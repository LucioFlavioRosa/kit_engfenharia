"""Modulo Python: lint (ruff), arquitetura (import-linter) e codigo sem uso (vulture)."""
from __future__ import annotations

import ast
import fnmatch
import re
from pathlib import Path

import tomllib

from ..common import Context, Result, SetupError, run, tool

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
}

HINTS = {
    "lint": "Corrija o apontamento; varios tem correcao automatica (ruff check --fix). "
            "Codigo sem uso se apaga. Nao silencie a regra com noqa.",
    "arquitetura": "Respeite a fronteira: mova o codigo para o modulo certo ou use a camada "
                   "compartilhada. Nao altere o contrato para passar.",
    "sem-uso": "Apague o codigo que ninguem chama. Nao crie um uso artificial.",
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


def gate_lint(ctx: Context) -> Result:
    paths = [p for p in (ctx.config["source"], ctx.config["tests"]) if (ctx.root / p).exists()]
    proc = run([tool("ruff"), "check", *paths, "--extend-select", RUFF_RULES,
                "--extend-per-file-ignores", f"{ctx.config['tests']}/**:ARG",
                "--output-format", "concise", "--no-cache"])
    if proc.returncode not in (0, 1):  # 1 = encontrou apontamentos; outro valor = ruff nao rodou
        raise SetupError(f"ruff falhou: {(proc.stderr or proc.stdout).strip()[-300:]}")
    problems = []
    trees: dict = {}
    for line in proc.stdout.splitlines():
        m = re.match(r"^(.+?):(\d+):\d+: (\w+) ", line)
        if not m or m.group(1) not in ctx.changed:
            continue
        argument = re.search(r"`(\w+)`", line) if m.group(3).startswith("ARG") else None
        if argument and _registered_by_decorator(ctx, m.group(1), int(m.group(2)), argument.group(1), trees):
            continue
        if m.group(3).startswith(UNUSED_RULES) or ctx.is_new_line(m.group(1), m.group(2)):
            problems.append(line)
    return ("FALHOU", problems) if problems else ("PASSOU", [])


def gate_architecture(ctx: Context) -> Result:
    pyproject = ctx.root / "pyproject.toml"
    data = tomllib.loads(pyproject.read_text()) if pyproject.exists() else {}
    declared = "importlinter" in data.get("tool", {}) or (ctx.root / ".importlinter").exists()
    if not declared:
        return "FALHOU", ["arquitetura nao declarada: adicione os contratos em "
                          "[tool.importlinter] no pyproject.toml (modelo em examples/ no kit)."]
    proc = run([tool("lint-imports"), "--no-cache"])
    if proc.returncode == 0:
        return "PASSOU", [line for line in proc.stdout.splitlines() if line.startswith("Contracts:")]
    lines = proc.stdout.strip().splitlines()
    start = next((i for i, line in enumerate(lines) if "Broken contracts" in line), 0)
    return "FALHOU", lines[start:] + proc.stderr.strip().splitlines()[-3:]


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
        raise SetupError(f"vulture falhou: {(proc.stderr or proc.stdout).strip()[-300:]}")
    pattern = re.compile(r"^(.+?):(\d+): unused (function|class|method) '(.+?)'")
    found = []
    for line in proc.stdout.splitlines():
        m = pattern.match(line)
        # os pontos de entrada so emprestam os usos: o que se cobra continua sendo `source`
        if (m and ctx.in_source(m.group(1)) and m.group(1) in ctx.changed
                and ctx.is_new_line(m.group(1), m.group(2))):
            found.append(f"{m.group(1)}:{m.group(2)}: {m.group(3)} '{m.group(4)}' sem uso")
    return ("FALHOU", found) if found else ("PASSOU", [])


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
    ("arquitetura", gate_architecture),
    ("sem-uso", gate_unused),
]
