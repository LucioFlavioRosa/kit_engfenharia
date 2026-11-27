"""Pecas compartilhadas pelo nucleo e pelos modulos de linguagem."""
from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

CONFIG_FILE = "quality-gates.toml"

# Resultado de um gate: (status, linhas de detalhe). Status: PASSOU, FALHOU ou AVISO.
Result = tuple[str, list[str]]


class SetupError(Exception):
    """O ambiente ou a configuracao nao permitem rodar os gates (codigo de saida 2)."""


@dataclass
class Context:
    """O que cada gate recebe."""

    root: Path
    config: dict
    profile: ModuleType | None
    merge_base: str
    changed: set[str]
    tmp: Path

    def in_source(self, path: str) -> bool:
        source = self.config["source"].strip("/")
        return source in ("", ".") or path.startswith(source + "/")


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, text=True, capture_output=True, **kw)


def tool(name: str) -> str:
    """Executavel instalado junto com os gates, mesmo com o venv nao ativado."""
    search = str(Path(sys.executable).parent) + os.pathsep + os.environ.get("PATH", "")
    found = shutil.which(name, path=search)
    if not found:
        raise SetupError(f"'{name}' nao encontrado. Instale os gates no ambiente do projeto.")
    return found


def npx(packages: list[str], binary: str, *args: str) -> list[str]:
    """Comando npx com as versoes fixadas pelo kit, sem depender do node_modules do projeto."""
    executable = shutil.which("npx")  # caminho completo: no Windows o npx e um .cmd
    if not executable:
        raise SetupError("npx nao encontrado: este gate precisa do Node.js.")
    command = [executable, "--yes"]
    for package in packages:
        command += ["-p", package]
    return [*command, binary, *args]


def quote(value: str) -> str:
    """Protege um valor para uso em um comando de shell declarado pelo projeto."""
    return subprocess.list2cmdline([value]) if os.name == "nt" else shlex.quote(value)


def git(*args: str) -> str:
    proc = run(["git", *args])
    if proc.returncode != 0:
        raise SetupError(f"git {' '.join(args)}: {proc.stderr.strip()}")
    return proc.stdout


def resolve_base(cli_base: str | None) -> str:
    """Devolve o commit em que a branch atual saiu da base."""
    base = cli_base
    if not base and os.environ.get("GITHUB_BASE_REF"):
        base = "origin/" + os.environ["GITHUB_BASE_REF"]
    if not base and os.environ.get("SYSTEM_PULLREQUEST_TARGETBRANCH"):
        base = "origin/" + os.environ["SYSTEM_PULLREQUEST_TARGETBRANCH"].removeprefix("refs/heads/")
    base = base or "origin/main"
    if run(["git", "rev-parse", "--verify", "--quiet", base]).returncode != 0:
        if base.startswith("origin/"):
            branch = base.removeprefix("origin/")
            run(["git", "fetch", "--no-tags", "origin", f"{branch}:refs/remotes/origin/{branch}"])
        if run(["git", "rev-parse", "--verify", "--quiet", base]).returncode != 0:
            raise SetupError(f"base '{base}' nao encontrada. O checkout precisa do historico "
                             "completo (fetch-depth: 0) ou informe --base.")
    proc = run(["git", "merge-base", base, "HEAD"])
    if proc.returncode != 0:
        raise SetupError(f"sem ancestral comum entre '{base}' e HEAD. O checkout precisa do "
                         "historico completo (fetch-depth: 0).")
    return proc.stdout.strip()


def changed_files(merge_base: str) -> set[str]:
    tracked = git("diff", "--name-only", "--diff-filter=ACMR", merge_base).split("\n")
    untracked = git("ls-files", "--others", "--exclude-standard").split("\n")
    return {f for f in tracked + untracked if f}


def file_at(ref: str, path: str) -> str | None:
    """Conteudo de um arquivo em um commit, ou None se ele nao existia."""
    proc = run(["git", "show", f"{ref}:{path}"])
    return proc.stdout if proc.returncode == 0 else None
