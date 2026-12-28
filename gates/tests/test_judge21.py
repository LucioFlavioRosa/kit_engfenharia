"""Comparação cega de dois resultados sem transmitir a hipótese."""

from unittest.mock import Mock

import pytest
from quality_gates import logic_review as logic

DIFF = """--- a/example.py
+++ b/example.py
@@ -1 +1 @@
-return previous
+return result
"""
ITEM = {
    "file": "example.py",
    "line": 1,
    "evidence": "Exemplo privado do primeiro voto.",
    "severity": "high",
}


def decide(actual, second, expected="other"):
    gen = Mock(return_value={"check": "ok", "findings": [ITEM]})
    judge = Mock(
        side_effect=[
            {
                "decision": "confirmed",
                "actual": actual,
                "expected": expected,
                "reason": "voto",
            },
            {"actual": second, "reason": "leitura independente"},
        ]
    )
    result = logic.review(DIFF, "regra", reviewer=gen, judge=judge)
    return result.decisions[0], judge


def test_blind_probe_has_code_but_no_vote_or_original_evidence():
    vote, judge = decide("3.5", "3.5", "3500")
    prompt, payload, _ = judge.call_args.args
    assert vote.decision == "confirmed"
    assert payload == {
        "NEW": "return result",
        "file": "example.py",
        "line": 1,
        "spec": "regra",
    }
    assert "NEW" in prompt and "3500" not in str(payload)
    assert ITEM["evidence"] not in str(payload)


@pytest.mark.parametrize(
    ("a", "b", "confirmed"),
    [
        ("['label','cost']", '["label", "cost"]', True),
        ("{'r': [1, 'ok']}", '{"r":[1,"ok"]}', True),
        ("{'s': 'a b'}", '{"s":"ab"}', False),
        ('{"elapsed_ms": 3.5}', "3.5", False),
        ("true", "1", False),
        ("[1]", "[1.0]", False),
        ('"false"', "false", False),
        ("[1,2]", "[2,1]", False),
        ("{'x': 0, 'x': 1}", '{"x":1}', False),
        ("['a' 'b']", '["ab"]', False),
        ("[REDACTED]", "[REDACTED]", False),
        ("17", "?", False),
        ("?", "?", False),
    ],
)
def test_structured_output(a, b, confirmed):
    vote, _ = decide(a, b)
    assert (vote.decision == "confirmed") == confirmed
    assert vote.judge_decision == "confirmed"
    assert vote.actual == a


def test_same_expected_after_normalization_does_not_call_probe():
    vote, judge = decide("['a']", "['a']", '["a"]')
    assert vote.decision == "inconclusive" and judge.call_count == 1


def test_uncertain_result_is_not_an_observed_disagreement():
    vote, _ = decide("True", "?")
    assert vote.probe_actual == "?" and "indetermin" in vote.reason
