"""Análise offline de uma captura pareada. Não invoca CLIs de IA."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "gates"))
from quality_gates import VERSION, benchmark, semantic_dedup
from quality_gates.benchmark_metrics import _usage, score
from quality_gates.reviewers import GENERAL, LOGIC

from evals.logic_specialist.provider import DATASET, compare_case, with_dedup

REFERENCE = DATASET.with_name("logic_specialist_reference.json")


def _stats(cases, groups):
    """Um defeito possível por caso. Relatos extras do mesmo defeito contam como cópias."""
    hits, missed, false_alarms = [], [], []
    duplicates = 0
    for case, findings in zip(cases, groups, strict=True):
        matching = sum(score(case, [f])[0] for f in findings)
        if matching:
            hits.append(case["id"])
            duplicates += matching - 1
        elif case["expected"]:
            missed.append(case["id"])
        false_alarms.extend([case["id"]] * (len(findings) - matching))
    tp, fp, fn = len(hits), len(false_alarms), len(missed)
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "duplicates": duplicates,
        "hits": hits,
        "missed": missed,
        "false_alarms": false_alarms,
        "precision": tp / (tp + fp) if tp + fp else None,
        "recall": tp / (tp + fn) if tp + fn else None,
    }


def _condition(cases, runs):
    groups = [row["findings"] for row in runs]
    calls = [call for row in runs for call in row["calls"]]
    return {
        "candidates": _stats(cases, groups),
        "confirmed": _stats(cases, [[f for f in group if f["decision"] == "confirmed"] for group in groups]),
        "filtered": sum(f["route"] == "duplicate" for group in groups for f in group),
        "usage": _usage(calls),
        "median_case_ms": median(sum(c["duration_ms"] for c in row["calls"]) for row in runs),
        "by_role": {
            role: _usage([c for c in calls if (c.get("reviewer_id") or c["role"]) == role])
            for role in ("general", "logic", "semantic", "judge", "probe")
        },
    }


def summarize(cases, records):
    benchmark.validate(cases)
    if set(records) != {c["id"] for c in cases} or any(len(c["expected"]) > 1 for c in cases):
        raise ValueError("A avaliação exige todos os casos e até um defeito por caso.")
    if len({(r["provider"], r["model"]) for r in records.values()}) != 1:
        raise ValueError("Provedores ou modelos diferentes.")
    pairs = [compare_case(c, records[c["id"]]) for c in cases]
    base, combined = zip(*pairs, strict=True)
    general = _condition(cases, base)
    both = _condition(cases, combined)
    specialist = _stats(cases, [[f for f in row["findings"] if f["module"] == "logic"] for row in combined])
    delta = {}
    for stage in ("candidates", "confirmed"):
        before, after = set(general[stage]["hits"]), set(both[stage]["hits"])
        delta[stage] = {
            "gained": sorted(after - before),
            "lost": sorted(before - after),
            "shared": sorted(before & after),
        }
    return {
        "cases": len(cases),
        "general": general,
        "with_logic": both,
        "with_logic_apply": _condition(cases, [with_dedup(c, records[c["id"]]) for c in cases]),
        "logic_candidates": specialist,
        "delta": delta,
    }


def capture(raw):
    records = {}
    for item in raw["results"]["results"]:
        result = json.loads(item["response"]["output"])
        key = result["id"]
        if key in records or key != item["vars"]["case_id"]:
            raise ValueError("Caso repetido ou trocado.")
        records[key] = result["records"]
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, help="JSON exportado pelo Promptfoo")
    parser.add_argument("--save", type=Path, help="Nova referência, sem sobrescrever")
    args = parser.parse_args()
    cases = json.loads(DATASET.read_text(encoding="utf-8"))
    versions = {
        "dataset": benchmark.digest(cases),
        "general": GENERAL.version,
        "logic": LOGIC.version,
        "prompts": benchmark.versions(),
        "semantic": semantic_dedup.PROMPT_ID,
    }
    if args.capture:
        records = capture(json.loads(args.capture.read_text(encoding="utf-8")))
    else:
        saved = json.loads(REFERENCE.read_text(encoding="utf-8"))
        if saved["versions"] != versions:
            raise ValueError("Base, instruções ou contratos alterados.")
        records = saved["records"]
    summary = summarize(cases, records)
    if args.save:
        if not args.capture:
            parser.error("--save exige --capture")
        with args.save.open("x", encoding="utf-8") as f:
            json.dump(
                {"kit": VERSION, "versions": versions, "records": records}, f, ensure_ascii=False, indent=2
            )
            f.write("\n")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
