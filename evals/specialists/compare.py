"""Reproduz o piloto dos especialistas 12.2 a 12.9 sem chamadas de IA."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "gates"))
from quality_gates.benchmark_metrics import _usage
from quality_gates.reviewers import REGISTRY

from evals.specialists import metrics
from evals.specialists.provider import DATASET

REFERENCE = DATASET.with_name("specialist_reference.json")
MODULES = tuple(m for m in REGISTRY.specialists if m.id != "logic")


def summarize(cases, records):
    metrics.validate(cases, records)
    names = tuple(m.id for m in MODULES)
    domains = [case["category"] for case in cases]
    if set(domains) != set(names):
        raise ValueError("A avaliação exige todos os domínios da etapa 12.2 a 12.9.")
    runs = metrics.replay(cases, records, domains)
    reports = {}
    for name in names:
        subset = [(case, run) for case, run in zip(cases, runs, strict=True) if case["category"] == name]
        selected, group = zip(*subset, strict=True)
        reports[name] = metrics.summarize_runs(selected, group, (name,))
    calls = [row for data in records.values() for row in data["responses"].values()]
    return {"totals": metrics.summarize_runs(cases, runs, names), "modules": reports, "usage": _usage(calls)}


if __name__ == "__main__":
    metrics.cli(DATASET, REFERENCE, MODULES, summarize)
