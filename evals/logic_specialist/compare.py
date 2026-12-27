"""Reprodução offline do piloto de lógica, com o formato de saída da etapa 12.1."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "gates"))
from quality_gates.reviewers import LOGIC

from evals.logic_specialist.provider import DATASET
from evals.specialists import metrics
from evals.specialists.metrics import capture

__all__ = ["capture", "summarize"]

REFERENCE = DATASET.with_name("logic_specialist_reference.json")


def summarize(cases, records):
    metrics.validate(cases, records)
    runs = metrics.replay(cases, records, ["logic"] * len(cases))
    report = metrics.summarize_runs(cases, runs, ("logic",))
    return {key.replace("specialist", "logic"): value for key, value in report.items()}


if __name__ == "__main__":
    metrics.cli(DATASET, REFERENCE, (LOGIC,), summarize)
