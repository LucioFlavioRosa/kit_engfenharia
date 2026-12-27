"""Experiência unificada e atualização de pacotes sem credenciais."""

import json
from zipfile import ZipFile

import pytest
from helpers import commit, make_repo, write
from quality_gates.adoption.commands import dispatch
from quality_gates.common import git
from quality_gates.report import Report
from quality_gates.review_cli import CLI


@pytest.fixture
def app(tmp_path, monkeypatch):
    root = make_repo(
        tmp_path,
        {"app/cart.py": "def total(n): return n + 1\n", "tests/test_cart.py": "pass"},
    )
    monkeypatch.chdir(root)
    assert dispatch("init", ["--with-review", "--tier", "completo"]) == 0
    commit(root, "ativação")
    base = git("rev-parse", "HEAD").strip()
    write(root, "app/cart.py", "def total(n): return n + 2\n")
    commit(root, "mudança")
    Report(
        base=base, commit=git("rev-parse", "HEAD").strip(), worktree_dirty=False
    ).write(tmp_path / "in", 0)
    (tmp_path / "spec").write_text("Somar uma unidade")
    return root


@pytest.mark.parametrize(
    ("author", "reviewer"), [("claude", "codex"), ("codex", "claude")]
)
def test_pair(app, monkeypatch, capsys, author, reviewer):
    seen = []

    def simulate(self, *_):
        seen.append(self.provider)
        return {"check": "ok", "findings": []}

    monkeypatch.setattr(CLI, "__call__", simulate)
    args = ["../in", "--author", author, "--risk", "critical", "--spec", "../spec"]
    capsys.readouterr()
    assert dispatch("review", args) == 0
    plan = json.loads(capsys.readouterr().out)
    assert plan["reviewer"] == reviewer and not seen
    assert dispatch("review", args + ["--run", "--sample", "--output", "../out"]) == 0
    assert seen == [reviewer] * plan["selection"]["planned_calls"]
    assert seen
    assert dispatch("review", args + ["--run", "--output", "../out"]) == 2


def test_offline_calibration(app, monkeypatch, capsys):
    monkeypatch.setattr(CLI, "__call__", lambda *_: pytest.fail("não chamar IA"))
    capsys.readouterr()
    assert dispatch("calibrate", ["--split", "holdout"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["cases"] == 27 and len(data["modules"]) == 9


def test_update_old_skills_preserving_customizations(app, monkeypatch):
    from quality_gates.adoption import data

    assets = data.assets()
    key = "entrega/SKILL.md"
    changed = app / ".agents" / "skills" / key
    changed.write_text("Conteúdo local.")
    sibling = app / ".claude" / "skills" / key
    previous = sibling.read_bytes()
    assets["skills"][key] += "\nNova versão.\n"
    monkeypatch.setattr(data, "assets", lambda: assets)
    assert dispatch("update", ["--dry-run"]) == 0 and sibling.read_bytes() == previous
    assert dispatch("update", []) == 0
    assert (
        sibling.read_text() == assets["skills"][key]
        and changed.read_text() == "Conteúdo local."
    )
    assert dispatch("update", []) == 0 and changed.read_text() == "Conteúdo local."


def test_bogus_wheel_never_installs(app, tmp_path, monkeypatch):
    path = tmp_path / "wrong.whl"
    with ZipFile(path, "w") as wheel:
        wheel.writestr("foreign.py", "")
    before = (app / ".quality-kit.json").read_bytes()
    assert dispatch("update", ["--wheel", str(path)]) == 2
    assert before == (app / ".quality-kit.json").read_bytes()


def test_calibration_is_separate(app, capsys):
    path = app / ".quality-kit.json"
    info = json.loads(path.read_text())
    info["tier"] = "essencial"
    path.write_text(json.dumps(info))
    assert dispatch("calibrate", []) == 2
    assert (
        dispatch(
            "review",
            ["../in", "--author", "codex", "--spec", "../spec", "--risk", "critical"],
        )
        == 2
    )
