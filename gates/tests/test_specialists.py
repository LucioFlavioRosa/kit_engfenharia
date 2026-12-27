"""Contratos dos especialistas 12.2 a 12.9 e composição com os revisores anteriores."""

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

PROFILES = {
    "data_integrity": ("functional", False),
    "security": ("security", False),
    "contracts": ("contract", False),
    "tests": ("functional", True),
    "architecture": ("standard", True),
    "performance": ("functional", False),
    "observability": ("functional", False),
    "ai_engineering": ("functional", False),
}
ALL = ("logic", *PROFILES)
DIFF = """--- a/sample.py
+++ b/sample.py
@@ -1,2 +1,2 @@
 def apply():
-    return 1
+    return 2
"""
SAMPLE = {
    "file": "sample.py",
    "line": 2,
    "kind": "functional",
    "gate_rule": "",
    "severity": "high",
    "evidence": "A operação retorna 2 em vez de 1.",
}
YES = {"decision": "confirmed", "expected": "1", "actual": "2", "reason": "O resultado mudou."}
PROBE = {"actual": "2", "reason": "Resultado do exemplo."}


def answer(*findings):
    return {"check": "Verificação sintética.", "findings": list(findings)}


def candidate(name):
    return SAMPLE | {"kind": PROFILES[name][0]}


def test_complete_catalog_is_opt_in_and_deterministic(tmp_path):
    cfg = tmp_path / "quality-gates.toml"
    cfg.write_text("[cross_review]\nspecialists = " + json.dumps(ALL[::-1]))
    requested = Policy.load(cfg)
    assert reviewers.REGISTRY.select(Policy().specialists) == (reviewers.GENERAL,)
    ordered = reviewers.REGISTRY.select(requested.specialists)
    assert [m.id for m in ordered] == ["general", *ALL]
    assert len({m.version for m in ordered}) == 10
    assert len({m.responsibility for m in ordered}) == 10
    assert len({m.prompt for m in ordered}) == 10
    for invalid in [("all",), ("general",), ("tests", "tests"), ("security", "../test")]:
        with pytest.raises(ValueError):
            Policy(specialists=invalid)


@pytest.fixture
def review(tmp_path, monkeypatch):
    src = tmp_path / "gates.json"
    report = Report(base="a" * 40, commit="b" * 40, worktree_dirty=False)
    report.record("lint", "AVISO", ["sample.py:2: F401 unused"])
    report.write(src, 1)
    before = src.read_bytes()
    monkeypatch.setattr("quality_gates.cross_review._diff", lambda *_: DIFF)
    monkeypatch.setattr(history, "location", lambda: tmp_path / "history.sqlite")
    monkeypatch.delenv("QUALITY_HISTORY", raising=False)

    def execute(
        names,
        *responses,
        author="claude",
        spec="O resultado esperado é 1.",
        mode="off",
        risk="critical",
        judge=True,
        status=0,
        disputes=(),
    ):
        model = Mock(side_effect=responses)
        monkeypatch.setattr(
            "quality_gates.review_cli.CLI.__call__", lambda self, *args: model(self.provider, *args)
        )
        out = tmp_path / "out.json"
        policy = Policy(specialists=names, semantic_dedup=mode, judge=judge)
        assert run(src, out, spec, author=author, risk=risk, policy=policy, disputes=disputes) == status
        assert src.read_bytes() == before and model.call_count == len(responses)
        assert "confidencial" not in out.read_text()
        data = json.loads(out.read_text())
        assert data["exit_code"] == 1
        return data["cross_review"], read_ai_review(data), [c.args for c in model.call_args_list]

    return execute


@pytest.mark.parametrize("name", PROFILES)
@pytest.mark.parametrize("author,provider", [("claude", "codex"), ("codex", "claude")])
def test_uses_own_prompt_context_category_and_credit(review, name, author, provider):
    audit, result, calls = review((name,), answer(), answer(candidate(name)), YES, PROBE, author=author)
    module = reviewers.REGISTRY.select((name,))[1]
    kind, diagnostics = PROFILES[name]
    assert module.requires == ("spec",) and module.categories == (kind,)
    assert [c[0] for c in calls] == [provider, provider, author, author]
    assert calls[1][1] == module.prompt
    assert set(calls[1][2]) == {"spec", "previous", "NEW", "added_lines"} | (
        {"gates"} if diagnostics else set()
    )
    assert "hypothesis" not in calls[-1][2]
    assert calls[1][3]["properties"]["findings"]["items"]["properties"]["kind"]["enum"] == [kind]
    (item,) = result.findings
    assert item.reviewer == provider and item.decision == "confirmed" and item.category == kind
    assert audit["reviewers"][1]["finding_ids"] == [item.finding_id]
    rows = history.load(history.location(), datetime(2020, 1, 1, tzinfo=UTC), datetime.now(UTC))
    metrics = summarize(rows, {})["review_modules"]
    assert metrics[name]["confirmed"] == metrics[name]["calls"] == 1
    assert metrics["general"]["confirmed"] == 0


@pytest.mark.parametrize("name", PROFILES)
def test_empty_report_does_not_call_judge(review, name):
    audit, result, _ = review((name,), answer(), answer())
    assert not result.findings and audit["counts"]["candidates"] == 0


@pytest.mark.parametrize("name", PROFILES)
def test_rejects_unrelated_category_without_partial_report(review, name):
    audit, result, _ = review((name,), answer(SAMPLE), answer(SAMPLE | {"kind": "advice"}), status=2)
    assert result is None and audit["reviewers"][1]["status"] == "incomplete"
    assert audit["original"]["findings"] and audit["decisions"] == []


@pytest.mark.parametrize("name", [k for k, (_, gates) in PROFILES.items() if not gates])
def test_modules_without_gate_context_cannot_suppress_judgment(review, name):
    audit, result, _ = review((name,), answer(), answer(candidate(name) | {"gate_rule": "F401"}), status=2)
    assert result is None and audit["calls"][-1]["status"] == "invalid"


@pytest.mark.parametrize("name", ["tests", "architecture"])
def test_existing_gate_has_priority_only_for_a_match(review, name):
    audit, result, _ = review((name,), answer(), answer(candidate(name) | {"gate_rule": "F401"}))
    assert not result.findings and audit["decisions"][0]["route"] == "gate"


@pytest.mark.parametrize("name", ["security", "contracts"])
def test_protected_kinds_cannot_be_grouped_semantically_or_skipped_for_low_severity(review, name):
    item = candidate(name) | {"severity": "low"}
    audit, result, _ = review(
        (name,),
        answer(item),
        answer(item | {"evidence": "Outra regra."}),
        YES,
        PROBE,
        YES,
        PROBE,
        mode="apply",
    )
    assert audit["semantic_dedup"]["status"] == "no_pairs"
    assert len(result.findings) == 2 and all(d["route"] == "judge" for d in audit["decisions"])


def test_all_specialists_share_one_exact_filter_and_keep_provenance(review):
    audit, result, calls = review(
        ALL[::-1],
        answer(SAMPLE),
        answer(SAMPLE),
        *(answer(candidate(n)) for n in PROFILES),
        *[YES, PROBE] * 4,
    )
    assert [c["reviewer_id"] for c in audit["calls"][:10]] == ["general", *ALL]
    assert len(calls) == 18 and audit["counts"]["candidates"] == 10 and len(result.findings) == 4
    assert len({entry["finding_ids"][0] for entry in audit["reviewers"]}) == 10
    assert sum(d["route"] == "duplicate" for d in audit["decisions"]) == 6


def test_absent_spec_skips_all_specialists(review):
    audit, result, _ = review(ALL, answer(), spec="  ")
    assert not result.findings
    assert [r["reason"] for r in audit["reviewers"][1:]] == ["missing_spec"] * 9


@pytest.mark.parametrize("risk", ["normal", "light"])
def test_explicit_selection_does_not_override_risk(review, risk):
    audit, result, _ = review(ALL, risk=risk)
    assert result is None and [r["reason"] for r in audit["reviewers"]] == ["risk"] * 10


def test_failure_in_middle_stops_others_without_publishing(review):
    audit, result, _ = review(
        ALL, answer(SAMPLE), answer(), answer(), subprocess.TimeoutExpired("confidencial", 5), status=2
    )
    assert result is None and audit["calls"][-1]["status"] == "timeout"
    assert [m["status"] for m in audit["reviewers"]] == ["completed"] * 3 + ["incomplete"] + ["not_run"] * 6


def test_no_judge_still_preserves_every_original(review):
    audit, result, _ = review(ALL, answer(), answer(), *(answer(candidate(n)) for n in PROFILES), judge=False)
    assert not result.findings and len(audit["original"]["findings"]) == 8
    assert audit["counts"]["skipped"] == 8
