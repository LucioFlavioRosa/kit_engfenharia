"""Compara as políticas locais com as mesmas respostas dos dois pilotos da etapa 12."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "gates"))
from quality_gates.reviewers import LOGIC, REGISTRY, selection

from evals.specialists import metrics, paired

MODULES = tuple(m.id for m in REGISTRY.specialists)


def load():
    cases, records, targets = [], {}, {}
    domains = tuple(m for m in REGISTRY.specialists if m.id != LOGIC.id)
    for stem, modules in (("logic_specialist", (LOGIC,)), ("specialist", domains)):
        root = ROOT / "benchmarks"
        group = json.loads((root / f"{stem}_cases.json").read_text(encoding="utf-8"))
        saved = json.loads((root / f"{stem}_reference.json").read_text(encoding="utf-8"))
        if saved["versions"] != metrics.versions_for(group, modules):
            raise ValueError("Base, instruções ou contratos alterados.")
        metrics.validate(group, saved["records"])
        if records.keys() & saved["records"].keys():
            raise ValueError("Caso repetido entre pilotos.")
        cases.extend(group)
        records.update(saved["records"])
        for case in group:
            targets[case["id"]] = LOGIC.id if stem == "logic_specialist" else case["category"]
    return cases, records, targets


def _generation(row):
    return [c["reviewer_id"] for c in row["calls"] if c["role"] == "reviewer"]


def compare(cases, records, targets):
    """A condição manual conhece o domínio. A automática só recebe o diff sanitizado e a política."""
    metrics.validate(cases, records)
    runs = {k: [] for k in ("general", "manual", "auto", "manual_apply", "auto_apply")}
    for case in cases:
        record = records[case["id"]]
        for name, rows in runs.items():
            manual = (targets[case["id"]],) if name.startswith("manual") else ()
            auto = MODULES if name.startswith("auto") else ()
            client = paired.PairedClient(record, None)
            rows.append(paired._run(case, client, manual, auto=auto, apply=name.endswith("_apply")))
    conditions = {}
    for name, rows in runs.items():
        result = metrics._condition(cases, rows, MODULES)
        result["generation_calls"] = sum(len(_generation(row)) for row in rows)
        conditions[name] = result
    routed = {row["id"]: _generation(row)[1:] for row in runs["auto"]}
    missed = [key for key, selected in routed.items() if targets[key] not in selected]
    return {
        "selection_version": selection.VERSION,
        "risk": "critical",
        "cases": len(cases),
        "conditions": conditions,
        "routed": routed,
        "without_target": missed,
    }


if __name__ == "__main__":
    print(json.dumps(compare(*load()), indent=2, ensure_ascii=False))
