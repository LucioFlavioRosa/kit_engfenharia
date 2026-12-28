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
    plans = pc.dependencies(["git", "node"], apply=False)
    assert all("winget" in item["command"] for item in plans)
    assert all(not item["applied"] for item in plans)
