"""Risco, relevância dos sinais e custo na seleção automática da v2.1."""

from collections import Counter
from unittest.mock import Mock

import pytest
from quality_gates import cross_review, reviewers
from quality_gates.reviewers import selection

ALL = tuple(m.id for m in reviewers.REGISTRY.specialists)


def diff(path, before, after):
    return f"--- a/{path}\n+++ b/{path}\n@@ -1 +1 @@\n-{before}\n+{after}\n"


def compute(raw, critical=True, manual=(), auto=ALL, legacy=False):
    clean, _, source = cross_review._inputs(raw, "regra", [])
    choices = selection.plan(
        manual, auto, critical=critical, diff=clean, source=source, legacy=legacy
    )
    return {
        c.module.id: c.signals
        for c in choices
        if c.reason is None and c.module.id != "general"
    }


@pytest.mark.parametrize(
    ("path", "old", "new", "modules"),
    [
        (
            "billing/unit.py",
            "from ports import Driver",
            "from vendor import Driver",
            ["architecture"],
        ),
        (
            "logic.ts",
            "import { Mail } from './model'",
            "import { Mail } from '@other/package'",
            ["architecture"],
        ),
        (
            "core.js",
            "const t = require('lib')",
            "const t = require('web')",
            ["architecture"],
        ),
        ("core.py", "from a import A", "from a import B", []),
        ("core.py", "from a import A", "from b import B", ["architecture"]),
        (
            "auth/policy.py",
            "from ports import Guard",
            "from storage import Guard",
            ["security", "architecture"],
        ),
        (
            "tests/test_order.py",
            "from service import Price",
            "from web import Price",
            ["tests"],
        ),
        ("docs/order.md", "from a import T", "from b import T", []),
        ("src/t.py", "return n >= cutoff", "return n > cutoff", ["logic"]),
        ("src/t.py", "return n > 1", "return n > 2", ["logic"]),
        ("src/t.py", "return x", "return y", []),
        ("src/t.py", "return a if owner else b", "return a", ["security"]),
        ("src/t.py", "return rows[:8]", "return list(rows)[:8]", ["performance"]),
        ("src/t.py", "return {**a, **b}", "return {**b, **a}", ["data_integrity"]),
        (
            "src/t.py",
            "return max(keys) + 1",
            "return len(keys) + 1",
            ["data_integrity"],
        ),
        ("src/t.py", "if denied: raise Error()", "if denied: return None", ["logic"]),
        ("src/t.py", "# from core import A", "# from web import A", []),
    ],
)
def test_changes(path, old, new, modules):
    assert list(compute(diff(path, old, new))) == modules


def test_local_signal_cannot_cancel_another_file_or_override_policy():
    raw = diff("billing/types.py", "from a import T", "from b import T")
    assert list(compute(raw, manual=("logic",), auto=("architecture",))) == [
        "logic",
        "architecture",
    ]
    assert list(compute(raw, auto=())) == []
    assert list(compute(raw + diff("billing/pay.py", "pass", "charge(order)"))) == [
        "logic",
        "data_integrity",
        "security",
        "architecture",
    ]
    assert list(compute(raw, legacy=True)) == ["logic", "data_integrity", "security"]


def test_bounded_suggestions_follow_risk():
    raw = diff("src/a.py", "return count >= 3", "return count >= 5")
    assert list(compute(raw, critical=False)) == []
    assert list(compute(raw)) == ["logic"]
    assert list(
        compute(diff("src/a.py", "if internal: return a", "return a"), critical=False)
    ) == ["security"]


def test_no_import_pair_across_hunks():
    raw = (
        diff("x.py", "from a import X", "unchanged()")
        + "@@ -7 +7 @@\n-old()\n+from b import X\n"
    )
    assert compute(raw) == {}


def review(
    votes,
    *,
    second_line=1,
    kind="functional",
    severity="high",
    manual=False,
    disputed=False,
):
    raw = (
        diff("price.py", "return x>=2", "return x>2")
        + "@@ -2 +2 @@\n-return y\n+return x\n"
    )
    item = {
        "file": "price.py",
        "line": 1,
        "severity": severity,
        "kind": kind,
        "evidence": "limite",
        "gate_rule": "",
    }
    provider = Mock(
        provider="codex",
        model=None,
        usage={},
        observed_model=None,
        side_effect=[
            {"check": "ok", "findings": [item]},
            {
                "check": "ok",
                "findings": [
                    dict(
                        item,
                        line=second_line,
                        evidence="outra análise",
                        kind="functional",
                    )
                ],
            },
        ],
    )
    judge = Mock(
        provider="codex", model=None, usage={}, observed_model=None, side_effect=votes
    )
    audit = {
        "reviewer": "codex",
        "risk": "critical",
        "counts": Counter(),
        "calls": [],
        "decisions": [],
    }
    cross_review.review_diff(
        raw,
        "X inclui 2",
        audit,
        provider,
        judge,
        gates=[],
        auto_specialists=() if manual else ("logic",),
        specialists=("logic",) if manual else (),
        disputes=("price.py:1",) if disputed else (),
    )
    return audit


YES = {
    "decision": "confirmed",
    "actual": "false",
    "expected": "true",
    "reason": "limite",
}
BLIND = {"actual": "false", "reason": "dois"}


def test_auto_shares_only_the_identical_blind_reading():
    audit = review([YES, BLIND, YES])
    assert [c["role"] for c in audit["calls"]] == [
        "reviewer",
        "reviewer",
        "judge",
        "probe",
        "judge",
    ]
    a, b = audit["decisions"]
    assert a["decision"] == b["decision"] == "confirmed"
    assert b["probe_reused_from"] == a["finding_id"]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"second_line": 2},
        {"kind": "security"},
        {"kind": "contract"},
        {"severity": "critical"},
        {"manual": True},
        {"disputed": True},
    ],
)
def test_protected_or_different_findings_still_get_fresh_probes(kwargs):
    audit = review([YES, BLIND, YES, BLIND], **kwargs)
    assert sum(c["role"] == "probe" for c in audit["calls"]) == 2


def test_no_reuse_for_disagreement_or_different_outcomes():
    audit = review([YES, dict(BLIND, actual="?"), YES, BLIND])
    assert [f["decision"] for f in audit["decisions"]] == ["inconclusive", "confirmed"]
    audit = review([YES, BLIND, dict(YES, expected="2"), BLIND])
    assert len(audit["calls"]) == 6
