"""Dependências de teste privadas, sem portas no host nem acesso à pilha do cliente."""

from __future__ import annotations

import base64
import re
import secrets
import time
from contextlib import contextmanager
from uuid import uuid4

from .core import Blocked
from .platform_check import docker

CATALOG = {
    "postgres": "postgres:17-alpine",
    "azurite": "mcr.microsoft.com/azure-storage/azurite:3.33.0",
}
IMAGE = r"[a-z0-9][a-z0-9./_-]*(?::[\w.-]+|@sha256:[a-f0-9]{64})"


def postgres_image(value):
    """Aceitar versões suportadas e digests completos do repositório oficial."""
    if isinstance(value, str) and re.fullmatch(
        r"(?:docker[.]io/(?:library/)?)?postgres@sha256:[0-9a-f]{64}", value
    ):
        return True
    return isinstance(value, str) and bool(
        re.fullmatch(
            r"postgres:(?:1[2-9]|2\d)(?:\.\d+)?(?:-(?:alpine|bookworm|bullseye|trixie)(?:\d+\.\d+)?)?",
            value,
        )
    )


def valid_image(value):
    return (
        isinstance(value, str)
        and re.fullmatch(IMAGE, value) is not None
        and not value.endswith(":latest")
    )


def policy(options):
    if not isinstance(options, dict) or options.keys() - {
        "image",
        "build",
        "services",
        "database",
        "min_tests",
        "allowed_skips",
        "required_suites",
        "workers",
        "parallel",
        "driver",
    }:
        raise Blocked("Opção de validação desconhecida.")
    from .images import MODES

    if "build" in options and ("image" in options or options["build"] not in MODES):
        raise Blocked("Selecione uma imagem existente ou uma receita aprovada.")
    services = options.get("services", [])
    if (
        not isinstance(services, list)
        or not all(isinstance(s, str) and s in CATALOG for s in services)
        or len(set(services)) != len(services)
        or ("image" in options and not valid_image(options["image"]))
        or (
            "database" in options
            and (
                "postgres" not in services
                or not isinstance(options["database"], str)
                or not re.fullmatch("[a-z_][a-z0-9_]{0,62}", options["database"])
            )
        )
        or (
            options.get("driver", "postgresql")
            not in (
                "postgresql",
                "postgresql+psycopg2",
                "postgresql+psycopg",
                "postgresql+asyncpg",
            )
        )
        or ("driver" in options and "postgres" not in services)
        or type(options.get("parallel", False)) is not bool
        or type(options.get("workers", 4)) is not int
        or not 1 <= options.get("workers", 4) <= 4
        or type(options.get("min_tests", 1)) is not int
        or options.get("min_tests", 1) < 1
    ):
        raise Blocked(
            "Confira as imagens, serviços, limites e requisitos de testes por projeto."
        )
    for field in ("allowed_skips", "required_suites"):
        values = options.get(field, [])
        if (
            not isinstance(values, list)
            or len(values) > 200
            or not all(
                isinstance(v, str)
                and re.fullmatch(
                    r"[\w./:, \u0300-\u036f-]{1,200}"
                    if field == "allowed_skips"
                    else r"[\w./: -]{1,200}",
                    v,
                )
                and v.strip()
                for v in values
            )
        ):
            raise Blocked("Use nomes exatos de testes ou módulos, sem curingas.")
    return options


def budget(cpus, memory, maximum):
    # Reservar CPU para o sistema e pelo menos 2 GiB por grupo.
    return max(1, min(maximum, 4, cpus - 1, memory // (2 * 1024**3)))


def resolve(image):
    if not valid_image(image):
        raise Blocked("Selecione uma imagem local com versão explícita.")
    image_id = docker(
        ["image", "inspect", image, "--format", "{{.Id}}"],
        reason=f"Construa ou instale a imagem local aprovada de testes ({image}).",
    ).stdout.strip()
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", image_id):
        raise Blocked("Não foi possível fixar a imagem local.")
    return image_id


def wait_service(container, kind):
    check = (
        ["pg_isready", "-h", "127.0.0.1", "-U", "postgres"]
        if kind == "postgres"
        else [
            "node",
            "-e",
            "const s=require('net').connect(10000,'127.0.0.1',()=>s.end());s.on('error',()=>process.exit(1))",
        ]
    )
    end = time.monotonic() + 60
    while time.monotonic() < end:
        if not docker(["exec", container, *check], timeout=7, check=False).returncode:
            return
        time.sleep(0.5)
    raise Blocked(f"Serviço de teste indisponível · {kind}.")


def start_dependencies(options, groups, key, images):
    label = "io.kit.local=" + key
    credentials = []
    docker(["network", "create", "--internal", "--label", label, key])
    for i in range(groups):
        config = {}
        for kind, image in images.items():
            alias = kind + str(i)
            if kind == "postgres":
                db = options.get("database", "kit_test")
                password = secrets.token_hex(20)
                args = [
                    "-e",
                    "POSTGRES_PASSWORD=" + password,
                    "-e",
                    "POSTGRES_DB=" + db,
                    image,
                ]
                dsn = f"postgresql://postgres:{password}@{alias}:5432/{db}"
                config.update(
                    DATABASE_URL=dsn,
                    PGHOST=alias,
                    PGPORT="5432",
                    PGUSER="postgres",
                    PGPASSWORD=password,
                    PGDATABASE=db,
                    EXIGIR_BANCO_NOS_TESTES="1",
                    BANCO_URL_TESTE=dsn.replace(
                        "postgresql:", options.get("driver", "postgresql") + ":"
                    ),
                )
            else:
                token = base64.b64encode(secrets.token_bytes(64)).decode("ascii")
                args = [
                    "-e",
                    "AZURITE_ACCOUNTS=kittest:" + token,
                    image,
                    "azurite-blob",
                    "--blobHost",
                    "0.0.0.0",
                    "--skipApiVersionCheck",
                ]
                connection = (
                    "DefaultEndpointsProtocol=http;AccountName=kittest;AccountKey="
                    + token
                    + f";BlobEndpoint=http://{alias}:10000/kittest;"
                )
                config.update(
                    BLOB_URL_TESTE=connection,
                    AZURE_STORAGE_CONNECTION_STRING=connection,
                )
            container = docker(
                [
                    "run",
                    "-d",
                    "--name",
                    key + "-" + alias,
                    "--label",
                    label,
                    "--network",
                    key,
                    "--network-alias",
                    alias,
                    "--security-opt",
                    "no-new-privileges",
                    *args,
                ],
                timeout=60,
            ).stdout.strip()
            if not re.fullmatch("[a-f0-9]{64}", container):
                raise Blocked("Não foi possível identificar o serviço descartável.")
            wait_service(container, kind)
        credentials.append(config)
    return credentials


@contextmanager
def isolated_services(options, groups, operation=None, *, postgres=None):
    """Cada worker tem serviços próprios. Só excluir recursos com rótulo desta chamada."""
    services = options.get("services", [])
    if not services:
        yield "none", []
        return
    if postgres and not postgres_image(postgres):
        raise Blocked("Versão do PostgreSQL sem receita aprovada.")
    images = {
        kind: resolve(postgres if kind == "postgres" and postgres else CATALOG[kind])
        for kind in services
    }
    key = "kit-test-" + (operation or uuid4().hex)
    label = "io.kit.local=" + key
    try:
        credentials = start_dependencies(options, groups, key, images)
        yield key, credentials
    finally:
        ids = docker(
            ["ps", "-aq", "--no-trunc", "--filter", "label=" + label]
        ).stdout.split()
        if ids:
            docker(
                ["container", "rm", "--force", "-v", *ids],
                timeout=90,
                reason="Confira a limpeza dos serviços temporários de testes.",
            )
        networks = docker(
            ["network", "ls", "-q", "--no-trunc", "--filter", "label=" + label]
        ).stdout.split()
        if networks:
            docker(
                ["network", "rm", *networks],
                reason="Confira a limpeza da rede temporária de testes.",
            )
