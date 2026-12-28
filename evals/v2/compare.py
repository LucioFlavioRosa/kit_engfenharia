"""Comparação pareada para o banco v2. A execução padrão é estritamente local."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

INSTALLED = __package__ == "quality_gates.adoption._evals"
ROOT = Path(__file__).resolve().parents[1 if INSTALLED else 2]
if not INSTALLED:
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(ROOT / "gates"))
from quality_gates import benchmark, reviewers
from quality_gates.review_cli import CLI
from quality_gates.reviewers import selection

if INSTALLED:
    from . import metrics, paired
else:
    from evals.specialists import metrics, paired

DB = ROOT / "benchmarks"
NAMES = tuple(m.id for m in reviewers.REGISTRY.specialists)
GROUPS = {
    "functional": 20,
    "security": 15,
    "data_integrity": 15,
    "architecture": 10,
    "tests": 10,
    "correct": 20,
    "historical": 10,
}
MODES = ("general", "manual", "auto")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _pair(item):
    return tuple(item[k].strip() for k in ("before", "after"))


def _files(case, seen, previous):
    paths = set()
    for item in (case, *case.get("files", [])):
        pair = _pair(item)
        if item["file"] in paths or not all(pair) or pair[0] == pair[1]:
            raise ValueError("Arquivo inválido ou repetido.")
        if pair in seen or (case["split"] != "regression" and pair in previous):
            raise ValueError("Alteração repetida ou conhecida fora da regressão.")
        paths.add(item["file"])
        seen.add(pair)


def validate(cases):
    benchmark.validate(cases)
    if Counter(c["group"] for c in cases) != GROUPS:
        raise ValueError("Distribuição divergente.")
    previous = {
        _pair(c)
        for stem in (
            "cases",
            "filter_cases",
            "logic_specialist_cases",
            "specialist_cases",
        )
        for c in read(DB / (stem + ".json"))
    }
    seen = set()
    for case in cases:
        if not re.fullmatch(r"[a-z0-9-]+", case["id"]):
            raise ValueError("ID de cenário inválido.")
        negative = case["group"] in ("correct", "historical")
        if len(case["expected"]) != int(not negative) or case["category"] not in NAMES:
            raise ValueError("Domínio ou gabarito divergente.")
        if case["group"] == "historical" and not case.get("origin"):
            raise ValueError("Controle sem referência.")
        _files(case, seen, previous)
    if Counter(c["split"] for c in cases) != {
        "regression": 46,
        "development": 27,
        "holdout": 27,
    }:
        raise ValueError("Partição divergente.")


def load_cases():
    cases = read(DB / "v2_cases.json")
    validate(cases)
    return cases


def runs(case, record, client=None):
    """Apenas a escolha manual consulta a categoria do gabarito."""
    return {
        key: paired._run(
            case,
            paired.PairedClient(record, client),
            (case["category"],) if key == "manual" else (),
            auto=NAMES if key == "auto" else (),
        )
        for key in MODES
    }


def collect_case(case, provider, model):
    record = {"provider": provider, "model": model, "responses": {}, "pipeline": 3}
    runs(case, record, CLI(provider=provider, model=model, timeout=180))
    return record


def versions(cases, *, legacy=False, protocol=3):
    return {
        **metrics.versions_for(cases, reviewers.REGISTRY.specialists, legacy=legacy, protocol=protocol),
        "selection": 1 if legacy else selection.VERSION,
    }


def collect(cases, directory, provider, model, jobs):
    """Uma captura por caso. Ao retomar, valida as respostas salvas antes de consultar o CLI."""
    directory.mkdir(parents=True, exist_ok=True)
    manifest = directory / "manifest.json"
    meta = {"versions": versions(cases), "provider": provider, "model": model}
    if not manifest.exists():
        write(manifest, meta)
    if read(manifest) != meta:
        raise ValueError("Provedor, modelo ou base divergente.")
    missing = []
    for c in cases:
        path = directory / (c["id"] + ".json")
        if path.exists():
            record = read(path)
            if (record["provider"], record["model"], record.get("pipeline")) != (provider, model, 3):
                raise ValueError("Modelo divergente na retomada.")
            runs(c, record)
        else:
            missing.append(c)
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        futures = {pool.submit(collect_case, c, provider, model): c for c in missing}
        for future in as_completed(futures):
            key = futures[future]["id"]
            try:
                row = future.result()
                write(directory / (key + ".json"), row)
                print(key, "ok", file=sys.stderr, flush=True)
            except (
                OSError,
                ValueError,
                RuntimeError,
                subprocess.SubprocessError,
                TypeError,
                KeyError,
            ) as exc:
                print(key, type(exc).__name__, file=sys.stderr, flush=True)
    return {c["id"]: read(directory / (c["id"] + ".json")) for c in cases}


def write(path, data):
    with path.open("x", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def _statistics(cases, rows, rates):
    from quality_gates.history_metrics import usage

    result = metrics._condition(cases, rows, NAMES)
    calls = [
        {**c, "tokens": c.get("tokens") or {}, "model": c.get("model") or "unknown"}
        for r in rows
        for c in r["calls"]
    ]
    priced = usage(calls, rates)
    result.update(usd=priced["usd"], unpriced=priced["unpriced"])
    for stage in ("candidates", "confirmed"):
        stats = result[stage]
        den = 2 * stats["tp"] + stats["fp"] + stats["fn"]
        stats["f1"] = 2 * stats["tp"] / den if den else None
        stats["critical_missed"] = sum(
            c["id"] in stats["missed"] and c["expected"][0]["critical"] for c in cases
        )
    return result


def _delta(left, right):
    return {
        stage: {
            "gained": sorted(set(right[stage]["hits"]) - set(left[stage]["hits"])),
            "lost": sorted(set(left[stage]["hits"]) - set(right[stage]["hits"])),
        }
        for stage in ("candidates", "confirmed")
    }


def _module(cases, rows, module, rates):
    pairs = [
        (c, r) for c, r in zip(cases, rows, strict=True) if c["category"] == module
    ]
    subset, items = zip(*pairs, strict=True)
    configs = {
        name: _statistics(subset, [r[name] for r in items], rates) for name in MODES
    }
    owned = [
        [f for f in r["manual"]["findings"] if f["module"] == module] for r in items
    ]
    alone = metrics._stats(subset, owned)
    exclusive = sorted(
        set(alone["hits"]) - set(configs["general"]["candidates"]["hits"])
    )
    for config in configs.values():
        del config["by_role"]
    return {
        "cases": len(subset),
        "positives": sum(bool(c["expected"]) for c in subset),
        "specialist_candidates": alone,
        "exclusive_candidates": exclusive,
        "manual_delta": _delta(configs["general"], configs["manual"]),
        "auto_delta": _delta(configs["general"], configs["auto"]),
        "additional_calls": configs["manual"]["usage"]["calls"]
        - configs["general"]["usage"]["calls"],
        **configs,
    }


def summarize(cases, records, rates):
    metrics.validate(cases, records)
    rows = [runs(case, records[case["id"]]) for case in cases]
    conditions = {
        mode: _statistics(cases, [r[mode] for r in rows], rates) for mode in MODES
    }
    routed = {
        case["id"]: [
            c["reviewer_id"]
            for c in row["auto"]["calls"]
            if c.get("reviewer_id") not in (None, "general")
        ]
        for case, row in zip(cases, rows, strict=True)
    }
    return {
        "pipeline": metrics.pipeline(records),
        "cases": len(cases),
        "split": cases[0]["split"],
        "provider": next(iter(records.values()))["provider"],
        "conditions": conditions,
        "modules": {
            key: _module(cases, rows, key, rates)
            for key in NAMES
            if any(c["category"] == key for c in cases)
        },
        "routing": routed,
        "without_target": [
            c["id"] for c in cases if c["category"] not in routed[c["id"]]
        ],
        "additional_modules": {
            c["id"]: sorted(set(routed[c["id"]]) - {c["category"]})
            for c in cases
            if set(routed[c["id"]]) - {c["category"]}
        },
        "auto_vs_manual": _delta(conditions["manual"], conditions["auto"]),
    }


def _records(args, parser, cases):
    if args.live:
        if not args.directory or not args.save or args.save.exists() or args.reference:
            parser.error(
                "Use --directory e --save para uma captura nova, sem --reference."
            )
        if args.model:
            from quality_gates.cross_review import Policy

            Policy(**{args.live + "_model": args.model})
        records = collect(cases, args.directory, args.live, args.model, args.jobs)
    else:
        if args.model or args.directory or args.save:
            parser.error("Gravação e configuração de modelo exigem --live.")
        saved = read(args.reference or DB / "v2" / (args.split + ".json"))
        if saved["versions"] != versions(cases, legacy=metrics.legacy_records(saved["records"]), protocol=metrics.pipeline(saved["records"])):
            raise ValueError("Base, perfis ou regras de seleção divergentes.")
        records = saved["records"]
    return records


def cli():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=benchmark.SPLITS, required=True)
    parser.add_argument("--rates", type=Path)
    parser.add_argument("--reference", type=Path)
    parser.add_argument("--live", choices=("codex", "claude"))
    parser.add_argument("--model")
    parser.add_argument("--jobs", type=int, choices=range(1, 5), default=1)
    parser.add_argument("--directory", type=Path)
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()
    cases = [c for c in load_cases() if c["split"] == args.split]
    rates = read(args.rates) if args.rates else {}
    records = _records(args, parser, cases)
    summary = summarize(cases, records, rates)
    if args.save:
        write(args.save, {"versions": versions(cases), "records": records})
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    cli()
