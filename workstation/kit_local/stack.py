"""Plano de ambiente sem escrita. O Compose normalizado nunca é salvo no checkout."""

from __future__ import annotations

import hashlib
import json
import re
import socket
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

import yaml
from quality_gates.adoption.files import read

from .core import Blocked, contained, home, load, name, write
from .maintenance import compatible, policy, policy_bytes
from .projects import verified

FILES = ("compose.yaml", "compose.yml", "docker-compose.yml", "docker-compose.yaml")
ALLOWED = {
    "image",
    "build",
    "command",
    "entrypoint",
    "working_dir",
    "ports",
    "expose",
    "environment",
    "volumes",
    "depends_on",
    "healthcheck",
    "restart",
    "user",
    "read_only",
    "tmpfs",
    "init",
    "platform",
    "mem_limit",
    "cpus",
    "stop_grace_period",
    "shm_size",
}
META = {
    "runtime",
    "role",
    "port",
    "host_port",
    "health",
    "smoke",
    "migrate",
    "seed",
    "test",
    "check",
    "quick",
    "native",
    "workdir",
}
IMAGES = {"python": "python:3.12-slim", "node": "node:22-slim"}
DB_KEYS = {
    "DATABASE_URL",
    "DB_HOST",
    "PGHOST",
    "REDIS_URL",
    "DATABASE_HOST",
    "POSTGRES_HOST",
}
PROD = re.compile(r"\b(prod|production|producao|produção)\b", re.IGNORECASE)


def identifier(value):
    if (
        not isinstance(value, str)
        or not re.fullmatch(r"[a-z][a-z0-9_-]{0,50}", value)
        or PROD.search(value.replace("_", " "))
    ):
        raise Blocked("Nome de serviço ou volume inválido. Selecione um destino local.")
    return value


def command(value):
    if (
        not isinstance(value, list)
        or not value
        or not all(isinstance(x, str) and x and "\0" not in x for x in value)
    ):
        raise Blocked(
            "Declare os argumentos em uma lista de textos, sem comandos de shell concatenados."
        )
    return value


def endpoint(value):
    fields = str(value).split(":")
    if len(fields) > 3 or (len(fields) == 3 and fields[0] != "127.0.0.1"):
        raise Blocked("Permita acesso às portas apenas em 127.0.0.1.")
    port = fields[-1].removesuffix("/tcp")
    host = fields[-2] if len(fields) > 1 else ""
    if (
        not port.isdigit()
        or not 0 < int(port) < 65536
        or (host and (not host.isdigit() or not 0 < int(host) < 65536))
    ):
        raise Blocked("Escolha uma porta TCP entre 1 e 65535.")
    return f"127.0.0.1:{host}:{port}"


def compose_source(root, settings):
    options = [f for f in FILES if (root / f).exists()]
    if "compose" in settings:
        options = [settings["compose"]]
    if len(options) > 1:
        raise Blocked("Há mais de um Compose. Indique kit.compose em kit.toml.")
    if not options:
        return {}
    path = contained(root, options[0])
    if not path.is_file() or path.stat().st_size > 512000:
        raise Blocked("Compose indisponível ou muito grande. Confira kit.compose.")
    raw = path.read_text(encoding="utf-8")
    try:
        if any(
            isinstance(t, (yaml.tokens.AliasToken, yaml.tokens.AnchorToken))
            for t in yaml.scan(raw)
        ):
            raise Blocked("Expanda as âncoras no Compose local antes da validação.")
        data = yaml.safe_load(raw)
    except yaml.YAMLError as exc:
        raise Blocked("Revise o YAML do Compose local.") from exc
    if not isinstance(data, dict) or data.keys() - {
        "services",
        "volumes",
        "networks",
        "version",
        "name",
    }:
        raise Blocked(
            "O Compose exige uma configuração local específica. Indique kit.compose."
        )
    if data.get("networks", {}) not in (
        {},
        {"default": None},
        {"default": {}},
        {"default": {"internal": True}},
    ):
        raise Blocked("Use uma rede privada exclusiva no Compose de desenvolvimento.")
    if not isinstance(data.get("services"), dict):
        raise Blocked("Defina services no Compose local.")
    return data


def mount(root, value, volumes, testing):
    if not isinstance(value, str):
        raise Blocked("Use volumes locais no formato origem:destino.")
    parts = value.split(":")
    if len(parts) not in (2, 3) or (len(parts) == 3 and parts[2] not in ("ro", "rw")):
        raise Blocked("Use um volume nomeado ou uma pasta relativa local.")
    src, dest = parts[:2]
    if (
        not dest.startswith("/")
        or ".sock" in value
        or ".." in PurePosixPath(dest).parts
    ):
        raise Blocked("Destino de volume inválido.")
    if src.startswith("."):
        path = contained(root, src)
        if not path.exists() or src.startswith(".."):
            raise Blocked("A pasta montada deve existir dentro do projeto.")
        if testing and (len(parts) < 3 or parts[2] != "ro"):
            raise Blocked(
                "Testes descartáveis exigem código montado em leitura ou imagem com código."
            )
        parts[0] = str(path)
    elif src not in volumes:
        raise Blocked(
            "Defina o volume local no Compose. Volumes externos não são aceitos."
        )
    return ":".join(parts)


def build_spec(root, value):
    if isinstance(value, str):
        value = {"context": value}
    if not isinstance(value, dict) or value.keys() - {
        "context",
        "dockerfile",
        "target",
    }:
        raise Blocked("Confirme um contexto de build simples e local.")
    context = contained(root, value.get("context", "."))
    dockerfile = contained(context, value.get("dockerfile", "Dockerfile"))
    if not dockerfile.is_file():
        raise Blocked("Dockerfile ausente. Confira o contexto do serviço.")
    return {**value, "context": str(context)}


def generated(root, runtime):
    if runtime not in IMAGES:
        raise Blocked("Escolha runtime python ou node, ou informe uma imagem aprovada.")
    body = [f"FROM {IMAGES[runtime]}", "WORKDIR /opt"]
    files = {}
    if runtime == "python":
        body.append("ENV PYTHONDONTWRITEBYTECODE=1")
        if (root / "requirements.txt").is_file():
            files["requirements.txt"] = read(root, "requirements.txt")
            body.extend(
                [
                    "COPY requirements.txt .",
                    "RUN python -m pip install --no-cache-dir -r requirements.txt",
                ]
            )
    elif (root / "package.json").is_file():
        if not (root / "package-lock.json").is_file():
            raise Blocked(
                "Geração para npm requer package-lock.json. Use o Dockerfile do projeto com outro gerenciador."
            )
        for file in ("package.json", "package-lock.json"):
            files[file] = read(root, file)
        body.extend(
            [
                "COPY package*.json ./",
                "RUN npm ci",
                "ENV PATH=/opt/node_modules/.bin:$PATH",
            ]
        )
    body.append("WORKDIR /opt/app")
    return {"Dockerfile": "\n".join(body) + "\n", **files}


def autodetect(root, key):
    if (root / "Dockerfile").is_file():
        return {key: {"build": "."}}
    if (root / "package.json").is_file():
        package = load(contained(root, "package.json"))
        scripts = package.get("scripts", {})
        script = next((k for k in ("dev", "start") if k in scripts), None)
        if script:
            return {
                key: {
                    "runtime": "node",
                    "command": ["npm", "run", script],
                    "test": ["npm", "test"],
                }
            }
    if (root / "manage.py").is_file():
        return {
            key: {
                "runtime": "python",
                "command": ["python", "manage.py", "runserver", "0.0.0.0:8000"],
                "port": 8000,
                "test": ["python", "manage.py", "test"],
            }
        }
    return {}


def services_for(root, key, settings):
    data = compose_source(root, settings)
    services = data.get("services", {})
    for service, values in policy(root).get("services", {}).items():
        if not isinstance(values, dict):
            raise Blocked("Cada serviço precisa de uma tabela própria.")
        services[service] = {**services.get(service, {}), **values}
    return services or autodetect(root, key), data.get("volumes", {})


@dataclass
class Stack:
    client: str
    project: str
    testing: bool
    compose: dict = field(
        default_factory=lambda: {
            "services": {},
            "volumes": {},
            "networks": {"default": {"internal": True}},
        }
    )
    files: dict = field(default_factory=dict)
    meta: dict = field(default_factory=dict)
    paths: dict = field(default_factory=dict)
    inputs: dict = field(default_factory=dict)
    native: dict = field(default_factory=dict)

    def fingerprint(self):
        hashes = {
            service: {
                file: hashlib.sha256(
                    content if isinstance(content, bytes) else content.encode()
                ).hexdigest()
                for file, content in files.items()
            }
            for service, files in self.files.items()
        }
        return hashlib.sha256(
            json.dumps(
                [self.compose, self.meta, self.inputs, hashes, self.native],
                sort_keys=True,
            ).encode()
        ).hexdigest()

    def authorize(self, trust):
        path = contained(home(), "trust", name(self.client), self.project + ".json")
        digest = self.fingerprint()
        if load(path, {}).get("hash") == digest:
            return
        if not trust:
            raise Blocked(
                "Configuração nova ou alterada. Confira os arquivos, scripts e imagens. Use --trust apenas com autorização."
            )
        write(path, {"hash": digest})

    def check_ports(self, owned):
        requested = set()
        for key, spec in self.compose["services"].items():
            for port in spec.get("ports", []):
                _, host, internal = port.split(":")
                if not host:
                    continue
                if host in requested:
                    raise Blocked(
                        f"Porta {host} repetida. Remova a porta fixa de um dos serviços."
                    )
                requested.add(host)
                if (key, host, internal) in owned:
                    continue
                try:
                    with socket.socket() as sock:
                        sock.bind(("127.0.0.1", int(host)))
                except OSError as e:
                    raise Blocked(
                        f"Porta {host} ocupada. Use uma porta dinâmica ou outra porta local. Nenhum serviço foi encerrado."
                    ) from e

    def summary(self):
        return {
            "project": self.project,
            "services": {
                k: {
                    "image": v.get("image", "build local"),
                    "ports": v.get("ports", []),
                    "role": self.meta[k]["role"],
                    "depends_on": list(v.get("depends_on", [])),
                }
                for k, v in self.compose["services"].items()
            },
            "native": sorted(self.native),
            "tasks": {
                key: sorted(
                    set(meta) & {"test", "check", "quick", "smoke", "migrate", "seed"}
                )
                for key, meta in self.meta.items()
            },
            "generated": {k: v["Dockerfile"] for k, v in self.files.items()},
            "configuration": self.fingerprint()[:12],
        }


def validate_environment(spec, services):
    values = spec.get("environment", {})
    if isinstance(values, list):
        if any("=" not in x for x in values):
            raise Blocked(
                "Não herde segredos do terminal. Declare referências locais aprovadas."
            )
        values = dict(v.split("=", 1) for v in values)
    if not isinstance(values, dict) or any(v is None for v in values.values()):
        raise Blocked(
            "Declare variáveis explícitas para o ambiente de desenvolvimento."
        )
    from quality_gates.redaction import SECRET_NAME

    for key, value in values.items():
        if (
            key == "POSTGRES_HOST_AUTH_METHOD"
            and value == "trust"
            and spec.get("image", "").startswith("postgres:")
            and not spec.get("ports")
        ):
            continue
        if not isinstance(key, str) or SECRET_NAME.search(key):
            raise Blocked(
                "Remova credenciais literais da configuração de serviços. Use dados sintéticos locais."
            )
        if PROD.search(str(value)) or "://" in str(value):
            raise Blocked(
                "Destino externo ou de produção. Selecione somente serviços locais."
            )
        if key.upper() in DB_KEYS and value not in services:
            raise Blocked(
                "O banco ou cache deve pertencer ao ambiente local do cliente."
            )


def add_service(config, root, key, raw, env):
    identifier(key)
    if isinstance(raw, dict) and "container_name" in raw:
        from .own_stack import private_volume

        if not private_volume({"name": raw["container_name"]}):
            raise Blocked("Nome fixo de contêiner inválido.")
        # O Compose gera o nome a partir do identificador privado do projeto.
        raw = {k: v for k, v in raw.items() if k != "container_name"}
    if not isinstance(raw, dict) or raw.keys() - ALLOWED - META:
        raise Blocked(
            f"Opção de serviço não suportada em {key}. Use um Compose local restrito."
        )
    if "$" in json.dumps(raw):
        raise Blocked(
            "O Compose requer interpolação. Forneça um perfil local sem variáveis herdadas ou segredos."
        )
    meta = {k: v for k, v in raw.items() if k in META}
    for action in ("smoke", "test", "check", "quick", "migrate", "seed"):
        if action in meta:
            command(meta[action])
    config.paths[key] = root
    spec = {k: v for k, v in raw.items() if k in ALLOWED}
    if env["mode"] == "native" or (env["mode"] == "hybrid" and meta.get("native")):
        if "health" in meta:
            command(meta["health"])
        if spec.keys() - {"command", "depends_on"}:
            raise Blocked(
                "O serviço nativo admite command e depends_on. Use um perfil próprio sem opções de container."
            )
        meta["depends_on"] = list(spec.get("depends_on", []))
        meta.setdefault("role", "application")
        config.native[key] = command(spec.get("command"))
        config.meta[key] = meta
        return
    if (meta.get("role") == "database" or role(key, spec) == "database") and (
        spec.get("ports") or "port" in meta
    ):
        auth = spec.get("environment", {})
        if "trust" in json.dumps(auth).lower():
            raise Blocked("O banco sem senha deve permanecer na rede privada.")
    if "build" in spec:
        spec["build"] = build_spec(root, spec["build"])
        file = Path(spec["build"]["context"]) / spec["build"].get(
            "dockerfile", "Dockerfile"
        )
        config.inputs[str(file)] = hashlib.sha256(file.read_bytes()).hexdigest()
    if not spec.get("build") and not spec.get("image"):
        if (root / "Dockerfile").is_file():
            spec["build"] = build_spec(root, ".")
        else:
            config.files[key] = generated(root, meta.get("runtime"))
            spec["build"] = {"context": "@" + key}
    if "image" in spec and not re.fullmatch(
        r"[A-Za-z0-9._/-]+(?::[\w.-]+|@sha256:[0-9a-f]{64})?", spec["image"]
    ):
        raise Blocked("Confira a imagem local e o registro autorizado.")
    if "build" in spec and "image" in spec:
        raise Blocked(
            "Use só build local ou imagem, para não substituir uma tag compartilhada."
        )
    if "port" in meta:
        spec["ports"] = [str(meta.get("host_port", "")) + ":" + str(meta["port"])]
    if "health" in meta:
        spec["healthcheck"] = {
            "test": ["CMD", *command(meta["health"])],
            "interval": "2s",
            "timeout": "3s",
            "retries": 12,
        }
    if config.testing:
        spec.pop("ports", None)
        spec.pop("restart", None)
    else:
        spec["ports"] = [endpoint(p) for p in spec.get("ports", [])]
    spec["volumes"] = [
        mount(root, v, config.compose["volumes"], config.testing)
        for v in spec.get("volumes", [])
    ]
    if key in config.files:
        spec["volumes"].append(f"{root}:/opt/app:ro")
    meta.setdefault("role", role(key, spec))
    config.meta[key] = meta
    config.compose["services"][key] = spec


def role(key, spec):
    source = (key + " " + spec.get("image", "")).lower()
    for label, terms in {
        "database": ["postgres", "mysql", "maria", "database"],
        "cache": ["redis", "memcached"],
        "queue": ["rabbitmq", "kafka"],
        "worker": ["worker", "celery"],
    }.items():
        if any(x in source for x in terms):
            return label
    return "application"


def plan(env, testing=False, *, stopping=False):
    roots = verified(env)
    client = name(env["client"])
    suffix = hashlib.sha256((str(env["root"]) + "/" + client).encode()).hexdigest()[:10]
    config = Stack(
        client, "kit-" + client + "-" + suffix + ("-test" if testing else ""), testing
    )
    for alias, root in roots.items():
        settings = (
            policy(root).get("kit", {}) if stopping else compatible(root, env, "status")
        )
        services, volumes = services_for(root, alias, settings)
        if not services and not settings.get("library"):
            raise Blocked(
                f"Não foi possível inferir o comando de {alias}. Declare [services.{alias}] em kit.toml ou marque kit.library."
            )
        for filename in (
            "kit.toml",
            "package.json",
            "package-lock.json",
            "pyproject.toml",
            "requirements.txt",
            "Dockerfile",
            "quality-gates.toml",
        ):
            blob = (
                policy_bytes(root) or None
                if filename == "kit.toml"
                else read(root, filename)
            )
            if blob is not None:
                config.inputs[str(root / filename)] = hashlib.sha256(blob).hexdigest()
        for volume, spec in (volumes or {}).items():
            from .own_stack import private_volume

            if (spec and not private_volume(spec)) or volume in config.compose[
                "volumes"
            ]:
                raise Blocked(
                    "Volume externo, personalizado ou duplicado. Separe os nomes por projeto."
                )
            config.compose["volumes"][identifier(volume)] = {}
        for key, raw in services.items():
            if key in config.meta:
                raise Blocked(
                    "Dois projetos usam o mesmo nome de serviço. Defina nomes distintos."
                )
            add_service(config, root, key, raw, env)
    services = config.compose["services"]
    if not config.meta:
        raise Blocked(
            "Nenhum serviço identificado. Para uma biblioteca use kit install e kit gates."
        )
    for key, spec in services.items():
        validate_environment(spec, services)
        if set(spec.get("depends_on", [])) - services.keys():
            raise Blocked(
                f"Dependência desconhecida para {key}. Confira o cadastro dos repositórios."
            )
    return config
