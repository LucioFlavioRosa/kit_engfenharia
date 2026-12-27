"""Indexação opcional com o CodeGraph local e versão conferida."""

import os
import shutil
import subprocess

from .. import graph_context
from ..common import run
from .files import read, target


def prepare(plan, dry):
    target(plan.root, ".codegraph")
    plan.notes.append(f"Índice local com CodeGraph {graph_context.VERSION} no PATH.")
    if not dry and (
        not shutil.which("codegraph")
        or run(["codegraph", "--version"], timeout=8).stdout.strip()
        != graph_context.VERSION
    ):
        raise ValueError(
            f"Disponibilize codegraph {graph_context.VERSION} no PATH antes de usar --index."
        )
    ignored = run(["git", "check-ignore", "-q", ".codegraph/"], cwd=plan.root)
    if ignored.returncode != 0:
        content = (read(plan.root, ".gitignore") or b"").decode("utf-8")
        sep = "" if not content or content.endswith("\n") else "\n"
        plan.propose(".gitignore", content + sep + ".codegraph/\n", explicit=True)


def synchronize(root):
    args = (
        ["sync"] if (root / ".codegraph").is_dir() else ["init", "-y", "--local-only"]
    )
    result = subprocess.run(
        ["codegraph", *args],
        check=False,
        capture_output=True,
        cwd=root,
        env={**os.environ, "CODEGRAPH_TELEMETRY": "0"},
        timeout=180,
    )
    if result.returncode:
        raise ValueError(
            "O índice não pôde ser preparado. Confira codegraph status e repita init --index."
        )
