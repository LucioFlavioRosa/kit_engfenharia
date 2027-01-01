"""Orçamento por execução e recuperação de cópias descartáveis interrompidas."""

from __future__ import annotations

import os
import re
import shutil
import stat
from contextlib import contextmanager
from uuid import uuid4

import psutil

from .core import Blocked, contained, home, load, write
from .integration import budget
from .platform_check import docker

GIB = 1024**3


def assess(maximum, cpus, memory, free, disk):
    if disk < 1 or free < 0.5:
        raise Blocked(
            "Recursos críticos. Libere memória ou espaço em disco antes dos testes. Nenhum cache foi apagado."
        )
    limit = budget(cpus, int(memory * GIB), maximum)
    if free < 3 or disk < 3:
        limit = 1
    elif free < 5:
        limit = min(limit, 2)
    return {
        "cpu_limit": limit,
        "available_gib": round(free, 2),
        "disk_gib": round(disk, 2),
        "docker_memory_gib": round(memory, 2),
        "pressure": free < 3 or disk < 5,
    }


def measure(maximum, folder):
    try:
        cpu, mem = map(
            int, docker(["info", "--format", "{{.NCPU}} {{.MemTotal}}"]).stdout.split()
        )
    except (ValueError, OSError) as exc:
        raise Blocked("Confira os recursos disponíveis no Docker local.") from exc
    return assess(
        maximum,
        cpu,
        mem / GIB,
        psutil.virtual_memory().available / GIB,
        shutil.disk_usage(folder).free / GIB,
    )


def active(pid, started):
    try:
        return abs(psutil.Process(pid).create_time() - started) < 0.01
    except psutil.NoSuchProcess:
        return False
    except (OSError, psutil.Error):
        return True


def cleanup(path):
    # Objetos empacotados do Git são somente leitura no Windows.
    def readonly(function, target, error):
        if (
            os.name != "nt"
            or not isinstance(error[1], PermissionError)
            or os.path.islink(target)
        ):
            raise error[1]
        os.chmod(target, stat.S_IWRITE)
        function(target)

    shutil.rmtree(path, onerror=readonly)


def recover():
    """Somente operações com registro privado, processo morto e rótulo e nome exatos."""
    root = contained(home(), "runs")
    recovered = 0
    if not root.is_dir():
        return recovered
    for item in root.iterdir():
        key = item.name
        if (
            not re.fullmatch("[a-f0-9]{32}", key)
            or item.is_symlink()
            or not item.is_dir()
        ):
            continue
        try:
            path = contained(root, key)
            ticket = load(contained(path, "owner.json"))
            if (
                not isinstance(ticket, dict)
                or ticket.get("id") != key
                or type(ticket.get("pid")) is not int
                or ticket["pid"] <= 0
                or type(ticket.get("started")) not in (float, int)
                or ticket["started"] <= 0
                or active(ticket["pid"], ticket["started"])
            ):
                continue
            if {x.name for x in path.iterdir()} - {
                "owner.json",
                "project",
                "driver",
            }:
                continue
        except (ValueError, OSError, OverflowError):
            continue
        for prefix in ("kit-check-", "kit-test-"):
            name = prefix + key
            label = "label=io.kit.local=" + name
            data = docker(
                [
                    "ps",
                    "-a",
                    "--no-trunc",
                    "--filter",
                    label,
                    "--format",
                    "{{.ID}} {{.Names}}",
                ]
            )
            for row in data.stdout.splitlines():
                ident, _, alias = row.partition(" ")
                if re.fullmatch("[a-f0-9]{64}", ident) and (
                    alias == name
                    if prefix == "kit-check-"
                    else re.fullmatch(
                        name
                        + r"(?:-(?:postgres[0-3]|azurite[0-3]|edge)|[-_](?:api|web|pace)[01][-_]1|-own-[\w.-]+)",
                        alias,
                    )
                ):
                    docker(["container", "rm", "--force", "-v", ident], timeout=90)
            if prefix == "kit-test-":
                data = docker(
                    [
                        "network",
                        "ls",
                        "--no-trunc",
                        "--filter",
                        label,
                        "--format",
                        "{{.ID}} {{.Name}}",
                    ]
                )
                for row in data.stdout.splitlines():
                    ident, _, alias = row.partition(" ")
                    if alias in (name, name + "-edge") and re.fullmatch(
                        "[a-f0-9]{64}", ident
                    ):
                        docker(["network", "rm", ident])
        if (path / "project" / "kit-compose.json").is_file():
            stack = "kit-test-" + key
            tagged = docker(
                [
                    "image",
                    "ls",
                    "--filter",
                    "label=io.kit.local=" + stack,
                    "--format",
                    "{{.Repository}}:{{.Tag}}",
                ]
            )
            for tag in tagged.stdout.splitlines():
                if re.fullmatch(r"kit-own:" + key + r"-[a-z0-9][a-z0-9_.-]*", tag):
                    docker(["image", "rm", tag], timeout=120)
        cleanup(path)
        recovered += 1
    return recovered


@contextmanager
def lease():
    key = uuid4().hex
    path = contained(home(), "runs", key)
    path.mkdir(exist_ok=False, parents=True, mode=0o700)
    owner = psutil.Process()
    write(
        path / "owner.json",
        {"id": key, "pid": owner.pid, "started": owner.create_time()},
    )
    try:
        yield key, path
    finally:
        cleanup(path)
