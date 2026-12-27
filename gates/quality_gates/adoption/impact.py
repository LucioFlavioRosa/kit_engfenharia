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
SENSITIVE = re.compile(
    r"auth|permiss|acesso|token|password|senha|secret|segredo|credential|organization_id|tenant_id|"
    r"migrat|migraç|contrat|contract|schema|concurr|thread|\block\b|\bdelete\b|\bdrop\b|"
    r"\bgrant\b|\brevoke\b|\btruncate\b|\bsubprocess\b|\beval\(|\bexec\(",
    re.IGNORECASE,
)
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


def affected(paths, language):
    if not paths:
        return set()
    if len(paths) > 16 or not graph._ready(git("rev-parse", "HEAD").strip()):
        raise ValueError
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
        return True
    for path in changed:
        if not safe_name(path) or SENSITIVE.search(path):
            return True
        file = target(Path.cwd(), path)
        if (
            not file.is_file()
            or file.stat().st_size > 131072
            or path == "CODEOWNERS"
            or any(file.match(p) for p in POLICY_NAMES)
        ):
            return True
        if not DOC.fullmatch(path) and SENSITIVE.search(
            file.read_text(encoding="utf-8")
        ):
            return True
    return bool(SENSITIVE.search(git("diff", "--no-ext-diff", "-U0", base, "--")))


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
        if high_risk(base, changed) or any(
            Path(f).match(p) for p in config.get("policy_paths", []) for f in changed
        ):
            return decision("full", "Mudança sensível, remoção ou política"), None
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
    except graph.ERRORS:
        return decision("full", "Impacto incerto ou índice indisponível"), None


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
