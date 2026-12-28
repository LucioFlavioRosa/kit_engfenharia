"""Comparação pareada do Judge e da seleção automática. Sem --live, usa apenas as capturas."""

from __future__ import annotations

import argparse
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "gates"))
from quality_gates import benchmark
from quality_gates.review_cli import CLI

from evals.specialists import metrics, paired
from evals.v2 import compare as v2

DB = v2.DB / "v21"
MODES = ("general_v2", "general_v21", "auto_v2", "auto_v21")


def inputs():
    base = v2.load_cases()
    known = [c for c in base if c["split"] == "holdout"]
    fresh = v2.read(DB / "fresh_cases.json")
    _validate_cases(base, fresh)
    previous = v2.read(v2.DB / "v2/holdout.json")
    if previous["versions"] != v2.versions(known, legacy=True):
        raise ValueError("Referência v2 alterada.")
    metrics.validate(known, previous["records"])
    if any(
        r["provider"] != "codex" or r["model"] is not None
        for r in previous["records"].values()
    ):
        raise ValueError("Referência exige Codex com o modelo padrão.")
    return known, fresh, previous["records"]


def _validate_cases(base, fresh):
    benchmark.validate(base + fresh)
    if any(
        c["split"] != "holdout" or not re.fullmatch(r"new-\d{2}", c["id"])
        for c in fresh
    ):
        raise ValueError("Identificação ou partição dos casos novos inválida.")
    if len(set(map(v2._pair, fresh))) != len(fresh) or {v2._pair(c) for c in base} & {
        v2._pair(c) for c in fresh
    }:
        raise ValueError("Caso novo já presente no banco v2.")
    if any(c["category"] not in v2.NAMES or len(c["expected"]) > 1 for c in fresh):
        raise ValueError("Categoria desconhecida ou múltiplos defeitos.")


def versions(cases, previous):
    return {
        "source": benchmark.digest(previous),
        "before": v2.versions(cases, legacy=True),
        "after": v2.versions(cases, protocol=2),
    }


def runs(case, record, client=None):
    return {
        key: paired._run(
            case,
            paired.PairedClient(record, client),
            (),
            auto=v2.NAMES if key.startswith("auto_") else (),
            legacy=key.endswith("_v2"),
        )
        for key in MODES
    }


def record_for(key, previous, extra):
    stored = previous.get(key, {}).get("responses", {})
    if stored.keys() & extra.keys():
        raise ValueError("Tentativa de substituir uma resposta da v2.")
    return {
        "provider": "codex",
        "model": None,
        "pipeline": 2,
        "responses": {**stored, **extra},
    }


def collect(cases, previous, work, jobs):
    """Retomada por caso. Nunca modifica a captura histórica."""
    work.mkdir(parents=True, exist_ok=True)
    meta = versions(cases, previous)
    manifest = work / "versions.json"
    if not manifest.exists():
        v2.write(manifest, meta)
    if v2.read(manifest) != meta:
        raise ValueError("Pasta de captura pertence a outra comparação.")

    def capture(case):
        key = case["id"]
        path = work / f"{key}.json"
        record = record_for(key, previous, v2.read(path) if path.exists() else {})
        try:
            runs(case, record, CLI(provider="codex", model=None, timeout=180))
            print(key, "ok", file=sys.stderr, flush=True)
        finally:
            old = previous.get(key, {}).get("responses", {})
            added = {k: v for k, v in record["responses"].items() if k not in old}
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(added, ensure_ascii=False), encoding="utf-8")
            tmp.replace(path)
        return key, added

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        return {"versions": meta, "responses": dict(pool.map(capture, cases))}


def contribution(cases, rows, general, name):
    """Crédito ao autor da ocorrência, não à categoria prevista pelo gabarito."""
    groups = [[f for f in r["findings"] if f["module"] == name] for r in rows]
    candidates = metrics._stats(cases, groups)
    confirmed = metrics._stats(
        cases, [[f for f in g if f["decision"] == "confirmed"] for g in groups]
    )
    return {
        "candidate_hits": candidates["hits"],
        "confirmed_hits": confirmed["hits"],
        "additional_vs_general": sorted(
            set(confirmed["hits"]) - set(general["confirmed"]["hits"])
        ),
        "false_alarms": confirmed["false_alarms"],
    }


def missed_routes(cases, rows):
    return [
        c["id"]
        for c, row in zip(cases, rows, strict=True)
        if c["expected"]
        and not any(call.get("reviewer_id") == c["category"] for call in row["calls"])
    ]


def describe(cases, records, rates):
    metrics.validate(cases, records)
    pairs = [runs(c, records[c["id"]]) for c in cases]
    result = {"cases": len(cases), "positives": sum(bool(c["expected"]) for c in cases)}
    for key in MODES:
        rows = [p[key] for p in pairs]
        stats = v2._statistics(cases, rows, rates)
        findings = [f for r in rows for f in r["findings"]]
        stats["inconclusive"] = sum(f["decision"] == "inconclusive" for f in findings)
        stats["probes_reused"] = sum(bool(f.get("probe_reused_from")) for f in findings)
        if key.startswith("auto_"):
            general = result[key.replace("auto_", "general_")]
            stats["modules"] = {
                name: {
                    **contribution(cases, rows, general, name),
                    **stats["by_role"][name],
                }
                for name in v2.NAMES
            }
            stats["missed_routes"] = missed_routes(cases, rows)
            stats["delta_general"] = v2._delta(general, stats)
        result[key] = stats
    for name in ("general", "auto"):
        result[name + "_delta"] = v2._delta(result[name + "_v2"], result[name + "_v21"])
    return result


def replay(known, fresh, previous, capture, rates):
    cases = known + fresh
    if capture["versions"] != versions(cases, previous):
        raise ValueError("Banco, prompts, contratos, seleção ou referência alterados.")
    extra = capture["responses"]
    if set(extra) != {c["id"] for c in cases}:
        raise ValueError("Captura incompleta ou caso desconhecido.")
    return {
        key: describe(
            group,
            {c["id"]: record_for(c["id"], previous, extra[c["id"]]) for c in group},
            rates,
        )
        for key, group in (("known", known), ("fresh", fresh))
    }


def cli():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", choices=["codex"])
    parser.add_argument("--work", type=Path)
    parser.add_argument("--save", type=Path)
    parser.add_argument("--capture", type=Path)
    parser.add_argument("--jobs", type=int, choices=range(1, 5), default=1)
    parser.add_argument("--rates", type=Path)
    args = parser.parse_args()
    known, fresh, previous = inputs()
    if args.live:
        if args.capture or not args.work or not args.save or args.save.exists():
            parser.error(
                "--live exige --work e --save novos ou retomáveis, sem --capture ou sobrescrita."
            )
        capture = collect(known + fresh, previous, args.work, args.jobs)
    else:
        if args.work or args.save:
            parser.error("--work e --save exigem --live.")
        capture = v2.read(args.capture or DB / "paired.json")
    result = replay(
        known, fresh, previous, capture, v2.read(args.rates) if args.rates else {}
    )
    if args.live:
        v2.write(args.save, capture)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    cli()
