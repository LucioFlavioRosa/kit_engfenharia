"""Amostras e execução de laboratório. Não dependem de login ou rede."""

import json
from types import SimpleNamespace

import pytest
from helpers import KIT_ROOT
from quality_gates import benchmark, history_metrics
from quality_gates import typed_review as typed
from quality_gates.review_cli import CLI


@pytest.fixture
def bench(monkeypatch):
    monkeypatch.syspath_prepend(str(KIT_ROOT))
    from evals.progressive import refinement

    monkeypatch.setattr(
        CLI, "__call__", lambda *_: pytest.fail("chamada não autorizada")
    )
    return refinement


def test_composition_and_labels(bench):
    known = bench.dataset("pilot")
    dev = bench.dataset("development")
    assert len(bench.dataset("multi")) == 12
    reserved = bench.dataset("reserve")
    assert not {c["id"] for c in dev} & {c["id"] for c in reserved}
    assert len(known) == 13 and len(dev) + len(reserved) == 12
    assert len(bench.dataset("price")) == 2
    assert len({c["id"] for c in bench.dataset("all")}) == 25
    assert bench.plan(dev + reserved, 1, False)["defects"] == 20
    for case in dev + reserved:
        for file in [case, *case.get("files", [])]:
            for side in ["before", "after"]:
                compile(file[side], file["file"], "exec")
        findings = [
            {"file": l["file"], "line": l["line"], "evidence": l["terms"][0]}
            for l in case["expected"]
        ]
        assert bench.defects.scores.match(case, findings)["missed"] == []


def test_legacy_scoring_identical(bench):
    c = bench.compare
    cases = c.pilot_cases()
    capture = c.v2.read(c.DB / "codex.json")
    previous = c.pilot(cases, capture, "codex", "codex")
    pairs = [
        c.comparison(item, capture["records"][item["id"]], "codex", "codex")
        for item in cases
    ]
    current = bench.defects.summarize(cases, pairs)
    for mode in c.FULL:
        for stage in ("candidates", "confirmed"):
            for key in (
                "hits",
                "missed",
                "tp",
                "fp",
                "fn",
                "duplicates",
                "precision",
                "recall",
                "critical_missed",
            ):
                assert previous[mode][stage][key] == current[mode][stage][key], (
                    mode,
                    stage,
                    key,
                )
        assert current[mode]["usage"]["calls"] == previous[mode]["usage"]["calls"]
        assert current[mode]["median_case_ms"] == previous[mode]["median_case_ms"]
    with pytest.raises(ValueError):
        c.summarize(bench.dataset("multi"), [], 4, c.FULL)


def fake(self, prompt, payload, schema):
    assert (
        not {
            "id",
            "terms",
            "expected",
            "category",
            "critical",
            "sample",
            "group",
            "rule",
        }
        & payload.keys()
    )
    self.usage = {"input_tokens": 30, "output_tokens": 8}
    self.observed_model = "test"
    value = lambda n: {"kind": "number", "value": str(n)}

    def row(x):
        return {
            "scope": "call",
            "function": "price",
            "stub": [],
            "arguments": [value(x)],
            "actual": value(x * 2),
        }

    if "findings" in schema["properties"]:
        items = []
        if "return 2 * n" in payload["NEW"]:
            items = [
                {
                    "file": "src/pricing/invoice.py",
                    "line": 2,
                    "kind": "functional",
                    "severity": "high",
                    "evidence": "14 para 7",
                    "gate_rule": "",
                }
            ]
        return {"check": "test", "findings": items}
    if schema is typed.VERDICT:
        return dict(row(7), expected=value(21), reason="ok", decision="confirmed")
    assert schema is typed.BLIND and "hypothesis" not in payload
    return {"reason": "ok", "observations": [row(9), row(7)]}


def test_end_to_end_budget_resume_replay(bench, tmp_path, monkeypatch):
    monkeypatch.setattr(bench.compare, "preflight", lambda *_: None)
    monkeypatch.setattr(CLI, "__call__", fake)
    args = SimpleNamespace(
        suite="price",
        live=True,
        work=tmp_path / "private",
        replay=False,
        rounds=2,
        max_calls=1,
        retry_format=False,
        rates=None,
    )
    with pytest.raises(ValueError, match="Teto"):
        bench.execute(args)
    assert len(list(args.work.glob("attempt-*"))) == 1
    args.max_calls = 250
    result = bench.execute(args)
    assert result["attempts_total"] == result["new_attempts"] + 1
    assert result["change_default"] is False
    for r in result["runs"]:
        assert set(r) == {"codex_reviews_claude", "claude_reviews_codex"}
        for entry in r.values():
            assert entry["price_multi_value_observations"] >= 1
            for mode in bench.compare.FULL:
                assert entry["total"][mode]["confirmed"]["hits"] == ["price-1/d1"]
                assert not entry["total"][mode]["confirmed"]["false_alarms"]
    assert "return 2 * n" not in json.dumps(result)
    args.live = False
    args.replay = True
    monkeypatch.setattr(CLI, "__call__", lambda *_: pytest.fail("online"))
    replay = bench.execute(args)
    assert replay["runs"] == result["runs"] and not replay["new_attempts"]
    args.rounds = 1
    with pytest.raises(ValueError, match="divergentes"):
        bench.execute(args)


def test_post_detection_losses(bench):
    c = bench.dataset("multi")[0]
    a, b = c["expected"]

    def result(label, name, decision):
        return {
            "module": name,
            "file": label["file"],
            "line": label["line"],
            "evidence": label["terms"][0],
            "judge_decision": "confirmed",
            "decision": decision,
            "stage": "probe",
            "cause": "missing_evidence",
        }

    row = {
        "id": c["id"],
        "status": "completed",
        "calls": [
            {
                "provider": "codex",
                "role": "reviewer",
                "reviewer_id": "contracts",
                "duration_ms": 1,
            }
        ],
        "findings": [result(a, "general", "inconclusive")],
    }
    pair = {mode: row for mode in bench.compare.FULL}
    pair["auto"] = dict(
        row,
        findings=row["findings"]
        + [result(a, "contracts", "confirmed"), result(b, "contracts", "confirmed")],
    )
    out = bench.defects.summarize([c], [pair])
    assert out["general"]["lost_after_vote"] == ["multi-01/d1"]
    profile = out["auto"]["specialists"]["contracts"]
    assert profile["recovered_confirmations"] == ["multi-01/d1"]
    assert profile["new_candidates"] == ["multi-01/d2"]


def test_tokens_without_overlap():
    calls = [
        {
            "provider": "codex",
            "model": "x",
            "tokens": {
                "input_tokens": 100,
                "cached_input_tokens": 30,
                "output_tokens": 5,
            },
        },
        {
            "provider": "claude",
            "model": "z",
            "tokens": {
                "input_tokens": 20,
                "cache_creation_input_tokens": 4,
                "cache_read_input_tokens": 2,
                "output_tokens": 10,
            },
        },
    ]
    result = history_metrics.usage(calls, {})
    assert result["usd"] is None and result["unpriced"] == 2
    a, b = result["token_breakdown"].values()
    assert a["uncached_input"] == 70 and a["cache_read"] == 30
    assert (
        b["uncached_input"] == 20 and b["cache_read"] == 2 and b["cache_created"] == 4
    )
    assert (
        benchmark.versions(protocol=4)["probe"]
        != benchmark.versions(protocol=3)["probe"]
    )
