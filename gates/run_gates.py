#!/usr/bin/env python3
"""Gates de qualidade: o mesmo script roda no GitHub Actions, no Azure Pipelines
e na maquina de quem desenvolve (pessoa ou agente).

Uso:  quality-gates [--base origin/main]

Compara o estado atual com o ponto em que a branch saiu da base e aplica:
  lint          ruff, com regras que premiam apagar codigo
  testes        pytest + cobertura das linhas alteradas
  arquitetura   contratos do import-linter declarados no pyproject.toml
  duplicacao    nenhum clone novo em relacao a base (jscpd)
  complexidade  funcao acima do limite nao pode nascer nem piorar (radon)
  sem-uso       funcao, classe ou metodo novo que ninguem chama (vulture)
  dependencias  aviso de biblioteca nova (a aprovacao e feita por revisor obrigatorio)

Sai com 0 se tudo passou, 1 se algum gate falhou, 2 se o ambiente esta incompleto.
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

VERSION = "0.2.0"
JSCPD = "jscpd@5.4.3"

DEFAULTS = {
    "source": "app",
    "tests": "tests",
    "diff_coverage_min": 70,
    "complexity_limit": 15,
    "ignore_decorators": [
        "@*.get", "@*.post", "@*.put", "@*.patch", "@*.delete", "@*.websocket",
        "@*.on_event", "@*.exception_handler", "@*.middleware", "@*.task", "@*.command",
        "@field_validator", "@model_validator", "@validator", "@root_validator",
    ],
}

# Minimo garantido, somado a configuracao de ruff do projeto (ou aos padroes do ruff):
# sem uso, argumento sem uso, codigo comentado, except generico.
RUFF_RULES = "F,ARG,ERA,BLE"

HINTS = {
    "lint": "Corrija o apontamento; varios tem correcao automatica (ruff check --fix). "
            "Codigo sem uso se apaga. Nao silencie a regra com noqa.",
    "testes": "Teste o comportamento novo. Teste sem assercao nao conta como cobertura.",
    "arquitetura": "Respeite a fronteira: mova o codigo para o modulo certo ou use a camada "
                   "compartilhada. Nao altere o contrato para passar.",
    "duplicacao": "Reutilize a implementacao que ja existe em vez de copiar. Se as duas "
                  "precisam existir, extraia a parte comum.",
    "complexidade": "Simplifique a logica. Nao fatie em funcoes minusculas so para baixar o numero.",
    "sem-uso": "Apague o codigo que ninguem chama. Nao crie um uso artificial.",
}


class SetupError(Exception):
    pass


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, text=True, capture_output=True, **kw)


def tool(name: str) -> str:
    """Executavel instalado junto com os gates, mesmo com o venv nao ativado."""
    search = str(Path(sys.executable).parent) + os.pathsep + os.environ.get("PATH", "")
    found = shutil.which(name, path=search)
    if not found:
        raise SetupError(f"'{name}' nao encontrado. Instale os gates no ambiente do projeto.")
    return found


def git(*args: str) -> str:
    proc = run(["git", *args])
    if proc.returncode != 0:
        raise SetupError(f"git {' '.join(args)}: {proc.stderr.strip()}")
    return proc.stdout


def load_config(root: Path) -> tuple[dict, dict]:
    pyproject = root / "pyproject.toml"
    data = tomllib.loads(pyproject.read_text()) if pyproject.exists() else {}
    config = {**DEFAULTS, **data.get("tool", {}).get("quality_gates", {})}
    return config, data


def resolve_base(cli_base: str | None) -> str:
    """Devolve o commit em que a branch atual saiu da base."""
    base = cli_base
    if not base and os.environ.get("GITHUB_BASE_REF"):
        base = "origin/" + os.environ["GITHUB_BASE_REF"]
    if not base and os.environ.get("SYSTEM_PULLREQUEST_TARGETBRANCH"):
        base = "origin/" + os.environ["SYSTEM_PULLREQUEST_TARGETBRANCH"].removeprefix("refs/heads/")
    base = base or "origin/main"
    if run(["git", "rev-parse", "--verify", "--quiet", base]).returncode != 0:
        if base.startswith("origin/"):
            branch = base.removeprefix("origin/")
            run(["git", "fetch", "--no-tags", "origin", f"{branch}:refs/remotes/origin/{branch}"])
        if run(["git", "rev-parse", "--verify", "--quiet", base]).returncode != 0:
            raise SetupError(f"base '{base}' nao encontrada. O checkout precisa do historico "
                             "completo (fetch-depth: 0) ou informe --base.")
    proc = run(["git", "merge-base", base, "HEAD"])
    if proc.returncode != 0:
        raise SetupError(f"sem ancestral comum entre '{base}' e HEAD. O checkout precisa do "
                         "historico completo (fetch-depth: 0).")
    return proc.stdout.strip()


def changed_files(merge_base: str) -> set[str]:
    tracked = git("diff", "--name-only", "--diff-filter=ACMR", merge_base).split("\n")
    untracked = git("ls-files", "--others", "--exclude-standard").split("\n")
    return {f for f in tracked + untracked if f}


def is_source(path: str, config: dict) -> bool:
    return path.endswith(".py") and path.startswith(config["source"].rstrip("/") + "/")


# --- gates: cada um devolve (status, linhas de detalhe) ----------------------

def gate_lint(config, **_):
    paths = [p for p in (config["source"], config["tests"]) if Path(p).exists()]
    proc = run([tool("ruff"), "check", *paths, "--extend-select", RUFF_RULES,
                "--extend-per-file-ignores", f"{config['tests']}/**:ARG",
                "--output-format", "concise", "--no-cache"])
    if proc.returncode == 0:
        return "PASSOU", []
    return "FALHOU", proc.stdout.strip().splitlines() or proc.stderr.strip().splitlines()[-5:]


def gate_tests(config, merge_base, tmp, **_):
    coverage_xml = tmp / "coverage.xml"
    proc = run([sys.executable, "-m", "pytest", config["tests"], "-q", "--no-header",
                f"--cov={config['source']}", f"--cov-report=xml:{coverage_xml}", "--cov-report="])
    if proc.returncode != 0:
        return "FALHOU", ["testes falharam:", *proc.stdout.strip().splitlines()[-15:]]
    proc = run([tool("diff-cover"), str(coverage_xml), "--compare-branch", merge_base,
                "--fail-under", str(config["diff_coverage_min"])])
    detail = [line for line in proc.stdout.splitlines() if line.strip() and not set(line) <= {"-"}]
    if proc.returncode != 0:
        return "FALHOU", [f"cobertura das linhas alteradas abaixo de {config['diff_coverage_min']}%:",
                          *detail, *proc.stderr.strip().splitlines()[-3:]]
    return "PASSOU", [line for line in detail if line.startswith(("Coverage", "No lines"))]


def gate_architecture(pyproject, **_):
    declared = "importlinter" in pyproject.get("tool", {}) or Path(".importlinter").exists()
    if not declared:
        return "FALHOU", ["arquitetura nao declarada: adicione os contratos em "
                          "[tool.importlinter] no pyproject.toml (modelo em examples/ no kit)."]
    proc = run([tool("lint-imports"), "--no-cache"])
    if proc.returncode == 0:
        return "PASSOU", [line for line in proc.stdout.splitlines() if line.startswith("Contracts:")]
    lines = proc.stdout.strip().splitlines()
    start = next((i for i, line in enumerate(lines) if "Broken contracts" in line), 0)
    return "FALHOU", lines[start:] + proc.stderr.strip().splitlines()[-3:]


def gate_duplication(config, merge_base, **_):
    if not shutil.which("npx"):
        raise SetupError("npx nao encontrado: o gate de duplicacao precisa do Node.js.")
    proc = run(["npx", "--yes", JSCPD, config["source"], "--format", "python",
                "--baseline-from-ref", merge_base, "--fail-on-new-clones",
                "--reporters", "console", "--no-colors", "--no-tips"])
    lines = [line for line in (proc.stdout + proc.stderr).splitlines() if line.strip()]
    return ("PASSOU", []) if proc.returncode == 0 else ("FALHOU", lines[-25:])


def complexities(source: str) -> dict[str, int]:
    from radon.complexity import cc_visit
    from radon.visitors import Function
    try:
        return {b.fullname: b.complexity for b in cc_visit(source) if isinstance(b, Function)}
    except SyntaxError:
        return {}


def gate_complexity(config, merge_base, changed, **_):
    limit = config["complexity_limit"]
    problems = []
    for path in sorted(f for f in changed if is_source(f, config)):
        head = complexities(Path(path).read_text())
        old = run(["git", "show", f"{merge_base}:{path}"])
        base = complexities(old.stdout) if old.returncode == 0 else {}
        for name, cc in sorted(head.items()):
            if cc <= limit:
                continue
            if name not in base:
                problems.append(f"{path}: {name} nasceu com complexidade {cc} (limite {limit})")
            elif cc > base[name]:
                problems.append(f"{path}: {name} piorou de {base[name]} para {cc} (limite {limit})")
    return ("FALHOU", problems) if problems else ("PASSOU", [])


def gate_unused(config, changed, **_):
    cmd = [tool("vulture"), config["source"], "--min-confidence", "60",
           "--ignore-decorators", ",".join(config["ignore_decorators"])]
    if Path("vulture_whitelist.py").exists():
        cmd.append("vulture_whitelist.py")
    proc = run(cmd)
    if proc.returncode not in (0, 3):  # 3 = encontrou codigo sem uso; outro valor = vulture nao rodou
        raise SetupError(f"vulture falhou: {(proc.stderr or proc.stdout).strip()[-300:]}")
    pattern = re.compile(r"^(.+?):(\d+): unused (function|class|method) '(.+?)'")
    found = []
    for line in proc.stdout.splitlines():
        m = pattern.match(line)
        if m and m.group(1) in changed:
            found.append(f"{m.group(1)}:{m.group(2)}: {m.group(3)} '{m.group(4)}' sem uso")
    return ("FALHOU", found) if found else ("PASSOU", [])


def requirement_names(text: str) -> set[str]:
    names = set()
    for line in text.splitlines():
        m = re.match(r"\s*([A-Za-z0-9][A-Za-z0-9._-]*)", line)
        if m and not line.lstrip().startswith(("#", "-")):
            names.add(m.group(1).lower().replace("_", "-"))
    return names


def dependencies(files: dict[str, str]) -> set[str]:
    names = set()
    for path, text in files.items():
        if path.endswith(".toml"):
            try:
                project = tomllib.loads(text).get("project", {})
            except tomllib.TOMLDecodeError:
                continue
            specs = list(project.get("dependencies", []))
            for extra in project.get("optional-dependencies", {}).values():
                specs += extra
            names |= requirement_names("\n".join(specs))
        else:
            names |= requirement_names(text)
    return names


def gate_dependencies(merge_base, **_):
    manifests = ["pyproject.toml", *sorted(str(p) for p in Path(".").glob("requirements*.txt"))]
    head = {p: Path(p).read_text() for p in manifests if Path(p).exists()}
    base = {}
    for path in manifests:
        old = run(["git", "show", f"{merge_base}:{path}"])
        if old.returncode == 0:
            base[path] = old.stdout
    added = sorted(dependencies(head) - dependencies(base))
    if added:
        return "AVISO", [f"dependencia nova: {', '.join(added)}. Exige aprovacao do revisor "
                         "obrigatorio dos arquivos de dependencia."]
    return "PASSOU", []


GATES = [
    ("lint", gate_lint),
    ("testes", gate_tests),
    ("arquitetura", gate_architecture),
    ("duplicacao", gate_duplication),
    ("complexidade", gate_complexity),
    ("sem-uso", gate_unused),
    ("dependencias", gate_dependencies),
]


def publish(results: list[tuple[str, str, list[str]]]) -> None:
    """Resumo no log e, quando houver, na pagina do pipeline (GitHub ou Azure)."""
    rows = ["| Gate | Resultado |", "|---|---|", *[f"| {n} | {s} |" for n, s, _ in results]]
    markdown = "\n".join(["### Gates de qualidade", "", *rows, ""])
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as fh:
            fh.write(markdown + "\n")
    if os.environ.get("TF_BUILD"):
        # fora do diretorio temporario do script: o agente do Azure le o arquivo depois
        summary = Path(os.environ.get("AGENT_TEMPDIRECTORY", tempfile.gettempdir())) / "gates.md"
        summary.write_text(markdown)
        print(f"##vso[task.uploadsummary]{summary}")
    for name, status, _ in results:
        if status == "FALHOU":
            if os.environ.get("GITHUB_ACTIONS"):
                print(f"::error title=Gate {name}::{HINTS[name]}")
            if os.environ.get("TF_BUILD"):
                print(f"##vso[task.logissue type=error]Gate {name}: {HINTS[name]}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--base", help="ref da branch de destino (padrao: detecta no CI, senao origin/main)")
    args = parser.parse_args()

    root = Path(git("rev-parse", "--show-toplevel").strip())
    os.chdir(root)
    config, pyproject = load_config(root)
    merge_base = resolve_base(args.base)
    changed = changed_files(merge_base)
    print(f"gates {VERSION} | base {merge_base[:10]} | {len(changed)} arquivo(s) alterado(s)\n")

    results = []
    with tempfile.TemporaryDirectory() as tmp_name:
        for name, gate in GATES:
            status, detail = gate(config=config, pyproject=pyproject, merge_base=merge_base,
                                  changed=changed, tmp=Path(tmp_name))
            results.append((name, status, detail))
            print(f"[{status}] {name}")
            for line in detail:
                print(f"    {line}")
            if status == "FALHOU":
                print(f"    Como corrigir: {HINTS[name]}")
    print()
    publish(results)

    failed = [name for name, status, _ in results if status == "FALHOU"]
    print(f"Resultado: {'FALHOU em ' + ', '.join(failed) if failed else 'todos os gates passaram'}")
    return 1 if failed else 0


def cli() -> None:
    try:
        sys.exit(main())
    except SetupError as exc:
        print(f"Ambiente incompleto: {exc}", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    cli()
