import json
from pathlib import Path

import pytest
from kit_local import experience as ex
from kit_local.core import Blocked


def test_telemetry_off_by_default(monkeypatch, tmp_path):
    monkeypatch.setenv("KIT_HOME", str(tmp_path / "test"))
    ex.track("loja", "up", 1, "pronto")
    assert not (tmp_path / "test").exists()


def test_first_pr_denominators_and_safe_aggregation():
    a = {
        "client": "acme",
        "agent": "codex",
        "platform": "macos",
        "version": "baseline",
        "first": True,
        "pr_s": 100,
        "first_test_s": 25,
        "installed": True,
        "rating": 4,
        "support": False,
        "configuration_errors": 1,
        "interventions": 1,
        "recovered": 0,
        "repairable": 0,
    }
    b = {
        **a,
        "support": True,
        "installed": False,
        "pr_s": None,
        "recovered": 1,
        "repairable": 1,
    }
    c = {**a, "version": "candidate", "pr_s": 80}
    result = ex.summarize([a, b, c])
    assert len(result) == 2
    baseline = result[0]
    assert baseline["no_pr"] == 1 and baseline["unassisted"] == 0.5
    assert (
        baseline["auto_recovery"] == 1
        and baseline["support_rate"] == 0.5
        and baseline["first_install_rate"] == 0.5
    )
    assert baseline["median_pr_s"] == 100 and "acme" not in json.dumps(result)
    assert result[1]["auto_recovery"] is None


def test_reject_private_text_and_impossible_counts():
    for data in (
        {"notes": "secret"},
        {"rating": 8},
        {"first_test_s": -1},
        {"recovered": 2, "repairable": 1},
        {"pr_s": float("nan")},
    ):
        with pytest.raises(Blocked):
            ex.validate(data)


def test_resume_context_detects_change(env):
    previous = ex.remember(env, pr=18, ci="pending", decision="scope")
    assert previous["pr"] == 18
    repo = Path(env["root"]) / "api"
    (repo / "foo").write_text("private data")
    summary = ex.resume(env)
    assert summary["changed"] and "private data" not in str(summary)
    assert summary["ci"] == "unknown"


def test_ready_status_requires_observations_and_approval():
    a = {
        "agent": "codex",
        "platform": "macos",
        "version": "candidate",
        "first": True,
        "installed": True,
        "support": False,
        "scenario": "onboarding",
        "pr_s": 170,
        "first_test_s": 60,
        "verified": True,
    }
    ex.validate(a)
    assert ex.assessment([])["decision"] == "insufficient"
    assert ex.assessment(ex.summarize([a]))["decision"] == "insufficient"
    complete = [a, {**a, "version": "baseline", "pr_s": 340}]
    result = ex.assessment(ex.summarize(complete))
    assert result["decision"] == "manual_review"
    for key in ("lost_work", "mixed_data", "false_ready"):
        failure = {**a, key: 1}
        ex.validate(failure)
        assert (
            ex.assessment(ex.summarize([*complete, failure]))["decision"] == "blocked"
        )
    with pytest.raises(Blocked):
        ex.validate({**a, "scenario": "client-name"})
    with pytest.raises(Blocked):
        ex.validate({**a, "pr_s": 10})


def test_no_crossover_of_partial_evidence():
    a = {
        "agent": "claude",
        "platform": "linux",
        "version": "candidate",
        "first": True,
        "installed": False,
        "support": True,
        "recovered_installs": 1,
        "scenario": "onboarding",
        "verified": True,
    }
    b = {**a, "version": "baseline", "scenario": "repair"}
    rows = ex.summarize([a, b])
    assert len(rows) == 2
    assert rows[0]["recovered_installs"] == 1
    assert ex.assessment(rows)["decision"] == "insufficient"
