"""Aceitação fora do checkout com o wheel instalado pelo job package."""

from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path


def execute(root, *command):
    completed = subprocess.run(
        command, cwd=root, check=True, capture_output=True, text=True, encoding="utf-8"
    )
    return completed.stdout


def main():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        execute(root, "git", "init", "-q", "-b", "main")
        for path in ("app", "tests"):
            (root / path).mkdir()
        (root / "app/__init__.py").write_text("")
        (root / "app/domain.py").write_text("x = 1\n")
        (root / "app/ui.py").write_text("y = 2\n")
        (root / "tests/test_one.py").write_text("def test_one(): assert True\n")
        execute(root, "git", "add", ".")
        execute(
            root,
            "git",
            "-c",
            "user.email=pilot@example.invalid",
            "-c",
            "user.name=Pilot",
            "commit",
            "-qm",
            "base",
        )
        init = [
            "quality-gates",
            "init",
            "--tier",
            "completo",
            "--forbid",
            "app.domain:app.ui",
            "--json",
        ]
        result = json.loads(execute(root, *init, "--dry-run"))
        assert result["dry_run"] and not execute(root, "git", "status", "--porcelain")
        execute(root, *init)
        second = json.loads(execute(root, *init))
        assert not second["created"] and not second["updated"]
        for prefix in (".agents", ".claude"):
            assert (root / prefix / "skills/entrega/SKILL.md").is_file()
            assert (root / prefix / "skills/_mattpocock/LICENSE").is_file()
        report = json.loads(
            execute(root, "quality-gates", "doctor", "--base", "HEAD", "--json")
        )
        assert report["ready"]
        user_file = root / ".agents/skills/tdd/SKILL.md"
        user_file.write_text("custom")
        changes = json.loads(execute(root, "quality-gates", "update", "--json"))
        assert ".agents/skills/tdd/SKILL.md" in changes["preserved"]
        assert user_file.read_text() == "custom"
        result = json.loads(
            execute(root, "quality-gates", "calibrate", "--split", "holdout")
        )
        assert result["cases"] == 27 and len(result["modules"]) == 9
        print(
            "Instalação, licença, perfis, reexecução, atualização e calibração local verificadas."
        )


if __name__ == "__main__":
    main()
