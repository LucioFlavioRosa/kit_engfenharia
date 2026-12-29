import importlib.util
from pathlib import Path

import pytest


def bootstrap():
    spec = importlib.util.spec_from_file_location(
        "setup_kit", Path(__file__).parents[1] / "bootstrap.py"
    )
    b = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(b)
    return b


def test_install_updates_and_removal(monkeypatch, tmp_path):
    b = bootstrap()
    user = tmp_path / "Lúcio Pessoa Local"
    root = user / ".kit-engenharia"
    monkeypatch.delenv("KIT_HOME", raising=False)
    monkeypatch.setattr(b.Path, "home", lambda: user)
    custom = user / ".claude/skills/kit-ambiente/SKILL.md"
    custom.parent.mkdir(parents=True)
    custom.write_text("custom")
    monkeypatch.setattr(b, "build", lambda d, w: d.mkdir(parents=True))
    monkeypatch.setattr(b, "validate", lambda d: True)
    monkeypatch.setattr(b, "fingerprint", lambda w: "a" * 24)
    assert b.manage("install", False, None)["preview"] and not root.exists()
    b.manage("install", True, None)
    assert (root / "current").read_text() == "a" * 24
    b.manage("install", True, None)
    assert len(list((root / "versions").iterdir())) == 1
    assert custom.read_text() == "custom"
    monkeypatch.setattr(b, "fingerprint", lambda w: "b" * 24)
    b.manage("install", True, None)
    assert (root / "current").read_text() == "b" * 24
    b.manage("rollback", True, None)
    assert (root / "current").read_text() == "a" * 24
    b.manage("uninstall", True, None)
    assert custom.read_text() == "custom"
    assert not (user / ".agents/skills/kit-ambiente/SKILL.md").exists()
    assert not (root / "current").exists()


def test_foreign_launcher(monkeypatch, tmp_path):
    b = bootstrap()
    monkeypatch.setenv("KIT_HOME", str(tmp_path / "root"))
    monkeypatch.setattr(b.Path, "home", lambda: tmp_path)
    cmd = b.launcher()
    cmd.parent.mkdir(parents=True)
    cmd.write_text("user-owned")
    with pytest.raises(ValueError):
        b.manage("install", True, None)
    assert cmd.read_text() == "user-owned"


def test_damaged_bundle(monkeypatch, tmp_path):
    b = bootstrap()
    wheels = tmp_path / "wheels"
    wheels.mkdir()
    (wheels / "quality_gates.whl").write_bytes(b"bad")
    (wheels / "sha256.json").write_text('{"quality_gates.whl":"no"}')
    with pytest.raises(ValueError):
        b.fingerprint(wheels)


def test_restore_exact_skill_version(monkeypatch, tmp_path):
    b = bootstrap()
    user = tmp_path / "Área de teste"
    monkeypatch.setattr(b, "SOURCE", tmp_path)
    skill = tmp_path / "workstation/kit_local/SKILL.md"
    skill.parent.mkdir(parents=True)
    monkeypatch.setattr(b, "build", lambda d, w: d.mkdir(parents=True))
    monkeypatch.setattr(b, "validate", lambda d: True)
    for version in ["a", "b"]:
        monkeypatch.setattr(b, "fingerprint", lambda w, v=version: v * 24)
        skill.write_text(version)
        b.manage("install", True, None, prefix=user)
    b.manage("rollback", True, None, prefix=user)
    assert (user / ".agents/skills/kit-ambiente/SKILL.md").read_text() == "a"
    assert ("%~dp0" if b.WIN else str(user)) in b.launcher(user).read_text()
    assert (user / ".kit-engenharia/current").read_text() == "a" * 24


def test_windows_user_path_is_independent_of_console_codepage(monkeypatch, tmp_path):
    b = bootstrap()
    monkeypatch.setattr(b, "WIN", True)
    user = tmp_path / "João Á"
    folder = user / ".kit-engenharia/versions" / ("b" * 24)
    cmd = b.files_for(folder, user)[b.launcher(user)]
    assert cmd.isascii() and b"%~dp0" in cmd and b"Scripts\\python.exe" in cmd
    assert b"DisableDelayedExpansion" in cmd
