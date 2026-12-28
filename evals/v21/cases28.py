"""Casos sintéticos do contrato com múltiplas entradas. Sem rede nem contas."""

import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "gates"))
from quality_gates import cross_review

DIFF = """--- a/pricing.py
+++ b/pricing.py
@@ -1,2 +1,2 @@
 def price(qty):
-    return qty * 3.0
+    return qty * 2.0
"""
SPEC = "Para quantidades inteiras 7 e 9, o preço é o triplo da quantidade. Para 7 retorna 21.0 e para 9 retorna 27.0."


class Answers:
    model = observed_model = None

    def __init__(self, name, case):
        self.usage = {}
        self.provider, self.case = name, case

    def __call__(self, instruction, data, schema):
        keys = schema["properties"]
        if "findings" in keys:
            return {
                "check": "cálculo",
                "findings": [
                    {
                        "file": "pricing.py",
                        "line": 2,
                        "severity": "high",
                        "evidence": "Para 7 resulta 14 em vez de 21.",
                        "kind": "functional",
                        "gate_rule": "",
                    }
                ],
            }
        if "decision" in keys:
            assert "case_input" in keys
            return {
                "case_input": "[7]",
                "actual": "14.0",
                "expected": "21.0",
                "reason": "voto",
                "decision": "confirmed",
            }
        assert (
            "observations" in keys
            and "hypothesis" not in data
            and "case_input" not in data
        )
        observations = [
            {"case_input": "[7]", "actual": "14.0"},
            {"case_input": "[9]", "actual": "18.0"},
        ]
        if self.case == "invertido":
            observations[0]["case_input"], observations[1]["case_input"] = "[9]", "[7]"
        if self.case == "ambiguo":
            observations = []
        return {
            "reason": "dois preços",
            "actual": "14.0 e 18.0",
            "observations": observations,
        }


def call_api(prompt, options, context):
    case = prompt.strip()
    assert case in ("correto", "invertido", "ambiguo")
    audit = {
        "reviewer": "codex",
        "calls": [],
        "counts": Counter(),
        "decisions": [],
        "risk": "critical",
    }
    cross_review.review_diff(
        DIFF, SPEC, audit, Answers("codex", case), Answers("claude", case), gates=[]
    )
    return {"output": json.dumps(audit["decisions"][0])}
