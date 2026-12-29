"""Prontidão da estação. O prazo de revisão do quality-gates permanece independente."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from subprocess import run as run_status

from quality_gates.adoption import doctor
from quality_gates.executables import executable
from quality_gates.graph_context import VERSION

from .core import Blocked
from .projects import git

STATUS_TIMEOUT = 30
MESSAGES = {
    "index_timeout": f"O CodeGraph não respondeu em {STATUS_TIMEOUT} s. Repita kit doctor antes de prosseguir.",
    "index_stale": "O índice está desatualizado ou não corresponde ao projeto. Confira a pasta e use kit repair --index.",
    "index_unavailable": "Não foi possível consultar o índice. Confira a instalação e execute codegraph status no projeto.",
}


def head(root):
    return git(root, "rev-parse", "HEAD").stdout.strip()


def matches(root, info):
    # Mesmas condições da revisão 2.1.0, verificadas em test_readiness.
    index = info["index"]
    return (
        info["initialized"] is True
        and info["version"] == VERSION
        and bool(info["projectPath"])
        and Path(info["projectPath"]).resolve() == root.resolve()
        and not any(info["pendingChanges"].values())
        and not info.get("worktreeMismatch")
        and not info.get("rebuildInProgress")
        and index["state"] == "complete"
        and not index.get("reindexRecommended")
        and not index.get("filesNeedingReindex")
    )


def index_check(root, required):
    env = {
        key: os.environ[key]
        for key in (
            "PATH",
            "HOME",
            "USERPROFILE",
            "SYSTEMROOT",
            "TMPDIR",
            "TEMP",
            "TMP",
            "COMSPEC",
            "PATHEXT",
        )
        if key in os.environ
    }
    env["CODEGRAPH_TELEMETRY"] = "0"
    reason = None
    try:
        if (
            Path(git(root, "rev-parse", "--show-toplevel").stdout.strip()).resolve()
            != root.resolve()
        ):
            raise ValueError("Diretório diferente da raiz do repositório.")
        before = head(root)
        result = run_status(
            [executable("codegraph"), "status", "--json"],
            cwd=root,
            check=True,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            env=env,
            timeout=STATUS_TIMEOUT,
        )
        if len(result.stdout) > 2_000_000:
            raise ValueError("Resposta excessiva")
        if not matches(root, json.loads(result.stdout)) or before != head(root):
            reason = "index_stale"
    except subprocess.TimeoutExpired:
        reason = "index_timeout"
    except (
        Blocked,
        ValueError,
        TypeError,
        AttributeError,
        KeyError,
        RuntimeError,
        OSError,
        subprocess.SubprocessError,
    ):
        reason = "index_unavailable"
    row = doctor.check(
        "index_fresh", reason is None, MESSAGES.get(reason, ""), optional=not required
    )
    if reason:
        row["reason"] = reason
    return row
