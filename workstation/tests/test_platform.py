from types import SimpleNamespace

import pytest
from kit_local import platform_check as pc
from kit_local.core import Blocked


@pytest.mark.parametrize(
    "target",
    [
        "tcp://127.0.0.1:2375",
        "ssh://remote",
        "unix:///tmp/untrusted",
        "npipe:////server/docker",
    ],
)
def test_remote_docker_never_called(monkeypatch, target):
    monkeypatch.setenv("DOCKER_HOST", target)
    monkeypatch.setattr(pc, "run", lambda *a, **kw: pytest.fail("chamada remota"))
    with pytest.raises(Blocked):
        pc.local_endpoint()


def test_context(monkeypatch):
    monkeypatch.delenv("DOCKER_HOST", raising=False)
    calls = []

    def check(argv, **kwargs):
        calls.append(argv)
        return SimpleNamespace(stdout="ssh://external")

    monkeypatch.setattr(pc, "run", check)
    with pytest.raises(Blocked):
        pc.local_endpoint()
    assert len(calls) == 1 and "inspect" in calls[0]


def test_detection_no_install(monkeypatch, tmp_path):
    monkeypatch.setenv("KIT_HOME", str(tmp_path / "state"))
    monkeypatch.setattr(pc, "locate", lambda *_: None)
    r = pc.diagnose("docker")
    assert r["state"] == "bloqueado" and not (tmp_path / "state").exists()
    assert pc.diagnose("native")["state"] == "bloqueado"


def test_optional_tools_dont_say_ready(monkeypatch, tmp_path):
    monkeypatch.setenv("KIT_HOME", str(tmp_path / "private"))
    monkeypatch.setattr(pc, "locate", lambda key: "/test" if key == "git" else None)
    monkeypatch.setattr(pc, "probe", lambda *args: "git version 2.45.0")
    assert pc.diagnose("native")["state"] == "parcial"


def test_no_global_change_by_default(monkeypatch):
    monkeypatch.setattr(pc, "run", lambda *a, **kw: pytest.fail("alteração indevida"))
    monkeypatch.setattr(pc.platform, "system", lambda: "Windows")
    monkeypatch.setattr(pc, "locate", lambda key: None)
    plans = pc.dependencies(["git", "node"], apply=False)
    assert "winget" in plans[0]["command"] and "node-portable" in plans[1]["command"]
    assert all(not item["applied"] for item in plans)


def test_auto_dependencies_are_limited_to_runtime(monkeypatch):
    monkeypatch.setattr(
        pc,
        "software",
        lambda key: {
            "git": "2.50.1",
            "node": "22.4.0",
            "npx": "10.0.0",
            "npm": "10.0.0",
        }.get(key),
    )
    assert pc.missing("native") == []
    assert pc.missing("docker") == ["docker"]
    assert pc.missing("hybrid", index=True) == ["docker", "codegraph"]


def test_abort_dependency_and_resume(monkeypatch):
    monkeypatch.setattr(pc.platform, "system", lambda: "Windows")
    seen = []

    def run(cmd, **kw):
        if "Git.Git" in cmd:
            seen.append("git")
        elif len(seen) == 1:
            seen.append("refused")
            raise Blocked("permission")
        else:
            seen.append("docker")

    monkeypatch.setattr(pc, "run", run)
    monkeypatch.setattr(pc, "locate", lambda key: None)
    monkeypatch.setattr(pc, "software", lambda key: "22.10.3" if key in seen else None)
    with pytest.raises(Blocked):
        pc.dependencies(["git", "docker"], apply=True)
    rows = pc.dependencies(["git", "docker"], apply=True)
    assert seen == ["git", "refused", "docker"]
    assert all(row["verified"] for row in rows)


def test_existing_npm_is_used_only_for_private_tools(monkeypatch, tmp_path):
    monkeypatch.setenv("KIT_HOME", str(tmp_path / "private"))
    monkeypatch.setattr(pc, "locate", lambda key: "npm" if key == "npm" else None)
    cmd = pc.dependency_command("node")
    assert cmd[0] == "node-portable" and "22.24.0" in cmd[1] and len(cmd[-1]) == 64
