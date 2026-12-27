"""Adaptador do Promptfoo para casos sintéticos versionados."""

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "gates"))
from quality_gates import benchmark
from quality_gates.review_cli import CLI

from evals.specialists.paired import collect_case, compare_case, with_dedup

__all__ = ["DATASET", "call_api", "compare_case", "with_dedup"]

DATASET = ROOT / "benchmarks" / "logic_specialist_cases.json"


def call_api(prompt, options, context):
    cases = json.loads(DATASET.read_text(encoding="utf-8"))
    benchmark.validate(cases)
    (case,) = [case for case in cases if case["id"] == prompt.strip()]
    client = CLI(provider=os.getenv("REVIEW_CLI", "codex"), model=os.getenv("REVIEW_MODEL"), timeout=180)
    result = collect_case(case, client, "logic", "logic_ok")
    return {"output": json.dumps(result, ensure_ascii=False)}
