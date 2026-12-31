"""Adaptador isolado da estação para o CLI 2.1.1rc2. Executado por caminho, sem importar o projeto."""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import sys
import tempfile
import tomllib
from pathlib import Path

from quality_gates import cli
from quality_gates.suite_evidence import evidence as evidence, vitest as vitest


def stage_modules():
    installed = Path("/opt/kit-js/node_modules")
    if not installed.is_dir():
        return
    policy = Path("quality-gates.toml")
    folder = (
        tomllib.loads(policy.read_text(encoding="utf-8-sig")).get("project_dir", ".")
        if policy.is_file()
        else "."
    )
    target = Path(folder)
    if (
        target.anchor
        or ".." in target.parts
        or not target.resolve().is_relative_to(Path.cwd())
        or not target.is_dir()
    ):
        raise ValueError("Pasta de instalação inválida.")
    shutil.copytree(installed, target / "node_modules", symlinks=True)


def execute(base, options):
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "report.json"
        sys.argv = ["quality-gates", "--base", base, "--report-json", str(target)]
        with open(os.devnull, "w") as sink, contextlib.redirect_stdout(sink):
            code = cli.main(station=options)
        if target.is_file():
            report = json.loads(target.read_bytes())
            print(json.dumps(report, ensure_ascii=True))
        return code


if __name__ == "__main__":
    if sys.argv[1] == "docker":
        shutil.copytree("/source", "/work/project", symlinks=True)
        os.chdir("/work/project")
        stage_modules()
    raise SystemExit(execute(sys.argv[2], json.loads(sys.argv[3])))
