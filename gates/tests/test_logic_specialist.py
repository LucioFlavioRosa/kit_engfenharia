"""Etapa 12.1. Integração do especialista registrado com a revisão cruzada."""

import json
import subprocess
from datetime import UTC, datetime
from unittest.mock import Mock

import pytest
from quality_gates import history, reviewers
from quality_gates.ai_review import read_ai_review
from quality_gates.cross_review import Policy, run
from quality_gates.history_metrics import summarize
from quality_gates.report import Report

DIFF = """--- a/orders.py
+++ b/orders.py
@@ -1,2 +1,2 @@
 def approve(total):
-    return total >= 100
+    return total > 100
"""
SPEC = "A partir de 100, aprovar. Para 100, retornar True."
BUG = {
    "file": "orders.py",
    "line": 2,
    "kind": "functional",
    "severity": "high",
    "evidence": "Para 100 a regra exige True e a nova condição retorna False.",
    "gate_rule": "",
}
YES = {"decision": "confirmed", "expected": "True", "actual": "False", "reason": "100 tem direito."}
PROBE = {"actual": "False", "reason": "O limite exato foi excluído."}
SAME = {"pairs": [{"pair": 0, "cause": "same", "impact": "same", "fix": "same", "reason": "Mesmo limite."}]}


def response(*items):
    return {"check": "Teste em 100.", "findings": list(items)}


def test_logic_is_explicit(tmp_path):
    cfg = tmp_path / "quality-gates.toml"
    cfg.write_text('[cross_review]\nspecialists = ["logic"]\n')
    enabled = Policy.load(cfg)
    assert reviewers.REGISTRY.select(Policy().specialists) == (reviewers.GENERAL,)
    general, specialist = reviewers.REGISTRY.select(enabled.specialists)
    assert specialist.id == "logic" and specialist.version != general.version
    assert specialist.inputs == specialist.requires == ("spec",)
    assert specialist.categories == ("functional",)
    for names in [("logic", "logic"), ("logic", "unknown"), ("general", "logic")]:
        with pytest.raises(ValueError):
            Policy(specialists=names)


@pytest.fixture
def review(tmp_path, monkeypatch):
    report = Report(base="a" * 40, commit="b" * 40, worktree_dirty=False)
    report.record("lint", "AVISO", ["orders.py:2: F401 unused"])
    path, output = tmp_path / "gates.json", tmp_path / "review.json"
    report.write(path, 1)
    original = path.read_bytes()
    monkeypatch.setattr("quality_gates.cross_review._diff", lambda *_: DIFF)
    monkeypatch.setattr(history, "location", lambda: tmp_path / "history.db")
    monkeypatch.delenv("QUALITY_HISTORY", raising=False)

    def execute(
        *answers,
        author="claude",
        spec=SPEC,
        mode="off",
        judge=True,
        risk="critical",
        enabled=True,
        status=0,
        disputes=(),
    ):
        client = Mock(side_effect=answers)
        monkeypatch.setattr(
            "quality_gates.review_cli.CLI.__call__", lambda self, *args: client(self.provider, *args)
        )
        policy = Policy(specialists=("logic",) if enabled else (), judge=judge, semantic_dedup=mode)
        assert run(path, output, spec, author=author, risk=risk, policy=policy, disputes=disputes) == status
        assert path.read_bytes() == original and len(answers) == client.call_count
        data = json.loads(output.read_text())
        assert data["exit_code"] == 1 and "privado" not in output.read_text()
        return data["cross_review"], read_ai_review(data), [c.args for c in client.call_args_list]

    return execute


@pytest.mark.parametrize("author,provider", [("claude", "codex"), ("codex", "claude")])
def test_incremental_finding_is_judged_and_attributed(review, author, provider):
    audit, result, calls = review(response(), response(BUG), YES, PROBE, author=author)
    assert [c[0] for c in calls] == [provider, provider, author, author]
    assert calls[1][1] == reviewers.LOGIC.prompt and calls[1][2]["spec"] == SPEC
    assert set(calls[1][2]) == {"NEW", "previous", "spec", "added_lines"}
    assert calls[0][2]["gates"][0]["rule"] == "F401"
    assert "hypothesis" not in calls[-1][2]
    (item,) = result.findings
    assert item.reviewer == provider and item.category == "functional" and item.decision == "confirmed"
    assert audit["reviewers"][1]["finding_ids"] == [item.finding_id]
    assert [c.get("reviewer_id") for c in audit["calls"]] == ["general", "logic", None, None]
    rows = history.load(history.location(), datetime(2020, 1, 1, tzinfo=UTC), datetime.now(UTC))
    summary = summarize(rows, {})
    assert summary["review_modules"]["logic"]["confirmed"] == 1
    assert summary["review_modules"]["general"]["candidates"] == 0
    assert summary["review_modules"]["logic"]["calls"] == 1 and summary["total"]["calls"] == 4


def test_general_only_is_unchanged(review):
    audit, result, _ = review(response(), enabled=False)
    assert not result.findings and len(audit["reviewers"]) == 1


@pytest.mark.parametrize("spec", ["", "  \n"])
def test_no_spec_skips_logic(review, spec):
    audit, result, _ = review(response(), spec=spec)
    assert audit["reviewers"][1]["reason"] == "missing_spec" and not result.findings


@pytest.mark.parametrize("risk", ["normal", "light"])
def test_risk_precedes_opt_in(review, risk):
    audit, result, _ = review(risk=risk)
    assert result is None and audit["reviewers"][1]["reason"] == "risk"


def test_valid_change_does_not_call_judge(review):
    audit, result, _ = review(response(), response(), spec="Apenas acima de 100. Para 100 retornar False.")
    assert audit["counts"]["candidates"] == 0 and not result.findings


def test_exact_duplicate_has_one_judgment(review):
    audit, result, _ = review(response(BUG), response(BUG), YES, PROBE)
    assert (
        len(result.findings) == 1 and audit["decisions"][1]["duplicate_of"] == result.findings[0].finding_id
    )
    assert audit["reviewers"][1]["finding_ids"] == [audit["decisions"][1]["finding_id"]]


@pytest.mark.parametrize("mode", ["off", "observe", "apply"])
def test_paraphrase_modes(review, mode):
    other = BUG | {"severity": "medium", "evidence": "Limite de aprovação excluído."}
    comparisons = [] if mode == "off" else [SAME]
    votes = [YES, PROBE] * (1 if mode == "apply" else 2)
    audit, result, _ = review(response(other), response(BUG), *comparisons, *votes, mode=mode)
    assert len(result.findings) == (1 if mode == "apply" else 2)
    if mode == "apply":
        assert (
            result.findings[0].severity == "high" and audit["decisions"][0]["reason"] == "semantic_duplicate"
        )


def test_no_judge_leaves_observation_only(review):
    audit, result, _ = review(response(), response(BUG), judge=False)
    assert audit["decisions"][0]["reason"] == "disabled" and not result.findings


@pytest.mark.parametrize(
    "failure",
    [
        response(BUG | {"kind": "advice"}),
        response(BUG | {"line": 1}),
        response(BUG | {"gate_rule": "F401"}),
        response(BUG | {"kind": "security"}),
        response(BUG | {"evidence": " "}),
        subprocess.TimeoutExpired("privado", 5),
    ],
)
def test_invalid_specialist_never_leaves_partial_verdict(review, failure):
    audit, result, _ = review(response(BUG), failure, status=2)
    assert result is None and audit["reviewers"][1]["status"] == "incomplete"
    assert audit["original"]["findings"][0]["evidence"] == BUG["evidence"] and not audit["decisions"]


def test_dispute_and_blind_disagreement(review):
    audit, result, _ = review(
        response(), response(BUG), YES, PROBE | {"actual": "True"}, risk="normal", disputes=("orders.py:2",)
    )
    assert not result.findings and audit["decisions"][0]["route"] == "disputed"
    assert audit["counts"]["inconclusive"] == 1
