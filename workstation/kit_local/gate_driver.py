"""Adaptador isolado da estação para o CLI 2.1.0. Executado por caminho, sem importar o projeto."""

from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path

from quality_gates import cli
from quality_gates.common import quote
from quality_gates.executables import front_compatible, probe
from quality_gates.redaction import sanitize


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
    except (ET.ParseError, ValueError, LookupError):
        return {**result, "reason": "invalid_report"}
    suites = set()
    for case in root.iter("testcase"):
        module = case.get("classname", "")
        name = case.get("name", "")
        if not name:
            return {**result, "reason": "invalid_case"}
        identifier = ".".join(filter(None, [module, name]))
        # Parâmetros podem conter valores da aplicação.
        label = sanitize(identifier.partition("[")[0])[:240]
        skipped = case.find("skipped")
        if skipped is not None:
            result["skips"].append(
                {
                    "name": label,
                    "reason": sanitize(skipped.get("message", "Sem motivo informado"))[
                        :220
                    ],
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


def vitest(command, config):
    if re.search(r"\bvitest\b", command):
        return True
    script = re.search(
        r"\bnpm\s+(?:--prefix(?:=|\s+)\S+\s+)?(?:run\s+)?([\w:.-]+)", command
    )
    if not script:
        return False
    folder = Path(config.get("project_dir") or ".")
    for file in (folder / "package.json", Path("package.json")):
        if file.is_file():
            task = json.loads(file.read_bytes()).get("scripts", {}).get(script[1], "")
            if re.search(r"\bvitest\b", task):
                return True
    return False


def run_suite(ctx, gate, options, observations):
    cmd = ctx.config.get("test_command", "")
    cap = options.get("capacity", 1)
    pytest_run = bool(re.search(r"\bpytest\b", cmd))
    groups = cap if pytest_run and options.get("parallel") else 1
    env = os.environ.copy()
    original = ctx.config
    ctx.config = original.copy()
    try:
        folder = ctx.tmp / "kit-proof"
        folder.mkdir()
        file = folder / "results.xml"
        if pytest_run:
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
        elif vitest(cmd, ctx.config) and "{kit_junit}" not in cmd:
            extra = " --" if re.search(r"\bnpm\b", cmd) and " -- " not in cmd else ""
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
            return "FALHOU", [summary, "Validação incompleta · " + data["reason"]]
        return status, [summary, *detail]
    finally:
        ctx.config = original
        os.environ.clear()
        os.environ.update(env)


def execute(base, options):
    original = cli.assemble_gates
    observed = {"seconds": {}}

    def timed(name, gate):
        def run(ctx):
            start = time.monotonic()
            try:
                if name == "testes":
                    if getattr(ctx.profile, "NAME", "") == "typescript":
                        node = shutil.which("node")
                        if not node or not front_compatible(probe(node, "--version")):
                            return "FALHOU", [
                                "Node incompatível no ambiente que executa o front."
                            ]
                    return run_suite(ctx, gate, options, observed)
                return gate(ctx)
            finally:
                observed["seconds"][name] = round(time.monotonic() - start, 3)

        return run

    # Adaptar apenas o subprocesso da estação. O wheel estável permanece intacto.
    def assemble(config, profile):
        return [(name, timed(name, gate)) for name, gate in original(config, profile)]

    cli.assemble_gates = assemble
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "report.json"
        sys.argv = ["quality-gates", "--base", base, "--report-json", str(target)]
        with open(os.devnull, "w") as sink, contextlib.redirect_stdout(sink):
            code = cli.main()
        if target.is_file():
            report = json.loads(target.read_bytes())
            for item in report["gates"]:
                item["seconds"] = observed["seconds"].get(item["gate"])
            report["tests"] = observed.get("tests")
            print(json.dumps(report, ensure_ascii=True))
        return code


if __name__ == "__main__":
    if sys.argv[1] == "docker":
        shutil.copytree("/source", "/work/project", symlinks=True)
        os.chdir("/work/project")
    raise SystemExit(execute(sys.argv[2], json.loads(sys.argv[3])))
