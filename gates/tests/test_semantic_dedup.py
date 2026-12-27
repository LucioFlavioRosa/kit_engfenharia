"""Etapa 10. Revisor, comparador, Judge e verificação cega sem rede."""

import json
import subprocess
from datetime import UTC, datetime
from unittest.mock import Mock

import pytest
from quality_gates import history
from quality_gates.ai_review import read_ai_review
from quality_gates.cross_review import Policy, run
from quality_gates.history_metrics import summarize
from quality_gates.report import Report

DIFF = """--- a/pay.py
+++ b/pay.py
@@ -1 +1,4 @@
-pass
+def pay(order):
+    charge(order)
+    save(order)
+    notify(order)
"""
A = {
    "file": "pay.py",
    "line": 2,
    "evidence": "Retentar debita duas vezes.",
    "kind": "functional",
    "severity": "medium",
    "gate_rule": "",
}
B = A | {
    "line": 3,
    "evidence": "Falta idempotência na cobrança repetida.",
    "severity": "high",
    "kind": "uncertain",
}
C = A | {"line": 4, "evidence": "A notificação pode ser enviada em duplicidade."}
YES = {
    "decision": "confirmed",
    "expected": "1",
    "actual": "2",
    "reason": "Duas execuções.",
}
PROBE = {"actual": "2", "reason": "Executado em duplicidade."}
NO = YES | {"decision": "rejected"}
SAME = {
    "pair": 0,
    "cause": "same",
    "impact": "same",
    "fix": "same",
    "reason": "O mesmo débito sem idempotência.",
}


def comparison(*votes):
    return {"pairs": list(votes)}


@pytest.fixture
def review(tmp_path, monkeypatch):
    src = tmp_path / "input.json"
    Report(base="a" * 40, commit="b" * 40, worktree_dirty=False).write(src, 0)
    before = src.read_bytes()
    monkeypatch.delenv("QUALITY_HISTORY", raising=False)
    monkeypatch.setattr(history, "location", lambda: tmp_path / "hist.sqlite")

    def execute(
        items,
        *answers,
        mode="apply",
        diff=DIFF,
        dispute=(),
        judge=True,
        author="claude",
        spec="Uma cobrança por pedido.",
        sample=True,
    ):
        dst = tmp_path / f"review-{mode}.json"
        client = Mock(side_effect=[{"check": "Teste", "findings": items}, *answers])
        monkeypatch.setattr("quality_gates.cross_review._diff", lambda *_: diff)
        monkeypatch.setattr(
            "quality_gates.review_cli.CLI.__call__",
            lambda self, *args: client(self.provider, *args),
        )
        policy = (
            Policy(judge=judge)
            if mode is None
            else Policy(judge=judge, semantic_dedup=mode)
        )
        assert (
            run(
                src,
                dst,
                spec,
                author=author,
                risk="critical",
                policy=policy,
                disputes=dispute,
                sample=sample,
            )
            == 0
        )
        assert before == src.read_bytes()
        data = json.loads(dst.read_text())
        assert data["exit_code"] == 0
        assert len(answers) + 1 == client.call_count
        return (
            data["cross_review"],
            read_ai_review(data).findings,
            client.call_args_list,
        )

    return execute


def test_policy(tmp_path):
    cfg = tmp_path / "quality-gates.toml"
    cfg.write_text('[cross_review]\nsemantic_dedup = "observe"\n')
    assert Policy.load(cfg).semantic_dedup == "observe"
    assert Policy().semantic_dedup == "off"
    for invalid in [True, None, [], "on"]:
        with pytest.raises(ValueError):
            Policy(semantic_dedup=invalid)


def test_default_does_not_change_flow(review):
    audit, findings, _ = review([A, B], YES, PROBE, YES, PROBE, mode=None)
    assert len(findings) == 2 and "semantic_dedup" not in audit
    assert audit["filter_version"] == 1


def test_observe_keeps_two_independent_votes(review):
    audit, findings, _ = review(
        [A, B], comparison(SAME), YES, PROBE, YES, PROBE, mode="observe"
    )
    info = audit["semantic_dedup"]
    assert len(findings) == 2 and info["proposed"] == {
        findings[0].finding_id: findings[1].finding_id
    }
    assert info["applied"] == {}
    assert [d["decision"] for d in audit["decisions"]] == ["confirmed", "confirmed"]


@pytest.mark.parametrize("author", ["codex", "claude"])
def test_apply_keeps_strongest_evidence_order_and_real_usage(review, author):
    audit, findings, calls = review(
        [A, A.copy(), B], comparison(SAME), YES, PROBE, author=author, sample=False
    )
    original = audit["original"]["findings"]
    assert [f["evidence"] for f in original] == [
        A["evidence"],
        A["evidence"],
        B["evidence"],
    ]
    assert (
        len(findings) == 1 and findings[0].severity == "high" and findings[0].line == 3
    )
    assert [d.get("duplicate_of") for d in audit["decisions"]] == [
        findings[0].finding_id
    ] * 2 + [None]
    assert audit["semantic_dedup"]["applied"] == {
        original[0]["finding_id"]: findings[0].finding_id
    }
    assert audit["decisions"][0]["reason"] == "semantic_duplicate"
    assert audit["counts"] == {
        "candidates": 3,
        "confirmed": 1,
        "rejected": 0,
        "inconclusive": 0,
        "skipped": 2,
    }
    assert [c["role"] for c in audit["calls"]] == [
        "reviewer",
        "semantic",
        "judge",
        "probe",
    ]
    assert calls[1].args[0] == author
    assert "hypothesis" not in calls[-1].args[2]
    assert calls[2].args[2]["hypothesis"]["evidence"] == B["evidence"]
    rows = history.load(
        history.location(), datetime(2020, 1, 1, tzinfo=UTC), datetime.now(UTC)
    )
    metrics = summarize(rows, {})
    assert metrics["total"]["calls"] == 4 and metrics["total"]["confirmed"] == 1
    assert any(key.startswith("semantic/") for key in metrics["roles"])
    assert "apply" in next(iter(metrics["version"]))
    assert "idempotência" not in json.dumps(rows, ensure_ascii=False)


@pytest.mark.parametrize("field", ["cause", "impact", "fix"])
@pytest.mark.parametrize("value", ["different", "uncertain"])
def test_each_dimension_must_agree(review, field, value):
    audit, findings, _ = review(
        [A, C], comparison(SAME | {field: value}), YES, PROBE, YES, PROBE
    )
    assert len(findings) == 2 and audit["semantic_dedup"]["proposed"] == {}


def test_no_transitive_merge_when_pair_disagrees(review):
    votes = comparison(SAME, SAME | {"pair": 1, "fix": "different"}, SAME | {"pair": 2})
    audit, findings, _ = review([A, B, C], votes, *[YES, PROBE] * 3)
    assert len(findings) == 3 and audit["semantic_dedup"]["proposed"] == {}


def test_unanimous_group_evaluated_once(review):
    votes = comparison(*(SAME | {"pair": i} for i in (2, 0, 1)))
    third = A | {"evidence": "Cobrança duplicada no retry.", "line": 4}
    audit, findings, _ = review([A, B, third], votes, YES, PROBE)
    assert len(findings) == 1 and len(audit["semantic_dedup"]["applied"]) == 2


@pytest.mark.parametrize("failed", [(NO,), (YES, PROBE | {"actual": "3"})])
def test_rejected_or_inconclusive_representative_does_not_hide_copy(review, failed):
    audit, findings, _ = review([A, B], comparison(SAME), *failed, YES, PROBE)
    assert len(findings) == 1 and findings[0].evidence == A["evidence"]
    assert audit["semantic_dedup"]["applied"] == {}


@pytest.mark.parametrize(
    "response",
    [
        comparison(),
        comparison(SAME, SAME),
        comparison(SAME | {"pair": False}),
        comparison(SAME | {"pair": 1}),
        comparison(SAME | {"reason": ""}),
        comparison(SAME | {"fix": "yes"}),
        comparison(SAME | {"extra": "unexpected"}),
        comparison(None),
        None,
        subprocess.TimeoutExpired("hidden", 1),
        FileNotFoundError("private"),
    ],
)
def test_bad_batch_falls_back_to_individual_votes(review, response):
    audit, findings, _ = review([A, B], response, YES, PROBE, YES, PROBE)
    assert len(findings) == 2 and audit["semantic_dedup"]["status"] == "fallback"
    assert audit["calls"][1]["status"] in ("invalid", "unavailable", "timeout")
    assert "private" not in json.dumps(audit)


@pytest.mark.parametrize(
    "change",
    [
        {"kind": "security"},
        {"kind": "contract"},
        {"severity": "critical"},
        {"evidence": "password=demo123"},
    ],
)
def test_sensitive_or_masked_items_never_grouped(review, change):
    audit, findings, _ = review([A | change, B], YES, PROBE, YES, PROBE)
    assert len(findings) == 2 and len(audit["calls"]) == 5


def test_dispute_and_exact_duplicate_are_protected(review):
    audit, findings, _ = review(
        [A, B, A], YES, PROBE, YES, PROBE, dispute=("pay.py:2",)
    )
    assert [d["route"] for d in audit["decisions"]] == [
        "disputed",
        "judge",
        "duplicate",
    ]
    assert len(findings) == 2


def test_disabled_judge_makes_no_extra_call(review):
    audit, findings, _ = review([A, B], judge=False)
    assert not findings and audit["semantic_dedup"]["status"] == "disabled"


def test_skips_low_signal(review):
    audit, findings, _ = review([A | {"severity": "low"}, B], YES, PROBE)
    assert len(findings) == 1 and audit["decisions"][0]["route"] == "low"


@pytest.mark.parametrize(
    "diff,second",
    [
        (
            DIFF
            + "diff --git a/x.py b/x.py\n--- a/x.py\n+++ b/x.py\n@@ -0,0 +1 @@\n+pay()\n",
            B | {"file": "x.py", "line": 1},
        ),
        (DIFF.replace("+    save(order)", "@@ -3 +3 @@\n+    save(order)"), B),
        (DIFF.replace("+    save(order)", "+def cancel(order):"), B | {"line": 4}),
        (DIFF + "+x\n" * 12, B | {"line": 16}),
    ],
)
def test_unrelated_locations(review, diff, second):
    audit, findings, _ = review([A, second], YES, PROBE, YES, PROBE, diff=diff)
    assert len(findings) == 2 and audit["semantic_dedup"]["status"] == "no_pairs"


def test_batch_is_bounded(review):
    rows = [A | {"evidence": f"causa {i}"} for i in range(7)]
    audit, findings, _ = review(rows, *[YES, PROBE] * 7)
    assert len(findings) == 7 and audit["semantic_dedup"]["status"] == "limit"


def test_redacted_reason_and_distinct_sensitive_values(review):
    audit, _findings, _ = review(
        [A, B], comparison(SAME | {"reason": "password=demo123"}), YES, PROBE
    )
    assert "demo123" not in json.dumps(audit)


def test_do_not_cross_unchanged_function_header(review):
    diff = DIFF.replace("+    save(order)", " def cancel(order):")
    audit, findings, _ = review([A, C], YES, PROBE, YES, PROBE, diff=diff)
    assert len(findings) == 2 and audit["semantic_dedup"]["status"] == "no_pairs"


def test_missing_spec_never_compares(review):
    audit, findings, _ = review([A, B], YES, YES, spec="")
    assert not findings and audit["semantic_dedup"]["status"] == "disabled"
    assert audit["counts"]["inconclusive"] == 2


def test_payload_limit_in_bytes(review):
    audit, findings, _ = review([A, B], YES, PROBE, YES, PROBE, spec="á" * 8001)
    assert len(findings) == 2 and audit["semantic_dedup"]["status"] == "limit"


def test_only_repeated_group_is_suppressed(review):
    votes = comparison(
        SAME,
        SAME | {"pair": 1, "fix": "different"},
        SAME | {"pair": 2, "cause": "different"},
    )
    audit, findings, _ = review([A, B, C], votes, YES, PROBE, YES, PROBE)
    assert [f.evidence for f in findings] == [B["evidence"], C["evidence"]]
    assert [d["route"] for d in audit["decisions"]] == ["duplicate", "judge", "judge"]


def test_history_separates_modes_and_counts_discarded_votes(review):
    for mode in (None, "observe", "apply"):
        args = [YES, PROBE] * (1 if mode == "apply" else 2)
        if mode:
            args.insert(0, comparison(SAME))
        review([A, B], *args, mode=mode, sample=False)
    rows = history.load(
        history.location(), datetime(2020, 1, 1, tzinfo=UTC), datetime.now(UTC)
    )
    metrics = summarize(rows, {})
    assert len(metrics["version"]) == 3
    assert metrics["total"]["calls"] == 15
    assert metrics["total"]["semantic_proposed"] == 2
    assert metrics["total"]["semantic_applied"] == 1
