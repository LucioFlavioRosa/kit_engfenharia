"""Identificação somente para leitura de um Compose local já iniciado pelo projeto."""

from __future__ import annotations

import json
import re
from pathlib import Path

from .core import Blocked
from .platform_check import docker, engine
from .runtime import inspect_service
from .stack import identifier

PROJECT = "com.docker.compose.project"
WORK = PROJECT + ".working_dir"
FILES = PROJECT + ".config_files"
SERVICE = "com.docker.compose.service"


def matches(folder, roots):
    if not folder or not Path(folder).is_absolute():
        return False
    return Path(folder) in roots.values()


def candidates(roots):
    fmt = '{{.Label "' + PROJECT + '"}}|{{.Label "' + WORK + '"}}'
    rows = docker(["ps", "-a", "--filter", "label=" + PROJECT, "--format", fmt]).stdout
    found = set()
    for line in rows.splitlines():
        project, sep, folder = line.partition("|")
        if sep and matches(folder, roots):
            found.add(identifier(project))
    return sorted(found)


def checked_service(info, project, roots):
    labels = info["Config"]["Labels"]
    directory = labels.get(WORK, "")
    if (
        not matches(directory, roots)
        or labels.get(PROJECT) != project
        or labels.get("com.docker.compose.oneoff", "false").lower() != "false"
    ):
        raise Blocked(
            "Pilha de origem ambígua. Confira a pasta de cada serviço do Compose."
        )
    base = Path(directory)
    for file in labels.get(FILES, "").split(","):
        path = base / file
        if (
            not file
            or path.parent != base
            or path.is_symlink()
            or not path.is_file()
            or path.suffix.lower() not in {".yaml", ".yml"}
        ):
            raise Blocked("O Compose precisa estar na raiz de um clone cadastrado.")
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


def discover(roots, selected=None):
    engine()
    options = candidates(roots)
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
        '{"Id":{{json .Id}},"Config":{"Labels":{{json .Config.Labels}},"Image":{{json .Config.Image}}},'
        + '"State":{"Status":{{json .State.Status}},"Running":{{json .State.Running}},"Health":{"Status":"{{if (index .State "Health")}}{{.State.Health.Status}}{{else}}running{{end}}"}},"HostConfig":{'
        + '"Privileged":{{json .HostConfig.Privileged}},"NetworkMode":{{json .HostConfig.NetworkMode}},"PidMode":{{json .HostConfig.PidMode}}},'
        + '"Mounts":{{json .Mounts}},"NetworkSettings":{"Ports":{{json .NetworkSettings.Ports}}}}'
    )
    rows = docker(["container", "inspect", "--format", fmt, *ids]).stdout.splitlines()
    services = {}
    if len(rows) != len(ids):
        raise Blocked("A pilha mudou durante a inspeção.")
    for cid, line in zip(ids, rows):
        raw = json.loads(line)
        key, state = checked_service(raw, selected, roots)
        if key in services or cid != state["id"]:
            raise Blocked("Serviços ambíguos. Confira nomes e réplicas na pilha local.")
        services[key] = state
    return selected, services
