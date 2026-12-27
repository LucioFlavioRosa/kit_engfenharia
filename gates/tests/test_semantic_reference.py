"""Reproduz offline o lote do comparador pela mesma entrada usada no Promptfoo."""

import hashlib
import json
import runpy
from pathlib import Path
from unittest.mock import Mock

from quality_gates.semantic_dedup import PROMPT_ID

ROOT = Path(__file__).resolve().parents[2]
BENCH = ROOT / "benchmarks"


def test_semantic_reference():
    source = (BENCH / "semantic_pairs.json").read_bytes()
    rows = json.loads(source)
    recorded = json.loads((BENCH / "semantic_reference.json").read_bytes())
    assert recorded["dataset_sha256"] == hashlib.sha256(source).hexdigest()
    assert recorded["prompt"] == PROMPT_ID
    assert set(recorded["batches"]) == {r["batch"] for r in rows}
    assert len(rows) == len({r["id"] for r in rows}) == 16
    assert sum(r["same"] for r in rows) == 8
    evaluate = runpy.run_path(str(ROOT / "evals/semantic/provider.py"))["evaluate"]
    for batch, snapshot in recorded["batches"].items():
        examples = [r for r in rows if r["batch"] == batch]
        results = [
            {"pair": i, **{k: v for k, v in pair.items() if k != "ids"}}
            for i, pair in enumerate(snapshot["pairs"])
        ]
        client = Mock(
            provider="codex",
            model=None,
            observed_model=None,
            usage=snapshot["call"]["tokens"],
            return_value={"pairs": results},
        )
        actual = evaluate(examples, client)
        client.assert_called_once()
        payload = client.call_args.args[1]
        for row, pair in zip(examples, payload["pairs"], strict=True):
            assert set(pair) == {"pair", "file", "a", "b"}
            for side in ("a", "b"):
                assert set(pair[side]) == {"code", "evidence", "kind", "line"}
                assert (
                    pair[side]["evidence"] == row[side]
                    and pair[side]["code"] == row["code"]
                )
        assert actual["pairs"] == snapshot["pairs"]
        assert (
            actual["merged"]
            == snapshot["merged"]
            == [r["id"] for r in examples if r["same"]]
        )
