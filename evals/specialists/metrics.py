"""Métricas por domínio e por configuração. O cálculo nunca consulta provedores."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from statistics import median

from quality_gates import VERSION, benchmark, semantic_dedup
from quality_gates.benchmark_metrics import _usage, score
from quality_gates.reviewers import GENERAL

from .paired import compare_case, with_dedup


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


def _condition(cases, runs, modules):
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
            for role in ("general", *modules, "semantic", "judge", "probe")
        },
    }


def validate(cases, records):
    benchmark.validate(cases)
    if set(records) != {c["id"] for c in cases} or any(len(c["expected"]) > 1 for c in cases):
        raise ValueError("A avaliação exige todos os casos e até um defeito por caso.")
    if len({(r["provider"], r["model"]) for r in records.values()}) != 1:
        raise ValueError("Provedores ou modelos diferentes.")


def replay(cases, records, names):
    runs = []
    for case, name in zip(cases, names, strict=True):
        data = records[case["id"]]
        baseline, combined = compare_case(case, data, module=name)
        applied = with_dedup(case, data, module=name)
        runs.append((baseline, combined, applied))
    return runs


def summarize_runs(cases, runs, modules):
    base, combined, applied = zip(*runs, strict=True)
    general = _condition(cases, base, modules)
    both = _condition(cases, combined, modules)
    specialist = _stats(cases, [[f for f in row["findings"] if f["module"] in modules] for row in combined])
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
        "with_specialist": both,
        "with_specialist_apply": _condition(cases, applied, modules),
        "specialist_candidates": specialist,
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


def pipeline(records):
    """Capturas anteriores à v2.1 não tinham o campo pipeline."""
    versions = {item.get("pipeline", 1) for item in records.values()}
    if versions not in ({1}, {2}, {3}):
        raise ValueError("Capturas de versões diferentes ou desconhecidas.")
    return versions.pop()


def legacy_records(records):
    return pipeline(records) == 1


def versions_for(cases, modules, *, legacy=False, protocol=3):
    return {
        "dataset": benchmark.digest(cases),
        "general": GENERAL.version,
        **{module.id: module.version for module in modules},
        "prompts": benchmark.versions(legacy=legacy, protocol=protocol),
        "semantic": semantic_dedup.PROMPT_ID,
    }


def cli(dataset, reference, modules, summarize):
    parser = argparse.ArgumentParser(description="Reprodução offline de comparações pareadas.")
    parser.add_argument("--capture", type=Path, help="JSON exportado pelo Promptfoo")
    parser.add_argument("--save", type=Path, help="Nova referência, sem sobrescrever")
    args = parser.parse_args()
    cases = json.loads(dataset.read_text(encoding="utf-8"))
    if args.capture:
        records = capture(json.loads(args.capture.read_text(encoding="utf-8")))
    else:
        saved = json.loads(reference.read_text(encoding="utf-8"))
        records = saved["records"]
    versions = versions_for(cases, modules, legacy=legacy_records(records), protocol=pipeline(records))
    if not args.capture and saved["versions"] != versions:
        raise ValueError("Base, instruções ou contratos alterados.")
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
