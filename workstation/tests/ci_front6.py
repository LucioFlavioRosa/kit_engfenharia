"""Comprovar Vitest, cobertura e imagem travada em uma cópia descartável no Docker local."""

import argparse
import json
import subprocess
import time
from pathlib import Path

from kit_local import validation
from kit_local.core import workspace, run
from quality_gates import VERSION


def journey(folder, manager):
    repo = folder / "repo"
    web = repo / "frontend"
    (web / "src").mkdir(parents=True)
    (web / "tests").mkdir()
    cmd = "pnpm --dir frontend" if manager == "pnpm" else "npm --prefix frontend"
    (repo / "quality-gates.toml").write_text(
        f'profile = "typescript"\nproject_dir = "frontend"\nsource = "frontend/src"\n'
        f'test_command = "{cmd} run test:coverage"\ncoverage_report = "frontend/coverage/lcov.info"\n'
    )
    (repo / ".dependency-cruiser.cjs").write_text(
        "module.exports={forbidden:[{name:'no-cycles',severity:'error',from:{},to:{circular:true}}]};"
    )
    (repo / ".gitignore").write_text("node_modules/\ncoverage/\n")
    (web / "package.json").write_text(
        json.dumps(
            {
                "name": "kit-pilot",
                "private": True,
                "type": "module",
                "scripts": {
                    "test:coverage": "vitest run --coverage --coverage.reporter=lcov"
                },
                "devDependencies": {"vitest": "3.2.6", "@vitest/coverage-v8": "3.2.6"},
            }
        )
    )
    (web / "src/calc.js").write_text("export const sum = (a, b) => a + b;\n")
    (web / "tests/calc.test.js").write_text("""import {test, expect} from 'vitest';
import {sum} from '../src/calc.js';
test('adds',()=>expect(sum(1,2)).toBe(3));
""")
    lock = (
        ["pnpm", "install", "--lockfile-only", "--ignore-scripts"]
        if manager == "pnpm"
        else [
            "npm",
            "install",
            "--package-lock-only",
            "--ignore-scripts",
            "--no-fund",
            "--no-audit",
        ]
    )
    run(lock, cwd=web, timeout=180)
    for cmd in [
        ["init", "-qb", "main"],
        ["add", "."],
        [
            "-c",
            "user.name=Kit",
            "-c",
            "user.email=test@example.invalid",
            "commit",
            "-qm",
            "fixture",
        ],
    ]:
        subprocess.run(["git", *cmd], cwd=repo, check=True)
    for i in range(3):
        start = time.monotonic()
        result = validation.isolated(
            repo, "HEAD", "kit-gates:" + VERSION, {"build": manager, "min_tests": 1}
        )
        tests = result.get("tests") or {}
        print(
            json.dumps(
                {
                    "manager": manager,
                    "round": i + 1,
                    "image": result.get("image_state"),
                    "exit": result["exit_code"],
                    "gates": {g["gate"]: g["status"] for g in result["gates"]},
                    "tests": tests,
                    "seconds": round(time.monotonic() - start, 2),
                }
            ),
            flush=True,
        )
        assert (
            result["exit_code"] == 0
            and tests.get("complete")
            and tests.get("executed") == 1
            and not tests.get("skipped")
        ), result
        assert not (web / "node_modules").exists()
        if i:
            assert result["image_state"] == "reused"
    assert not subprocess.check_output(["git", "status", "--porcelain"], cwd=repo)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("manager", choices=("npm", "pnpm"))
    parser.add_argument("--trust", required=True, action="store_true")
    args = parser.parse_args()
    with workspace("kf-") as path:
        journey(Path(path), args.manager)
