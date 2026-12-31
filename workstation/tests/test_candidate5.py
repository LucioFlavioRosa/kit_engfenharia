"""Critérios de aceitação do ambiente da RC5."""

import pytest

from kit_local import probes, platform_check, integration
from kit_local.core import Blocked


def test_runtime_is_private_and_validated(tmp_path, monkeypatch):
    from kit_local import private_node as node

    monkeypatch.setenv("KIT_HOME", str(tmp_path / "João"))
    monkeypatch.setattr(
        node, "download", lambda uri, target: target.write_bytes(b"corrupted")
    )
    with pytest.raises(Blocked, match="SHA-256"):
        node.install()
    assert not node.bin_dir().exists()


def test_runtime_reuse(tmp_path, monkeypatch):
    from kit_local import private_node as node

    monkeypatch.setenv("KIT_HOME", str(tmp_path))
    monkeypatch.setattr(platform_check, "usable", lambda tool: True)
    monkeypatch.setattr(node, "download", lambda *a: pytest.fail("download indevido"))
    platform_check.ensure_node()


def test_preparation_plan_requires_explicit_permission():
    row = {"project": "front", "service": "web", "port": 80}
    with pytest.raises(Blocked):
        probes.validate({"browser": {**row, "provision": 1}}, {"front": "x"})
    assert probes.validate({"browser": {**row, "provision": True}}, {"front": "x"})


def test_runner_needs_lock_and_permission(tmp_path, monkeypatch):
    (tmp_path / "playwright.config.js").touch()
    monkeypatch.setattr(
        probes, "run", lambda *a, **kw: pytest.fail("download não autorizado")
    )
    target = {"project": "web", "service": "app", "port": 80}
    services = {"app": {"ports": {"80": "8101"}, "state": "running"}}
    assert (
        probes.browser(target, services, {"web": tmp_path})["status"]
        == "missing_runner"
    )
    assert (
        probes.browser({**target, "provision": True}, services, {"web": tmp_path})[
            "status"
        ]
        == "missing_lock"
    )


def test_forbid_nonregistry_dependencies():
    from kit_local.browser_setup import allowed

    item = {
        "resolved": "https://registry.npmjs.org/example/-/example-1.0.0.tgz",
        "integrity": "sha512-abc",
    }
    assert allowed(item)
    for change in (
        {"resolved": "file:../../pkg"},
        {"resolved": "https://registry.npmjs.org.other.invalid/a"},
        {"integrity": ""},
        {"link": True},
    ):
        assert not allowed({**item, **change})


def test_worker_limits():
    assert integration.budget(2, 8 * 1024**3, 4) == 1
    assert integration.budget(12, 6 * 1024**3, 4) == 3


def test_lock_comparison_accepts_only_git_newlines():
    from kit_local.browser_setup import same_lock

    original = b'{\r\n  "version": "1"\r\n}\r\n'
    lf = original.replace(b"\r\n", b"\n")
    assert same_lock(original, lf) and same_lock(original, original)
    assert not same_lock(original, lf.replace(b"1", b"2"))
    assert not same_lock(original, lf + b" ")
