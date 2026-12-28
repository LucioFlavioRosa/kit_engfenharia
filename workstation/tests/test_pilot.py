from datetime import date, timedelta

import pytest
from kit_local.pilot import evaluate, record


def test_denominators_and_no_client_text(tmp_path):
    file = tmp_path / "pilot.sqlite"
    start = date(2026, 1, 1)
    for _ in range(2):
        record(file, "pr-privado", start, True, "silent", 1)
    record(file, "2", start, True, "alerts", None)
    record(file, "3", start, True, "missed", None)
    record(file, "4", start, False, "missed", None)
    record(file, "5", start + timedelta(days=30), True, "alerts", None)
    r = evaluate(file, start, asof=start + timedelta(days=15))
    assert (
        r["eligible"],
        r["reviewed"],
        r["silent"],
        r["sampled"],
        r["omissions"],
    ) == (3, 2, 1, 1, 1)
    assert r["coverage"] == 2 / 3 and not r["window_complete"]
    assert b"pr-privado" not in file.read_bytes()
    with pytest.raises(ValueError):
        record(file, "abc", start, True, "alerts", 0)


def test_empty_never_scores_zero(tmp_path):
    data = evaluate(tmp_path / "no.sqlite", date.today())
    assert data["coverage"] is None and data["omission_rate"] is None
    assert not (tmp_path / "no.sqlite").exists()


def test_excludes_future_and_preserves_sample(tmp_path):
    day = date(2026, 1, 1)
    path = tmp_path / "pilot.sqlite"
    record(path, "A", day, True, "silent", 0)
    record(path, "A", day, True, "silent", None)
    record(path, "B", day + timedelta(days=10), True, "silent", 3)
    r = evaluate(path, day, asof=day + timedelta(days=1))
    assert r["eligible"] == r["sampled"] == 1 and r["omissions"] == 0
    assert evaluate(path, day, asof=day + timedelta(days=30))["window_complete"]


def test_evidence_requires_feedback_from_silent_review(tmp_path):
    from datetime import date, timedelta

    from kit_local import pilot

    start = date(2026, 1, 1)
    file = tmp_path / "pilot.sqlite"
    pilot.record(file, "pr-a", start, True, "silent", None)
    assert pilot.evaluate(file, start, asof=start)["adoption_evidence"] == "collecting"
    later = start + timedelta(days=30)
    report = pilot.evaluate(file, start, asof=later)
    assert (
        report["adoption_evidence"] == "insufficient"
        and report["silent_unchecked"] == 1
    )
    pilot.record(file, "pr-a", start, True, "silent", 0)
    assert (
        pilot.evaluate(file, start, asof=later)["adoption_evidence"] == "manual_review"
    )
