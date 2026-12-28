"""Exercita os prompts reais contra as respostas gravadas, sem iniciar nenhum CLI."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from evals.v21 import clarify, compare


def call_api(prompt, options, context):
    known, fresh, previous = compare.inputs()
    saved = compare.v2.read(compare.DB / "paired.json")
    if saved["versions"] != compare.versions(known + fresh, previous):
        raise ValueError("Captura incompatível com os prompts ou o banco.")
    key = prompt.strip()
    if key == "integer-only":
        results, _ = clarify.run(compare.v2.read(compare.DB / "integer_only.json"))
    else:
        case = next(c for c in known + fresh if c["id"] == key)
        record = compare.record_for(key, previous, saved["responses"][key])
        results = compare.runs(case, record)
    result = results["auto_v21"]
    confirmed = [f for f in result["findings"] if f["decision"] == "confirmed"]
    return {
        "output": json.dumps(
            {
                "confirmed": len(confirmed),
                "actual": [f["probe_actual"] for f in confirmed],
                "verified": all(
                    f["judge_decision"] == "confirmed" and f["probe_actual"]
                    for f in confirmed
                ),
            }
        )
    }
