"""Troca explícita por um wheel local confiável, sem buscar versões pela rede."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from email.parser import BytesParser
from zipfile import BadZipFile, ZipFile

from .. import VERSION
from . import install
from .files import state


def wheel_version(path):
    try:
        match = re.fullmatch(
            r"quality_gates-([0-9]+\.[0-9]+\.[0-9]+(?:rc[0-9]+)?)-py3-none-any\.whl",
            path.name,
        )
        if not match:
            raise ValueError("Informe um wheel oficial e compatível do quality-gates.")
        version = match[1]
        with ZipFile(path) as archive:
            meta = BytesParser().parsebytes(
                archive.read(f"quality_gates-{version}.dist-info/METADATA")
            )
            if meta["Name"] != "quality-gates" or meta["Version"] != version:
                raise ValueError("Nome ou versão do pacote incompatível.")
            if "quality_gates/adoption/managed.json" not in archive.namelist():
                raise ValueError("Esta versão requer a instalação tradicional com pip.")
        return version
    except (BadZipFile, KeyError) as exc:
        raise ValueError("Wheel inválido ou incompleto.") from exc


def upgrade(root, args):
    wheel = args.wheel.resolve(strict=True)
    version = wheel_version(wheel)
    if not state(root):
        raise ValueError("Execute init antes de atualizar.")
    if sys.prefix == sys.base_prefix and not args.dry_run:
        raise ValueError("A troca do pacote requer um ambiente virtual ativo.")
    install.prepare(root, args)
    if args.dry_run:
        report = {
            "current": VERSION,
            "target": version,
            "dry_run": True,
            "actions": ["pip install --no-index", "pip check", "quality-gates update"],
        }
        print(
            json.dumps(report, ensure_ascii=False, indent=2)
            if args.json
            else f"Prévia · {VERSION} → {version}. Instalar o wheel local, conferir dependências e sincronizar as skills."
        )
        return 0
    python = [sys.executable, "-I", "-m"]
    for cmd in (
        ["pip", "check"],
        ["pip", "install", "--dry-run", "--no-index", str(wheel)],
        ["pip", "install", "--no-deps", "--no-index", "--force-reinstall", str(wheel)],
        ["pip", "check"],
    ):
        if subprocess.run([*python, *cmd], check=False, stdout=sys.stderr).returncode:
            raise ValueError(
                "Falha na instalação ou nas dependências. Confira pip check e restaure o wheel anterior."
            )
    command = [*python, "quality_gates.cli", "update"]
    if args.json:
        command.append("--json")
    return subprocess.run(command, cwd=root, check=False).returncode
