import os

import pytest
from kit_local import maintenance, projects
from kit_local import validation as v
from kit_local.core import Blocked


def test_compare_requires_same_clean_commit_and_no_skips():
    report = {
        "schema_version": 1,
        "kit_version": v.VERSION,
        "profile": "python",
        "base_sha": "a" * 40,
        "head_sha": "b" * 40,
        "worktree_dirty": False,
        "exit_code": 0,
        "gates": [{"gate": "lint", "status": "OK"}],
        "error": None,
    }
    assert v.compare(report, report)["ok"]
    for change in (
        {"base_sha": "1" * 40},
        {"worktree_dirty": True},
        {"exit_code": 1},
        {"head_sha": "2" * 40},
        {"gates": []},
        {"gates": [{"gate": "lint", "status": "NAO_EXECUTADO"}]},
    ):
        altered = {**report, **change}
        assert not v.compare(report, altered)["ok"]
    assert not v.compare({**report, "exit_code": 1}, {**report, "exit_code": 1})["ok"]


def test_gate_checkout_does_not_copy_credentials(env, tmp_path):
    root = projects.verified(env)["api"]
    (root / "example.py").write_text("a=1")
    (root / ".env").write_text("not a real password")
    with pytest.raises(Blocked):
        v.snapshot(root, tmp_path / "temporary")
    (root / ".env").unlink()
    (root / ".gitignore").write_text(".env\n")
    (root / ".env").write_text("not a real password")
    v.snapshot(root, tmp_path / "copy")
    assert not (tmp_path / "copy/.env").exists()
    assert not (tmp_path / "copy/.git/objects/info/alternates").exists()
    assert (tmp_path / "copy/example.py").read_text() == "a=1"
    assert (tmp_path / "copy/app/x.py").read_text() == "value=42"


@pytest.mark.skipif(
    not os.getenv("KIT_TEST_IMAGE"), reason="Imagem de gates local necessária"
)
def test_container_gates(env):
    root = projects.verified(env)["api"]
    (root / "kit.toml").write_text('[kit]\nforbid="app.domain:app.ui"\n')
    (root / "app/__init__.py").touch()
    (root / "app/domain.py").write_text("def total(n):\n    return n * 2\n")
    (root / "app/ui.py").write_text(
        "from .domain import total\n\ndef label(n):\n    return str(total(n))\n"
    )
    (root / "tests/test_x.py").write_text(
        "from app.ui import label\n\ndef test_total():\n    assert label(7) == '14'\n"
    )
    maintenance.configure(env, "api", apply=True)
    projects.git(root, "add", ".")
    projects.git(
        root,
        "-c",
        "user.email=test@example.invalid",
        "-c",
        "user.name=qa",
        "commit",
        "-qm",
        "base",
    )
    base = projects.describe(root)["commit"]
    (root / "app/domain.py").write_text("def total(n):\n    return 2 * n\n")
    projects.git(root, "add", "app/domain.py")
    projects.git(
        root,
        "-c",
        "user.email=test@example.invalid",
        "-c",
        "user.name=qa",
        "commit",
        "-qm",
        "change",
    )
    before = projects.describe(root)
    good = v.isolated(root, base, os.getenv("KIT_TEST_IMAGE"))
    assert good["exit_code"] == 0 and len(good["gates"]) >= 6, good
    assert v.compare(good, good)["ok"], (
        v.compare(good, good),
        [r["status"] for r in good["gates"]],
    )
    assert projects.describe(root) == before
    host_checkout = root.parent / "host-copy"
    v.snapshot(root, host_checkout)
    on_host = v.host(host_checkout, base)
    assert v.compare(good, on_host)["ok"], (v.compare(good, on_host), on_host["error"])
    assert projects.describe(root) == before
    (root / "app/domain.py").write_text("def total(n):\n    return 3 * n\n")
    bad = v.isolated(root, base, os.getenv("KIT_TEST_IMAGE"))
    assert bad["exit_code"] != 0 and any(
        item["status"] == "FALHOU" for item in bad["gates"]
    )
    assert "3 * n" in (root / "app/domain.py").read_text()
