"""Comparações reproduzíveis com um especialista por domínio e sem consultas de IA no CI."""

import json
import runpy
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest
from quality_gates import benchmark, reviewers
from quality_gates.review_cli import CLI

ROOT = Path(__file__).resolve().parents[2]
EVAL = ROOT / "evals/specialists"
CASES = json.loads((ROOT / "benchmarks/specialist_cases.json").read_text())
NAMES = tuple(m.id for m in reviewers.REGISTRY.specialists if m.id != "logic")


def test_coverage_and_no_shared_inputs():
    benchmark.validate(CASES)
    assert {c["category"] for c in CASES} == set(NAMES)
    assert len(CASES) == 32
    for domain in NAMES:
        group = [c for c in CASES if c["category"] == domain]
        assert sorted(len(c["expected"]) for c in group) == [0, 0, 1, 1]
        assert {c["file"] for c in group} == {"sample.py", "sample.ts"}
    pairs = {(c["before"], c["after"]) for c in CASES}
    assert len(pairs) == len(CASES)
    for filename in ("cases.json", "logic_specialist_cases.json"):
        previous = json.loads((ROOT / "benchmarks" / filename).read_text())
        assert not pairs.intersection((c["before"], c["after"]) for c in previous)


@pytest.mark.parametrize("name", NAMES)
def test_adapter_sends_only_relevant_module_and_no_labels(monkeypatch, name):
    api = runpy.run_path(str(EVAL / "provider.py"))
    model = Mock(return_value={"check": "sem alteração indevida", "findings": []})
    monkeypatch.setattr(CLI, "__call__", lambda self, *args: model(*args))
    monkeypatch.setenv("REVIEW_CLI", "codex")
    case = next(c for c in CASES if c["category"] == name and not c["expected"])
    output = json.loads(api["call_api"](case["id"], {}, {})["output"])
    general, specialist = reviewers.REGISTRY.select((name,))
    assert [c.args[0] for c in model.call_args_list] == [general.prompt, specialist.prompt]
    assert output["candidate_ok"] and output["id"] == case["id"]
    for call in model.call_args_list:
        assert not {"expected", "category", "split", "id", "terms"}.intersection(call.args[1])


@pytest.fixture
def analysis():
    return runpy.run_path(str(EVAL / "compare.py"))


def test_missing_or_extraneous_cases_fail_closed(analysis):
    with pytest.raises(ValueError):
        analysis["summarize"](CASES, {})
    with pytest.raises(ValueError):
        analysis["summarize"](CASES, {"unknown": {}})
    with pytest.raises(ValueError):
        analysis["summarize"](
            CASES, {case["id"]: {"provider": case["id"], "model": "same"} for case in CASES}
        )


def test_reports_exclusive_findings_and_real_usage(analysis):
    paired = runpy.run_path(str(EVAL / "paired.py"))
    records = {}
    for case in CASES:
        module = case["category"]
        kind = reviewers.REGISTRY.select((module,))[1].categories[0]
        items = []
        for expected in case["expected"]:
            items.append(
                {
                    "file": case["file"],
                    "line": expected["line"],
                    "evidence": expected["terms"][0],
                    "gate_rule": "",
                    "kind": kind,
                    "severity": "high",
                }
            )
        model = Mock(
            provider="codex",
            model=None,
            observed_model=None,
            usage={"input_tokens": 5},
            side_effect=[
                {"check": "Conferido.", "findings": []},
                {"check": "Conferido.", "findings": items},
                {"decision": "confirmed", "expected": "A", "actual": "B", "reason": "Regra."},
                {"actual": "B", "reason": "Valor."},
            ],
        )
        records[case["id"]] = paired["collect_case"](case, model, module, "candidate_ok")["records"]
    result = analysis["summarize"](CASES, records)
    assert set(result["modules"]) == set(NAMES)
    for report in result["modules"].values():
        assert report["general"]["confirmed"]["fn"] == 2
        assert report["with_specialist"]["confirmed"]["tp"] == 2
        assert report["specialist_candidates"]["tp"] == 2
        assert len(report["delta"]["confirmed"]["gained"]) == 2
    assert result["usage"]["calls"] == 96 and result["usage"]["tokens"]["input_tokens"] == 480
    assert result["totals"]["with_specialist_apply"]["confirmed"]["tp"] == 16
    assert result["totals"]["general"]["usage"]["calls"] == 32


def test_reference_runs_offline_from_another_directory(monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", "")
    run = subprocess.run(
        [sys.executable, str(EVAL / "compare.py")], cwd=tmp_path, text=True, capture_output=True, check=True
    )
    result = json.loads(run.stdout)
    assert result["totals"]["cases"] == len(CASES)
    assert set(result["modules"]) == set(NAMES)
    for name, report in result["modules"].items():
        assert report["cases"] == 4
        baseline = report["general"]["by_role"]
        both = report["with_specialist"]["by_role"]
        assert baseline["general"] == both["general"]
        assert baseline[name]["calls"] == 0
        assert both[name]["calls"] == both["general"]["calls"] == 4
        stats = report["specialist_candidates"]
        assert stats["tp"] + stats["fn"] == 2
        if name in {"security", "contracts"}:
            assert report["with_specialist_apply"]["by_role"]["semantic"]["calls"] == 0
