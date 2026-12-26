"""Contrato do benchmark. Estes testes nunca invocam provedores reais."""

import json

import pytest
from quality_gates import benchmark as bench
from quality_gates.benchmark_metrics import metrics, score

CASE = {
    "id": "test-1",
    "split": "holdout",
    "category": "state",
    "file": "x.py",
    "before": "def change(n):\n    return n + 1",
    "after": "def change(n):\n    return n - 1",
    "spec": "Incrementar n.",
    "expected": [{"line": 2, "terms": ["decrementa", "n - 1"], "critical": True}],
}
FIND = {
    "finding_id": "a",
    "file": "x.py",
    "line": 2,
    "evidence": "decrementa o valor",
    "decision": "confirmed",
}


def test_one_to_one_and_wrong_evidence():
    assert score(CASE, [FIND, FIND | {"finding_id": "b"}]) == (1, 1, 0, 0)
    for field in ({"file": "y.py"}, {"line": 3}, {"evidence": "variável pouco clara"}):
        assert score(CASE, [FIND | field]) == (0, 1, 1, 1)
    assert score(CASE | {"expected": []}, [FIND]) == (0, 1, 0, 0)


def test_undefined_denominators_are_not_perfect_scores():
    result = metrics(0, 0, 0, 0)
    assert result["precision"] is result["recall"] is result["f1"] is None
    result = metrics(0, 0, 1, 1)
    assert result["precision"] is None and result["recall"] == result["f1"] == 0
    result = metrics(3, 1, 2, 1)
    assert result["precision"] == 0.75 and result["recall"] == 0.6 and result["f1"] == pytest.approx(2 / 3)


def test_separate_selection_from_confirmation():
    findings = [
        FIND | {"decision": "inconclusive"},
        FIND | {"finding_id": "b", "decision": "skipped", "evidence": "noise"},
    ]
    report = bench.summarize(
        [CASE], [{"id": "test-1", "status": "completed", "findings": findings, "calls": []}]
    )
    assert report["overall"]["candidates"]["fp"] == 1
    assert report["overall"]["forwarded"]["fp"] == 0
    assert report["overall"]["confirmed"]["critical_missed"] == 1
    assert report["by_category"]["state"] == report["overall"]
    assert report["decisions"] == {"inconclusive": 1, "skipped": 1}


def test_incomplete_is_never_scored_as_clean():
    report = bench.summarize([CASE], [{"id": "test-1", "status": "incomplete", "calls": []}])
    assert report["failed"] == ["test-1"]
    assert report["evaluated"] == 0 and report["overall"]["candidates"]["fn"] == 0


@pytest.mark.parametrize(
    "bad",
    [
        {"line": 1, "terms": ["x"], "critical": False},
        {"line": 2, "terms": [], "critical": True},
        {"line": 2, "terms": [""], "critical": True},
    ],
)
def test_bad_labels_rejected(bad):
    with pytest.raises(ValueError):
        bench.validate([CASE | {"expected": [bad]}])


def test_duplicate_case_leak_rejected():
    with pytest.raises(ValueError):
        bench.validate([CASE, CASE | {"id": "copy", "split": "development"}])


def test_real_pipeline_without_exposing_answers(monkeypatch):
    seen = []

    def scripted(self, instruction, payload, schema):
        seen.append(json.dumps(payload))
        if "findings" in schema["properties"]:
            return {
                "check": "n=1",
                "findings": [
                    {
                        "file": "x.py",
                        "line": 2,
                        "evidence": "decrementa o valor",
                        "severity": "high",
                        "kind": "functional",
                        "gate_rule": "",
                    }
                ],
            }
        if "decision" in schema["properties"]:
            return {"actual": "0", "expected": "2", "decision": "confirmed", "reason": "decrementa"}
        return {"actual": "0", "reason": "1-1=0"}

    monkeypatch.setattr("quality_gates.review_cli.CLI.__call__", scripted)
    row = bench.evaluate(CASE, "codex", "claude", "model-a", "model-b")
    assert [x["provider"] for x in row["calls"]] == ["codex", "claude", "claude"]
    assert row["findings"][0]["decision"] == "confirmed"
    assert len(seen) == 3 and all("holdout" not in x and "terms" not in x and "test-1" not in x for x in seen)


def test_replay_no_calls_and_no_hidden_changes(tmp_path, monkeypatch):
    def forbidden(*a, **kw):
        pytest.fail("replay attempted to invoke model")

    monkeypatch.setattr(bench, "evaluate", forbidden)
    cases = [CASE]
    sample = tmp_path / "cases.json"
    sample.write_text(json.dumps(cases))
    capture = {
        "schema_version": 1,
        "dataset": bench.digest(cases),
        "split": "holdout",
        "source": "live",
        "prompts": bench.versions(),
        "kit_version": "test",
        "reviewer": {"provider": "claude", "model": "v1"},
        "judge": {"provider": "codex", "model": "v2"},
        "runs": [
            {
                "id": CASE["id"],
                "status": "completed",
                "calls": [{"role": "reviewer", "duration_ms": 10, "tokens": {"input_tokens": 5}}],
                "findings": [FIND],
            }
        ],
    }
    frozen = tmp_path / "record.json"
    frozen.write_text(json.dumps(capture))
    out = tmp_path / "out.json"
    args = ["run", "--cases", str(sample), "--replay", str(frozen), "--output", str(out)]
    assert bench.cli(args) == 0
    result = json.loads(out.read_text())
    assert result["mode"] == "replay" and result["summary"]["overall"]["confirmed"]["tp"] == 1
    assert result["summary"]["usage"]["reviewer"]["tokens"] == {"input_tokens": 5}
    assert bench.cli(args) == 2
    sample.write_text(json.dumps([CASE | {"spec": "Outra regra"}]))
    assert bench.cli(args[:-2]) == 2


def test_partial_data_incompatible_and_duplicate_runs():
    row = {"id": "test-1", "status": "incomplete", "calls": []}
    with pytest.raises(ValueError):
        bench.summarize([CASE], [row, row])
    with pytest.raises(ValueError):
        bench.summarize([CASE], [])
    summary = bench.summarize([CASE], [row])
    with pytest.raises(ValueError):
        bench.compare(summary, summary)


def test_comparison_detects_critical_loss():
    row = {"id": "test-1", "status": "completed", "findings": [FIND], "calls": []}
    old = bench.summarize([CASE], [row])
    new = bench.summarize([CASE], [row | {"findings": []}])
    change = bench.compare(new, old)
    assert change["confirmed"]["recall"] == -1 and change["confirmed"]["critical_missed"] == 1
    assert change["confirmed"]["precision"] is None


def test_default_replays_published_reference_without_cli(monkeypatch, tmp_path):
    from helpers import KIT_ROOT

    monkeypatch.chdir(KIT_ROOT)

    def offline(*args, **kwargs):
        pytest.fail("O teste da referência não pode abrir subprocessos.")

    monkeypatch.setattr(bench.subprocess, "run", offline)
    out = tmp_path / "out.json"
    assert bench.cli(["run", "--baseline", "benchmarks/reference.json", "--output", str(out)]) == 0
    data = json.loads(out.read_text())
    assert data["summary"]["evaluated"] == 12
    assert data["delta"]["confirmed"]["critical_missed"] == 0
    assert all(v in (0, None) for v in data["delta"]["confirmed"].values())
    assert data["summary"]["sample_sizes"] == dict.fromkeys(("calculo", "estado", "contrato", "colecoes"), 3)


@pytest.mark.parametrize(
    "invalid_args", [[], ["--live"], ["--live", "--reviewer", "codex", "--judge", "claude"]]
)
def test_model_selection_is_explicit(invalid_args, tmp_path, monkeypatch):
    monkeypatch.setattr(bench, "evaluate", lambda *_: pytest.fail("não deveria consultar modelos"))
    sample = tmp_path / "cases.json"
    sample.write_text(json.dumps([CASE]))
    flags = invalid_args or ["--reviewer", "codex"]
    assert bench.cli(["run", "--cases", str(sample), "--output", str(tmp_path / "x.json"), *flags]) == 2


def test_failure_live_preserves_record_without_claiming_completion(monkeypatch, tmp_path):
    def fail(*args):
        raise FileNotFoundError("secret details")

    monkeypatch.setattr("quality_gates.review_cli.CLI.__call__", fail)
    sample = tmp_path / "cases.json"
    sample.write_text(json.dumps([CASE]))
    out = tmp_path / "x.json"
    assert (
        bench.cli(
            [
                "run",
                "--cases",
                str(sample),
                "--output",
                str(out),
                "--live",
                "--reviewer",
                "claude",
                "--reviewer-model",
                "model-a",
                "--judge",
                "codex",
                "--judge-model",
                "model-b",
            ]
        )
        == 2
    )
    data = json.loads(out.read_text())
    assert data["summary"]["evaluated"] == 0 and data["summary"]["failed"] == ["test-1"]
    assert data["summary"]["usage"]["reviewer"]["missing_usage"] == 1
    assert "secret details" not in out.read_text()


def test_multi_bug_case_and_partial_detection():
    case = CASE | {"expected": CASE["expected"] + [{"line": 3, "terms": ["invalid"], "critical": False}]}
    assert score(case, [FIND]) == (1, 0, 1, 0)
    assert score(case, [FIND, FIND | {"line": 3, "evidence": "invalid"}]) == (2, 0, 0, 0)


def test_resume_only_failures_with_same_config(tmp_path, monkeypatch):
    first = CASE | {"id": "first", "expected": []}
    last = CASE | {"id": "last"}
    cases = [first, last]
    complete = {"id": "first", "status": "completed", "findings": [], "calls": []}
    failed = {
        "id": "last",
        "status": "incomplete",
        "error": "TimeoutExpired",
        "calls": [{"role": "judge", "duration_ms": 800, "tokens": None}],
    }
    responses = iter([complete, failed])
    roles = ("codex", "claude", "model-a", "model-b")
    monkeypatch.setattr(bench, "evaluate", lambda *_: next(responses))
    saved = bench.collect(cases, *roles)
    path = tmp_path / "saved.json"
    path.write_text(json.dumps(saved))
    with pytest.raises(ValueError):
        bench.collect(cases, "codex", "claude", "change", "model-b", resume=path)
    monkeypatch.setattr(
        bench,
        "evaluate",
        lambda case, *_: {"id": case["id"], "status": "completed", "findings": [FIND], "calls": []},
    )
    resumed = bench.collect(cases, *roles, resume=path)
    assert resumed["runs"][0] == complete
    assert resumed["runs"][1]["attempts"] == [failed]
    assert bench.summarize(cases, resumed["runs"])["usage"]["judge"]["missing_usage"] == 1


def test_reference_shows_where_a_valid_finding_was_lost():
    from helpers import KIT_ROOT

    cases = [
        c
        for c in json.loads((KIT_ROOT / "benchmarks/cases.json").read_text(encoding="utf-8"))
        if c["split"] == "holdout"
    ]
    record = bench.replay(KIT_ROOT / "benchmarks/reference.json", cases)
    result = bench.summarize(cases, record["runs"])
    assert result["overall"]["judged"]["tp"] == 8
    assert result["overall"]["confirmed"]["tp"] == 7
    assert result["by_case"]["case-28"]["confirmed"] == (0, 0, 1, 0)
    assert result["usage"]["reviewer"]["missing_usage"] == 1
