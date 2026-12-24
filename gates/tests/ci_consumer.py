"""Fixture do CI que executa a Action composta em outro repositório Git."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from helpers import commit, git, make_repo, write

CONFIG = """source = "src"
test_command = "node test.cjs"
coverage_report = "coverage.info"
duplication_format = "javascript"
"""
TEST = """const assert = require('node:assert/strict');
const { writeFileSync } = require('node:fs');
assert.equal(require('./src/answer.cjs')(), 42);
writeFileSync('coverage.info', 'SF:src/answer.cjs\\nDA:1,1\\nend_of_record\\n');
"""
SCENARIOS = {"success": 0, "violation": 1, "configuration": 2}


def prepare(folder: Path, scenario: str) -> None:
    folder.mkdir()
    repo = make_repo(folder, {
        "quality-gates.toml": CONFIG, "src/answer.cjs": "module.exports = () => 42;\n",
        "test.cjs": TEST, ".gitignore": "coverage.info\n",
    })
    base = os.environ.get("GITHUB_BASE_REF") or "main"
    git(repo, "update-ref", f"refs/remotes/origin/{base}", "HEAD")
    write(repo, "README.md", "Projeto consumidor de teste.\n")
    if scenario == "violation":
        write(repo, "src/answer.cjs", "module.exports = () => 0;\n")
    if scenario == "configuration":
        write(repo, "quality-gates.toml", 'source = [\n')
    commit(repo, scenario)


def verify(path: Path, scenario: str, outcome: str) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    expected = SCENARIOS[scenario]
    assert data["schema_version"] == 1, data
    assert "ai_review" not in data, data
    assert data["exit_code"] == expected, data
    assert outcome == ("failure" if expected else "success"), outcome
    assert data["head_sha"], data
    gates = {item["gate"]: item["status"] for item in data["gates"]}
    if scenario == "success":
        assert gates == dict.fromkeys(("testes", "duplicacao", "complexidade", "dependencias"),
                                      "PASSOU"), gates
    elif scenario == "violation":
        assert gates.get("testes") == "FALHOU", gates
    else:
        assert data["error"]["kind"] == "configuracao", data


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("action", choices=("prepare", "verify"))
    cli.add_argument("path", type=Path)
    cli.add_argument("scenario", choices=SCENARIOS)
    cli.add_argument("--outcome", choices=("success", "failure"))
    args = cli.parse_args()
    if args.action == "prepare":
        prepare(args.path, args.scenario)
    else:
        verify(args.path, args.scenario, args.outcome)
