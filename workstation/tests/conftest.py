import subprocess

import pytest
from kit_local.projects import register, select


@pytest.fixture
def source(tmp_path, monkeypatch):
    monkeypatch.setenv("KIT_HOME", str(tmp_path / "privado"))
    origin = tmp_path / "Cópia fonte"
    origin.mkdir()
    (origin / "app").mkdir()
    (origin / "app/x.py").write_text("value=42")
    (origin / "tests").mkdir()
    (origin / "tests/test_x.py").write_text("def test_it(): assert True")
    for cmd in [
        ["init", "-qb", "main"],
        ["add", "."],
        [
            "-c",
            "user.name=test",
            "-c",
            "user.email=qa@example.invalid",
            "commit",
            "-qm",
            "init",
        ],
    ]:
        subprocess.run(["git", *cmd], cwd=origin, check=True)
    return origin


@pytest.fixture
def env(source):
    register(
        "loja",
        source.parent / "Cliente",
        ["api=" + str(source)],
        local=True,
        apply=True,
    )
    return select("loja")
