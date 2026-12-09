"""Modulo Python: lint (ruff), docstring (opcional), arquitetura (import-linter) e codigo
sem uso (vulture)."""
from __future__ import annotations

import ast
import fnmatch
import re
from pathlib import Path

import tomllib

from ..common import CONFIG_FILE, ConfigurationError, Context, Result, SetupError, run, tool
from ..redaction import sanitize

NAME = "python"

DEFAULTS = {
    "source": "app",
    "tests": "tests",
    "test_command": "{python} -m pytest {tests} -q --no-header --cov={source} "
                    "--cov-report=xml:{coverage_report} --cov-report=",
    "duplication_format": "python",
    "manifests": ["pyproject.toml", "requirements*.txt"],
    # Decoradores com que um framework registra a funcao (rota, validador, tratador de
    # evento). A funcao conta como usada no gate sem-uso, e os argumentos dela nao sao
    # cobrados no lint: a assinatura e ditada pelo framework.
    "ignore_decorators": [
        "@*.get", "@*.post", "@*.put", "@*.patch", "@*.delete", "@*.websocket",
        "@*.on_event", "@*.exception_handler", "@*.middleware", "@*.task", "@*.command",
        "@*.listens_for", "@field_validator", "@model_validator", "@validator", "@root_validator",
    ],
    # Arquivos fora de `source` que usam o codigo dele (pontos de entrada). O que eles
    # chamam conta como usado no gate sem-uso. Os que nao existem sao ignorados.
    "entry_points": ["main.py"],
    # Gate docstring: desligado. Com `require_docstring = true`, funcao, metodo e classe
    # publicos novos precisam de docstring.
    "require_docstring": False,
}

HINTS = {
    "lint": "Corrija o apontamento; varios tem correcao automatica (ruff check --fix). "
            "Codigo sem uso se apaga. Nao silencie a regra com noqa.",
    "arquitetura": "Respeite a fronteira: mova o codigo para o modulo certo ou use a camada "
                   "compartilhada. Nao altere o contrato para passar.",
    "sem-uso": "Apague o codigo que ninguem chama. Nao crie um uso artificial.",
    "docstring": "Escreva a primeira linha com verbo no presente: o que o codigo faz, no "
                 "vocabulario do negocio, e de 3 a 5 sinonimos entre parenteses (ex.: Valida o "
                 "vencimento do boleto (prazo, data limite, expiracao)). E por esse texto que a "
                 "proxima busca no CodeGraph acha o codigo. Se houver parametro com regra, liste em "
                 "Args (uma linha cada) e o retorno em Returns. Nao registre historico nem decisao "
                 "no docstring: isso vai em docs/historico.md. Padrao completo: docs/docstring.md no kit.",
}

# Minimo garantido, somado a configuracao de ruff do projeto (ou aos padroes do ruff):
# sem uso, argumento sem uso, codigo comentado, except generico.
RUFF_RULES = "F,ARG,ERA,BLE"

# Import e variavel sem uso bloqueiam em qualquer ponto de um arquivo que a branch tocou:
# apagar e barato, e o import pode ter ficado sem uso por uma mudanca em outra linha. As
# demais regras so bloqueiam nas linhas que a branch adicionou ou alterou. Argumento sem
# uso fica nesse segundo grupo: tira-lo muda a assinatura e todos os que chamam a funcao.
UNUSED_RULES = ("F401", "F841")


def _registered_by_decorator(ctx: Context, path: str, line: int, argument: str, trees: dict) -> bool:
    """O argumento e de uma funcao que um framework registra por decorador?

    Em uma rota, a dependencia que exige login e um argumento que o corpo nao usa, e
    mesmo assim nao e codigo morto.
    """
    if path not in trees:
        try:
            trees[path] = ast.parse((ctx.root / path).read_text(encoding="utf-8", errors="replace"))
        except (OSError, SyntaxError):
            trees[path] = None
    if trees[path] is None:
        return False
    patterns = [pattern.lstrip("@") for pattern in ctx.config["ignore_decorators"]]
    for node in ast.walk(trees[path]):
        if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        spec = node.args
        arguments = [*spec.posonlyargs, *spec.args, *spec.kwonlyargs, *filter(None, (spec.vararg, spec.kwarg))]
        if any(arg.arg == argument and arg.lineno == line for arg in arguments):
            names = [ast.unparse(d.func if isinstance(d, ast.Call) else d) for d in node.decorator_list]
            return any(fnmatch.fnmatchcase(name, pattern) for name in names for pattern in patterns)
    return False


def _python_files_outside_source(ctx: Context) -> list[str]:
    """Arquivos Python que a branch alterou fora de `source` e de `tests`.

    O CI do projeto costuma rodar o ruff no repositorio todo, e o gate olhava so o codigo e os
    testes: uma mudanca em `scripts/` ou em `docs/` passava aqui e falhava la.
    """
    tests = ctx.config["tests"].strip("/")
    return sorted(path for path in ctx.changed
                  if path.endswith((".py", ".pyi")) and not ctx.in_source(path)
                  and not (tests and path.startswith(tests + "/")) and (ctx.root / path).is_file())


def gate_lint(ctx: Context) -> Result:
    paths = [p for p in (ctx.config["source"], ctx.config["tests"]) if (ctx.root / p).exists()]
    proc = run([tool("ruff"), "check", *paths, "--extend-select", RUFF_RULES,
                "--extend-per-file-ignores", f"{ctx.config['tests']}/**:ARG",
                "--output-format", "concise", "--no-cache"])
    if proc.returncode not in (0, 1):  # 1 = encontrou apontamentos; outro valor = ruff nao rodou
        raise SetupError(f"ruff falhou: {sanitize(proc.stderr or proc.stdout).strip()[-300:]}")
    output = proc.stdout
    outside = _python_files_outside_source(ctx)
    if outside:  # so a configuracao do projeto, sem o minimo do kit; `--force-exclude` respeita os `exclude` dela
        more = run([tool("ruff"), "check", *outside, "--force-exclude", "--output-format", "concise", "--no-cache"])
        if more.returncode not in (0, 1):
            raise SetupError(f"ruff falhou: {sanitize(more.stderr or more.stdout).strip()[-300:]}")
        output += "\n" + more.stdout
    problems = []
    trees: dict = {}
    for line in output.splitlines():
        m = re.match(r"^(.+?):(\d+):\d+: (\w+) ", line)
        # no Windows o ruff escreve o caminho com barra invertida; o git e `changed`, so com a normal
        path = m.group(1).replace("\\", "/") if m else ""
        if not m or path not in ctx.changed:
            continue
        argument = re.search(r"`(\w+)`", line) if m.group(3).startswith("ARG") else None
        if argument and _registered_by_decorator(ctx, path, int(m.group(2)), argument.group(1), trees):
            continue
        if m.group(3).startswith(UNUSED_RULES) or ctx.is_new_line(path, m.group(2)):
            problems.append(path + line[len(m.group(1)):])  # o relatorio sai igual em qualquer sistema
    return ("FALHOU", problems) if problems else ("PASSOU", [])


def gate_architecture(ctx: Context) -> Result:
    pyproject = ctx.root / "pyproject.toml"
    data = tomllib.loads(pyproject.read_text(encoding="utf-8")) if pyproject.exists() else {}
    declared = "importlinter" in data.get("tool", {}) or (ctx.root / ".importlinter").exists()
    if not declared:
        return "FALHOU", ["arquitetura nao declarada: adicione os contratos em "
                          "[tool.importlinter] no pyproject.toml (modelo em examples/ no kit)."]
    proc = run([tool("lint-imports"), "--no-cache"])
    if proc.returncode == 0:
        return "PASSOU", [line for line in proc.stdout.splitlines() if line.startswith("Contracts:")]
    lines = sanitize(proc.stdout).strip().splitlines()
    start = next((i for i, line in enumerate(lines) if "Broken contracts" in line), 0)
    return "FALHOU", lines[start:] + sanitize(proc.stderr).strip().splitlines()[-3:]


def gate_unused(ctx: Context) -> Result:
    declared = ctx.config.get("entry_points") or []
    entries = [path for path in ([declared] if isinstance(declared, str) else declared)
               if (ctx.root / path).exists() and not ctx.in_source(path)]
    cmd = [tool("vulture"), ctx.config["source"], *entries, "--min-confidence", "60",
           "--ignore-decorators", ",".join(ctx.config["ignore_decorators"])]
    if (ctx.root / "vulture_whitelist.py").exists():
        cmd.append("vulture_whitelist.py")
    proc = run(cmd)
    if proc.returncode not in (0, 3):  # 3 = encontrou codigo sem uso; outro valor = vulture nao rodou
        raise SetupError(f"vulture falhou: {sanitize(proc.stderr or proc.stdout).strip()[-300:]}")
    pattern = re.compile(r"^(.+?):(\d+): unused (function|class|method) '(.+?)'")
    found = []
    for line in proc.stdout.splitlines():
        m = pattern.match(line)
        # no Windows o vulture escreve o caminho com barra invertida; o git e `changed`, so com a normal
        path = m.group(1).replace("\\", "/") if m else ""
        # os pontos de entrada so emprestam os usos: o que se cobra continua sendo `source`
        if m and ctx.in_source(path) and path in ctx.changed and ctx.is_new_line(path, m.group(2)):
            found.append(f"{path}:{m.group(2)}: {m.group(3)} '{m.group(4)}' sem uso")
    return ("FALHOU", found) if found else ("PASSOU", [])


def _is_accessor_or_overload(node: ast.AST) -> bool:
    """Setter, deleter e overload repetem o nome de outro codigo e nao ganham docstring."""
    names = [ast.unparse(d.func if isinstance(d, ast.Call) else d) for d in node.decorator_list]
    return any(name.split(".")[-1] in ("setter", "deleter", "overload") for name in names)


def _missing_docstrings(tree: ast.Module) -> list[tuple[int, str, str]]:
    """(linha, tipo, nome) de funcao, metodo e classe publicos sem docstring.

    Publico e o que nao comeca com sublinhado, no topo do modulo ou direto no corpo de uma
    classe publica. Funcao dentro de funcao e classe dentro de classe (a `Config` do
    Pydantic, por exemplo) nao sao interface e ficam de fora.
    """
    found = []

    def check(node: ast.AST, kind: str) -> None:
        if not node.name.startswith("_") and not (ast.get_docstring(node) or "").strip():
            found.append((node.lineno, kind, node.name))

    for node in tree.body:
        if isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
            check(node, "classe")
            for member in node.body:
                if (isinstance(member, ast.FunctionDef | ast.AsyncFunctionDef)
                        and not _is_accessor_or_overload(member)):
                    check(member, "metodo")
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and not _is_accessor_or_overload(node):
            check(node, "funcao")
    return found


def gate_docstring(ctx: Context) -> Result:
    """Funcao, metodo ou classe publicos novos precisam de docstring (opcional).

    O texto do docstring e o que a busca do CodeGraph enxerga: sem ele, o codigo so e
    achado por quem ja sabe o nome. O gate confere que o docstring existe, nao que e bom.
    """
    required = ctx.config.get("require_docstring", False)
    if not isinstance(required, bool):
        raise ConfigurationError(f"`require_docstring` em {CONFIG_FILE} deve ser true ou false.")
    if not required:
        return "DESLIGADO", [f"sem `require_docstring = true` em {CONFIG_FILE}: docstring em codigo "
                             "novo nao e exigido."]
    patterns = ctx.config["test_files"]
    tests = ctx.config["tests"].strip("/")
    problems = []
    for path in sorted(ctx.changed):
        name = path.rsplit("/", 1)[-1]
        is_test = (path.startswith(tests + "/")
                   or any(fnmatch.fnmatchcase(name, p) or fnmatch.fnmatchcase(path, p) for p in patterns))
        if not (path.endswith(".py") and ctx.in_source(path) and not is_test
                and (ctx.root / path).is_file()):
            continue
        try:
            tree = ast.parse((ctx.root / path).read_text(encoding="utf-8", errors="replace"))
        except SyntaxError:
            continue  # o lint acusa o arquivo que nao compila
        problems += [f"{path}:{line}: {kind} '{symbol}' sem docstring"
                     for line, kind, symbol in _missing_docstrings(tree) if ctx.is_new_line(path, line)]
    return ("FALHOU", problems) if problems else ("PASSOU", [])


def _requirement_names(text: str) -> set[str]:
    names = set()
    for line in text.splitlines():
        m = re.match(r"\s*([A-Za-z0-9][A-Za-z0-9._-]*)", line)
        if m and not line.lstrip().startswith(("#", "-")):
            names.add(m.group(1).lower().replace("_", "-"))
    return names


def dependency_names(files: dict[str, str]) -> set[str]:
    """Nomes das dependencias declaradas em pyproject.toml e requirements*.txt."""
    names = set()
    for path, text in files.items():
        if Path(path).suffix == ".toml":
            try:
                project = tomllib.loads(text).get("project", {})
            except tomllib.TOMLDecodeError:
                continue
            specs = list(project.get("dependencies", []))
            for extra in project.get("optional-dependencies", {}).values():
                specs += extra
            names |= _requirement_names("\n".join(specs))
        else:
            names |= _requirement_names(text)
    return names


GATES = [
    ("lint", gate_lint),
    ("docstring", gate_docstring),
    ("arquitetura", gate_architecture),
    ("sem-uso", gate_unused),
]
