import subprocess

import pytest
from kit_local import projects as p
from kit_local.core import Blocked, home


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


@pytest.mark.parametrize(
    "url",
    [
        "https://me:pass@github.com/team/a",
        "http://github.com/abc/def",
        "https://github.com/org/a?token=123",
        "-c",
        "file:///tmp/a",
        "ssh://u@bad.host/org/a",
        "../repo",
        "https://github.com/org/../x",
    ],
)
def test_reject_bad_url(url):
    with pytest.raises(Blocked):
        p.origin(url)


@pytest.mark.parametrize(
    "url",
    [
        "git@github.com:org/project.git",
        "https://github.com/org/project.git",
        "https://dev.azure.com/org/Meu%20Projeto/_git/api",
        "git@ssh.dev.azure.com:v3/org/Proj/api",
    ],
)
def test_git_providers(url):
    assert p.origin(url) == url


def test_resume(source):
    dest = source.parent / "Cliente á"
    missing = source.parent / "indisponivel"
    repos = ["api=" + str(source), "ui=" + str(missing)]
    preview = p.register("loja", dest, repos, local=True)
    assert not home().exists() and not dest.exists()
    assert preview["planned"] == ["api", "ui"]
    first = p.register("loja", dest, repos, local=True, apply=True)
    assert first["blocked"] == ["ui"] and (dest / "api/app/x.py").exists()
    changed = dest / "api/app/x.py"
    changed.write_text("custom")
    subprocess.run(["git", "clone", "-q", str(source), str(missing)], check=True)
    done = p.register("loja", dest, repos, local=True, apply=True)
    assert not done["blocked"] and changed.read_text() == "custom"
    assert p.select(None)["client"] == "loja"
    assert p.describe(dest / "api")["dirty"]
    with pytest.raises(Blocked):
        p.register("outro", dest, repos, local=True, apply=True)
    with pytest.raises(Blocked):
        p.register("loja", dest, ["api=" + str(missing)], local=True, apply=True)


def test_no_autoselection_when_ambiguous(source):
    for key in ("um", "dois"):
        p.register(
            key, source.parent / key, ["app=" + str(source)], local=True, apply=True
        )
    with pytest.raises(Blocked):
        p.select(None)
    p.activate("dois")
    assert p.select(None)["client"] == "dois"
    with pytest.raises(Blocked):
        p.select("prod")


def test_foreign_clone_and_dirty_state(source):
    dest = source.parent / "dest"
    (dest / "api").mkdir(parents=True)
    note = dest / "api/salvar"
    note.write_text("keep")
    r = p.register("loja", dest, ["api=" + str(source)], apply=True, local=True)
    assert r["blocked"] == ["api"] and note.read_text() == "keep"
    assert not (dest / "api/.git").exists()
