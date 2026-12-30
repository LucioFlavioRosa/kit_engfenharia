"""Identificação somente para leitura de um Compose local já iniciado pelo projeto."""

from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

from . import compose_check
from .core import Blocked
from .platform_check import docker, engine
from .runtime import inspect_service
from .stack import identifier

PROJECT = "com.docker.compose.project"
WORK = PROJECT + ".working_dir"
FILES = PROJECT + ".config_files"
SERVICE = "com.docker.compose.service"
# Única pasta aceita fora dos clones, na raiz do cadastro.
LOCAL = "ambiente-local"
BUILD = {"context", "dockerfile", "target", "args"}


def local_folder(env, roots):
    """Pasta reservada ao Compose que integra os clones, ou None se não houver."""
    folder = Path(env["root"]) / LOCAL
    if (
        folder in roots.values()
        or folder.is_symlink()
        or not folder.is_dir()
        or (folder / ".git").exists()
    ):
        return None
    return folder


def matches(folder, roots, local=None):
    if not folder or not Path(folder).is_absolute():
        return False
    return Path(folder) in roots.values() or (
        local is not None and Path(folder) == local
    )


def cloned(path, roots):
    target = path.resolve()
    return any(target.is_relative_to(root.resolve()) for root in roots.values())


def literal_args(value):
    if isinstance(value, dict):
        pairs = value.items()
    elif isinstance(value, list):
        # Sem '=' o Compose procura o valor no ambiente.
        if any(not isinstance(arg, str) or "=" not in arg for arg in value):
            return False
        pairs = (arg.split("=", 1) for arg in value)
    else:
        return False
    return all(
        isinstance(key, str)
        and key
        and "$" not in key
        and isinstance(item, (str, int, float))
        and "$" not in str(item)
        for key, item in pairs
    )


def build_files(build, directory, roots, service):
    refused = Blocked(
        f"Confira o build de {service}. Use arquivos dos clones cadastrados e somente valores literais, sem variáveis."
    )
    if isinstance(build, str):
        build = {"context": build}
    if (
        not isinstance(build, dict)
        or build.keys() - BUILD
        or not literal_args(build.get("args", {}))
    ):
        raise refused
    context = build.get("context", ".")
    dockerfile = build.get("dockerfile", "Dockerfile")
    if any(
        not isinstance(v, str)
        or not v.strip()
        or "$" in v
        or "://" in v
        or v.startswith(("~", "//", "\\\\"))
        for v in (context, dockerfile, build.get("target", "default"))
    ):
        raise refused
    origin = directory / context
    file = origin / dockerfile
    try:
        if (
            not cloned(origin, roots)
            or not cloned(file, roots)
            or not origin.is_dir()
            or not file.is_file()
        ):
            raise refused
    except (OSError, RuntimeError):
        raise refused from None
    return origin, file


def local_services(files, roots, *, require_build=True):
    """Validar também os arquivos adicionais antes de invocar o Compose local."""
    refused = Blocked(
        "Confira os arquivos locais do Compose. Use serviços explícitos sem include ou extends."
    )
    names = set()
    built = False
    for path in files:
        if path.stat().st_size > 512000:
            raise refused
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
        except (yaml.YAMLError, UnicodeError, RecursionError):
            raise refused from None
        services = data.get("services") if isinstance(data, dict) else None
        if not isinstance(services, dict) or "include" in data:
            raise refused
        for key, spec in services.items():
            if not isinstance(spec, dict) or "extends" in spec:
                raise refused
            names.add(identifier(key))
            if "build" in spec:
                build_files(spec["build"], path.parent, roots, key)
                built = True
    if require_build and not built:
        raise Blocked(
            f"O Compose em {LOCAL} precisa de um build dos clones cadastrados."
        )
    return names


def candidates(roots, local=None):
    fmt = '{{.Label "' + PROJECT + '"}}|{{.Label "' + WORK + '"}}'
    rows = docker(["ps", "-a", "--filter", "label=" + PROJECT, "--format", fmt]).stdout
    found = set()
    for line in rows.splitlines():
        project, sep, folder = line.partition("|")
        if sep and matches(folder, roots, local):
            found.add(identifier(project))
    return sorted(found)


def checked_service(info, project, roots, local=None, *, manifest=None):
    labels = info["Config"]["Labels"]
    directory = labels.get(WORK, "")
    if (
        not matches(directory, roots, local)
        or labels.get(PROJECT) != project
        or labels.get("com.docker.compose.oneoff", "false").lower() != "false"
    ):
        raise Blocked(
            "Pilha de origem ambígua. Confira a pasta de cada serviço do Compose."
        )
    base = Path(directory)
    files = []
    for file in labels.get(FILES, "").split(","):
        path = base / file
        if (
            not file
            or path.parent != base
            or path.is_symlink()
            or not path.is_file()
            or path.suffix.lower() not in {".yaml", ".yml"}
        ):
            raise Blocked(
                f"O Compose precisa estar na raiz de um clone cadastrado ou em {LOCAL}."
            )
        files.append(path)
    if manifest is not None:
        if manifest and files != manifest:
            raise Blocked("Os serviços não compartilham os mesmos arquivos do Compose.")
        if not manifest:
            manifest.extend(files)
    elif base not in roots.values() and labels.get(SERVICE) not in local_services(
        files, roots
    ):
        raise Blocked("O serviço ativo não consta no Compose do cadastro.")
    host = info["HostConfig"]
    if (
        host.get("Privileged")
        or host.get("NetworkMode") == "host"
        or host.get("PidMode") == "host"
        or any(
            "docker.sock" in str(m.get("Destination", ""))
            or "docker.sock" in str(m.get("Source", ""))
            for m in info.get("Mounts", [])
        )
    ):
        raise Blocked("O isolamento do serviço Docker não foi confirmado.")
    key = identifier(labels.get(SERVICE))
    bindings = info.get("NetworkSettings", {}).get("Ports") or {}
    if any(v and (not k.endswith("/tcp") or len(v) != 1) for k, v in bindings.items()):
        raise Blocked("Confira se cada porta publicada tem um único destino TCP local.")
    state = inspect_service(info)
    for internal, port in state["ports"].items():
        if any(
            not str(p).isdigit() or not 1 <= int(p) <= 65535 for p in (internal, port)
        ):
            raise Blocked("Não foi possível identificar a porta local.")
    if not re.fullmatch("[0-9a-f]{64}", info["Id"]):
        raise Blocked("Identificação de contêiner inválida.")
    return key, {**state, "id": info["Id"], "image": info["Config"]["Image"]}


def discover(roots, selected=None, local=None):
    engine()
    options = candidates(roots, local)
    if not selected and len(options) == 1:
        selected = options[0]
    if not selected or selected not in options:
        raise Blocked(
            "Nenhuma pilha única corresponde aos clones. Confira o Compose ativo e selecione somente o projeto local aprovado."
        )
    ids = docker(
        ["ps", "-aq", "--no-trunc", "--filter", "label=" + PROJECT + "=" + selected]
    ).stdout.split()
    if (
        not ids
        or len(ids) > 100
        or not all(re.fullmatch("[0-9a-f]{64}", i) for i in ids)
    ):
        raise Blocked("Não foi possível conferir os contêineres do projeto.")
    # Consultar somente as propriedades de saúde, portas e identidade necessárias.
    fmt = (
        '{"Id":{{json .Id}},"Created":{{json .Created}},"Config":{"Cmd":{{json .Config.Cmd}},"Entrypoint":{{json .Config.Entrypoint}},"Labels":{{json .Config.Labels}},"Image":{{json .Config.Image}}},'
        + '"State":{"Status":{{json .State.Status}},"Running":{{json .State.Running}},"Health":{"Status":"{{if (index .State "Health")}}{{.State.Health.Status}}{{else}}running{{end}}"}},"HostConfig":{'
        + '"Privileged":{{json .HostConfig.Privileged}},"NetworkMode":{{json .HostConfig.NetworkMode}},"PidMode":{{json .HostConfig.PidMode}}},'
        + '"Mounts":{{json .Mounts}},"NetworkSettings":{"Ports":{{json .NetworkSettings.Ports}}}}'
    )
    rows = docker(["container", "inspect", "--format", fmt, *ids]).stdout.splitlines()
    services = {}
    infos = {}
    files = []
    if len(rows) != len(ids):
        raise Blocked("A pilha mudou durante a inspeção.")
    for cid, line in zip(ids, rows):
        raw = json.loads(line)
        key, state = checked_service(raw, selected, roots, local, manifest=files)
        if key in services or cid != state["id"]:
            raise Blocked("Serviços ambíguos. Confira nomes e réplicas na pilha local.")
        services[key] = state
        infos[key] = raw
    directory = files[0].parent
    local_services(files, roots, require_build=directory == local)
    specs = compose_check.normalized(selected, files)
    if set(specs) != set(services):
        raise Blocked(
            "Os serviços ativos diferem do Compose atual. Confira os serviços e perfis do projeto."
        )
    inputs = list(files)
    env_file = directory / ".env"
    if env_file.is_file():
        inputs.append(env_file)
    built = False
    for key, state in services.items():
        spec = specs[key]
        watched = list(inputs)
        if "build" in spec:
            _, dockerfile = build_files(spec["build"], directory, roots, key)
            watched.append(dockerfile)
            built = True
        mismatch = compose_check.divergence(spec, infos[key], state, watched)
        if mismatch:
            state["drift"] = mismatch
    if directory == local and not built:
        raise Blocked("A pilha ativa não contém um build dos clones cadastrados.")
    return selected, services
