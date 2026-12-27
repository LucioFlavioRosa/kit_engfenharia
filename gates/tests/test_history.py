"""Histórico em bases temporárias, sem credenciais ou chamadas reais."""

import json
from copy import deepcopy
from datetime import UTC, datetime, timedelta

import pytest
from quality_gates import calibration as cal
from quality_gates import history as h
from quality_gates.ai_review import AIReview, Finding

NOW = datetime(2026, 12, 24, 12, tzinfo=UTC)
RATES = {"codex/m1": {"input_tokens": 2, "cached_input_tokens": 1, "output_tokens": 4}}


def sample(number=1, age=0):
    item = Finding(
        finding_id="f1",
        reviewer="codex",
        category="functional",
        severity="high",
        evidence="private evidence",
        file="private/project/cart.py",
        line=12,
        decision="confirmed",
    )
    call = {
        "provider": "codex",
        "role": "reviewer",
        "model": "m1",
        "status": "completed",
        "duration_ms": 21,
        "tokens": {"input_tokens": 100, "cached_input_tokens": 30, "output_tokens": 10},
    }
    review = AIReview(findings=(item,)).to_dict()
    audit = {
        "schema_version": 1,
        "author": "claude",
        "reviewer": "codex",
        "risk": "critical",
        "status": "completed",
        "calls": [call],
        "duration_ms": 25,
        "filter_version": 1,
        "original": deepcopy(review),
        "decisions": [{"finding_id": "f1", "decision": "confirmed", "route": "judge"}],
        "run_id": f"{number:032x}",
        "started_at": (NOW - timedelta(days=age)).isoformat(),
        "source": "live",
        "prompts": {"reviewer": "d" * 64, "judge": "a" * 64, "probe": "b" * 64},
    }
    return {"schema_version": 1, "kit_version": "0.7.14", "cross_review": audit, "ai_review": review}


def response(data, flags, minute=0, thread="c"):
    result = deepcopy(data)
    result["pr_comments"] = {
        "mode": "feedback",
        "actions": {"f1": "read"},
        "threads": {"f1": thread.ljust(64, "0")},
        "observed_at": (NOW + timedelta(minutes=minute)).isoformat(),
    }
    result["ai_review"]["findings"][0]["feedback"] = flags
    return result


@pytest.fixture
def db(tmp_path):
    return tmp_path / "history.db"


def stats(db, days=7, rates=None):
    return cal.summarize(h.load(db, NOW - timedelta(days=days), NOW), rates or {})


def test_import_and_feedback_are_idempotent(db):
    data = sample()
    h.save(db, data)
    assert stats(db)["total"]["response"] is None
    last = response(data, {"useful": False, "false_positive": True})
    for row in (last, last, data, response(data, {"useful": True}, -1)):
        h.save(db, row)
    total = stats(db, rates=RATES)["total"]
    assert (total["reviews"], total["published"], total["responses"]) == (1, 1, 1)
    assert total["useful"] == 0 and total["false_positive"] == 1 and total["addressed"] is None
    assert total["usd"] == pytest.approx(210 / 1_000_000)
    assert total["median_ms"] == 25
    assert b"private" not in db.read_bytes()


def test_thread_reuse_and_denominators(db):
    h.save(db, response(sample(1, 2), {"useful": True}, -2))
    h.save(db, response(sample(2, 1), {"useful": True, "duplicate": False}, -1))
    h.save(db, response(sample(3), {}, thread="d"))
    h.save(db, sample(4))
    summary = stats(db)
    total = summary["total"]
    assert total["reviews"] == 4 and total["published"] == 2 and total["response"] == 0.5
    assert total["useful"] == 1 and total["duplicate"] == 0 and total["false_positive"] is None
    assert total["usd"] is None
    assert summary["category"]["functional"]["published"] == 2
    assert summary["language"]["Python"]["reviews"] == 4
    assert summary["reviewer"]["codex"]["reviews"] == 4
    assert not summary["suggestions"]


def test_windows_failed_and_exempt(db):
    for i, age in enumerate([1, 10, 31, -1]):
        h.save(db, sample(i, age))
    for i, state in enumerate(("skipped", "incomplete"), 10):
        data = sample(i)
        del data["ai_review"]
        audit = data["cross_review"]
        audit.update(status=state, decisions=[], calls=[] if state == "skipped" else audit["calls"])
        del audit["original"]
        h.save(db, data)
    assert stats(db)["total"]["completed"] == 1
    assert stats(db, 30)["total"]["completed"] == 2
    assert stats(db)["total"]["incomplete"] == stats(db)["total"]["skipped"] == 1
    assert stats(db)["total"]["confirmed"] == 1


def test_samples_and_benchmarks_excluded(db):
    data = sample()
    data["cross_review"]["source"] = "sample"
    assert not h.save(db, data)
    with pytest.raises(ValueError):
        h.save(db, {"schema_version": 1, "source": "live", "runs": []})
    assert stats(db)["total"]["reviews"] == 0


def test_conflicting_id(db):
    data = sample()
    h.save(db, data)
    data["cross_review"]["duration_ms"] = 42
    with pytest.raises(ValueError):
        h.save(db, data)
    assert stats(db)["total"]["median_ms"] == 25


def test_suggestions_require_explicit_votes(db):
    for i in range(11):
        h.save(db, response(sample(i), {"false_positive": i < 4}, thread=f"{i:064x}"))
    summary = stats(db)
    assert any("functional" in line for line in summary["suggestions"])
    assert "functional" in cal.markdown(summary, 30)


def test_no_sample_history_and_write_errors_do_not_change_review(db, monkeypatch, capsys):
    monkeypatch.setattr(h, "location", lambda: db)
    monkeypatch.setenv("QUALITY_HISTORY", "off")
    h.automatic(sample())
    assert not db.exists()
    monkeypatch.delenv("QUALITY_HISTORY")
    db.mkdir()
    h.automatic(sample())
    assert "Histórico não salvo" in capsys.readouterr().err


def test_cli_and_period(db, tmp_path, monkeypatch):
    monkeypatch.setattr(h, "location", lambda: db)
    data = sample()
    data["cross_review"]["started_at"] = datetime.now(UTC).isoformat()
    source = tmp_path / "input.json"
    source.write_text(json.dumps(data))
    assert cal.cli(["import", str(source), str(source)]) == 0
    dest = tmp_path / "report.json"
    args = ["report", "--days", "7", "--json", "--output", str(dest)]
    assert cal.cli(args) == 0 and cal.cli(args) == 2
    assert json.loads(dest.read_text())["total"]["reviews"] == 1
    assert cal.cli(["report", "--days", "0"]) == 2


def test_critical_swap_is_a_regression(tmp_path):
    from helpers import KIT_ROOT

    folder = KIT_ROOT / "benchmarks"
    cases = folder / "filter_cases.json"
    original = folder / "filter_reference.json"
    before = json.loads(original.read_text())
    after = deepcopy(before)
    before["runs"][0]["findings"] = []
    after["runs"][1]["findings"] = []
    left, right = tmp_path / "before", tmp_path / "after"
    left.write_text(json.dumps(before))
    right.write_text(json.dumps(after))
    result = cal.compare(cases, left, right)
    assert result["delta"]["fn"] == 0 and result["lost_critical"] == [("filter-2", 2)]
    assert cal.cli(["compare", str(cases), str(left), str(right)]) == 1
    before["runs"][0]["status"] = "incomplete"
    left.write_text(json.dumps(before))
    assert cal.cli(["compare", str(cases), str(left), str(right)]) == 2


def test_partial_cost_and_claude_cache(db):
    data = sample()
    data["cross_review"]["calls"].append(
        {
            "role": "judge",
            "provider": "claude",
            "model": "m2",
            "status": "completed",
            "duration_ms": 4,
            "tokens": {
                "input_tokens": 100,
                "cache_read_input_tokens": 10,
                "cache_creation_input_tokens": 20,
                "output_tokens": 5,
            },
        }
    )
    h.save(db, data)
    assert stats(db, rates=RATES)["total"]["usd"] is None
    rates = RATES | {
        "claude/m2": {
            "input_tokens": 2,
            "cache_read_input_tokens": 1,
            "cache_creation_input_tokens": 3,
            "output_tokens": 4,
        }
    }
    assert stats(db, rates=rates)["total"]["usd"] == pytest.approx(500 / 1e6)
    assert stats(db, rates=rates)["roles"]["judge/claude/m2"]["calls"] == 1


def test_recorded_holdout_check():
    from helpers import KIT_ROOT

    folder = KIT_ROOT / "benchmarks"
    result = cal.compare(
        folder / "filter_cases.json", folder / "filter_reference.json", folder / "calibration_check.json"
    )
    assert result["candidate"]["tp"] == 2 and not result["regression"]


def test_fewer_than_ten_does_not_trigger(db):
    for i in range(9):
        h.save(db, response(sample(i), {"false_positive": True}, thread=f"{i:064x}"))
    assert stats(db)["suggestions"] == []


def test_history_attributes_review_to_running_kit_and_preserves_legacy(db):
    new, legacy = sample(1), sample(2)
    new["cross_review"]["kit_version"] = "1.0.0rc1"
    h.save(db, new)
    h.save(db, legacy)
    assert [row["kit"] for row in h.load(db, NOW, NOW)] == ["1.0.0rc1", "0.7.14"]
