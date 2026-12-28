"""Regressões do piloto. Todos os executáveis de teste são locais."""

import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest
from quality_gates import logic_review as logic
from quality_gates.adoption import doctor, impact
from quality_gates.review_cli import CLI
from test_judge21 import DIFF, ITEM


@pytest.mark.parametrize("extension", [".cmd", ".exe"])
def test_windows_exec_and_doctor_use_same_path(monkeypatch, tmp_path, extension):
    exe = tmp_path / "Usuário teste" / ("codex" + extension)
    monkeypatch.setattr("shutil.which", lambda *a, **kw: str(exe))
    called = []

    def fake(cmd, **kwargs):
        called.append(cmd[0])
        if "--help" in cmd:
            assert "input" not in kwargs
            return subprocess.CompletedProcess(cmd, 0, "--ephemeral --no-subagents", "")
        assert kwargs.get("shell", False) is False
        assert "conteúdo" in kwargs["input"] and "conteúdo" not in str(cmd)
        Path(cmd[cmd.index("--output-last-message") + 1]).write_text("{}")
        return subprocess.CompletedProcess(cmd, 0, '{"type":"turn.completed"}', "")

    monkeypatch.setattr(subprocess, "run", fake)
    assert (
        CLI(provider="codex", model=None, timeout=10)("x", {"data": "conteúdo"}, {})
        == {}
    )
    assert called == [str(exe)]
    result = doctor.agent_check("codex")
    assert called[-1] == str(exe)
    assert result["status"] == "warning" and "--no-read-memories" in result["message"]


def test_unavailable_and_failed_help(monkeypatch):
    monkeypatch.setattr("shutil.which", lambda *a, **kw: None)
    assert "Instale" in doctor.agent_check("codex")["message"]
    monkeypatch.setattr("shutil.which", lambda *a, **kw: sys.executable)
    monkeypatch.setattr(
        subprocess, "run", Mock(side_effect=subprocess.TimeoutExpired("help", 1))
    )
    assert doctor.agent_check("codex")["status"] == "warning"


def result(observations, case="[7]", actual="14.0", probe="14.0 e 18.0"):
    reviewer = Mock(return_value={"check": "ok", "findings": [ITEM]})
    judge = Mock(
        side_effect=[
            {
                "decision": "confirmed",
                "actual": actual,
                "expected": "21.0",
                "case_input": case,
                "reason": "voto",
            },
            {
                "actual": probe,
                "reason": "segunda leitura",
                "observations": observations,
            },
        ]
    )
    vote = logic.review(
        DIFF, "Para x=7 e x=9, calcule o triplo.", reviewer=reviewer, judge=judge
    ).decisions[0]
    if judge.call_count == 2:
        blind = judge.call_args.args[1]
        assert "case_input" not in blind
        assert ITEM["evidence"] not in json.dumps(blind, ensure_ascii=False)
        assert "observations" in judge.call_args.args[2]["required"]
    else:
        assert vote.decision == "inconclusive" and "Entrada" in vote.reason
    return vote


def obs(case, value):
    return {"case_input": case, "actual": value}


def test_blind_observations_match_by_input():
    vote = result([obs("[9]", "18.0"), obs("[7]", "14.0")])
    assert vote.decision == "confirmed" and vote.probe_actual == "14.0"


@pytest.mark.parametrize(
    "outputs",
    [
        [],
        [obs("[9]", "14.0")],
        [obs("[9]", "14.0"), obs("[7]", "18.0")],
        [obs("[7]", "14.0"), obs("[ 7 ]", "14.0")],
        [obs("[7]", "?")],
        [obs("[7.0]", "14.0")],
        [obs("[7]", "14")],
        [obs("[7]", "[REDACTED]")],
        [obs("[7]", "14.0"), obs("[9]", "?"), obs("[9]", "18.0")],
        [{"case_input": "[7]"}],
        "14.0 e 18.0",
    ],
)
def test_unknown_or_wrong_case_never_confirms(outputs):
    assert result(outputs).decision == "inconclusive"


@pytest.mark.parametrize("case", ["?", "[]", "[REDACTED]", '{"x":7,"x":8}', ""])
def test_unbound_input_never_confirms(case):
    assert result([obs(case, "14.0")], case).decision == "inconclusive"


@pytest.mark.parametrize(
    "name",
    ["author", "authorName", "authorship", "autores", "tokenize", "clock", "dropdown"],
)
def test_ordinary_identifier_not_sensitive(name):
    assert impact.signal(name) is None


@pytest.mark.parametrize(
    "name",
    [
        "auth",
        "oauth2",
        "isAuthorized",
        "access_token",
        "permissions",
        "revokeGrant",
        "organizationId",
        "deleteUser",
        "drop_table",
        "secretKey",
        "tenant_id",
        "userPassword",
        "migration",
    ],
)
def test_sensitive_identifier_keeps_full(name):
    assert impact.signal(name)


def test_non_sensitive_refactor_ts(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "service.ts").write_text("// author: ana\nconst x = 2")
    monkeypatch.setattr(
        impact, "git", lambda *a: "" if "--name-only" in a else "+const x = 2"
    )
    assert not impact.high_risk("HEAD", ["service.ts"])
    (tmp_path / "service.ts").write_text("const canAccess = auth.user")
    reason = impact.high_risk("HEAD", ["service.ts"])
    assert "auth" in reason and "canAccess" not in reason


def test_single_input_association():
    assert result([obs("[7]", "14.0")], probe="14.0").decision == "confirmed"
    assert result([obs("[9]", "14.0")], probe="14.0").decision == "inconclusive"
    assert result([], probe="14.0").decision == "inconclusive"
    assert result([obs("[7]", "14.0")], probe="18.0").decision == "inconclusive"


@pytest.mark.parametrize(
    "version,valid",
    [("v25.9.0", False), ("v22.17.1", True), ("v24.1.0", True), ("unknown", False)],
)
def test_node_version(monkeypatch, version, valid):
    monkeypatch.setattr(doctor, "locate", lambda name: name)
    monkeypatch.setattr(doctor, "probe", lambda *args: version)
    assert (doctor.node_check("typescript")["status"] == "ok") == valid


def test_real_windows_shim(tmp_path, monkeypatch):
    """Exercita a seleção do shim real em um runner Windows, sem chamar um modelo."""
    if sys.platform != "win32":
        pytest.skip("Requer o resolvedor de processos do Windows.")
    import os

    folder = tmp_path / "Espaço á"
    folder.mkdir()
    shim = folder / "codex.cmd"
    shim.write_text(
        '@echo off\r\nif "%1"=="exec" if "%2"=="--help" echo --no-subagents\r\n',
        encoding="ascii",
    )
    monkeypatch.setenv("PATH", str(folder) + os.pathsep + os.environ["PATH"])
    check = doctor.agent_check("codex")
    assert "--no-read-memories" in check["message"]
    assert Path(
        CLI(provider="codex", model=None, timeout=10)._command(tmp_path, {})[0]
    ).samefile(shim)
