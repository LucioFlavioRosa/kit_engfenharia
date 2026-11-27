"""Nucleo: gates que valem para qualquer linguagem.

Nada aqui conhece Python, Java ou TypeScript. O que varia por projeto vem da
configuracao (quality-gates.toml) ou dos padroes do modulo de linguagem.
"""
from __future__ import annotations

import shutil
import subprocess
import sys

from .common import CONFIG_FILE, Context, Result, SetupError, file_at, quote, run, tool

JSCPD = "jscpd@5.4.3"

DEFAULTS = {
    "diff_coverage_min": 70,   # % minimo de cobertura das linhas alteradas
    "complexity_limit": 15,    # acima disso, funcao nao pode nascer nem piorar
    "manifests": ["pyproject.toml", "requirements*.txt", "package.json", "pom.xml",
                  "build.gradle", "build.gradle.kts", "go.mod", "Cargo.toml", "*.csproj"],
}

HINTS = {
    "testes": "Teste o comportamento novo. Teste sem assercao nao conta como cobertura.",
    "duplicacao": "Reutilize a implementacao que ja existe em vez de copiar. Se as duas "
                  "precisam existir, extraia a parte comum.",
    "complexidade": "Simplifique a logica. Nao fatie em funcoes minusculas so para baixar o numero.",
}


def gate_tests(ctx: Context) -> Result:
    """Roda o comando de teste do projeto e exige cobertura nas linhas alteradas."""
    command = ctx.config.get("test_command")
    if not command:
        return "FALHOU", [f"`test_command` nao declarado em {CONFIG_FILE}."]
    declared = ctx.config.get("coverage_report")
    report = ctx.root / declared if declared else ctx.tmp / "coverage.xml"
    report.unlink(missing_ok=True)  # um relatorio antigo nao pode valer por este PR
    values = {"python": quote(sys.executable), "coverage_report": quote(str(report)),
              "source": ctx.config["source"], "tests": ctx.config.get("tests", "")}
    for key, value in values.items():
        command = command.replace("{" + key + "}", value)
    proc = subprocess.run(command, shell=True, text=True, capture_output=True)
    if proc.returncode != 0:
        return "FALHOU", ["testes falharam:", *(proc.stdout + proc.stderr).strip().splitlines()[-15:]]
    if not report.exists():
        return "FALHOU", [f"o comando de teste nao gerou o relatorio de cobertura em {report}."]

    minimum = ctx.config["diff_coverage_min"]
    proc = run([tool("diff-cover"), str(report), "--compare-branch", ctx.merge_base,
                "--fail-under", str(minimum)])
    detail = [line for line in proc.stdout.splitlines() if line.strip() and not set(line) <= {"-"}]
    if proc.returncode != 0:
        return "FALHOU", [f"cobertura das linhas alteradas abaixo de {minimum}%:",
                          *detail, *proc.stderr.strip().splitlines()[-3:]]
    return "PASSOU", [line for line in detail if line.startswith(("Coverage", "No lines"))]


def gate_duplication(ctx: Context) -> Result:
    """Nenhum bloco copiado que nao existia na branch de destino."""
    if not shutil.which("npx"):
        raise SetupError("npx nao encontrado: o gate de duplicacao precisa do Node.js.")
    cmd = ["npx", "--yes", JSCPD, ctx.config["source"], "--baseline-from-ref", ctx.merge_base,
           "--fail-on-new-clones", "--reporters", "console", "--no-colors", "--no-tips"]
    if ctx.config.get("duplication_format"):
        cmd += ["--format", ctx.config["duplication_format"]]
    proc = run(cmd)
    lines = [line for line in (proc.stdout + proc.stderr).splitlines() if line.strip()]
    return ("PASSOU", []) if proc.returncode == 0 else ("FALHOU", lines[-25:])


def complexities(path: str, code: str) -> dict[str, int] | None:
    """Complexidade por funcao, ou None se a linguagem do arquivo nao e suportada.

    Funcoes de mesmo nome no arquivo (metodos de classes diferentes) contam pela maior.
    """
    import lizard

    if lizard.get_reader_for(path) is None:
        return None
    result: dict[str, int] = {}
    for function in lizard.analyze_file.analyze_source_code(path, code).function_list:
        result[function.name] = max(result.get(function.name, 0), function.cyclomatic_complexity)
    return result


def gate_complexity(ctx: Context) -> Result:
    """Funcao acima do limite nao pode nascer nem piorar. Abaixo dele, cresce a vontade."""
    limit = ctx.config["complexity_limit"]
    problems = []
    for path in sorted(f for f in ctx.changed if ctx.in_source(f) and (ctx.root / f).is_file()):
        head = complexities(path, (ctx.root / path).read_text(errors="replace"))
        if head is None:
            continue
        base = complexities(path, file_at(ctx.merge_base, path) or "") or {}
        for name, value in sorted(head.items()):
            if value <= limit:
                continue
            if name not in base:
                problems.append(f"{path}: {name} nasceu com complexidade {value} (limite {limit})")
            elif value > base[name]:
                problems.append(f"{path}: {name} piorou de {base[name]} para {value} (limite {limit})")
    return ("FALHOU", problems) if problems else ("PASSOU", [])


def gate_dependencies(ctx: Context) -> Result:
    """Avisa quando o PR mexe nas dependencias. Quem bloqueia e o revisor obrigatorio."""
    manifests = sorted({str(path.relative_to(ctx.root)) for pattern in ctx.config["manifests"]
                        for path in ctx.root.glob(pattern) if path.is_file()})
    head = {path: (ctx.root / path).read_text(errors="replace") for path in manifests}
    base = {path: text for path in manifests if (text := file_at(ctx.merge_base, path)) is not None}
    approval = "Exige aprovacao do revisor obrigatorio dos arquivos de dependencia."

    names = getattr(ctx.profile, "dependency_names", None)
    if names:  # o modulo da linguagem sabe ler os arquivos e dizer o nome de cada dependencia
        added = sorted(names(head) - names(base))
        return ("AVISO", [f"dependencia nova: {', '.join(added)}. {approval}"]) if added else ("PASSOU", [])

    detail = []  # sem modulo: mostra as linhas novas de cada arquivo de dependencias
    for path in manifests:
        before = {line.strip() for line in base.get(path, "").splitlines()}
        new = [line.strip() for line in head[path].splitlines() if line.strip() and line.strip() not in before]
        detail += [f"{path}: + {line}" for line in new[:10]]
    return ("AVISO", [*detail, approval]) if detail else ("PASSOU", [])


GATES = [
    ("testes", gate_tests),
    ("duplicacao", gate_duplication),
    ("complexidade", gate_complexity),
    ("dependencias", gate_dependencies),
]
