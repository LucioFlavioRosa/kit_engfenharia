"""Build local autorizado. O contexto nunca contém .git, credenciais ou código do cliente."""

from __future__ import annotations

import base64
import csv
import hashlib
import io
import json
import re
import zipfile
from importlib.metadata import distribution
from pathlib import Path

import yaml
from quality_gates import VERSION
from quality_gates.profiles.typescript import BIOME, DEPCRUISE, TYPESCRIPT, KNIP

from . import browser_setup, integration
from .core import Blocked, contained, workspace
from .platform_check import docker

MODES = ("base", "python", "npm", "pnpm")
RECIPE = Path(__file__).with_name("Gates.Dockerfile")


def wheel():
    """Reconstruir somente os arquivos do wheel puro conferidos pelo RECORD instalado."""
    pkg = distribution("quality-gates")
    meta = f"quality_gates-{VERSION}.dist-info"
    if pkg.version != VERSION or not pkg.files:
        raise Blocked("Use a instalação completa da versão aprovada dos gates.")
    buf = io.BytesIO()
    index = io.StringIO()
    writer = csv.writer(index)
    with zipfile.ZipFile(buf, "w") as archive:
        for f in sorted(pkg.files, key=str):
            name = f.as_posix()
            if (
                not name.startswith(("quality_gates/", meta + "/"))
                or f.name in {"RECORD", "INSTALLER", "REQUESTED", "direct_url.json"}
                or "__pycache__" in f.parts
            ):
                continue
            if ".." in f.parts or not f.hash or f.hash.mode != "sha256":
                raise Blocked("Arquivo do kit sem verificação de integridade.")
            data = pkg.locate_file(f).read_bytes()
            value = (
                base64.urlsafe_b64encode(hashlib.sha256(data).digest())
                .decode()
                .rstrip("=")
            )
            if value != f.hash.value:
                raise Blocked(
                    "Instalação dos gates divergente. Restaure a versão aprovada."
                )
            archive.writestr(zipfile.ZipInfo(name), data)
            writer.writerow([name, "sha256=" + value, len(data)])
        writer.writerow([meta + "/RECORD", "", ""])
        archive.writestr(zipfile.ZipInfo(meta + "/RECORD"), index.getvalue().encode())
    return buf.getvalue()


def read(root, filename):
    p = contained(root, filename)
    if not p.is_file() or p.stat().st_size > 32_000_000:
        raise Blocked(
            "Dependências sem arquivo local compatível. Use uma imagem aprovada."
        )
    return p.read_bytes()


def inputs(root, mode):
    if mode == "base":
        return {}, ""
    if mode == "python":
        data = read(root, "requirements-dev.txt")
        logical = data.decode("utf-8-sig").replace("\r\n", "\n").replace("\\\n", " ")
        entries = [
            line.strip()
            for line in logical.splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        ]
        if not entries or any(
            not re.fullmatch(
                r"[A-Za-z0-9._-]+(?:\[[\w,.-]+\])?==[\w.+-]+(?: +--hash=sha256:[a-fA-F0-9]{64})+",
                line,
            )
            for line in entries
        ):
            raise Blocked(
                "O build exige requirements-dev.txt com versões e hashes SHA-256, sem URLs ou comandos."
            )
        return (
            {"requirements-dev.txt": data},
            """
COPY requirements-dev.txt /tmp/deps.txt
RUN python -m pip install --no-cache-dir --require-hashes --no-deps --only-binary=:all: --target /opt/test-deps -r /tmp/deps.txt && echo /opt/test-deps > /usr/local/lib/python3.12/site-packages/kit-test.pth
""",
        )
    if mode not in ("npm", "pnpm"):
        raise Blocked("Selecione uma receita conhecida do kit.")
    package = json.loads(read(root, "package.json"))
    if not isinstance(package, dict):
        raise Blocked("Confira package.json antes do build.")
    # Somente dependências. Não importar scripts ou configurações de registro.
    slim = {
        k: package[k]
        for k in ("dependencies", "devDependencies", "optionalDependencies")
        if k in package
    }
    if not slim or any(
        not isinstance(section, dict)
        or any(
            not re.fullmatch(r"(?:@[\w.-]+/)?[\w.-]+", name)
            or not isinstance(version, str)
            or not re.fullmatch(r"[\w .|^~<>=*+-]+", version)
            for name, version in section.items()
        )
        for section in slim.values()
    ):
        raise Blocked("Use dependências públicas travadas ou uma imagem pré-aprovada.")
    files = {"package.json": json.dumps(slim, sort_keys=True).encode()}
    if mode == "npm":
        raw = read(root, "package-lock.json")
        lock = json.loads(raw)
        if (
            not isinstance(lock, dict)
            or lock.get("lockfileVersion") not in (2, 3)
            or not isinstance(lock.get("packages"), dict)
            or any(
                not name.startswith("node_modules/") or not browser_setup.allowed(item)
                for name, item in lock["packages"].items()
                if name
            )
        ):
            raise Blocked("Confira o lockfile npm antes do build.")
        files["package-lock.json"] = raw
        command = "npm ci --ignore-scripts --no-fund --no-audit"
    else:
        raw = read(root, "pnpm-lock.yaml")
        try:
            lock = yaml.safe_load(raw)
        except (yaml.YAMLError, RecursionError) as exc:
            raise Blocked("Lockfile pnpm inválido.") from exc
        if (
            not isinstance(lock, dict)
            or str(lock.get("lockfileVersion")) != "9.0"
            or not isinstance(lock.get("packages"), dict)
            or not lock["packages"]
            or re.search(
                rb"(?:https?:|\bfile:|\blink:|git\+|workspace:|!<|[&*]\w)", raw
            )
            or any(
                not isinstance(v, dict)
                or not isinstance(v.get("resolution"), dict)
                or set(v["resolution"]) != {"integrity"}
                or not re.fullmatch(
                    r"sha512-[\w+/=]+", str(v["resolution"]["integrity"])
                )
                for v in lock["packages"].values()
            )
        ):
            raise Blocked("Confira o lockfile pnpm v9 ou utilize uma imagem aprovada.")
        files["pnpm-lock.yaml"] = raw
        command = "npm install --ignore-scripts -g pnpm@10.34.11 && pnpm install --frozen-lockfile --ignore-scripts"
    return (
        files,
        f"""
RUN npm_config_offline=false npx --yes -p {BIOME} biome --version && \
    npm_config_offline=false npx --yes -p {DEPCRUISE} -p {TYPESCRIPT} depcruise --version && \
    npm_config_offline=false npx --yes -p {KNIP} -p {TYPESCRIPT} knip --version
WORKDIR /opt/kit-js
COPY package.json *lock.* ./
RUN npm_config_offline=false {command.replace("&& pnpm", "&& npm_config_offline=false pnpm")}
WORKDIR /work
""",
    )


def prepare(root, mode):
    from .probes import browser_root

    if mode in ("npm", "pnpm"):
        root = browser_root(root)
    files, extra = inputs(root, mode)
    files[f"quality_gates-{VERSION}-py3-none-any.whl"] = wheel()
    files["Dockerfile"] = RECIPE.read_bytes() + extra.encode()
    key = hashlib.sha256()
    for name, data in sorted(files.items()):
        key.update(name.encode() + hashlib.sha256(data).digest())
    signature = key.hexdigest()
    tag = "kit-gates:local-" + signature[:24]
    result = docker(
        [
            "image",
            "inspect",
            tag,
            "--format",
            '{{index .Config.Labels "io.kit.recipe"}}',
        ],
        check=False,
    )
    if not result.returncode:
        if result.stdout.strip() != signature:
            raise Blocked("O nome da imagem local já está ocupado por outra receita.")
        return tag, "reused"
    with workspace("kb-") as tmp:
        for name, data in files.items():
            (tmp / name).write_bytes(data)
        docker(
            ["build", "--label", "io.kit.recipe=" + signature, "--tag", tag, str(tmp)],
            timeout=1200,
            reason="Build local incompleto. Confira o acesso aos pacotes e a compatibilidade do lockfile.",
        )
    integration.resolve(tag)
    return tag, "built"
