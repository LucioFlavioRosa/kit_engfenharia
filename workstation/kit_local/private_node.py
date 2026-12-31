"""Distribuição oficial privada, selecionada por plataforma e vinculada a um hash."""

from __future__ import annotations

import hashlib
import os
import platform
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path

from .core import Blocked, contained, home

VERSION = "22.24.0"
# https://nodejs.org/dist/v22.24.0/SHASUMS256.txt
HASHES = {
    "node-v22.24.0-darwin-arm64.tar.gz": "3c50870c74752340f1413be9b5005f1b1d71dbbe8e1a890a9425568614a75b5b",
    "node-v22.24.0-darwin-x64.tar.gz": "c31d8e8e0312aa534472f9bbc08745cc00df11ec32038a29a52c34a486478741",
    "node-v22.24.0-linux-arm64.tar.xz": "2c80687029b236cb3db838be270e061391b6cee0bf32ac9aa303a3f15c405152",
    "node-v22.24.0-linux-x64.tar.xz": "d97f6cf3dcda8aac8401ffc168b0e6b6debb387a10816752e40e4bc88de33fa2",
    "node-v22.24.0-win-arm64.zip": "05f458a6f16a9f035b1ee8e007416892b081fc3e3ce89f8f60feba99a8efae61",
    "node-v22.24.0-win-x64.zip": "4263b6f719b291ceec663d4416100e745429f3981e76eb97d362409e635e3366",
}


def artifact():
    system = {"Windows": "win", "Darwin": "darwin", "Linux": "linux"}.get(
        platform.system()
    )
    arch = platform.machine().lower()
    arch = {"x86_64": "x64", "amd64": "x64", "aarch64": "arm64"}.get(arch, arch)
    ext = {"win": "zip", "linux": "tar.xz"}.get(system, "tar.gz")
    name = f"node-v{VERSION}-{system}-{arch}.{ext}"
    if name not in HASHES:
        raise Blocked(
            "Plataforma sem Node portátil homologado. Use uma instalação local compatível."
        )
    return name


def location():
    return contained(home(), "rt", "n" + VERSION)


def bin_dir():
    return location() if os.name == "nt" else contained(location(), "bin")


def activate():
    folder = bin_dir()
    if folder.is_dir() and str(folder) not in os.environ.get("PATH", "").split(
        os.pathsep
    ):
        os.environ["PATH"] = str(folder) + os.pathsep + os.environ.get("PATH", "")


def download(uri, target):
    with (
        urllib.request.urlopen(uri, timeout=60) as response,
        target.open("xb") as stream,
    ):
        while chunk := response.read(1024 * 1024):
            if stream.tell() + len(chunk) > 128 * 1024**2:
                raise Blocked("Tamanho inesperado no download do Node.")
            stream.write(chunk)


def install():
    destination = location()
    name = artifact()
    if destination.exists():
        raise Blocked(
            "O Node privado está incompleto. Preserve a pasta e confira a instalação."
        )
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(dir=destination.parent, prefix="n") as tmp:
            file = Path(tmp) / "download"
            download(f"https://nodejs.org/dist/v{VERSION}/{name}", file)
            with file.open("rb") as handle:
                if hashlib.file_digest(handle, "sha256").hexdigest() != HASHES[name]:
                    raise Blocked("SHA-256 do Node divergente. Instalação recusada.")
            base = (
                name.removesuffix(".zip")
                .removesuffix(".tar.gz")
                .removesuffix(".tar.xz")
            )
            if name.endswith(".zip"):
                with zipfile.ZipFile(file) as archive:
                    archive.extractall(tmp)
            else:
                if not hasattr(tarfile, "data_filter"):
                    raise Blocked(
                        "Use o Python atualizado para extrair o Node local com segurança."
                    )
                with tarfile.open(file) as archive:
                    archive.extractall(tmp, filter="data")
            staged = Path(tmp) / base
            program = "node.exe" if os.name == "nt" else "bin/node"
            if not (staged / program).is_file():
                raise Blocked("Pacote do Node incompleto.")
            staged.rename(destination)
    except (OSError, tarfile.TarError, zipfile.BadZipFile) as exc:
        raise Blocked(
            "Falha no preparo privado do Node. Confira rede, espaço e permissões locais."
        ) from exc
    activate()
