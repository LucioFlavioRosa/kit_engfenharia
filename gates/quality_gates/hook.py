"""Hook de pre-push opcional: roda os gates antes de cada push de branch.

O git roda o hook em qualquer cliente que faca o push: pessoa, Claude Code ou Codex. Ele
nao e uma garantia (`git push --no-verify` o ignora); o CI continua sendo a barreira.
"""
from __future__ import annotations

import os
import stat
from pathlib import Path

from .common import SetupError, git, run

MARKER = "# quality-gates: pre-push"
# Os testes costumam precisar de banco e levam minutos: ficam para o CI.
DEFAULT_SKIP = ("testes",)

SCRIPT = f"""#!/bin/sh
{MARKER} (instalado por `quality-gates --install-hook`; remova com `--remove-hook`)
# Roda os gates antes de cada push de branch. Apagar branch e enviar tag nao rodam nada.
zero=0000000000000000000000000000000000000000
pushing=0
while read -r local_ref local_sha remote_ref remote_sha; do
  case "$local_ref" in
    refs/heads/*) [ "$local_sha" != "$zero" ] && pushing=1 ;;
  esac
done
[ "$pushing" = 1 ] || exit 0
if ! command -v quality-gates >/dev/null 2>&1; then
  echo "quality-gates nao foi encontrado no PATH deste terminal: o push nao seguiu." >&2
  echo "Ative o ambiente em que o kit esta instalado e repita o push." >&2
  exit 1
fi
exec quality-gates{{skip}}
"""


def render(skip: list[str]) -> str:
    return SCRIPT.replace("{skip}", f" --skip {','.join(skip)}" if skip else "")


def hook_path(root: Path) -> Path:
    path = Path(git("rev-parse", "--git-path", "hooks/pre-push").strip())
    return path if path.is_absolute() else root / path


def custom_hooks_dir() -> str:
    proc = run(["git", "config", "--get", "core.hooksPath"])
    return proc.stdout.strip() if proc.returncode == 0 else ""


def is_ours(path: Path) -> bool:
    return path.is_file() and MARKER in path.read_text(encoding="utf-8", errors="replace")


def install(root: Path, skip: list[str]) -> Path:
    if custom_hooks_dir():
        raise SetupError(f"core.hooksPath aponta para {custom_hooks_dir()}: um gerenciador de hooks cuida dos "
                         "hooks deste repositorio. Chame `quality-gates"
                         + (f" --skip {','.join(skip)}" if skip else "") + "` no pre-push dele.")
    path = hook_path(root)
    if path.exists() and not is_ours(path):
        raise SetupError(f"ja existe um pre-push que nao e do kit ({path}). Chame `quality-gates"
                         + (f" --skip {','.join(skip)}" if skip else "") + "` nele, ou remova-o e instale de novo.")
    path.parent.mkdir(parents=True, exist_ok=True)
    # LF e UTF-8 em qualquer sistema: um CRLF quebra o sh que o git usa no Windows
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(render(skip))
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return path


def remove(root: Path) -> Path | None:
    path = hook_path(root)
    if not is_ours(path):
        return None
    os.remove(path)
    return path
