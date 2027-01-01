"""Homologação em ambiente virtual já instalado, sem consultas a modelos."""

import argparse
import json
import os
import platform
import subprocess
import sys
import tomllib
from importlib.metadata import version
from pathlib import Path
from xml.etree import ElementTree

from quality_gates import VERSION
from quality_gates.cross_review import Policy

ROOT = Path(__file__).resolve().parents[2]
GATES = (
    "pilot_rc5",
    "pilot_rc6",
    "windows28",
    "judge21",
    "progressive",
    "efficiency",
    "refinement",
    "defects",
    "rc5",
    "rc6",
)
DOCKER = {
    "test_daily_docker",
    "test_container_gates",
    "test_disposable_integration",
    "test_real_two_clients_and_regression",
    "test_real_hybrid_generated_image_and_host_to_container",
}
SHIM = "test_real_windows_shim"


def check_tests(report, windows):
    cases = ElementTree.parse(report).findall(".//testcase")
    skipped = [t.attrib["name"] for t in cases if t.find("skipped") is not None]
    allowed = set(DOCKER)
    if not windows:
        allowed.add(SHIM)
    if sum(t.attrib["name"] == SHIM for t in cases) != 1 or set(skipped) - allowed:
        raise ValueError(f"Teste obrigatório ausente ou pulado. Pulados: {skipped}")
    if any(t.find("error") is not None or t.find("failure") is not None for t in cases):
        raise ValueError("A suíte registrou erros ou falhas.")
    return {"passed": len(cases) - len(skipped), "skipped": skipped}


def run(*args):
    subprocess.run([sys.executable, *args], cwd=ROOT, check=True)


def run_journey(index):
    run = subprocess.run(
        [
            sys.executable,
            "-I",
            "workstation/tests/ci_journey.py",
            *(["--index"] if index else []),
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        timeout=900,
        check=False,
    )
    if run.returncode:
        try:
            reason = json.loads(run.stdout).get("reason")
        except (ValueError, AttributeError):
            reason = None
        if reason not in (
            "index_timeout",
            "index_unavailable",
            "index_stale",
            "validation_not_run",
            "configuration",
            "regression_not_detected",
            "unexpected_exit",
        ):
            reason = "journey_failed"
        return {"result": "blocked", "reason": reason}
    data = json.loads(run.stdout)
    if data.get("result") != "passed" or data.get("repos") != 2:
        raise ValueError("Jornada incompleta.")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "output", type=Path, help="pasta nova para o relatório e o pacote"
    )
    parser.add_argument(
        "--bundle", type=Path, help="validar um pacote offline já montado"
    )
    parser.add_argument(
        "--index", action="store_true", help="validar também CodeGraph local na jornada"
    )
    args = parser.parse_args()
    folder = args.output.resolve()
    folder.mkdir(parents=True, exist_ok=False)
    print("Laboratório:", folder, flush=True)
    # Tudo fica restrito a este processo e seus filhos, inclusive no CI.
    os.environ["PATH"] = (
        str(Path(sys.executable).parent) + os.pathsep + os.environ.get("PATH", "")
    )
    os.environ["PYTHONUTF8"] = "1"
    tmp = folder / "Área do João"
    tmp.mkdir()
    for key in ("TEMP", "TMP", "TMPDIR"):
        os.environ[key] = str(tmp)
    summary = {
        "system": platform.system(),
        "python": platform.python_version(),
        "quality-gates": VERSION,
        "kit-consultoria": version("kit-consultoria"),
        "index": "pending" if args.index else "not_requested",
        "calls": 0,
        "bundle": "pending",
    }

    def checkpoint(step):
        summary["step"] = step
        (folder / "resumo.json").write_text(
            json.dumps(summary, indent=2) + "\n", encoding="utf-8"
        )

    checkpoint("preflight")
    expected = tomllib.loads(
        (ROOT / "workstation/pyproject.toml").read_text(encoding="utf-8")
    )["project"]["version"]
    if summary["kit-consultoria"] != expected:
        raise ValueError(
            "Versão instalada diferente da revisão de teste. Recrie o ambiente de homologação."
        )

    policy = Policy()
    if policy.protocol != 3 or policy.progressive or policy.retry_format:
        raise ValueError("A política padrão de revisão mudou.")
    summary["protocol"] = policy.protocol
    checkpoint("dependencies")
    run("-m", "pip", "check")
    from kit_local import platform_check, private_node

    private_node.activate()
    platform_check.ensure_node()
    checkpoint("pytest")
    report = folder / "pytest.xml"
    run(
        "-m",
        "pytest",
        "-q",
        "-rs",
        f"--junitxml={report}",
        *(f"gates/tests/test_{name}.py" for name in GATES),
        "workstation/tests",
    )
    summary["tests"] = check_tests(report, os.name == "nt")
    checkpoint("adoption")
    run("gates/tests/ci_adoption.py")
    checkpoint("plan")
    plan_path = folder / "plano.json"
    run(
        "evals/progressive/refinement.py",
        "--suite",
        "all",
        "--rounds",
        "2",
        "--save",
        plan_path,
    )
    plan = json.loads(plan_path.read_bytes())
    expected = {
        "cases": 25,
        "defects": 29,
        "controls": 7,
        "rounds": 2,
        "protocol": 4,
        "scoring": 2,
    }
    if plan["calls"] != 0 or any(plan["plan"][k] != v for k, v in expected.items()):
        raise ValueError("O plano de regressão mudou.")
    summary["plan_only"] = expected
    checkpoint("journey")
    summary["journey"] = run_journey(args.index)
    if summary["journey"]["result"] != "passed":
        checkpoint("journey")
        raise SystemExit(summary["journey"]["reason"])
    if args.index:
        summary["index"] = "passed"
    checkpoint("bundle")
    archive = args.bundle.resolve() if args.bundle else folder / "kit.zip"
    if not args.bundle:
        run("workstation/bundle.py", archive)
    bundle_report = folder / "installer.json"
    try:
        run("workstation/tests/ci_bundle.py", archive, "--report", bundle_report)
    except subprocess.CalledProcessError:
        summary["bundle"] = "failed"
        if bundle_report.is_file():
            summary["installer"] = json.loads(bundle_report.read_bytes())
        checkpoint("bundle")
        raise
    summary["installer"] = json.loads(bundle_report.read_bytes())
    summary["bundle"] = "passed"
    checkpoint("complete")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
