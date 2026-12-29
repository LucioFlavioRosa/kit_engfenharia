from pathlib import Path

import pytest
from kit_local import maintenance as m
from kit_local.core import Blocked


def test_preview_install_idempotent_and_rollback(env):
    repo = Path(env["root"]) / "api"
    (repo / "AGENTS.md").write_text("original")
    before = inventory(repo)
    preview = m.configure(env, "api")
    assert not preview["applied"] and inventory(repo) == before
    first = m.configure(env, "api", apply=True)
    assert first["applied"] and (repo / ".agents/skills/entrega/SKILL.md").exists()
    assert not m.configure(env, "api", apply=True)["applied"]
    assert m.undo(env, "api", apply=False)["changes"]
    assert inventory(repo) != before
    m.undo(env, "api", apply=True)
    assert inventory(repo) == before


def inventory(repo):
    return {
        str(p.relative_to(repo)): p.read_bytes()
        for p in repo.rglob("*")
        if p.is_file() and ".git" not in p.parts
    }


def test_repair_missing_preserve_custom(env):
    m.configure(env, "api", apply=True)
    repo = Path(env["root"]) / "api"
    custom = repo / ".agents/skills/entrega/SKILL.md"
    custom.write_text("my rules")
    missing = repo / ".claude/skills/tdd/SKILL.md"
    missing.unlink()
    data = m.configure(env, "api", apply=True, action="repair")
    assert missing.exists() and custom.read_text() == "my rules"
    assert any("entrega/SKILL.md" in k for k in data["preserved"])
    with pytest.raises(Blocked):
        m.undo(env, "api", apply=True, all_changes=True)
    assert custom.read_text() == "my rules" and missing.exists()


def test_interrupted_change_can_recover(env, monkeypatch):
    def fail(self):
        k = next(iter(self.edits))
        (self.root / k).write_bytes(self.edits[k][1])
        raise RuntimeError("power lost")

    monkeypatch.setattr(m.install.Plan, "apply", fail)
    with pytest.raises(RuntimeError):
        m.configure(env, "api", apply=True)
    with pytest.raises(Blocked):
        m.configure(env, "api", apply=True)
    m.undo(env, "api", apply=True)
    assert not (Path(env["root"]) / "api/quality-gates.toml").exists()


def test_unsafe_metadata_paths_blocked(tmp_path):
    with pytest.raises(Blocked):
        m.managed(tmp_path, "../secret")
    with pytest.raises(Blocked):
        m.managed(tmp_path, ".git/config")


def test_pin_blocks_change(env):
    repo = Path(env["root"]) / "api"
    (repo / "kit.toml").write_text('[kit]\nversion="9.9.9"\n')
    with pytest.raises(Blocked):
        m.configure(env, "api", apply=True)
    assert not (repo / ".quality-kit.json").exists()


def test_update_respects_project_profile_and_approved_ci(env):
    root = Path(env["root"]) / "api"
    (root / "requirements.txt").write_text("# example")
    (root / "kit.toml").write_text(
        '[kit]\nci="github"\nref="v2"\ntier="completo"\nagent="both"\nreview=true\n'
    )
    first = m.configure(env, "api", apply=True)
    assert first["tier"] == "completo"
    assert (root / ".github/workflows/quality-gates.yml").exists()
    assert "[cross_review]" in (root / "quality-gates.toml").read_text()
    assert not m.configure(env, "api", action="update", apply=True)["applied"]
    assert not m.configure(env, "api", action="repair", apply=True)["applied"]


def test_wrong_tier_cannot_update_silently(env):
    root = Path(env["root"]) / "api"
    (root / "kit.toml").write_text('[kit]\ntier="essencial"')
    m.configure(env, "api", apply=True)
    (root / "kit.toml").write_text('[kit]\ntier="recomendado"')
    with pytest.raises(Blocked):
        m.configure(env, "api", action="update", apply=True)
    m.configure(env, "api", action="install", apply=True)
    assert m.state(root)["tier"] == "recomendado"
