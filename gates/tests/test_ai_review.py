"""Contrato opcional da revisão de IA no relatório dos gates."""

import json

import pytest
from quality_gates import VERSION
from quality_gates.ai_review import AIReview, Feedback, Finding, read_ai_review
from quality_gates.report import Report


def finding(**changes):
    fields = {
        "finding_id": "REV-1",
        "reviewer": "logic",
        "category": "correctness:state",
        "severity": "high",
        "evidence": "Estado inválido",
    }
    return Finding(**(fields | changes))


def test_legacy_report_unchanged(tmp_path):
    path = tmp_path / "report.json"
    Report().write(path, 0)
    data = json.loads(path.read_text())
    assert data == {
        "schema_version": 1,
        "kit_version": VERSION,
        "head_sha": None,
        "base_sha": None,
        "profile": None,
        "worktree_dirty": None,
        "exit_code": 0,
        "policy_changes": [],
        "reproduce": None,
        "gates": [],
        "error": None,
    }
    assert read_ai_review(data) is None


def test_review_without_findings_is_explicit(tmp_path):
    path = tmp_path / "report.json"
    Report(ai_review=AIReview()).write(path, 0)
    data = json.loads(path.read_text())
    assert data["ai_review"] == {"schema_version": 1, "findings": []}
    assert read_ai_review(data) == AIReview()


def test_round_trip_preserves_ids_negative_feedback_and_gates(tmp_path):
    path = tmp_path / "report.json"
    review = AIReview(
        findings=(
            finding(),
            finding(
                finding_id="REV-2",
                confidence=0,
                file="src/app.py",
                line=8,
                column=2,
                introduced_by_change=False,
                suggestion="Rever a transição",
                decision="rejected",
                feedback=Feedback(useful=False, false_positive=True, duplicate=False, addressed=False),
            ),
        )
    )
    report = Report(ai_review=review)
    gate = report.record("lint", "AVISO", ["a.py:4: F401 unused"])
    report.write(path, 0)
    data = json.loads(path.read_text())
    assert data["exit_code"] == 0 and data["gates"] == [gate]
    first, second = data["ai_review"]["findings"]
    assert first == {
        "source": "ai",
        "finding_id": "REV-1",
        "reviewer": "logic",
        "category": "correctness:state",
        "severity": "high",
        "evidence": "Estado inválido",
    }
    assert second["feedback"]["useful"] is False
    assert read_ai_review(data) == review


def test_sanitizes_on_publication(tmp_path, monkeypatch):
    path = tmp_path / "report.json"
    item = finding(
        reviewer="demo_key",
        file="demo_key.py",
        category="demo_key",
        evidence="::error::demo_key",
        suggestion="##vso[task]demo_key",
    )
    monkeypatch.setenv("TEST_TOKEN", "demo_key")
    Report(ai_review=AIReview(findings=(item,))).write(path, 0)
    raw = path.read_text()
    assert "demo_key" not in raw and "::error" not in raw and "##vso[" not in raw
    assert read_ai_review(json.loads(raw)).findings[0].file == "[REDACTED].py"


@pytest.mark.parametrize(
    "changes",
    [{"confidence": value} for value in (-0.1, 1.1, True, float("nan"), float("inf"), "1")]
    + [
        {"line": 2},
        {"file": "a", "line": 0},
        {"file": "a", "line": True},
        {"column": 1},
        {"severity": "urgent"},
        {"decision": "maybe"},
        {"evidence": " "},
        {"finding_id": ""},
        {"introduced_by_change": 1},
        {"feedback": {}},
    ],
)
def test_invalid_finding(changes):
    with pytest.raises(ValueError):
        finding(**changes)


def test_reject_duplicate_ids_and_invalid_feedback():
    with pytest.raises(ValueError):
        AIReview(findings=(finding(), finding()))
    with pytest.raises(ValueError):
        Feedback(useful=1)


@pytest.mark.parametrize(
    "block",
    [
        None,
        {},
        {"schema_version": 2, "findings": []},
        {"schema_version": True, "findings": []},
        {"schema_version": 1, "findings": {}},
        {"schema_version": 1, "findings": [{"source": "lint"}]},
    ],
)
def test_invalid_or_unknown_review_is_not_silently_ignored(block):
    with pytest.raises(ValueError):
        read_ai_review({"schema_version": 1, "ai_review": block})


def test_secret_in_id_cannot_replace_existing_report(tmp_path, monkeypatch):
    path = tmp_path / "report.json"
    Report().write(path, 0)
    before = path.read_bytes()
    monkeypatch.setenv("TEST_TOKEN", "sensitive-id")
    review = AIReview(findings=(finding(finding_id="sensitive-id"),))
    with pytest.raises(ValueError) as error:
        Report(ai_review=review).write(path, 0)
    assert "sensitive-id" not in str(error.value)
    assert path.read_bytes() == before


def test_partial_feedback_and_upper_confidence_bound():
    review = AIReview(findings=(finding(confidence=1, feedback=Feedback(useful=True)),))
    data = review.to_dict()
    assert data["findings"][0]["feedback"] == {"useful": True}
    assert read_ai_review({"schema_version": 1, "ai_review": data}) == review


@pytest.mark.parametrize(
    "bad", [{"source": "ai"}, {"source": "ai", "feedback": "no"}, {"source": "ai", "unknown": False}]
)
def test_malformed_finding(bad):
    with pytest.raises(ValueError):
        read_ai_review({"schema_version": 1, "ai_review": {"schema_version": 1, "findings": [bad]}})


def test_unknown_outer_version():
    with pytest.raises(ValueError):
        read_ai_review({"schema_version": 2})
