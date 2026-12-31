"""Evidência de execução comum à estação e aos gates diretos do CI."""

from __future__ import annotations

import json
import os
import re
import shutil
import shlex
import xml.etree.ElementTree as ET
from pathlib import Path

from .common import ConfigurationError, quote
from .redaction import sanitize


def policy(config, station=None):
    settings = config.get("test_evidence", {})
    if not isinstance(settings, dict) or settings.keys() - {
        "min_tests",
        "required_suites",
        "allowed_skips",
    }:
        raise ConfigurationError("Confira as opções de [test_evidence].")
    minimum = settings.get("min_tests", 1)
    if type(minimum) is not int or minimum < 1:
        raise ConfigurationError("test_evidence.min_tests deve ser inteiro positivo.")
    for key in ("required_suites", "allowed_skips"):
        items = settings.get(key, [])
        if not isinstance(items, list) or not all(
            isinstance(item, str) and item.strip() and not set("*?") & set(item)
            for item in items
        ):
            raise ConfigurationError(f"test_evidence.{key} exige nomes exatos.")
    cmd = config.get("test_command", "")
    if station is None and "test_evidence" not in config:
        ci = any(
            os.getenv(key, "").lower() in ("true", "1")
            for key in ("TF_BUILD", "GITHUB_ACTIONS", "CI")
        )
        if not ci or not (
            re.search(r"\bpytest\b", cmd) or vitest(cmd, config) or "{kit_junit}" in cmd
        ):
            return None
    options = dict(station or {})
    options["min_tests"] = max(minimum, options.get("min_tests", 1))
    options["required_suites"] = sorted(
        set(settings.get("required_suites", []))
        | set(options.get("required_suites", []))
    )
    if "test_evidence" in config:
        allowed = set(settings.get("allowed_skips", []))
        if station is not None:
            allowed.intersection_update(options.get("allowed_skips", []))
        options["allowed_skips"] = sorted(allowed)
    return options


def evidence(path, options):
    """Exigir JUnit desta execução. Um pulo de módulo pode ocultar muitos testes."""
    result = {
        "complete": False,
        "executed": 0,
        "failed": 0,
        "skipped": 0,
        "passed": 0,
        "failures": [],
        "skips": [],
        "reason": "missing_report",
    }
    if not path.is_file() or path.is_symlink() or path.stat().st_size > 64_000_000:
        return result
    try:
        raw = path.read_bytes()
        if b"<!DOCTYPE" in raw.upper() or b"\0" in raw:
            return result
        root = ET.fromstring(raw)
        if root.tag not in {"testsuite", "testsuites"}:
            return result
        for suite in root.iter():
            if suite.tag in {"testsuite", "testsuites"}:
                cases = list(suite.iter("testcase"))
                if int(suite.get("tests", len(cases))) != len(cases):
                    return {**result, "reason": "invalid_counts"}
                for kind in ("skipped", "errors", "failures"):
                    tag = {
                        "skipped": "skipped",
                        "errors": "error",
                        "failures": "failure",
                    }[kind]
                    if kind in suite.attrib and int(suite.get(kind)) != sum(
                        c.find(tag) is not None for c in cases
                    ):
                        return {**result, "reason": "invalid_counts"}
    except (ET.ParseError, ValueError, LookupError, OSError):
        return {**result, "reason": "invalid_report"}
    suites = set()
    incidents = []

    for case in root.iter("testcase"):
        module = case.get("classname", "")
        name = case.get("name", "")
        if not name:
            return {**result, "reason": "invalid_case"}
        identifier = ".".join(filter(None, [module, name]))
        # Parâmetros podem conter valores da aplicação.
        label = sanitize(identifier.partition("[")[0])[:240]
        skipped = case.find("skipped")
        error = case.find("error")
        if (
            error is not None
            and not module
            and re.fullmatch(r"gw[0-9]+", name)
            and case.find("failure") is None
            and skipped is None
        ):
            message = (error.get("message", "") + " " + (error.text or "")).strip()
            incidents.append(
                "parallel_collection"
                if re.search(
                    r"^(?:collection failure\s+)?Different tests were collected between gw\d+ and gw\d+\b",
                    message,
                )
                else "worker_interrupted"
            )
            continue
        if skipped is not None:
            reason = skipped.get("message", "")
            if reason.strip().lower() in ("collection skipped", "skipped", ""):
                reason = (skipped.text or "").strip().splitlines()
                reason = reason[-1] if reason else "Motivo não fornecido na coleta."
                if "Skipped: " in reason:
                    reason = reason.partition("Skipped: ")[2].removesuffix("')")

            result["skips"].append(
                {
                    "name": label,
                    "reason": sanitize(reason)[:220],
                    "approved": identifier in options.get("allowed_skips", []),
                }
            )
            result["skipped"] += 1
        elif case.find("error") is not None or case.find("failure") is not None:
            result["failures"].append(label)
            result["failed"] += 1
        else:
            suites.add(module)
            result["passed"] += 1
    if incidents:
        result["worker_errors"] = len(incidents)
    result["executed"] = result["passed"] + result["failed"]
    result["minimum"] = options.get("min_tests", 1)
    result["missing_suites"] = [
        name
        for name in options.get("required_suites", [])
        if not any(m == name or m.startswith(name + ".") for m in suites)
    ]
    result["reason"] = next(
        (
            key
            for key, bad in [
                ("test_failures", result["failed"]),
                ("worker_interrupted", "worker_interrupted" in incidents),
                ("parallel_collection", incidents),
                ("unapproved_skips", any(not s["approved"] for s in result["skips"])),
                ("below_minimum", result["executed"] < result["minimum"]),
                ("missing_suites", result["missing_suites"]),
            ]
            if bad
        ),
        None,
    )
    result["complete"] = not result["reason"]
    return result


def runner(command, config):
    """Só encaminhar flags a um comando simples com destino conhecido."""
    if re.search(r"[;&|\n\r<>]", command):
        return None
    try:
        args = shlex.split(command)
    except ValueError:
        return None
    if not args:
        return None
    tool = args.pop(0).removesuffix(".cmd")
    if tool in ("vitest", "npx", "pnpx", "bunx"):
        return "vitest" if tool == "vitest" or "vitest" in args else None
    if tool not in ("npm", "pnpm", "yarn", "bun"):
        return None
    folder = None
    switches = {
        "npm": {"--prefix"},
        "pnpm": {"--dir", "-C"},
        "yarn": {"--cwd"},
        "bun": {"--cwd"},
    }[tool]
    ran = False
    while args:
        first = args.pop(0)
        flag, eq, value = first.partition("=")
        if first in ("run", "run-script") and not ran:
            ran = True
        elif flag in switches and folder is None:
            folder = value if eq else args.pop(0) if args else ""
            if not folder:
                return None
        else:
            break
    else:
        return None
    if not re.fullmatch(r"[\w:.-]+", first):
        return None
    folder = Path(folder or config.get("project_dir") or ".")
    path = folder / "package.json"
    if (
        folder.anchor
        or ".." in folder.parts
        or not path.resolve().is_relative_to(Path.cwd().resolve())
    ):
        return None
    try:
        if not path.is_file() or path.stat().st_size > 2_000_000:
            return None
        task = json.loads(path.read_bytes()).get("scripts", {}).get(first)
    except (OSError, ValueError, AttributeError):
        return None
    if (
        isinstance(task, str)
        and re.search(r"(?:^|\s|/)vitest(?:\s|$)", task)
        and not re.search(r"[;&|\n\r<>]", task)
    ):
        return tool
    return None


def vitest(command, config):
    return runner(command, config) is not None


def run_suite(ctx, gate, options, observations):
    cmd = ctx.config.get("test_command", "")
    cap = options.get("capacity", 1)
    pytest_run = bool(re.search(r"\bpytest\b", cmd))
    manager = runner(cmd, ctx.config) if not pytest_run else None
    if (
        not pytest_run
        and "{kit_junit}" not in cmd
        and not manager
        and "KIT_JUNIT_FILE" not in cmd
        and "test_evidence" not in ctx.config
    ):
        observations["tests"] = {
            "complete": False,
            "reason": "unsupported_runner",
            "executed": 0,
            "failed": 0,
            "passed": 0,
            "skipped": 0,
        }
        return "FALHOU", [
            "Sem adaptador de contagem. Configure a saída JUnit com {kit_junit} ou declare [test_evidence] para KIT_JUNIT_FILE."
        ]
    if not pytest_run:
        cap = max(1, cap - 1)
    groups = cap if pytest_run and options.get("parallel") else 1
    env = os.environ.copy()
    original = ctx.config
    ctx.config = original.copy()
    try:
        folder = ctx.tmp / "kit-proof"
        folder.mkdir()
        file = folder / "results.xml"
        if pytest_run:
            # Uma sessão de pytest externa pode ter invocado o kit em um worker.
            for key in (
                "PYTEST_XDIST_WORKER",
                "PYTEST_XDIST_WORKER_COUNT",
                "PYTEST_XDIST_TESTRUNUID",
            ):
                os.environ.pop(key, None)
            # Um único relatório por sessão, inclusive com xdist.
            shutil.copyfile(
                Path(__file__).with_name("kit_worker.py"), folder / "kit_worker.py"
            )
            os.environ.update(
                KIT_PROOFS=str(folder),
                KIT_GROUPS=str(groups),
                PYTHONPATH=str(folder) + os.pathsep + env.get("PYTHONPATH", ""),
                PYTEST_PLUGINS="kit_worker"
                + ("," + env["PYTEST_PLUGINS"] if env.get("PYTEST_PLUGINS") else ""),
            )
            args = " --junitxml=" + json.dumps(file.as_posix(), ensure_ascii=False)
            if groups > 1:
                args += f" -n {groups} --dist loadfile --max-worker-restart 0"
            os.environ["PYTEST_ADDOPTS"] = env.get("PYTEST_ADDOPTS", "") + args
        elif manager and "{kit_junit}" not in cmd:
            extra = " --" if manager == "npm" and "--" not in shlex.split(cmd) else ""
            ctx.config["test_command"] = (
                cmd
                + extra
                + " --reporter=junit --outputFile="
                + quote(str(file))
                + f" --maxWorkers={cap}"
            )
        else:
            ctx.config["test_command"] = cmd.replace("{kit_junit}", quote(str(file)))
        os.environ.update(
            VITEST_MIN_FORKS="1",
            VITEST_MAX_FORKS=str(cap),
            VITEST_MAX_THREADS=str(cap),
            VITEST_MIN_THREADS="1",
            KIT_JUNIT_FILE=str(file),
        )
        services = json.loads(env.get("KIT_TEST_SERVICES", "[]"))
        if services:
            os.environ.update(services[0])
            os.environ["QUALITY_GATES_REDACT_ENV"] = ",".join(
                [env.get("QUALITY_GATES_REDACT_ENV", ""), *services[0]]
            )
        status, detail = gate(ctx)
        data = evidence(file, options)
        data["workers"] = groups if pytest_run else cap
        if pytest_run and data["complete"]:
            for worker in (
                ["main"] if groups == 1 else ["gw" + str(n) for n in range(groups)]
            ):
                proof = folder / (worker + ".json")
                stats = json.loads(proof.read_bytes()) if proof.is_file() else {}
                if (
                    stats.get("deselected")
                    or stats.get("total") != data["executed"] + data["skipped"]
                ):
                    data.update(complete=False, reason="collection_mismatch")
                    break
        observations["tests"] = data
        summary = f"Executados {data['executed']} · falhas {data['failed']} · pulados {data['skipped']}"
        if not data["complete"]:
            return "FALHOU", [
                summary,
                "Validação incompleta · " + data["reason"],
                *detail,
            ]
        return status, [summary, *detail]
    finally:
        ctx.config = original
        os.environ.clear()
        os.environ.update(env)
