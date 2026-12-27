"""Comparação pareada do generalista com e sem lógica, reproduzida sem credenciais."""

import json
import runpy
from pathlib import Path
from unittest.mock import Mock

import pytest
from quality_gates.benchmark import validate

ROOT = Path(__file__).resolve().parents[2]
BENCH = ROOT / "benchmarks"
EVAL = ROOT / "evals/logic_specialist"
CASES = json.loads((BENCH / "logic_specialist_cases.json").read_text())
BUG = {
    "file": "rules.py",
    "line": 2,
    "kind": "functional",
    "severity": "high",
    "gate_rule": "",
    "evidence": "Para 7500 deve retornar True mas retorna False.",
}
YES = {"decision": "confirmed", "expected": "True", "actual": "False", "reason": "Excluiu 7500."}
PROBE = {"actual": "False", "reason": "7500 não é maior que 7500."}


def answer(*items):
    return {"check": "Conferido.", "findings": list(items)}


def client(*answers):
    return Mock(
        provider="codex", model=None, observed_model=None, usage={"input_tokens": 10}, side_effect=answers
    )


@pytest.fixture
def api():
    return runpy.run_path(str(EVAL / "provider.py"))


def test_isolated_scenarios():
    validate(CASES)
    assert len(CASES) == 16 and sum(len(c["expected"]) for c in CASES) == 8
    for category in ("limites", "calculo", "estados", "regras"):
        group = [c for c in CASES if c["category"] == category]
        assert len(group) == 4 and sum(bool(c["expected"]) for c in group) == 2
    assert len({(c["before"], c["after"]) for c in CASES}) == 16
    previous = json.loads((BENCH / "cases.json").read_text())
    assert not {(c["before"], c["after"]) for c in CASES} & {(c["before"], c["after"]) for c in previous}


def test_replay_shares_baseline_and_hides_labels(api):
    model = client(answer(BUG), YES, PROBE, answer(BUG))
    records = {}
    base, combined = api["compare_case"](CASES[0], records, model)
    assert model.call_count == 4
    for c in model.call_args_list:
        assert not {"expected", "category", "split", "id", "terms"}.intersection(c.args[1])
    assert len(base["calls"]) == 3 and len(combined["calls"]) == 4
    assert combined["findings"][1]["route"] == "duplicate"
    assert api["compare_case"](CASES[0], records) == (base, combined)
    with pytest.raises(ValueError):
        api["compare_case"](CASES[0], {})


@pytest.fixture
def analysis():
    return runpy.run_path(str(EVAL / "compare.py"))


def test_overlap_is_not_a_false_positive(api, analysis):
    other = BUG | {"evidence": "7500 resulta em False em vez de True."}
    same = {"pairs": [{"pair": 0, "cause": "same", "impact": "same", "fix": "same", "reason": "Mesmo erro."}]}
    model = client(answer(BUG), YES, PROBE, answer(other), YES, PROBE, same)
    records = {}
    api["compare_case"](CASES[0], records, model)
    with pytest.raises(ValueError, match="semântica"):
        api["with_dedup"](CASES[0], records)
    api["with_dedup"](CASES[0], records, model)
    report = analysis["summarize"]([CASES[0]], {CASES[0]["id"]: records})
    assert model.call_count == 7
    assert report["with_logic_apply"]["usage"]["calls"] == 5
    assert report["with_logic_apply"]["filtered"] == 1
    assert report["with_logic_apply"]["confirmed"]["duplicates"] == 0
    assert report["with_logic"]["confirmed"]["duplicates"] == 1
    assert report["with_logic"]["confirmed"]["fp"] == 0
    assert report["delta"]["confirmed"]["gained"] == []
    assert report["delta"]["confirmed"]["shared"] == ["rule-01"]
    assert report["general"]["usage"]["calls"] == 3 and report["with_logic"]["usage"]["calls"] == 6
    assert report["with_logic"]["usage"]["tokens"]["input_tokens"] == 60


def test_incremental_finding_and_negative_control(api, analysis):
    model = client(answer(), answer(BUG), YES, PROBE)
    records = {}
    api["compare_case"](CASES[0], records, model)
    report = analysis["summarize"]([CASES[0]], {"rule-01": records})
    assert report["general"]["confirmed"]["fn"] == 1
    assert report["delta"]["confirmed"]["gained"] == ["rule-01"]
    assert report["delta"]["confirmed"]["lost"] == []
    assert report["logic_candidates"]["tp"] == 1
    incorrect = BUG | {"file": "rules.ts", "evidence": "Outro relato."}
    reject = YES | {"decision": "rejected"}
    records = {}
    api["compare_case"](CASES[1], records, client(answer(), answer(incorrect), reject))
    report = analysis["summarize"]([CASES[1]], {"rule-02": records})
    assert report["with_logic"]["candidates"]["fp"] == 1
    assert report["with_logic"]["confirmed"]["fp"] == 0


def test_incomplete_or_mixed_capture_is_rejected(analysis):
    with pytest.raises(ValueError):
        analysis["summarize"](CASES, {})
    with pytest.raises(ValueError):
        analysis["summarize"](CASES, {c["id"]: {"provider": c["id"], "model": None} for c in CASES})


def test_adapter_rejects_unknown_case(api):
    with pytest.raises(ValueError):
        api["call_api"]("unknown", {}, {})


def test_same_request_is_never_reused_within_a_single_condition(api):
    other = BUG | {"evidence": "7500 passou a ser recusado."}
    records = {}
    model = client(answer(BUG), YES, PROBE, answer(other), YES, PROBE | {"actual": "True"})
    _, combined = api["compare_case"](CASES[0], records, model)
    assert model.call_count == 6
    assert [f["decision"] for f in combined["findings"]] == ["confirmed", "inconclusive"]
    assert len(records["responses"]) == 6


def test_general_only_win_is_not_credited_to_logic(api, analysis):
    model = client(answer(BUG), YES, PROBE, answer())
    records = {}
    api["compare_case"](CASES[0], records, model)
    report = analysis["summarize"]([CASES[0]], {"rule-01": records})
    assert report["logic_candidates"]["fn"] == 1
    assert report["with_logic"]["confirmed"]["tp"] == 1
    assert not report["delta"]["confirmed"]["gained"]


def test_capture_checks_correspondence(analysis):
    payload = {"id": "rule-01", "records": {}}
    item = {"vars": {"case_id": "rule-01"}, "response": {"output": json.dumps(payload)}}
    with pytest.raises(ValueError):
        analysis["capture"]({"results": {"results": [item, item]}})
    item["vars"]["case_id"] = "unexpected"
    with pytest.raises(ValueError):
        analysis["capture"]({"results": {"results": [item]}})


def test_versioned_replay_without_ai(monkeypatch):
    import subprocess
    import sys

    # Ambiente sem CLIs de IA. O interpretador tem caminho absoluto.
    monkeypatch.setenv("PATH", "")
    result = subprocess.run(
        [sys.executable, str(EVAL / "compare.py")], text=True, capture_output=True, check=True
    )
    report = json.loads(result.stdout)
    assert report["cases"] == 16
    assert report["general"]["by_role"]["logic"]["calls"] == 0
    assert report["with_logic"]["by_role"]["logic"]["calls"] == 16
    assert report["general"]["by_role"]["general"] == report["with_logic"]["by_role"]["general"]
    assert report["delta"]["confirmed"]["gained"] == []
    assert report["delta"]["confirmed"]["lost"] == []
    for condition, calls, copies in (("general", 32, 0), ("with_logic", 64, 8), ("with_logic_apply", 56, 0)):
        assert report[condition]["usage"]["calls"] == calls
        assert report[condition]["confirmed"]["duplicates"] == copies
        for stage in ("candidates", "confirmed"):
            stats = report[condition][stage]
            assert (stats["tp"], stats["fp"], stats["fn"]) == (8, 0, 0)


def test_promptfoo_exercises_both_arms_without_sending_the_answer(api, analysis, monkeypatch):
    from quality_gates.review_cli import CLI

    fake = client(answer(), answer(BUG), YES, PROBE)
    monkeypatch.setenv("REVIEW_CLI", "codex")
    monkeypatch.setattr(CLI, "__call__", lambda self, *args: fake(*args))
    item = api["call_api"]("rule-01", {}, {})
    output = json.loads(item["output"])
    assert output["logic_ok"] is True and fake.call_count == 4
    assert all("rule-01" not in str(call.args[1]) for call in fake.call_args_list)
    assert analysis["summarize"]([CASES[0]], {"rule-01": output["records"]})["logic_candidates"]["tp"] == 1
