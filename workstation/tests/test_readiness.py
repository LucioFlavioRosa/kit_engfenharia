"""Regressões de Windows de 66.1 a 66.5, sem alterar a máquina."""

import json
import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import ci_compatibility
import ci_journey
import pytest
from kit_local import cli, experience, maintenance, runtime, stack
from kit_local import platform_check as pc
from kit_local.core import Blocked
from quality_gates import graph_context
from test_local_cli import call


def status(root):
    return {
        "initialized": True,
        "version": graph_context.VERSION,
        "projectPath": str(root),
        "pendingChanges": {"added": 0},
        "index": {"state": "complete"},
    }


def invoke(root, monkeypatch, *, response=None, timeout=False, required=True):
    from kit_local import readiness

    monkeypatch.setattr(readiness, "executable", lambda _: "codegraph.cmd")
    monkeypatch.setenv("KIT_PRIVATE_TEST", "no")

    def run(cmd, **kwargs):
        assert cmd == ["codegraph.cmd", "status", "--json"]
        assert kwargs["cwd"] == root
        assert kwargs["env"]["CODEGRAPH_TELEMETRY"] == "0"
        assert "KIT_PRIVATE_TEST" not in kwargs["env"]
        if timeout or kwargs["timeout"] < 5.5:
            raise subprocess.TimeoutExpired(cmd, kwargs["timeout"], stderr=b"private")
        return SimpleNamespace(stdout=json.dumps(response or status(root)).encode())

    monkeypatch.setattr(readiness, "run_status", run)
    return readiness.index_check(root, required)


def test_slow_index_keeps_review_budget(source, monkeypatch):
    assert invoke(source, monkeypatch)["status"] == "ok"
    with (
        patch.object(graph_context, "executable", return_value="codegraph"),
        patch.object(
            graph_context.subprocess, "run", return_value=SimpleNamespace(stdout=b"{}")
        ) as run,
    ):
        graph_context._query("status")
        assert run.call_args.kwargs["timeout"] == 5


@pytest.mark.parametrize("required,expected", [(True, "error"), (False, "warning")])
def test_index_timeout_does_not_tell_people_to_rebuild(
    source, monkeypatch, required, expected
):
    check = invoke(source, monkeypatch, timeout=True, required=required)
    assert check["status"] == expected and check["reason"] == "index_timeout"
    assert (
        "30" in check["message"]
        and "repair" not in check["message"]
        and "private" not in str(check)
    )


@pytest.mark.parametrize(
    "override",
    [
        {"version": "0"},
        {"initialized": False},
        {"projectPath": "outra"},
        {"pendingChanges": {"added": 1}},
        {"worktreeMismatch": True},
        {"rebuildInProgress": True},
        {"index": {"state": "pending"}},
        {"index": {"state": "complete", "reindexRecommended": True}},
        {"index": {"state": "complete", "filesNeedingReindex": 1}},
    ],
)
def test_index_rules_match_stable(source, monkeypatch, override):
    data = {**status(source), **override}
    with (
        maintenance.inside(source),
        patch.object(graph_context, "_query", return_value=data),
    ):
        assert not graph_context._ready(maintenance.describe(source)["commit"])
    check = invoke(source, monkeypatch, response=data)
    assert check["status"] == "error" and check["reason"] == "index_stale"


def test_malformed_status_is_not_a_timeout(source, monkeypatch):
    assert (
        invoke(source, monkeypatch, response={"index": None})["reason"]
        == "index_unavailable"
    )


def test_moving_head_is_not_ready(source, monkeypatch):
    from kit_local import readiness

    values = iter(["old", "new"])
    monkeypatch.setattr(readiness, "head", lambda _: next(values))
    assert invoke(source, monkeypatch)["reason"] == "index_stale"


@pytest.mark.parametrize(
    "system,key",
    [
        ("Windows", "ProgramFiles"),
        ("Windows", "PROGRAMFILES"),
        ("Darwin", "ProgramFiles"),
    ],
)
def test_compose_filter_keeps_only_windows_install_directory(monkeypatch, system, key):
    monkeypatch.setattr(pc.platform, "system", lambda: system)
    monkeypatch.setenv(key, r"C:\Program Files")
    monkeypatch.setenv("UNRELATED_TEST_VALUE", "private")
    monkeypatch.setenv("DOCKER_CONTEXT", "desktop-linux")
    endpoint = "npipe:////./pipe/dockerDesktopLinuxEngine"
    monkeypatch.setattr(pc, "local_endpoint", lambda: endpoint)

    def run(cmd, **kw):
        env = {k.upper(): v for k, v in kw["env"].items()}
        assert cmd[1:3] == ["--host", endpoint]
        assert ("PROGRAMFILES" in env) == (system == "Windows")
        assert "UNRELATED_TEST_VALUE" not in env and "DOCKER_CONTEXT" not in env
        if system == "Windows":
            assert env["PROGRAMFILES"] == r"C:\Program Files"
        return SimpleNamespace(stdout="5.7.0")

    monkeypatch.setattr(pc, "run", run)
    pc.docker(["compose", "version", "--short"])


def test_missing_compose_is_actionable(monkeypatch):
    monkeypatch.setattr(pc, "local_endpoint", lambda: "unix:///var/run/docker.sock")

    def fake(cmd, **kw):
        if "compose" in cmd:
            raise Blocked(kw["reason"])
        return SimpleNamespace(stdout="29.9.3")

    monkeypatch.setattr(pc, "run", fake)
    with pytest.raises(Blocked, match="Docker Compose"):
        pc.engine()


def test_skipped_validation_is_not_a_test_failure():
    with pytest.raises(ci_journey.JourneyFailure, match="index_timeout"):
        ci_journey.expect_test_failure({"validations": {}, "reason": "index_timeout"})
    with pytest.raises(ci_journey.JourneyFailure, match="validation_not_run"):
        ci_journey.expect_test_failure({"validations": {}})
    ci_journey.expect_test_failure(
        {"ready": False, "validations": {"test": {"ok": False}}}
    )


def test_index_timeout_surfaces_in_project_diagnostic(env, monkeypatch):
    from kit_local import readiness

    root = Path(env["root"]) / "api"
    (root / "kit.toml").write_text('[kit]\ntools=["codegraph"]\n')
    (root / ".codegraph").mkdir()
    monkeypatch.setattr(
        maintenance.doctor, "diagnose", lambda *a, **kw: {"checks": [], "ready": True}
    )
    monkeypatch.setattr(
        pc, "diagnose", lambda *a: {"tools": {}, "issues": [], "warnings": []}
    )
    monkeypatch.setattr(readiness, "executable", lambda _: "codegraph.cmd")

    def slow(*args, **kw):
        raise subprocess.TimeoutExpired("status", 30)

    monkeypatch.setattr(readiness, "run_status", slow)
    data = cli.diagnostic(env)
    assert data["reason"] == "index_timeout" and data["state"] == "bloqueado"
    assert "CodeGraph" in data["issues"][0] and "api" in data["issues"][0]


def test_start_blocked_before_tests_preserves_reason(env, monkeypatch, capsys):
    monkeypatch.setattr(
        stack,
        "plan",
        lambda *a, **kw: SimpleNamespace(authorize=lambda t: None, summary=dict),
    )
    monkeypatch.setattr(
        cli,
        "diagnostic",
        lambda *a: {
            "issues": ["api · CodeGraph indisponível"],
            "warnings": [],
            "tools": {},
            "reason": "index_timeout",
        },
    )

    def execute(e, action, **kwargs):
        assert action == "up"
        return {"ready": True, "ok": True}

    monkeypatch.setattr(runtime, "execute", execute)
    data = call(capsys, "start", "--validate", "--apply", code=1)
    assert (
        data["reason"] == "index_timeout"
        and not data["ready"]
        and data["validations"] == {}
    )
    assert experience.resume(env)["tests"] == "not_run"


@pytest.mark.parametrize(
    "payload,expected",
    [
        (b'{"reason":"index_timeout"}', "index_timeout"),
        (b'{"reason":"local path and credentials"}', "journey_failed"),
        (b"not json", "journey_failed"),
    ],
)
def test_compatibility_only_exports_fixed_reasons(monkeypatch, payload, expected):
    def run(argv, **kw):
        assert argv[-1] == "--index"
        return SimpleNamespace(returncode=1, stdout=payload)

    monkeypatch.setattr(ci_compatibility.subprocess, "run", run)
    assert ci_compatibility.run_journey(True) == {
        "result": "blocked",
        "reason": expected,
    }


def test_partial_checkpoint_includes_failure_before_docker(tmp_path):
    from runpy import run_path

    include = run_path(str(Path(__file__).resolve().parents[1] / "homologate.py"))[
        "include_partial"
    ]
    folder = tmp_path / "lab"
    folder.mkdir()
    summary = {"phase": "compatibility", "docker": {"status": "pending"}}
    path = folder / "resumo.json"
    path.write_text("{")
    include(summary, tmp_path)
    assert "compatibility" not in summary
    data = {
        "tests": {"passed": 361},
        "step": "journey",
        "journey": {"result": "blocked", "reason": "index_timeout"},
    }
    path.write_text(json.dumps(data))
    include(summary, tmp_path)
    assert (
        summary["docker"]["status"] == "pending"
        and summary["reason"] == "index_timeout"
    )
    assert summary["compatibility"] == data
