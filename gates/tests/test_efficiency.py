"""O benchmark mede as mesmas entradas e não autoriza alterar a política."""

import runpy
from pathlib import Path

import pytest
from quality_gates.review_cli import CLI

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture()
def bench(monkeypatch):
    monkeypatch.setattr(CLI, "__call__", lambda *_: pytest.fail("replay online"))
    return runpy.run_path(str(ROOT / "evals/progressive/compare.py"))


def test_history_is_offline_and_separate(bench):
    groups = bench["historical"]()
    assert [g["cases"] for g in groups.values()] == [46, 27, 27, 12]
    assert [g["protocol"] for g in groups.values()] == [1, 1, 2, 2]
    assert groups["holdout"]["auto"]["usage"]["calls"] == 140
    assert groups["fresh"]["auto"]["usage"]["calls"] == 53
    for g in groups.values():
        assert set(g["progressive"]["specialists"]) == set(bench["v2"].NAMES)
        assert "twice" not in g
        assert g["progressive"]["usage"]["calls"] <= g["auto"]["usage"]["calls"]


def test_audit_blocks_lost_critical_even_when_count_is_equal(bench):
    old = {
        "confirmed": {"hits": ["a"], "precision": 1, "duplicates": 10},
        "usage": {"calls": 10},
        "median_case_ms": 100,
    }
    new = {
        "confirmed": {"hits": ["b"], "precision": 1, "duplicates": 1},
        "usage": {"calls": 6},
        "median_case_ms": 70,
    }
    audit = bench["audit"](old, new, {"a"})
    assert audit["lost_critical"] == ["a"] and not audit["meets_targets"]
    assert audit["gained"] == ["b"] and audit["lost"] == ["a"]
    assert bench["audit"](
        old, {**new, "confirmed": {**new["confirmed"], "hits": ["a"]}}, {"a"}
    )["meets_targets"]


def test_missing_denominator_is_not_zero(bench):
    stats = {
        "confirmed": {"hits": [], "precision": None, "duplicates": 0},
        "usage": {"calls": 0},
        "median_case_ms": 0,
    }
    audit = bench["audit"](stats, stats, set())
    assert audit["savings"]["calls"] is None and not audit["meets_targets"]


def test_pilot_and_unique_contributions(bench):
    cases = bench["pilot_cases"]()
    saved = bench["v2"].read(bench["DB"] / "codex.json")
    result = bench["pilot"](cases, saved, "codex", "codex")
    assert (result["cases"], result["positives"]) == (13, 9)
    assert [result[k]["usage"]["calls"] for k in bench["FULL"]] == [31, 57, 49, 62, 49]
    assert all(result[k]["confirmed"]["tp"] == 9 for k in bench["FULL"])
    assert not result["progressive"]["audit"]["meets_targets"]
    assert all(not m["unique"] for m in result["auto"]["specialists"].values())
    assert result["progressive_dedup"]["confirmed"]["duplicates"] == 4
    assert result["twice"]["by_role"]["general"]["calls"] == 26
    assert result["twice"]["confirmed"]["duplicates"] == 9


@pytest.mark.parametrize(
    "change", ["provider", "role", "protocol", "spec", "second", "missing"]
)
def test_incompatible_capture_is_not_evidence(bench, change):
    cases = bench["pilot_cases"]()
    saved = bench["v2"].read(bench["DB"] / "codex.json")
    row = saved["records"]["pilot-01"]["codex"]
    if change == "provider":
        row["provider"] = "claude"
    elif change == "role":
        saved["manifest"]["judge"] = "claude"
    elif change == "protocol":
        row["pipeline"] = 2
    elif change == "spec":
        cases[0]["spec"] += "!"
    elif change == "second":
        row["responses"] = {
            k: v for k, v in row["responses"].items() if not k.endswith("-2")
        }
    else:
        del saved["records"]["pilot-01"]
    with pytest.raises(ValueError):
        bench["pilot"](cases, saved, "codex", "codex")


@pytest.mark.parametrize("reviewer,judge", [("codex", "claude"), ("claude", "codex")])
def test_cross_collect_on_synthetic_case_resume_and_replay(
    bench, reviewer, judge, tmp_path, monkeypatch
):
    sent = []

    def response(client, instruction, payload, schema):
        sent.append(client.provider)
        assert "expected" not in payload and "category" not in payload
        props = schema["properties"]
        if "findings" in props:
            assert client.provider == reviewer
            return {
                "check": "feito",
                "findings": [
                    {
                        "file": "src/pricing.py",
                        "line": 2,
                        "kind": "functional",
                        "severity": "high",
                        "evidence": "24 vs 30",
                        "gate_rule": "",
                    }
                ],
            }
        assert client.provider == judge
        if "decision" in props:
            return {
                "decision": "confirmed",
                "case_input": "[6,true]",
                "expected": "24",
                "actual": "30",
                "reason": "limite",
            }
        assert "hypothesis" not in payload
        return {
            "actual": "30",
            "observations": [{"case_input": "[6,true]", "actual": "30"}],
            "reason": "cálculo",
        }

    monkeypatch.setattr(CLI, "__call__", response)
    cases = bench["pilot_cases"]()[:1]
    capture = bench["collect"](cases, tmp_path, reviewer, judge)
    assert sent.count(reviewer) == 3 and sent.count(judge) == 4
    monkeypatch.setattr(CLI, "__call__", lambda *_: pytest.fail("Repetiu chamada"))
    assert bench["collect"](cases, tmp_path, reviewer, judge) == capture
    result = bench["pilot"](cases, capture, reviewer, judge)
    assert result["progressive"]["confirmed"]["tp"] == 1
    assert result["progressive"]["usage"]["calls"] == 3
    assert result["progressive"]["providers_by_role"] == {
        "general": {reviewer: 1},
        "judge": {judge: 1},
        "probe": {judge: 1},
    }
    with pytest.raises(ValueError):
        bench["collect"](cases, tmp_path, judge, reviewer)


def test_unique_requires_no_other_profile(bench):
    case = bench["pilot_cases"]()[0]
    match = {"file": case["file"], "line": 2, "evidence": "24", "decision": "confirmed"}
    rows = [{"findings": [{**match, "module": "logic"}], "calls": []}]
    general = {"confirmed": {"hits": []}}
    calc = bench["contributions"]
    assert calc([case], rows, general)["logic"]["unique"] == [case["id"]]
    rows[0]["findings"].append({**match, "module": "tests"})
    both = calc([case], rows, general)
    assert both["logic"]["additional_vs_general"] == [case["id"]]
    assert not both["logic"]["unique"] and not both["tests"]["unique"]


@pytest.mark.parametrize("missing", ["login", "cli", "flags"])
def test_preflight_stops_before_spending(bench, monkeypatch, missing):
    import subprocess

    commands = []

    def status(args, **kw):
        commands.append(args)
        return subprocess.CompletedProcess(args, 0, b'{"loggedIn":false}')

    monkeypatch.setattr(
        bench["executables"], "locate", lambda x: None if missing == "cli" else x
    )
    monkeypatch.setattr(
        bench["executables"],
        "missing_flags",
        lambda *_: ["--tools"] if missing == "flags" else [],
    )
    monkeypatch.setattr(subprocess, "run", status)
    with pytest.raises(ValueError, match="claude"):
        bench["preflight"](True)
    assert commands == (
        [["claude", "auth", "status", "--json"]] if missing == "login" else []
    )


def test_bad_duration_cannot_improve_audit(bench):
    cases = bench["pilot_cases"]()
    saved = bench["v2"].read(bench["DB"] / "codex.json")
    first = saved["records"]["pilot-01"]["codex"]["responses"]
    next(iter(first.values()))["duration_ms"] = -1
    with pytest.raises(ValueError):
        bench["pilot"](cases, saved, "codex", "codex")


def test_cross_command_replays_both_simulated_directions(bench, monkeypatch, tmp_path):
    """Teste do fluxo completo sem usar contas. As respostas locais simulam ambos os CLIs."""
    import sys
    from collections import Counter

    from quality_gates import benchmark

    saved = bench["v2"].read(bench["DB"] / "codex.json")
    replies = {
        key: entry
        for row in saved["records"].values()
        for key, entry in row["codex"]["responses"].items()
    }
    occurrences = Counter()
    checks = []

    def simulate(client, instruction, payload, schema):
        digest = benchmark.digest([instruction, payload, schema])
        key = (client.provider, digest)
        occurrences[key] += 1
        return replies[f"{digest}-{occurrences[key]}"]["answer"]

    monkeypatch.setattr(CLI, "__call__", simulate)
    main = bench["main"]
    monkeypatch.setitem(main.__globals__, "preflight", checks.append)
    path = tmp_path / "simulated.json"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "compare.py",
            "--live",
            "cross",
            "--work",
            str(tmp_path / "capture"),
            "--save",
            str(path),
        ],
    )
    main()
    assert checks == [True]
    report = bench["v2"].read(path)
    assert set(report) == {"codex_reviews_claude", "claude_reviews_codex"}
    for key, data in report.items():
        reviewer, judge = key.split("_reviews_")
        roles = data["auto"]["providers_by_role"]
        assert set(roles["general"]) == {reviewer}
        assert set(roles["judge"]) == set(roles["probe"]) == {judge}
        assert data["cases"] == 13 and data["positives"] == 9
    with pytest.raises(SystemExit):
        main()
    assert checks == [True]
