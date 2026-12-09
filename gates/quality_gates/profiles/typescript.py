"""Modulo de front: TypeScript e JavaScript, incluindo JSX e TSX.

lint         Biome
arquitetura  dependency-cruiser, com as regras declaradas pelo projeto
sem-uso      knip: arquivo que ninguem importa e export que ninguem usa

As ferramentas rodam via npx nas versoes fixadas aqui, sem depender do que o projeto
tem instalado, para o resultado ser o mesmo em todos os projetos.
"""
from __future__ import annotations

import json
import re

from ..common import ConfigurationError, Context, Result, SetupError, npx, project_dir, run
from ..redaction import sanitize

NAME = "typescript"

BIOME = "@biomejs/biome@2.6.9"
DEPCRUISE = "dependency-cruiser@18.9.0"
KNIP = "knip@6.48.0"
# Compilador que o dependency-cruiser e o knip usam para ler o codigo. A serie 7.0 do
# TypeScript nao serve: sem um compilador compativel, o dependency-cruiser nao enxerga
# os arquivos e passaria em silencio.
TYPESCRIPT = "typescript@6.0.3"

DEFAULTS = {
    "source": "src",
    # Convencao: o projeto expoe um script `test:coverage` que roda os testes com o
    # runner dele (vitest, jest, node) e grava a cobertura em LCOV no caminho abaixo.
    "test_command": "npm run test:coverage",
    "coverage_report": "coverage/lcov.info",
    "duplication_format": "typescript,tsx,javascript,jsx",
    # no front os testes costumam ficar ao lado do codigo, e bloco repetido em teste e comum
    "duplication_ignore": "**/*.test.*,**/*.spec.*",
    "manifests": ["package.json"],
}

HINTS = {
    "lint": "Corrija o apontamento; varios tem correcao automatica "
            "(npx @biomejs/biome lint --write). Codigo sem uso se apaga. "
            "Nao silencie a regra com biome-ignore.",
    "arquitetura": "Respeite a fronteira: mova o codigo para o modulo certo ou use a pasta "
                   "compartilhada. Nao altere a regra para passar.",
    "sem-uso": "Apague o export ou o arquivo que ninguem importa. Nao crie um uso artificial.",
}

# Minimo garantido mesmo quando o projeto tem configuracao propria do Biome.
LINT_FLOOR = ["correctness/noUnusedImports", "correctness/noUnusedVariables",
              "correctness/noUnusedFunctionParameters"]

ARCHITECTURE_CONFIGS = (".dependency-cruiser.cjs", ".dependency-cruiser.js",
                        ".dependency-cruiser.mjs", ".dependency-cruiser.json")
# Violacoes que ja existiam quando o projeto adotou o kit. Com este arquivo na raiz, so
# violacao nova bloqueia.
KNOWN_VIOLATIONS = ".dependency-cruiser-known-violations.json"


def _biome(ctx: Context, command: list[str]) -> list[str]:
    """Apontamentos do Biome que valem para esta branch.

    Codigo sem uso bloqueia em qualquer ponto de um arquivo que a branch tocou. As demais
    regras so bloqueiam nas linhas que a branch adicionou ou alterou.
    """
    proc = run(command)
    try:
        diagnostics = json.loads(proc.stdout)["diagnostics"]
    except (json.JSONDecodeError, KeyError) as exc:
        raise SetupError(f"biome falhou: {sanitize(proc.stderr or proc.stdout).strip()[-300:]}") from exc
    lines = []
    for item in diagnostics:
        location = item.get("location") or {}
        start = location.get("start") or {}
        # o caminho vem da ferramenta; o git e `changed` usam so a barra normal
        path = location.get("path", "").replace("\\", "/")
        line, rule = start.get("line"), item.get("category", "")
        if item.get("severity") not in ("error", "warning") or path not in ctx.changed:
            continue
        if "noUnused" in rule or ctx.is_new_line(path, line):
            lines.append(f"{path}:{line}:{start.get('column', '?')} {rule}: {item.get('message', '')}")
    return lines


def gate_lint(ctx: Context) -> Result:
    command = npx([BIOME], "biome", "lint", ctx.config["source"], "--error-on-warnings",
                  "--reporter=json", "--colors=off", "--no-errors-on-unmatched",
                  "--max-diagnostics=none")
    problems = _biome(ctx, command)
    if any((ctx.root / name).exists() for name in ("biome.json", "biome.jsonc")):
        floor = _biome(ctx, [*command, *[f"--only={rule}" for rule in LINT_FLOOR]])
        problems += [line for line in floor if line not in problems]
    return ("FALHOU", problems) if problems else ("PASSOU", [])


def gate_architecture(ctx: Context) -> Result:
    config = next((name for name in ARCHITECTURE_CONFIGS if (ctx.root / name).exists()), None)
    if not config:
        return "FALHOU", ["arquitetura nao declarada: adicione as regras em .dependency-cruiser.cjs "
                          "na raiz do projeto (modelo em examples/ no kit)."]
    command = npx([DEPCRUISE, TYPESCRIPT], "depcruise", ctx.config["source"],
                  "--config", config, "--output-type", "err")
    if (ctx.root / KNOWN_VIOLATIONS).exists():
        command += ["--ignore-known", KNOWN_VIOLATIONS]
    proc = run(command)
    output = proc.stdout + proc.stderr
    # Com um Node fora da faixa que ele aceita, o dependency-cruiser sai com erro: isso nao e violacao.
    unsupported = re.search(r"Your node version \(([^)]+)\) is not supported", output)
    if unsupported:
        accepted = re.search(r"runs on these node versions:\s*(\S+)", output)
        raise SetupError(f"o dependency-cruiser nao aceita o Node {unsupported.group(1)}"
                         + (f" (aceita {accepted.group(1)})" if accepted else "")
                         + ": troque a versao do Node deste terminal e rode de novo. "
                         "Isto nao e violacao de arquitetura.")
    if "missing-tsc-transpiler" in output or re.search(r"\b0 modules", output):
        raise SetupError("dependency-cruiser nao conseguiu ler nenhum arquivo de "
                         f"'{ctx.config['source']}': {sanitize(output).strip()[-300:]}")
    lines = [line.strip() for line in sanitize(output).splitlines() if line.strip()]
    if proc.returncode == 0:
        return "PASSOU", [line.lstrip("✔ ") for line in lines if "cruised" in line]
    return "FALHOU", lines


def gate_unused(ctx: Context) -> Result:
    folder = project_dir(ctx.config)
    if folder and not (ctx.root / folder / "package.json").is_file():
        raise ConfigurationError(f"`project_dir = \"{folder}\"`: nao ha package.json em {folder}/.")
    # O knip acha o projeto pelo package.json da pasta onde roda e devolve caminhos relativos
    # a ela; o resto do kit trabalha com caminhos relativos a raiz do repositorio.
    where = ["--directory", folder] if folder else []
    prefix = folder + "/" if folder else ""
    proc = run(npx([KNIP, TYPESCRIPT], "knip", "--reporter", "json", *where))
    try:
        issues = json.loads(proc.stdout)["issues"]
    except (json.JSONDecodeError, KeyError) as exc:
        raise SetupError(f"knip falhou: {sanitize(proc.stderr or proc.stdout).strip()[-300:]}") from exc
    found = []
    for issue in issues:
        path = prefix + issue.get("file", "").replace("\\", "/")
        if path not in ctx.changed or not ctx.in_source(path):
            continue
        if issue.get("files"):
            found.append(f"{path}: arquivo que ninguem importa")
        for kind, label in (("exports", "export"), ("types", "tipo")):
            for item in issue.get(kind, []):
                if ctx.is_new_line(path, item.get("line")):  # export antigo sem uso nao bloqueia
                    found.append(f"{path}:{item.get('line')}: {label} '{item.get('name')}' sem uso")
    return ("FALHOU", found) if found else ("PASSOU", [])


def dependency_names(files: dict[str, str]) -> set[str]:
    """Nomes das dependencias declaradas no package.json."""
    names: set[str] = set()
    for text in files.values():
        try:
            package = json.loads(text)
        except json.JSONDecodeError:
            continue
        for section in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
            names |= set(package.get(section) or {})
    return names


GATES = [
    ("lint", gate_lint),
    ("arquitetura", gate_architecture),
    ("sem-uso", gate_unused),
]
