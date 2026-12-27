"""Planeja escritas dentro do consumidor e protege arquivos que ele mantém."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from .. import VERSION

STATE = ".quality-kit.json"
TIERS = ("essencial", "recomendado", "completo")
AGENTS = ("both", "claude", "codex")


def target(root, name):
    parts = PurePosixPath(name).parts
    if (
        not parts
        or Path(name).anchor
        or "\\" in name
        or ":" in name
        or any(p == ".." or p.lower() == ".git" for p in parts)
    ):
        raise ValueError("Caminho fora do projeto.")
    p = root
    for part in parts:
        p = p / part
        if p.is_symlink() or not p.resolve().is_relative_to(root.resolve()):
            raise ValueError(f"Não é seguro seguir um link em {name}.")
    return p


def read(root, name):
    path = target(root, name)
    return path.read_bytes() if path.exists() else None


def state(root):
    raw = read(root, STATE)
    if raw is None:
        return {}
    info = json.loads(raw)
    if (
        not isinstance(info, dict)
        or info.get("schema") != 1
        or info.get("tier") not in TIERS
        or info.get("agent") not in AGENTS
        or not isinstance(info.get("files"), dict)
    ):
        raise ValueError(f"Confira o manifesto {STATE}.")
    return info


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def replace(path, content):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        name = Path(temp.name)
        try:
            temp.write(content)
        except OSError:
            temp.close()
            name.unlink(missing_ok=True)
            raise
    try:
        name.chmod(path.stat().st_mode & 0o777)
        os.replace(name, path)
    finally:
        name.unlink(missing_ok=True)


@dataclass
class Plan:
    root: Path
    old: dict
    tier: str
    agent: str
    edits: dict = field(default_factory=dict)
    preserved: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    owned: dict = field(default_factory=dict)

    def __post_init__(self):
        self.owned = dict(self.old.get("files", {}))

    def propose(self, name, text, *, managed=False, explicit=False):
        previous = read(self.root, name)
        blob = text.encode("utf-8")
        if previous == blob:
            return
        if (
            previous is not None
            and not explicit
            and (not managed or self.owned.get(name) != digest(previous))
        ):
            self.preserved.append(name)
            return
        self.edits[name] = (previous, blob)
        if managed:
            self.owned[name] = digest(blob)

    def finish(self):
        info = {
            "schema": 1,
            "kit_version": VERSION,
            "tier": self.tier,
            "agent": self.agent,
            "files": self.owned,
        }
        self.propose(
            STATE, json.dumps(info, indent=2, sort_keys=True) + "\n", explicit=True
        )

    def apply(self):
        done = []
        try:
            for name, (previous, blob) in self.edits.items():
                p = target(self.root, name)
                if read(self.root, name) != previous:
                    raise ValueError(f"{name} mudou durante a instalação.")
                p.parent.mkdir(parents=True, exist_ok=True)
                if previous is None:
                    with p.open("xb") as output:
                        done.append((p, previous))
                        output.write(blob)
                else:
                    replace(p, blob)
                    done.append((p, previous))
        except (OSError, ValueError):
            for p, previous in reversed(done):
                if previous is None:
                    p.unlink(missing_ok=True)
                else:
                    replace(p, previous)
            raise

    def summary(self, language, source, dry_run):
        return {
            "kit_version": VERSION,
            "tier": self.tier,
            "agent": self.agent,
            "language": language,
            "source": source,
            "dry_run": dry_run,
            "created": [k for k, v in self.edits.items() if v[0] is None],
            "updated": [k for k, v in self.edits.items() if v[0] is not None],
            "preserved": sorted(self.preserved),
            "notes": self.notes,
        }
