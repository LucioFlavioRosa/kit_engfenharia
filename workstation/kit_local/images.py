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
from quality_gates.profiles.typescript import BIOME, DEPCRUISE, KNIP, TYPESCRIPT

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


def valid_pnpm(data):
    # Não consultar a origem em texto de avisos. Validar também valores YAML
    # decodificados e chaves de importadores, pacotes e snapshots.
    try:
        if any(
            isinstance(
                t,
                (yaml.tokens.AliasToken, yaml.tokens.AnchorToken, yaml.tokens.TagToken),
            )
            for t in yaml.scan(data)
        ):
            return False
        lock = yaml.safe_load(data)

        def safe(value, depth=0):
            if depth > 32:
                return False
            if isinstance(value, dict):
                return all(
                    isinstance(k, str) and safe(k, depth + 1) and safe(v, depth + 1)
                    for k, v in value.items()
                )
            if isinstance(value, list):
                return all(safe(v, depth + 1) for v in value)
            return not isinstance(value, str) or not re.search(
                r"(?i)(?:https?:|file:|link:|git[+:]|ssh:|workspace:|github:|gitlab:|bitbucket:|^//)",
                value,
            )

        if not isinstance(lock, dict) or str(lock.get("lockfileVersion")) != "9.0":
            return False
        packages = lock.get("packages")
        if not isinstance(packages, dict) or not packages:
            return False
        if not safe({k: v for k, v in lock.items() if k != "packages"}):
            return False
        for key, entry in packages.items():
            if not isinstance(key, str) or not safe(key) or not isinstance(entry, dict):
                return False
            if not isinstance(entry.get("deprecated", ""), str) or not safe(
                {k: v for k, v in entry.items() if k != "deprecated"}
            ):
                return False
            resolution = entry.get("resolution")
            if (
                not isinstance(resolution, dict)
                or set(resolution) != {"integrity"}
                or not re.fullmatch(r"sha512-[\w+/=]+", str(resolution["integrity"]))
            ):
                return False
        return True
    except (yaml.YAMLError, RecursionError, ValueError, TypeError):
        return False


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
        if not valid_pnpm(raw):
            raise Blocked("Confira a origem e a integridade do pnpm-lock.yaml v9.")
        if contained(root, "pnpm-workspace.yaml").is_file():
            try:
                workspace_data = yaml.safe_load(read(root, "pnpm-workspace.yaml"))
            except yaml.YAMLError as exc:
                raise Blocked("pnpm-workspace.yaml · YAML inválido.") from exc
            if isinstance(workspace_data, dict):
                if any(
                    not isinstance(workspace_data.get(field, []), list)
                    or any(
                        not isinstance(v, str) for v in workspace_data.get(field, [])
                    )
                    for field in ("onlyBuiltDependencies", "ignoredBuiltDependencies")
                ) or not isinstance(workspace_data.get("allowBuilds", {}), dict):
                    raise Blocked(
                        "pnpm-workspace.yaml · configuração de builds inválida."
                    )
            if (
                isinstance(workspace_data, dict)
                and "strictDepBuilds" in workspace_data
                and type(workspace_data["strictDepBuilds"]) is not bool
            ):
                raise Blocked(
                    "pnpm-workspace.yaml · strictDepBuilds deve ser booleano."
                )
            if (
                not isinstance(workspace_data, dict)
                or set(workspace_data)
                - {
                    "packages",
                    "onlyBuiltDependencies",
                    "strictDepBuilds",
                    "ignoredBuiltDependencies",
                    "allowBuilds",
                }
                or workspace_data.get("packages", []) not in ([], ["."])
            ):
                raise Blocked(
                    "pnpm-workspace.yaml · Workspace pnpm com múltiplos pacotes ou configuração especial exige imagem revisada."
                )
            # Scripts desabilitados. A lista de builds do projeto não concede permissão.
            files["pnpm-workspace.yaml"] = b"packages: ['.']\n"
        files["pnpm-lock.yaml"] = raw
        command = "npm install --ignore-scripts -g pnpm@10.34.11 && pnpm install --frozen-lockfile --ignore-scripts"
    return (
        files,
        f"""
RUN npm_config_offline=false npx --yes -p {BIOME} biome --version && \
    npm_config_offline=false npx --yes -p {DEPCRUISE} -p {TYPESCRIPT} depcruise --version && \
    npm_config_offline=false npx --yes -p {KNIP} -p {TYPESCRIPT} knip --version
WORKDIR /opt/kit-js
COPY package.json *lock.* {"pnpm-workspace.yaml " if "pnpm-workspace.yaml" in files else ""}./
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
