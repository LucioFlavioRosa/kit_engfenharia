"""Comparação sem alterar a pilha. O conteúdo resolvido do Compose fica no processo."""

from __future__ import annotations

import json
from datetime import datetime

from .core import Blocked
from .platform_check import docker


def normalized(project, files):
    cmd = ["compose", "-p", project, "--project-directory", str(files[0].parent)]
    for path in files:
        cmd.extend(["-f", str(path)])
    cmd.extend(["config", "--format", "json"])
    try:
        data = json.loads(docker(cmd, timeout=30).stdout)
        specs = data["services"]
        if (
            isinstance(specs, dict)
            and specs
            and all(isinstance(s, dict) for s in specs.values())
        ):
            return specs
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        pass
    raise Blocked(
        "Não foi possível conferir a configuração efetiva do Compose. Confira os arquivos e dependências locais."
    ) from None


def ports_match(ports, live):
    """Uma porta dinâmica pode variar no host, nunca no destino ou na interface."""
    if not isinstance(ports, list) or len(ports) != len(live):
        return False
    seen = set()
    for port in ports:
        if (
            not isinstance(port, dict)
            or port.get("protocol", "tcp") != "tcp"
            or port.get("host_ip") != "127.0.0.1"
        ):
            return False
        target = str(port.get("target"))
        published = str(port.get("published", ""))
        if (
            target in seen
            or target not in live
            or published not in {"", "0", live[target]}
        ):
            return False
        seen.add(target)
    return True


def divergence(spec, raw, actual, inputs):
    if not ports_match(spec.get("ports", []), actual["ports"]):
        return "ports"
    config = raw["Config"]
    for field, attr in (
        ("image", "Image"),
        ("command", "Cmd"),
        ("entrypoint", "Entrypoint"),
    ):
        if spec.get(field) is not None and spec[field] != config.get(attr):
            return field
    # Nem toda versão do Compose produz o mesmo hash no config e no up.
    # Um arquivo mais recente impede atribuir a configuração ao contêiner.
    try:
        created = datetime.fromisoformat(raw["Created"])
        if created.tzinfo is None or not inputs:
            return "unconfirmed"
        if any(path.stat().st_mtime > created.timestamp() for path in inputs):
            return "newer_file"
    except (KeyError, OSError, TypeError, ValueError, OverflowError):
        return "unconfirmed"
    return None
