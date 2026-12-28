"""Use a mesma descoberta no diagnóstico e nas chamadas reais, inclusive shims npm."""

import os
import re
import shutil
import subprocess
import tempfile


def locate(name: str) -> str | None:
    found = shutil.which(name)
    return os.path.abspath(found) if found else None


def executable(name: str) -> str:
    path = locate(name)
    if not path and os.name == "nt":
        raise FileNotFoundError(f"Instale {name} no PATH e repita o diagnóstico.")
    # Em POSIX o próprio exec procura no PATH. Nunca invocar um shell.
    return path or name


def probe(path: str, *args: str) -> str:
    """Consulta local de capacidade fora do projeto, sem histórico nem autenticação."""
    try:
        with tempfile.TemporaryDirectory(prefix="kit-doctor-") as folder:
            result = subprocess.run(
                [path, *args],
                cwd=folder,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                encoding="utf-8",
                errors="replace",
                timeout=6,
                env={
                    key: val
                    for key, val in os.environ.items()
                    if key.upper()
                    in {
                        "PATH",
                        "HOME",
                        "USERPROFILE",
                        "SYSTEMROOT",
                        "COMSPEC",
                        "PATHEXT",
                        "TEMP",
                        "TMP",
                        "TMPDIR",
                        "APPDATA",
                        "LOCALAPPDATA",
                    }
                },
                check=False,
            )
        return result.stdout.strip() if result.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def missing_flags(path: str, provider: str) -> list[str] | None:
    required = {
        "codex": (
            "--no-read-memories",
            "--no-subagents",
            "--ignore-user-config",
            "--ephemeral",
            "--sandbox",
            "--disable",
            "--web-search",
            "--skip-git-repo-check",
            "--effort",
            "--json",
            "--output-schema",
            "--output-last-message",
        ),
        "claude": (
            "--restricted",
            "--tools",
            "--strict-mcp-config",
            "--no-session-persistence",
            "--permission-mode",
            "--output-format",
            "--json-schema",
            "--effort",
        ),
    }
    text = (
        probe(path, "exec", "--help") if provider == "codex" else probe(path, "--help")
    )
    if not text:
        return None
    flags = set(re.findall(r"(?<![\w-])--[a-z][a-z0-9-]*", text))
    return [flag for flag in required[provider] if flag not in flags]


def front_compatible(node: str) -> bool:
    match = re.fullmatch(r"v?(\d+)\.\d+\.\d+", node)
    return bool(match and (int(match[1]) in (22, 24) or int(match[1]) >= 26))
