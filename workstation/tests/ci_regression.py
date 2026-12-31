"""Suíte de gates em processos isolados. --compare confere a paridade por caso."""

import argparse
import json
import os
import subprocess
import sys
import time
from collections import Counter
from importlib.util import find_spec
from pathlib import Path
from xml.etree import ElementTree

import psutil
from kit_local.core import workspace
from kit_local import private_node
from kit_local.platform_check import usable
from quality_gates.common import npx
from quality_gates.core import JSCPD

ROOT = Path(__file__).resolve().parents[2]


def results(xml):
    cases = ElementTree.parse(xml).findall(".//testcase")
    counts = Counter()
    for case in cases:
        status = next(
            (s for s in ("error", "failure", "skipped") if case.find(s) is not None),
            "passed",
        )
        counts[(case.get("classname"), case.get("name"), status)] += 1
    if not counts or not any(k[-1] == "passed" for k in counts):
        raise ValueError("Não há testes executados no relatório.")
    return counts


def prepare_tools(folder):
    # Os workers de Python, JS e TypeScript usariam o mesmo cache npx vazio.
    # O primeiro download precisa terminar antes de qualquer cenário.
    tool = subprocess.run(
        npx([JSCPD], "jscpd", "--version"),
        cwd=folder,
        check=True,
        timeout=180,
        stdout=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )
    if JSCPD.split("@")[-1] not in tool.stdout.split():
        raise ValueError("Versão de jscpd diferente da distribuição de testes.")


def suite(workers, folder, focused):
    output = folder / f"gates-{workers}.xml"
    tests = (
        [
            "gates/tests/test_pilot_rc5.py",
            "gates/tests/test_pilot_rc6.py",
            "gates/tests/test_ci_revision.py",
        ]
        if focused
        else ["gates/tests"]
    )
    command = [
        sys.executable,
        "-m",
        "pytest",
        "-q",
        "-rs",
        *tests,
        f"--junitxml={output}",
    ]
    if workers > 1:
        command += [
            "-n",
            str(workers),
            "--dist",
            "loadfile",
            "--max-worker-restart",
            "0",
        ]
    start = time.monotonic()
    subprocess.run(command, cwd=ROOT, check=True)
    cases = results(output)
    print(
        json.dumps(
            {
                "workers": workers,
                "cases": sum(cases.values()),
                "skipped": sum(n for k, n in cases.items() if k[-1] == "skipped"),
                "seconds": round(time.monotonic() - start, 2),
            }
        ),
        flush=True,
    )
    return cases


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compare", action="store_true")
    parser.add_argument("--focused", action="store_true")
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=4)
    args = parser.parse_args()
    private_node.activate()
    if not usable("node"):
        parser.error(
            "Os ensaios exigem Node compatível com npm e npx. Ative o runtime privado do kit."
        )
    # Os testes do próprio kit não criam um Postgres por worker.
    # Os projetos com serviços permanecem sujeitos ao orçamento de integração.
    workers = max(
        1,
        min(
            os.cpu_count() or 1,
            psutil.virtual_memory().available // 1024**3,
            args.workers,
        ),
    )
    if workers > 1 and not find_spec("xdist"):
        print("pytest-xdist indisponível. Usando um processo.", flush=True)
        workers = 1
    if args.compare and workers == 1:
        parser.error("Não há dois processos disponíveis para comparar.")
    with workspace("qr-") as folder:
        prepare_tools(folder)
        actual = suite(workers, folder, args.focused)
        if args.compare and actual != suite(1, folder, args.focused):
            raise ValueError(
                "Resultados divergentes entre a execução em série e em paralelo."
            )


if __name__ == "__main__":
    main()
