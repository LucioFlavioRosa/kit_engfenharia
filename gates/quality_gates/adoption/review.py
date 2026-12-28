"""Uma interface para os dois autores. Prévia por padrão e benchmark independente."""

from __future__ import annotations

import argparse
import json
import tomllib
from pathlib import Path

from .. import benchmark, cross_review
from ..common import CONFIG_FILE, git
from . import data
from .files import read, state


def project():
    root = Path(git("rev-parse", "--show-toplevel").strip()).resolve()
    return root, state(root).get("tier", "manual")


def review(argv):
    parser = argparse.ArgumentParser(prog="quality-gates review", description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--author", required=True, choices=cross_review.OTHER)
    parser.add_argument(
        "--risk", required=True, choices=("light", "normal", "critical")
    )
    parser.add_argument("--spec", type=Path, required=True)
    parser.add_argument("--grave", action="store_true")
    parser.add_argument("--dispute", action="append", default=[])
    parser.add_argument("--sample", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--plan", action="store_true", help="prévia local, padrão")
    mode.add_argument(
        "--run",
        action="store_true",
        help="executar a política com os provedores autorizados",
    )
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    if args.run != bool(args.output):
        parser.error("--run exige --output e a prévia não grava relatório.")
    root, tier = project()
    config = tomllib.loads((read(root, CONFIG_FILE) or b"").decode("utf-8"))
    if tier == "essencial" or "cross_review" not in config:
        raise ValueError(
            "Revisão não habilitada. Confira o perfil e a política aprovada do projeto."
        )
    policy = cross_review.Policy.load(root / CONFIG_FILE)
    options = {
        "author": args.author,
        "risk": args.risk,
        "grave": args.grave,
        "disputes": tuple(args.dispute),
        "policy": policy,
    }
    spec = args.spec.read_text(encoding="utf-8")
    if args.run:
        result = cross_review.run(
            args.report, args.output, spec, sample=args.sample, **options
        )
        if result:
            print("Revisão incompleta. Confira o relatório antes da integração.")
        return result
    plan = cross_review.preview(args.report, spec, **options)
    print(json.dumps(plan, ensure_ascii=False, indent=2))
    return 0


def calibrate(argv):
    parser = argparse.ArgumentParser(
        prog="quality-gates calibrate",
        description="Reproduz o benchmark de 100 casos localmente. Sem chamadas aos modelos.",
    )
    parser.add_argument("--split", choices=benchmark.SPLITS, default="development")
    parser.add_argument("--rates", type=Path)
    args = parser.parse_args(argv)
    _, tier = project()
    if tier != "completo":
        raise ValueError("A calibração integrada pertence ao perfil completo.")
    if (data.HERE / "managed.json").is_file():
        from ._evals import compare
    else:
        # O checkout usa as mesmas fontes que o construtor do wheel.
        import sys

        sys.path.insert(0, str(data.ROOT))
        try:
            from evals.v2 import compare
        finally:
            sys.path.remove(str(data.ROOT))
    cases = [c for c in compare.load_cases() if c["split"] == args.split]
    saved = compare.read(compare.DB / "v2" / (args.split + ".json"))
    if saved["versions"] != compare.versions(cases, legacy=compare.metrics.legacy_records(saved["records"]), protocol=compare.metrics.pipeline(saved["records"])):
        raise ValueError("Referência incompatível com a versão do kit.")
    rates = compare.read(args.rates) if args.rates else {}
    report = compare.summarize(cases, saved["records"], rates)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0
