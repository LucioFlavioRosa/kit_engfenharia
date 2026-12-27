"""Base independente e calibração pareada do roadmap v2."""

import json
import runpy
import subprocess
import sys
from collections import Counter
from copy import deepcopy
from pathlib import Path

import pytest
from quality_gates import benchmark, reviewers

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "evals/v2/compare.py"


@pytest.fixture
def api():
    return runpy.run_path(str(SCRIPT))


def test_dataset(api):
    cases = api["load_cases"]()
    assert Counter(c["group"] for c in cases) == {
        "functional": 20,
        "security": 15,
        "data_integrity": 15,
        "architecture": 10,
        "tests": 10,
        "correct": 20,
        "historical": 10,
    }
    assert len(cases) == len({c["id"] for c in cases}) == 100
    for split in benchmark.SPLITS:
        subset = [c for c in cases if c["split"] == split]
        assert any(c["expected"] for c in subset) and any(
            not c["expected"] for c in subset
        )
        assert {c["category"] for c in subset} == {
            m.id for m in reviewers.REGISTRY.specialists
        }
        assert any(c.get("files") for c in subset) or split == "regression"
    assert all(c.get("origin") for c in cases if c["group"] == "historical")


@pytest.mark.parametrize(
    "target", ["id", "expected", "files", "origin", "category", "overlap"]
)
def test_reject_invalid_or_leaked_cases(api, target):
    cases = api["load_cases"]()
    example = next(c for c in cases if c["split"] == "holdout" and c["expected"])
    if target == "id":
        example["id"] = cases[0]["id"]
    elif target == "expected":
        example["expected"][0]["line"] = 999
    elif target == "files":
        example["files"] = [{"file": example["file"], "before": "a", "after": "b"}]
    elif target == "origin":
        next(c for c in cases if c["group"] == "historical").pop("origin")
    elif target == "category":
        example["category"] = "unknown"
    else:
        example.update({k: cases[0][k] for k in ("before", "after", "expected")})
    with pytest.raises(ValueError):
        api["validate"](cases)


def test_no_labels_in_payload(api, monkeypatch):
    from quality_gates.review_cli import CLI

    seen = []

    def review(self, prompt, payload, schema):
        assert not {
            "id",
            "expected",
            "group",
            "split",
            "origin",
            "category",
            "terms",
        }.intersection(payload)
        seen.append(payload)
        return {"check": "ok", "findings": []}

    monkeypatch.setattr(CLI, "__call__", review)
    case = next(c for c in api["load_cases"]() if c.get("files"))
    record = api["collect_case"](case, "codex", None)
    assert set(seen[0]["added_lines"]) == {case["file"], case["files"][0]["file"]}
    before = len(seen)
    api["runs"](case, record)
    assert before == len(seen)
    damaged = deepcopy(record)
    damaged["responses"].clear()
    with pytest.raises(ValueError):
        api["runs"](case, damaged)


@pytest.mark.parametrize(
    ("split", "size", "expected", "results"),
    [
        ("regression", 46, 24, [(17, 0, 96), (20, 0, 190), (20, 0, 167)]),
        ("development", 27, 23, [(17, 1, 73), (18, 1, 142), (18, 1, 136)]),
        ("holdout", 27, 23, [(16, 2, 77), (18, 3, 148), (17, 4, 143)]),
    ],
)
def test_offline_same_cases(tmp_path, monkeypatch, split, size, expected, results):
    monkeypatch.setenv("PATH", "")
    output = subprocess.run(
        [sys.executable, str(SCRIPT), "--split", split],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=True,
    )
    result = json.loads(output.stdout)
    assert result["split"] == split
    assert result["cases"] == size and len(result["modules"]) == 9
    for mode, values in zip(("general", "manual", "auto"), results, strict=True):
        stats = result["conditions"][mode]
        final = stats["confirmed"]
        assert final["tp"] + final["fn"] == expected
        assert (final["tp"], final["fp"], stats["usage"]["calls"]) == values
        assert final["precision"] == pytest.approx(values[0] / sum(values[:2]))
        assert final["recall"] == pytest.approx(values[0] / expected)
        assert final["f1"] == pytest.approx(2 * values[0] / (expected + sum(values[:2])))
    assert sum(m["cases"] for m in result["modules"].values()) == size
    assert all(m["manual"]["usd"] is None for m in result["modules"].values())
