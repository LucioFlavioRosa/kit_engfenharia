"""Seleção só por adesão explícita e comparação de papéis sem nenhuma sessão real."""

import json
from unittest.mock import Mock

import pytest
from quality_gates import cross_review as cr
from quality_gates import history
from quality_gates.report import Report
from quality_gates.review_cli import CLI

DIFF = (
    "--- a/pricing.py\n+++ b/pricing.py\n@@ -1 +1 @@\n-return x >= 9\n+return x > 9\n"
)
BUG = {
    "file": "pricing.py",
    "line": 1,
    "kind": "functional",
    "severity": "high",
    "evidence": "Para 9 perde desconto",
    "gate_rule": "",
}
VOTE = {
    "decision": "confirmed",
    "expected": "true",
    "actual": "false",
    "reason": "Limite inclusivo",
}
BLIND = {"actual": "false", "reason": "9 > 9 é falso"}
EMPTY = {"check": "OK", "findings": []}
ONE = {**EMPTY, "findings": [BUG]}


@pytest.fixture
def scenario(tmp_path, monkeypatch):
    src, dst = tmp_path / "gates.json", tmp_path / "result.json"
    Report(base="a" * 40, commit="b" * 40, worktree_dirty=False).write(src, 1)
    monkeypatch.setattr(history, "location", lambda: tmp_path / "history.db")
    monkeypatch.delenv("QUALITY_HISTORY", raising=False)

    def run(
        *answers,
        diff=DIFF,
        author="claude",
        profiles=("logic",),
        manual=(),
        progressive=True,
        judge=True,
        disputes=(),
        risk="critical",
        status=0,
        semantic="off",
    ):
        monkeypatch.setattr(cr, "_diff", lambda *_: diff)
        policy = cr.Policy(
            auto_specialists=profiles,
            specialists=manual,
            progressive=progressive,
            judge=judge,
            semantic_dedup=semantic,
        )
        options = {
            "author": author,
            "risk": risk,
            "disputes": disputes,
            "policy": policy,
        }
        calls = Mock(side_effect=answers)
        monkeypatch.setattr(
            CLI, "__call__", lambda client, *args: calls(client.provider, *args)
        )
        plan = cr.preview(src, "9 inclusive", **options)
        assert not calls.called
        code = cr.run(src, dst, "9 inclusive", **options)
        data = json.loads(dst.read_text())
        assert code == status and data["exit_code"] == 1
        if status == 0:
            assert json.loads(history._record(data)[0][2])["selection_version"] in (
                2,
                3,
            )
        return plan, data["cross_review"]

    return run


def test_policy(tmp_path):
    assert cr.Policy().progressive is False
    p = tmp_path / "policy.toml"
    p.write_text("[cross_review]\nprogressive=true\nauto_specialists=['logic']")
    assert cr.Policy.load(p).progressive
    for bad in (1, 0, "true", None):
        with pytest.raises(ValueError):
            cr.Policy(progressive=bad)


@pytest.mark.parametrize("author", ["claude", "codex"])
def test_confirmed_only_and_preflight(scenario, author):
    plan, a = scenario(ONE, VOTE, BLIND, author=author)
    assert plan["selection"]["conditional"] == ["logic"]
    assert plan["selection"]["planned_calls"] == 2
    assert a["selection"]["version"] == 3
    assert a["reviewers"][1]["reason"] == "confirmed_general"
    assert a["selection"]["planned_calls"] == 1
    assert [c["provider"] for c in a["calls"]] == [cr.OTHER[author], author, author]
    assert a["counts"]["confirmed"] == 1


def test_original_strategy_unchanged(scenario):
    plan, a = scenario(ONE, EMPTY, VOTE, BLIND, progressive=False)
    assert (
        plan["selection"]
        == a["selection"]
        == {"version": 2, "mode": "auto", "planned_calls": 2}
    )
    assert [c["role"] for c in a["calls"]] == ["reviewer", "reviewer", "judge", "probe"]


def test_no_confirmation_requires_specialist_without_second_vote(scenario):
    _, a = scenario(ONE, VOTE, {**BLIND, "actual": "true"}, EMPTY)
    assert [c["role"] for c in a["calls"]] == ["reviewer", "judge", "probe", "reviewer"]
    assert a["counts"]["inconclusive"] == 1 and a["counts"]["confirmed"] == 0


def test_preserve_critical_no_findings(scenario):
    _, a = scenario(EMPTY, ONE, VOTE, BLIND)
    assert a["counts"]["confirmed"] == 1
    assert a["calls"][1]["reviewer_id"] == "logic"


@pytest.mark.parametrize(
    "options",
    [
        {"disputes": ("pricing.py:1",)},
        {"manual": ("logic",)},
        {"diff": DIFF + "+x = 1\n"},
        {"semantic": "observe"},
    ],
)
def test_explicit_or_complex_cases_keep_plan(scenario, options):
    plan, a = scenario(ONE, EMPTY, VOTE, BLIND, **options)
    assert not plan["selection"]["conditional"]
    assert a["calls"][1]["reviewer_id"] == "logic"


@pytest.mark.parametrize(
    "kind,severity",
    [
        ("security", "high"),
        ("contract", "high"),
        ("functional", "critical"),
        ("uncertain", "high"),
    ],
)
def test_protected_finding_never_skips(scenario, kind, severity):
    _, a = scenario(
        {**ONE, "findings": [{**BUG, "kind": kind, "severity": severity}]},
        EMPTY,
        VOTE,
        BLIND,
    )
    assert a["calls"][1]["reviewer_id"] == "logic"


@pytest.mark.parametrize(
    "profile,path",
    [
        ("security", "auth.py"),
        ("data_integrity", "transactions.py"),
        ("contracts", "schemas.py"),
        ("architecture", "adrs.py"),
    ],
)
def test_mandatory_profiles_run_on_silence(scenario, profile, path):
    plan, a = scenario(
        EMPTY, EMPTY, diff=DIFF.replace("pricing.py", path), profiles=(profile,)
    )
    assert plan["selection"]["conditional"] == []
    assert a["calls"][1]["reviewer_id"] == profile


def test_no_judge_no_shortcut(scenario):
    _, a = scenario(ONE, EMPTY, judge=False)
    assert [c["role"] for c in a["calls"]] == ["reviewer", "reviewer"]


def test_failure_is_not_a_skip(scenario):
    _, a = scenario(ONE, ValueError("bad"), status=2)
    assert a["status"] == "incomplete"
    assert a["calls"][-1]["status"] == "invalid"
    assert a["reviewers"][1]["status"] == "not_run"


def test_risk_skip_kept(scenario):
    plan, a = scenario(risk="light")
    assert plan["selection"]["planned_calls"] == 0 and not a["calls"]


def test_masked_input_keeps_plan(scenario):
    plan, a = scenario(
        ONE, EMPTY, VOTE, BLIND, diff=DIFF.replace("x >= 9", "[REDACTED] >= 9")
    )
    assert not plan["selection"]["conditional"]
    assert a["calls"][1]["reviewer_id"] == "logic"


def test_rejection_does_not_suppress_independent_findings(scenario):
    other = {**ONE, "findings": [{**BUG, "evidence": "outro efeito na taxa"}]}
    _, a = scenario(ONE, {**VOTE, "decision": "rejected"}, other, VOTE, BLIND)
    assert [d["decision"] for d in a["decisions"]] == ["rejected", "confirmed"]
    assert [c["role"] for c in a["calls"]].count("judge") == 2


def test_sensitive_change_keeps_logic_even_without_permission_for_security(scenario):
    change = DIFF.replace("pricing.py", "auth/pricing.py")
    item = {**ONE, "findings": [{**BUG, "file": "auth/pricing.py"}]}
    plan, a = scenario(item, EMPTY, VOTE, BLIND, diff=change)
    assert not plan["selection"]["conditional"]
    assert [c.get("reviewer_id") for c in a["calls"][:2]] == ["general", "logic"]
