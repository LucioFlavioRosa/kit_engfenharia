"""Seleção conservadora de testes para iteração local. CI sempre usa os gates completos."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from .. import graph_context as graph
from ..cli import load_config, run_checks
from ..common import changed_files, git, resolve_base
from ..policy import POLICY_NAMES
from ..report import Report
from .files import target

CI = (
    "CI",
    "GITHUB_ACTIONS",
    "TF_BUILD",
    "GITHUB_BASE_REF",
    "SYSTEM_PULLREQUEST_TARGETBRANCH",
)
# Retorne só a categoria. O texto de uma linha pode conter senhas.
SENSITIVE = re.compile(
    r"(?<![a-z0-9])(?P<auth>(?:(?:un|re|o)?auth(?:2|n|z|enticate\w*|entic\w*|oriz\w*|oris\w*)?|"
    r"autoriz\w*|permiss\w*|acesso|role|acl|jwt|login))(?=$|[^a-z0-9])|"
    r"(?<![a-z0-9])(?P<credencial>tokens?|passwords?|senhas?|secrets?|segredos?|credentials?|api[_ -]?key)(?![a-z0-9])|"
    r"(?P<isolamento>(?:organization|tenant)[_ -]?id)|"
    r"(?<![a-z0-9])(?P<estrutura>migrat\w*|migraç\w*|contrat\w*|contract\w*|schemas?)(?![a-z0-9])|"
    r"(?<![a-z0-9])(?P<concorrencia>concurr\w*|threads?|locks?|locking)(?![a-z0-9])|"
    r"(?<![a-z0-9])(?P<operacao>delete|drop|grant|revoke|truncate|subprocess|eval|exec)(?![a-z0-9])",
    re.IGNORECASE,
)


def signal(text):
    words = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", text)
    match = SENSITIVE.search(words) or SENSITIVE.search(text)
    return match.lastgroup if match else None


PY_TEST = re.compile(r"(?:test_[\w-]+|[\w-]+_test)\.py$")
JS_TEST = re.compile(r"\.(?:test|spec)\.[cm]?[jt]sx?$")
DOC = re.compile(
    r"(?:docs/[\w./ -]+\.(?:md|rst|txt)|(?:readme|changelog|contributing)(?:\.md|\.rst)?)$",
    re.IGNORECASE,
)


def decision(mode, reason, files=()):
    return {"mode": mode, "reason": reason, "tests": sorted(files)}


def safe_name(path):
    return (
        isinstance(path, str)
        and re.fullmatch(r"[\w][\w./ -]*", path)
        and all(not part.startswith((".", "-")) for part in path.split("/"))
    )


def is_test(path, language):
    if not safe_name(path):
        return False
    if language == "typescript":
        return bool(JS_TEST.search(path))
    return bool(PY_TEST.fullmatch(Path(path).name))


class IndexUnavailable(ValueError):
    """O índice não é utilizável para esta seleção."""


def affected(paths, language):
    if not paths:
        return set()
    if len(paths) > 16:
        raise ValueError
    try:
        ready = graph._ready(git("rev-parse", "HEAD").strip())
    except graph.ERRORS as exc:
        raise IndexUnavailable from exc
    if not ready:
        raise IndexUnavailable
    tests = set()
    for path in sorted(paths):
        # Consultas individuais impedem que um arquivo sem cobertura seja ocultado por outro.
        result = graph._query("affected", "--depth", "3", "--", path)
        rows = result["affectedTests"]
        if result["changedFiles"] != [path] or not isinstance(rows, list) or not rows:
            raise ValueError
        for name in rows:
            if not is_test(name, language) or not target(Path.cwd(), name).is_file():
                raise ValueError
            tests.add(name)
    return tests


def classify(changed, language, source):
    direct, modules = set(), set()
    extensions = {".py"} if language == "python" else graph.EXTENSIONS - {".py", ".pyi"}
    for name in changed:
        if DOC.fullmatch(name):
            continue
        if is_test(name, language):
            direct.add(name)
        elif (
            Path(name).suffix in extensions
            and Path(name).name not in ("__init__.py", "conftest.py")
            and (source == "." or name.startswith(source + "/"))
        ):
            modules.add(name)
        else:
            raise ValueError
    return direct, modules


def high_risk(base, changed):
    if git(
        "diff", "--no-renames", "--name-only", "--diff-filter=DT", base, "--"
    ).strip():
        return "Remoção ou mudança de tipo"
    for path in sorted(changed):
        if not safe_name(path):
            return "Caminho não reconhecido"
        if category := signal(path):
            return f"Mudança sensível no caminho ({category})"
        file = target(Path.cwd(), path)
        if (
            not file.is_file()
            or file.stat().st_size > 131072
            or path == "CODEOWNERS"
            or any(file.match(p) for p in POLICY_NAMES)
        ):
            return "Política ou arquivo sem leitura segura"
        if not DOC.fullmatch(path) and (
            category := signal(file.read_text(encoding="utf-8"))
        ):
            return f"Mudança sensível no arquivo ({category})"
    # Incluir também remoções, ignorando cabeçalhos e nomes de funções do Git.
    for row in git("diff", "--no-ext-diff", "-U0", base, "--").splitlines():
        if (
            row.startswith(("+", "-"))
            and not row.startswith(("+++ b/", "--- a/"))
            and (category := signal(row))
        ):
            return f"Mudança sensível no diff ({category})"
    return None


def runner(module, config):
    if not module or module.NAME not in ("python", "typescript"):
        return None
    if config.get("test_command") != module.DEFAULTS["test_command"] or config.get(
        "project_dir"
    ):
        return None
    if module.NAME == "python":
        return [sys.executable, "-m", "pytest", "-q", "--"]
    pkg = json.loads(Path("package.json").read_text(encoding="utf-8"))
    vitest = Path("node_modules/vitest/vitest.mjs")
    if not vitest.is_file() or not re.fullmatch(
        r"vitest(?: run)? --coverage", pkg["scripts"]["test:coverage"]
    ):
        return None
    return ["node", str(vitest), "run"]


def choose(base, risk):
    if any(os.environ.get(k) for k in CI) or risk == "critical":
        return decision("full", "CI ou risco crítico"), None
    config, module = load_config(Path.cwd())
    changed = changed_files(base)
    try:
        if reason := high_risk(base, changed):
            return decision("full", reason), None
        if any(
            Path(f).match(p) for p in config.get("policy_paths", []) for f in changed
        ):
            return decision("full", "Política do projeto"), None
        if all(DOC.fullmatch(p) for p in changed):
            return decision("static", "Documentação ou nenhuma mudança"), None
        cmd = runner(module, config)
        if not cmd:
            return decision(
                "full", "Comando de testes ou módulo sem seleção segura"
            ), None
        direct, modules = classify(changed, module.NAME, config["source"])
        selected = direct | affected(modules, module.NAME)
        if not selected or len(selected) > 32:
            raise ValueError
        return decision(
            "targeted", "Testes alterados e dependências identificadas", selected
        ), cmd
    except IndexUnavailable:
        return decision(
            "full",
            "Índice indisponível ou desatualizado. Confira codegraph status e codegraph sync.",
        ), None
    except graph.ERRORS:
        return decision(
            "full", "Impacto incerto ou sem testes relacionados verificáveis"
        ), None


def quick(argv):
    parser = argparse.ArgumentParser(prog="quality-gates quick", description=__doc__)
    parser.add_argument(
        "--plan", action="store_true", help="mostrar prévia JSON sem executar gates"
    )
    parser.add_argument("--base")
    parser.add_argument(
        "--risk", choices=("light", "normal", "critical"), default="normal"
    )
    args = parser.parse_args(argv)
    os.chdir(git("rev-parse", "--show-toplevel").strip())
    base = resolve_base(args.base)
    plan, runner_cmd = choose(base, args.risk)
    if args.plan:
        print(json.dumps(plan, ensure_ascii=False, indent=2))
        return 0
    partial = plan["mode"] != "full"
    print(f"{plan['mode']} · {plan['reason']}", flush=True)
    if partial:
        print(
            "Validação parcial local. A integração exige os gates completos.",
            flush=True,
        )
    status = run_checks(base, Report(), ["testes"] if partial else [])
    if runner_cmd:
        print("Testes selecionados · " + ", ".join(plan["tests"]), flush=True)
        result = subprocess.run([*runner_cmd, *plan["tests"]], check=False)
        if result.returncode:
            return 1 if result.returncode == 1 else 2
    return status
