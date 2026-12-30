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


def test_universal_bundle_picks_runtime_and_verifies_instructions(
    tmp_path, monkeypatch
):
    b = bootstrap()
    monkeypatch.setattr(b, "SOURCE", tmp_path)
    monkeypatch.setattr(b.platform, "machine", lambda: "AMD64")
    monkeypatch.setattr(b.platform, "system", lambda: "Windows")
    version = ".".join(map(str, b.sys.version_info[:2]))
    skill = tmp_path / "workstation/kit_local/SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_bytes(b"agent")
    (tmp_path / "plataformas.json").write_text(
        b.json.dumps(
            {
                "targets": [f"windows-x64-{version}"],
                "skill_sha256": b.hash_bytes(b"agent"),
            }
        )
    )
    with pytest.raises(ValueError):
        b.check_python()
    (tmp_path / "wheels").mkdir()
    b.check_python()
    skill.write_bytes(b"different")
    with pytest.raises(ValueError):
        b.check_python()
    skill.write_bytes(b"agent")
    monkeypatch.setattr(b.platform, "machine", lambda: "ARM64")
    with pytest.raises(ValueError):
        b.check_python()


def test_first_contact_instructions_agree():
    b = bootstrap()
    assert (b.SOURCE / "CLAUDE.md").read_bytes() == (
        b.SOURCE / "AGENTS.md"
    ).read_bytes()
    text = (b.SOURCE / "workstation/kit_local/SKILL.md").read_text(encoding="utf-8")
    for clue in (
        "kit connect",
        "kit prepare",
        "kit profile",
        "kit start",
        "kit finish",
        "--trust",
        "terminal",
    ):
        assert clue in text


def test_homologation_accepts_matching_universal_archive(tmp_path, monkeypatch):
    from runpy import run_path
    from zipfile import ZipFile

    b = bootstrap()
    extract = run_path(str(b.SOURCE / "workstation/homologate.py"))["extract"]
    monkeypatch.setattr(b.platform, "system", lambda: "Windows")
    monkeypatch.setattr(b.platform, "machine", lambda: "AMD64")
    version = ".".join(map(str, b.sys.version_info[:2]))
    archive = tmp_path / "kit.zip"
    manifest = {
        "targets": [f"windows-x64-{version}"],
        "skill_sha256": b.hash_bytes(b"agent"),
    }
    with ZipFile(archive, "w") as z:
        z.writestr("plataformas.json", b.json.dumps(manifest))
        z.writestr("workstation/kit_local/SKILL.md", b"agent")
        z.writestr("wheels/sha256.json", b.json.dumps({"a.whl": b.hash_bytes(b"a")}))
        z.writestr("wheels/a.whl", b"a")
    extract(archive, tmp_path)
    assert (tmp_path / "a.whl").read_bytes() == b"a"
    monkeypatch.setattr(b.platform, "machine", lambda: "arm64")
    with pytest.raises(ValueError):
        extract(archive, tmp_path)


def test_check_runtime_reports_wrong_version_or_broken_package(
    tmp_path, monkeypatch, capsys
):
    b = bootstrap()
    monkeypatch.setattr(b, "SOURCE", tmp_path)
    monkeypatch.setattr(b.sys, "argv", ["bootstrap.py", "--check-runtime", "any"])
    b.main()
    assert capsys.readouterr().out.strip() == "kit-runtime-ok"
    b.sys.argv[-1] = "3.99"
    with pytest.raises(SystemExit) as wrong:
        b.main()
    assert wrong.value.code == 10
    b.sys.argv[-1] = "any"
    (tmp_path / "plataformas.json").write_text("{")
    with pytest.raises(SystemExit) as invalid:
        b.main()
    assert invalid.value.code == 11
    assert "KIT_PACKAGE_INVALID" in capsys.readouterr().err
    assert not (tmp_path / ".kit-engenharia").exists()


def test_post_install_checks_do_not_wait_for_input(tmp_path, monkeypatch):
    b = bootstrap()
    python = b.interpreter(tmp_path)
    python.parent.mkdir()
    python.touch()
    calls = []

    def check(argv, **kwargs):
        assert kwargs["stdin"] == b.subprocess.DEVNULL
        assert 0 < kwargs["timeout"] <= 60
        calls.append(argv)
        return b.subprocess.CompletedProcess(argv, 0)

    monkeypatch.setattr(b.subprocess, "run", check)
    assert b.validate(tmp_path) and len(calls) == 3
