"""A etapa 13 só pode reutilizar as respostas reais já gravadas na etapa 12."""

import json
import runpy
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "evals/selection/compare.py"


def test_paired_replay_without_executables(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", "")
    command = [sys.executable, str(SCRIPT)]
    result = subprocess.run(command, text=True, check=True, capture_output=True, cwd=tmp_path)
    output = json.loads(result.stdout)
    assert output["cases"] == 48
    base, manual, auto = (output["conditions"][k] for k in ("general", "manual", "auto"))
    assert base["generation_calls"] == 48 and manual["generation_calls"] == 96
    assert base["generation_calls"] < auto["generation_calls"] < manual["generation_calls"]
    assert base["confirmed"]["tp"] == 17 and manual["confirmed"]["tp"] == 20
    assert auto["by_role"]["general"] == base["by_role"]["general"]
    assert len(output["routed"]) == 48
    assert sum(len(ids) for ids in output["routed"].values()) == auto["generation_calls"] - 48
    for report in output["conditions"].values():
        assert report["confirmed"]["tp"] + report["confirmed"]["fn"] == 24
        assert report["usage"]["missing_usage"] == 0
        assert report["usage"]["calls"] == sum(x["calls"] for x in report["by_role"].values())


def test_no_substitution_if_a_response_is_missing():
    api = runpy.run_path(str(SCRIPT))
    cases, records, targets = api["load"]()
    records[cases[0]["id"]]["responses"].clear()
    with pytest.raises(ValueError, match="Resposta ausente"):
        api["compare"](cases, records, targets)
