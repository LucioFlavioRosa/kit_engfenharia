"""Promptfoo local. Exercita o protocolo 4 com respostas injetadas."""

import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "gates"))
from quality_gates import cross_review, typed_review

DIFF = """--- a/price.py
+++ b/price.py
@@ -1,2 +1,2 @@
 def price(n):
-    return n * 3
+    return n * 2
"""


LABEL = """--- a/price.py
+++ b/price.py
@@ -1,2 +1,2 @@
 def test_text():
-    assert source() == "done"
+    assert source() in "done"
"""


def scenario(text, passed):
    return {
        "scope": "call",
        "function": "source",
        "arguments": [],
        "stub": [{"function": "source", "returns": {"kind": "text", "value": text}}],
        "actual": {"kind": "boolean", "value": passed},
    }


def sequence(inverted):
    return {
        "kind": "array",
        "value": json.dumps(
            ["publish()", "write(7)"] if inverted else ["write(7)", "publish()"]
        ),
    }


def with_callbacks():
    return {
        "scope": "call",
        "function": "complete",
        "arguments": [
            {"kind": "number", "value": "7"},
            {"kind": "callback", "value": "write"},
            {"kind": "callback", "value": "publish"},
        ],
        "stub": [],
        "actual": sequence(True),
    }


class Answers:
    model = observed_model = None
    protocol = 4
    retry_format = False

    def __init__(self, provider, case):
        self.provider = provider
        self.case = case
        self.usage = {}

    def __call__(self, prompt, payload, schema):
        mock = self.case.startswith("retorno_")
        if "findings" in schema["properties"]:
            assert typed_review.REVIEW in prompt
            return {
                "check": "cálculo",
                "findings": [
                    {
                        "file": "price.py",
                        "line": 2,
                        "severity": "high",
                        "kind": "functional",
                        "evidence": "HIPOTESE_PRIVADA. Aceita do"
                        if mock
                        else "HIPOTESE_PRIVADA. 7 resulta em 14",
                        "gate_rule": "",
                    }
                ],
            }

        def num(n):
            return {"kind": "number", "value": str(n)}

        def obs(n, result):
            return {
                "scope": "call",
                "function": "price",
                "stub": [],
                "arguments": [num(n)],
                "actual": num(result),
            }

        if schema is typed_review.VERDICT:
            assert prompt == typed_review.JUDGE
            if mock:
                return dict(
                    scenario("do", "true"),
                    expected={"kind": "boolean", "value": "false"},
                    reason="pertença",
                    decision="confirmed",
                )
            if self.case.startswith("callback"):
                return dict(
                    with_callbacks(),
                    expected=sequence(False),
                    reason="ordem",
                    decision="confirmed",
                )
            row = obs(7, 14)
            if self.case == "argumento":
                row["arguments"] = '"[7]"'
            return dict(row, expected=num(21), reason="cálculo", decision="confirmed")
        assert prompt == typed_review.PROBE and schema is typed_review.BLIND
        assert not {"hypothesis", "expected", "arguments", "decision"} & payload.keys()
        assert "HIPOTESE_PRIVADA" not in json.dumps(payload)
        if mock:
            rows = [scenario("no", "false"), scenario("do", "true")]
            if self.case == "retorno_divergente":
                rows[1] = scenario("do", "false")
            elif self.case == "retorno_ausente":
                rows.pop()
            elif self.case == "retorno_duplicado":
                rows.append(rows[1])
            return {"reason": "conferência", "observations": rows}
        rows = [obs(9, 18), obs(7, 14)]
        if self.case == "inversao":
            rows = [obs(9, 14), obs(7, 18)]
        if self.case == "texto":
            rows[1]["actual"]["kind"] = "text"
        if self.case == "vazio":
            rows = []
        if self.case == "duplicado":
            rows.append(obs(7, 14))
        if self.case == "misto":
            rows.append(
                {
                    "scope": "static",
                    "function": "",
                    "arguments": [],
                    "stub": [],
                    "actual": num(0),
                }
            )
        if self.case in ("outra_funcao", "apenas_outra"):
            alternate = dict(obs(7, 23), function="other")
            rows = rows + [alternate] if self.case == "outra_funcao" else [alternate]
        if self.case == "incerta":
            rows.append(
                dict(with_callbacks(), arguments=[{"kind": "unknown", "value": ""}])
            )
        if self.case.startswith("callback"):
            target = with_callbacks()
            if self.case == "callback_trocado":
                target["arguments"][1:] = reversed(target["arguments"][1:])
            if self.case == "callback_texto":
                target["arguments"][1]["kind"] = "text"
            if self.case == "callback_conflito":
                target["actual"] = sequence(False)
            rows.append(target)
        return {"reason": "cálculo", "observations": rows}


def call_api(prompt, options, context):
    case = prompt.strip()
    audit = {
        "reviewer": "codex",
        "calls": [],
        "counts": Counter(),
        "decisions": [],
        "risk": "critical",
    }
    mock = case.startswith("retorno_")
    diff = LABEL if mock else DIFF
    spec = (
        'O teste deve falhar se source() devolver "do" ou "no".'
        if mock
        else "price(7) vale 21 e price(9) vale 27"
    )
    if case.startswith("callback"):
        diff = (
            DIFF.replace("price(n)", "complete(n, write, publish)")
            .replace("return n * 3", "write(n); publish()")
            .replace("return n * 2", "publish(); write(n)")
        )
        spec = "complete(7, write, publish) deve chamar write(7) e depois publish()."
    cross_review.review_diff(
        diff,
        spec,
        audit,
        Answers("codex", case),
        Answers("claude", case),
        gates=[],
    )
    return {"output": json.dumps(audit["decisions"][0])}
