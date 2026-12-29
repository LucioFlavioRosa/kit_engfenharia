"""Homologação em ambiente virtual já instalado, sem consultas a modelos."""

import argparse
import json
import os
import platform
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path
from xml.etree import ElementTree

from quality_gates import VERSION
from quality_gates.cross_review import Policy

ROOT = Path(__file__).resolve().parents[2]
GATES = (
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
    "test_container_gates",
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
    policy = Policy()
    if policy.protocol != 3 or policy.progressive or policy.retry_format:
        raise ValueError("A política padrão de revisão mudou.")
    run("-m", "pip", "check")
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
    tests = check_tests(report, os.name == "nt")
    run("gates/tests/ci_adoption.py")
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
    journey = subprocess.run(
        [
            sys.executable,
            "-I",
            "workstation/tests/ci_journey.py",
            *(["--index"] if args.index else []),
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        timeout=900,
        check=True,
    )
    archive = args.bundle.resolve() if args.bundle else folder / "kit.zip"
    if not args.bundle:
        run("workstation/bundle.py", archive)
    run("workstation/tests/ci_bundle.py", archive)
    summary = {
        "system": platform.system(),
        "python": platform.python_version(),
        "quality-gates": VERSION,
        "kit-consultoria": version("kit-consultoria"),
        "protocol": policy.protocol,
        "tests": tests,
        "journey": json.loads(journey.stdout),
        "index": "passed" if args.index else "not_requested",
        "bundle": "passed",
        "plan_only": expected,
        "calls": plan["calls"],
    }
    text = json.dumps(summary, indent=2)
    (folder / "resumo.json").write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
