"""Reprodução sem provedores da comparação v2.0 × v2.1."""

import runpy
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "evals/v21/compare.py"


@pytest.fixture
def source(monkeypatch):
    api = runpy.run_path(str(SCRIPT))
    monkeypatch.setattr(
        api["CLI"], "__call__", lambda *_: pytest.fail("O replay chamou o provedor")
    )
    known, fresh, previous = api["inputs"]()
    capture = api["v2"].read(api["DB"] / "paired.json")
    return api, known, fresh, previous, capture


def test_offline_replay(source):
    api, known, fresh, previous, saved = source
    assert (len(known), len(fresh)) == (27, 12)
    results = api["replay"](known, fresh, previous, saved, {})
    old = results["known"]["auto_v2"]
    new = results["known"]["auto_v21"]
    assert old["confirmed"]["tp"] == 17
    assert new["confirmed"]["tp"] == 23
    assert new["confirmed"]["fp"] == old["confirmed"]["fp"] == 4
    assert new["usage"]["calls"] == 140 < old["usage"]["calls"]
    assert new["probes_reused"] == 15
    assert len(old["missed_routes"]) == 6 and not new["missed_routes"]
    assert len(new["modules"]["architecture"]["confirmed_hits"]) == 4
    assert not new["modules"]["architecture"]["additional_vs_general"]
    assert results["fresh"]["positives"] == 8
    fresh_auto = results["fresh"]["auto_v21"]
    assert fresh_auto["confirmed"]["tp"] == 8
    assert fresh_auto["confirmed"]["false_alarms"] == ["new-09"]
    assert fresh_auto["usage"]["calls"] == 53
    assert fresh_auto["probes_reused"] == 5
    assert not fresh_auto["missed_routes"]
    for result in results.values():
        for mode in api["MODES"]:
            row = result[mode]
            assert row["usage"]["calls"] == sum(
                s["calls"] for s in row["by_role"].values()
            )
            assert (
                row["confirmed"]["tp"] + row["confirmed"]["fn"] == result["positives"]
            )


@pytest.mark.parametrize(
    "change", ["prompt", "case", "response", "overwrite", "partial"]
)
def test_replay_rejects_drift_or_missing_response(source, change):
    api, known, fresh, previous, saved = source
    if change == "prompt":
        saved["versions"]["after"]["prompts"]["judge"] = "outro"
    elif change == "case":
        fresh[0]["spec"] = "outra regra"
    elif change == "response":
        saved["responses"][fresh[0]["id"]].clear()
    elif change == "overwrite":
        key = known[0]["id"]
        saved["responses"][key].update(previous[key]["responses"])
    else:
        saved["responses"].pop(fresh[-1]["id"])
    with pytest.raises(ValueError):
        api["replay"](known, fresh, previous, saved, {})


def test_version_mixing_not_allowed(source):
    api = source[0]
    with pytest.raises(ValueError):
        api["metrics"].legacy_records({"old": {}, "new": {"pipeline": 2}})


def test_precondition_does_not_replace_original_control(source):
    api, _, fresh, _, _ = source
    separate = runpy.run_path(str(SCRIPT.with_name("clarify.py")))
    example = separate["example"]()
    assert example["id"] not in {case["id"] for case in fresh}
    original = next(c for c in fresh if c["id"] == "new-09")
    assert example["spec"] != original["spec"]
    assert api["v2"]._pair(example) == api["v2"]._pair(original)
    saved = api["v2"].read(api["DB"] / "integer_only.json")
    results, _ = separate["run"](saved)
    assert all(not r["findings"] for r in results.values())
