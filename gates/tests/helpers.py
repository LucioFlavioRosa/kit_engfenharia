"""Apoio aos cenarios: monta um repositorio git temporario e roda os gates nele."""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

GATES_DIR = Path(__file__).resolve().parents[1]
KIT_ROOT = GATES_DIR.parent
CI_VARIABLES = ("CI", "GITHUB_ACTIONS", "GITHUB_BASE_REF", "GITHUB_STEP_SUMMARY",
                "TF_BUILD", "SYSTEM_PULLREQUEST_TARGETBRANCH", "AGENT_TEMPDIRECTORY")


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True)


def write(repo: Path, relative: str, content: str) -> None:
    path = repo / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)


def append(repo: Path, relative: str, content: str) -> None:
    with open(repo / relative, "a") as handle:
        handle.write(content)


def commit(repo: Path, message: str) -> None:
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--allow-empty", "-m", message)


def make_repo(tmp_path: Path, files: dict[str, str]) -> Path:
    """Projeto na branch `pr`, com `main` publicada em um remoto local."""
    project = tmp_path / "project"
    for relative, content in files.items():
        write(project, relative, content)
    git(project, "init", "-q", "-b", "main")
    git(project, "config", "user.email", "kit@example.com")
    git(project, "config", "user.name", "kit")
    commit(project, "base")
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    git(project, "remote", "add", "origin", str(remote))
    git(project, "push", "-q", "-u", "origin", "main")
    git(project, "checkout", "-q", "-b", "pr")
    return project


def run_gates(repo: Path, *args: str, env: dict | None = None, commit_first: bool = True):
    """Commita o que mudou e roda os gates. Devolve (codigo de saida, {gate: status}, saida).

    Com commit_first=False a mudanca fica so na pasta de trabalho, como na maquina de quem
    ainda nao commitou.
    """
    if commit_first:
        commit(repo, "mudanca do PR")
    clean = {k: v for k, v in os.environ.items() if k not in CI_VARIABLES}
    # o codigo desta copia do kit vem antes de qualquer versao instalada
    clean["PYTHONPATH"] = str(GATES_DIR) + os.pathsep + clean.get("PYTHONPATH", "")
    proc = subprocess.run([sys.executable, "-m", "quality_gates.cli", *args], cwd=repo, text=True,
                          capture_output=True, encoding="utf-8", env={**clean, **(env or {})})
    output = proc.stdout + proc.stderr
    statuses = {name: status for status, name in
                re.findall(r"^\[(PASSOU|FALHOU|AVISO|DESLIGADO|PULADO)\] (\S+)$", output, re.M)}
    return proc.returncode, statuses, output


def failed(statuses: dict) -> set[str]:
    return {name for name, status in statuses.items() if status == "FALHOU"}
