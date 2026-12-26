"""Reprocessa a captura da etapa 4 sem rede. O ruído artificial fica fora da referência."""

import json

import pytest
from helpers import KIT_ROOT
from quality_gates import benchmark as bench
from quality_gates.benchmark_metrics import metrics
from quality_gates.review_cli import CLI


def _responses(row, noisy):
    items = []
    votes = []
    for finding in row["findings"]:
        item = {key: finding[key] for key in ("file", "line", "severity", "evidence")}
        item.update(kind=finding["category"], gate_rule="")
        items.append(item)
        if noisy:
            items.extend(
                [
                    item.copy(),
                    item | {"severity": "medium", "kind": "advice", "evidence": "Renomear a variável."},
                    item | {"severity": "low", "kind": "standard", "evidence": "Rever a indentação."},
                ]
            )
        votes.extend(
            [
                {
                    "decision": finding["judge_decision"],
                    "reason": finding["judge_reason"],
                    "actual": finding["actual"],
                    "expected": finding["expected"],
                },
                {"reason": finding["probe_reason"], "actual": finding["probe_actual"]},
            ]
        )
    return iter([{"check": "reprodução", "findings": items}, *votes])


@pytest.mark.parametrize("noisy", [False, True])
def test_stage_four_filters(monkeypatch, noisy):
    folder = KIT_ROOT / "benchmarks"
    cases = [c for c in json.loads((folder / "cases.json").read_text()) if c["split"] == "holdout"]
    saved = bench.replay(folder / "reference.json", cases)["runs"]
    before = bench.summarize(cases, saved)
    assert before["overall"]["confirmed"]["tp"] == 7
    rows = []
    for case, captured in zip(cases, saved, strict=True):
        assert captured["id"] == case["id"]
        responses = _responses(captured, noisy)
        monkeypatch.setattr(CLI, "__call__", lambda *args, values=responses: next(values))
        rows.append(bench.evaluate(case, "codex", "codex", "offline", "offline"))
        assert next(responses, None) is None
    after = bench.summarize(cases, rows)
    assert after["evaluated"] == 12
    assert after["by_case"]["case-28"]["confirmed"] == (1, 0, 0, 0)
    assert after["overall"]["candidates"]["fp"] == (24 if noisy else 0)
    assert after["overall"]["forwarded"]["fp"] == 0
    assert after["overall"]["confirmed"] == metrics(8, 0, 0, 0)
    assert after["usage"]["judge"]["calls"] == 8
    assert after["routes"] == ({"judge": 8, "duplicate": 8, "low": 8, "advice": 8} if noisy else {"judge": 8})


def test_new_capture_and_filter_version(monkeypatch, tmp_path):
    folder = KIT_ROOT / "benchmarks"
    cases = json.loads((folder / "filter_cases.json").read_text())
    bench.validate(cases)
    record = bench.replay(folder / "filter_reference.json", cases)
    summary = bench.summarize(cases, record["runs"])
    assert summary["evaluated"] == 4
    assert summary["overall"]["confirmed"] == metrics(2, 0, 0, 0)
    record.pop("filter_version")
    path = tmp_path / "old.json"
    path.write_text(json.dumps(record))
    with pytest.raises(ValueError, match="filtros"):
        bench.collect(
            cases, "codex", "codex", record["reviewer"]["model"], record["judge"]["model"], resume=path
        )
