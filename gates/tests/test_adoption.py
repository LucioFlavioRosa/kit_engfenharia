"""Contratos de adoção em consumidores Git temporários."""

import json
import os
import subprocess
import sys
import tomllib

import pytest
from helpers import GATES_DIR, make_repo, write


def invoke(repo, *args, code=0):
    env = {**os.environ, "PYTHONPATH": str(GATES_DIR)}
    proc = subprocess.run(
        [sys.executable, "-m", "quality_gates.cli", *args],
        cwd=repo,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )
    assert proc.returncode == code, proc.stdout + proc.stderr
    return proc.stdout + proc.stderr


@pytest.fixture
def project(tmp_path):
    return make_repo(
        tmp_path,
        {
            "app/__init__.py": "",
            "app/orders.py": "x = 1",
            "tests/test_orders.py": "def test_it(): assert True",
            "pyproject.toml": '[tool.importlinter]\nroot_package="app"\n[[tool.importlinter.contracts]]\nname="limite"\ntype="forbidden"\nsource_modules=["app.orders"]\nforbidden_modules=["app.products"]\n',
        },
    )


def tree(repo):
    return {
        p.relative_to(repo).as_posix(): p.read_bytes()
        for p in repo.rglob("*")
        if ".git" not in p.parts and p.is_file()
    }


def test_first_run(project):
    old = tree(project)
    data = json.loads(invoke(project, "init", "--dry-run", "--json"))
    assert tree(project) == old and data["language"] == "python"
    assert data["tier"] == "recomendado"
    invoke(project, "init")
    cfg = tomllib.loads((project / "quality-gates.toml").read_text())
    assert cfg["profile"] == "python" and cfg["source"] == "app"
    assert "cross_review" not in cfg
    now = tree(project)
    assert now["CLAUDE.md"].count(b"@AGENTS.md") == 1
    assert (
        now[".agents/skills/entrega/SKILL.md"] == now[".claude/skills/entrega/SKILL.md"]
    )
    assert ".agents/skills/_mattpocock/LICENSE" in now
    assert (
        "codegraph" in tomllib.loads(now[".codex/config.toml"].decode())["mcp_servers"]
    )
    assert "jscpd" in json.loads(now[".mcp.json"])["mcpServers"]
    invoke(project, "init")
    assert now == tree(project)


def test_existing_policy_and_agent_files(project):
    write(project, "quality-gates.toml", 'profile="python"\ndiff_coverage_min=97\n')
    write(project, ".mcp.json", '{"mcpServers":{"own":{}}}')
    write(project, ".codex/config.toml", 'model="my-model"\n')
    write(project, "AGENTS.md", "Regras locais\n")
    write(project, ".claude/skills/tdd/SKILL.md", "Conteúdo local.")
    old = tree(project)
    info = json.loads(invoke(project, "init", "--json"))
    assert ".claude/skills/tdd/SKILL.md" in info["preserved"]
    assert all(tree(project)[k] == v for k, v in old.items())
    assert not (project / ".claude/skills/tdd/mocking.md").exists()


@pytest.mark.parametrize("tier", ["essencial", "recomendado", "completo"])
def test_tiers(project, tier):
    args = ["init", "--tier", tier, "--agent", "codex"]
    if tier != "essencial":
        args.append("--with-review")
    invoke(project, *args)
    assert not (project / ".claude").exists() and not (project / ".mcp.json").exists()
    assert (project / ".agents/skills/entrega").exists() == (tier != "essencial")
    config = tomllib.loads((project / "quality-gates.toml").read_text())
    if tier != "essencial":
        assert len(config["cross_review"]["auto_specialists"]) == 9
    doctor = json.loads(invoke(project, "doctor", "--json"))
    assert doctor["tier"] == tier and doctor["ready"]
    assert doctor["capabilities"]["calibration"] == (tier == "completo")


def test_invalid_options_are_atomic(project):
    old = tree(project)
    for args in [
        ("--source", "../outside"),
        ("--tier", "essencial", "--with-review"),
        ("--ci", "github"),
        ("--forbid", "broken"),
    ]:
        invoke(project, "init", *args, code=2)
        assert old == tree(project)


def test_missing_or_invalid_policy(project):
    for cfg in (None, "profile=[", "profile=42", 'profile="future"'):
        if cfg:
            write(project, "quality-gates.toml", cfg)
        old = tree(project)
        data = json.loads(invoke(project, "doctor", "--json", code=2))
        assert not data["ready"] and tree(project) == old
        if cfg:
            invoke(project, "init", code=2)
        assert tree(project) == old


def test_typescript(tmp_path):
    repo = make_repo(
        tmp_path,
        {
            "src/main.ts": "export const x=1",
            "package.json": '{"scripts":{"test:coverage":"vitest run --coverage"}}',
        },
    )
    invoke(
        repo,
        "init",
        "--tier",
        "essencial",
        "--forbid",
        "src/domain:src/ui",
        "--ci",
        "github",
        "--ref",
        "a" * 40,
    )
    assert (
        tomllib.loads((repo / "quality-gates.toml").read_text())["profile"]
        == "typescript"
    )
    assert (repo / ".dependency-cruiser.json").exists()
    assert "@" + "a" * 40 in (repo / ".github/workflows/quality-gates.yml").read_text()
    assert "npm ci" in (repo / ".github/workflows/quality-gates.yml").read_text()


def test_symlink_outside_is_rejected(project, tmp_path):
    try:
        (project / ".agents").symlink_to(tmp_path, target_is_directory=True)
    except OSError as exc:
        if getattr(exc, "winerror", None) != 1314:
            raise
        pytest.skip("Esta conta Windows não pode criar links simbólicos.")
    invoke(project, "init", code=2)
    assert (
        not (tmp_path / "skills").exists()
        and not (project / "quality-gates.toml").exists()
    )


def test_drift_and_repair(project):
    invoke(project, "init")
    target = project / ".agents/skills/entrega/SKILL.md"
    other = project / ".claude/skills/rodada/SKILL.md"
    target.write_text("personalizado")
    other.unlink()
    old = tree(project)
    data = json.loads(invoke(project, "update", "--dry-run", "--json"))
    assert (
        tree(project) == old and ".agents/skills/entrega/SKILL.md" in data["preserved"]
    )
    invoke(project, "update")
    assert target.read_text() == "personalizado" and other.exists()
    new = tree(project)
    invoke(project, "update")
    assert new == tree(project)
    assert target.read_text() == "personalizado"


def test_no_unrequested_review(project):
    invoke(project, "init")
    invoke(
        project,
        "review",
        "absent",
        "--author",
        "codex",
        "--risk",
        "critical",
        "--spec",
        "AGENTS.md",
        "--run",
        "--output",
        "result",
        code=2,
    )
    assert not (project / "result").exists()


def test_doctor_missing_architecture(tmp_path):
    repo = make_repo(tmp_path, {"src/thing.py": "pass", "test/test_one.py": "pass"})
    invoke(repo, "init")
    data = json.loads(invoke(repo, "doctor", "--json", code=2))
    assert "architecture" in {c["id"] for c in data["checks"] if c["status"] == "error"}
    assert tomllib.loads((repo / "quality-gates.toml").read_text())["tests"] == "test"


def test_repeated_contract_and_azure(tmp_path):
    root = make_repo(
        tmp_path,
        {"app/service.py": "x = 1", "app/db.py": "x = 2", "requirements.txt": ""},
    )
    args = [
        "init",
        "--forbid",
        "app.service:app.db",
        "--ci",
        "azure",
        "--ref",
        "v1.0.0",
    ]
    invoke(root, *args)
    before = tree(root)
    invoke(root, *args)
    assert tree(root) == before
    assert "ref: refs/tags/v1.0.0" in (root / "azure-pipelines.yml").read_text()
    invoke(root, "init", "--forbid", "app.db:app.service", code=2)
    assert tree(root) == before


def test_mixed_project(project):
    write(project, "ui/main.ts", "x = 1")
    invoke(project, "init", code=2)
    invoke(project, "init", "--source", "app", "--language", "datascience")
    assert 'profile = "datascience"' in (project / "quality-gates.toml").read_text()


def test_index_preview_is_local(project):
    previous = tree(project)
    info = json.loads(invoke(project, "init", "--dry-run", "--json", "--index"))
    assert ".gitignore" in info["created"] and previous == tree(project)


def test_partial_write_rolled_back(project, monkeypatch):
    from pathlib import Path

    from quality_gates.adoption.files import Plan

    plan = Plan(project, {}, "essencial", "both")
    plan.propose("test1", "data")
    plan.propose("test2", "data")
    old = Path.open

    def opened(self, *args, **kwargs):
        if self.name == "test2":
            raise OSError("no access")
        return old(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", opened)
    with pytest.raises(OSError):
        plan.apply()
    assert not (project / "test1").exists()


def test_invalid_lock_outside_repo(project, tmp_path):
    (project / ".quality-kit.json").write_text("[]")
    invoke(project, "update", code=2)
    assert not (project / "quality-gates.toml").exists()


def test_doctor_detects_missing_dependency_even_with_tools_on_path(
    project, monkeypatch
):
    from importlib import metadata

    from quality_gates.adoption import doctor

    invoke(project, "init")
    original = metadata.version

    def missing(package):
        if package == "pytest-cov":
            raise metadata.PackageNotFoundError(package)
        return original(package)

    monkeypatch.setattr(metadata, "version", missing)
    result = doctor.diagnose(project, "origin/main")
    assert not result["ready"]
    assert any(
        c["id"] == "dependencies" and "pytest-cov" in c["message"]
        for c in result["checks"]
    )


def test_language_alias(tmp_path):
    root = make_repo(
        tmp_path,
        {"src/main.js": "let x = 1", "quality-gates.toml": 'profile="javascript"\n'},
    )
    assert json.loads(invoke(root, "init", "--json"))["language"] == "typescript"
    assert (root / "quality-gates.toml").read_text() == 'profile="javascript"\n'


@pytest.mark.parametrize("ref", ["v0", "v1.0.0", "v2", "v2.0.0"])
def test_ci_templates_use_the_requested_ref(project, ref):
    invoke(project, "init", "--ci", "github", "--ref", ref)
    invoke(project, "init", "--ci", "azure", "--ref", ref)
    github = (project / ".github/workflows/quality-gates.yml").read_text()
    azure = (project / "azure-pipelines.yml").read_text()
    assert f"quality-gates.yml@{ref}\n" in github
    assert f"ref: refs/tags/{ref}\n" in azure


@pytest.mark.parametrize("copies", [0, 2])
def test_ambiguous_ci_template_is_rejected(copies):
    from quality_gates.adoption.install import render_template

    templates = {"github-workflow.yml": "uses: kit/quality-gates.yml@v2\n" * copies}
    with pytest.raises(ValueError, match="única referência"):
        render_template(templates, True, "v2.0.0")
