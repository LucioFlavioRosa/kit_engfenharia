"""Operações contra o projeto Compose local identificado pelo cliente e pela pasta."""

from __future__ import annotations

import copy
import json
import re
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from quality_gates.redaction import sanitize

from . import native, stack
from .core import Blocked, run
from .platform_check import docker, engine

ACTIONS = (
    "up",
    "down",
    "restart",
    "status",
    "logs",
    "stats",
    "test",
    "check",
    "quick",
    "seed",
    "migrate",
    "smoke",
    "reset",
    "clean",
)
TESTS = {"test", "check", "quick"}


def order(services, selected):
    done = []
    pending = set()

    def visit(key):
        if key in pending or key not in services:
            raise Blocked(
                "Dependência inválida ou circular. Confira a lista de serviços."
            )
        if key not in done:
            pending.add(key)
            for parent in services[key].get("depends_on", []):
                visit(parent)
            pending.remove(key)
            done.append(key)

    for name in selected or services:
        visit(name)
    return done


def execution_order(config, keys):
    services = {
        **config.compose["services"],
        **{k: config.meta[k] for k in config.native},
    }
    return order(services, keys)


def inspect_service(info):
    state = info["State"]
    current = state.get("Status", "stopped")
    if state.get("Running"):
        current = state.get("Health", {}).get("Status", "running")
    ports = {}
    for key, bindings in (info.get("NetworkSettings", {}).get("Ports") or {}).items():
        for port in bindings or []:
            if port["HostIp"] != "127.0.0.1":
                raise Blocked(
                    "Porta exposta além de localhost. Interrompa o ambiente e confira o Compose."
                )
            ports[key.split("/")[0]] = port["HostPort"]
    return {
        "state": current,
        "ports": ports,
        "addresses": ["127.0.0.1:" + p for p in ports.values()],
    }


def readiness(expected, states):
    pending = [
        k
        for k in expected
        if states.get(k, {}).get("state") not in ("running", "healthy")
    ]
    unchecked = [k for k in expected if states.get(k, {}).get("state") == "running"]
    return {
        "ready": bool(expected) and not pending and not unchecked,
        "pending": pending,
        "unchecked": unchecked,
        "services": states,
    }


def rendered(config, tmp, project):
    data = copy.deepcopy(config.compose)
    for service, spec in data["services"].items():
        spec["labels"] = {"io.kit.local": project}
        if spec.get("ports"):
            # Uma rede interna sozinha impede o mapeamento de portas no Engine 20.
            # A rede adicional pertence exclusivamente a este projeto e só aos serviços expostos.
            data["networks"]["local"] = {"labels": {"io.kit.local": project}}
            spec["networks"] = ["default", "local"]
        if "build" in spec:
            spec["build"]["labels"] = {"io.kit.build": project}
        if service in config.files:
            folder = tmp / service
            folder.mkdir()
            for filename, blob in config.files[service].items():
                (folder / filename).write_bytes(
                    blob if isinstance(blob, bytes) else blob.encode()
                )
            spec["build"]["context"] = str(folder)
    for vol in data["volumes"].values():
        vol["labels"] = {"io.kit.local": project}
    data["networks"]["default"]["labels"] = {"io.kit.local": project}
    return data


def assert_owned(project):
    for kind, cmd in (
        ("volume", ["volume", "ls", "-q"]),
        ("network", ["network", "ls", "-q"]),
        ("container", ["ps", "-aq"]),
    ):
        ids = docker(
            [*cmd, "--filter", "label=com.docker.compose.project=" + project]
        ).stdout.split()
        if not ids:
            continue
        fmt = "{{json .Labels}}" if kind != "container" else "{{json .Config.Labels}}"
        rows = docker([kind, "inspect", "--format", fmt, *ids]).stdout
        if len(rows.splitlines()) != len(ids) or any(
            (json.loads(row) or {}).get("io.kit.local") != project
            for row in rows.splitlines()
        ):
            raise Blocked(
                "O projeto Compose contém recursos que o kit não criou. Nenhum deles será alterado."
            )


def release_builds(spec, project):
    # O Compose antigo pode manter as tags quando down --rmi local termina com êxito.
    names = {
        project + separator + key + ":latest"
        for key, service in spec["services"].items()
        if "build" in service
        for separator in ("-", "_")
    }
    if not names:
        return
    tagged = docker(
        [
            "image",
            "ls",
            "--filter",
            "label=io.kit.build=" + project,
            "--format",
            "{{.Repository}}:{{.Tag}}",
        ]
    ).stdout.splitlines()
    for ref in sorted(names.intersection(tagged)):
        docker(
            ["image", "rm", ref],
            reason="A imagem local ainda está em uso. Confira os recursos antes de repetir a limpeza.",
        )


@contextmanager
def compose(config):
    if not config.compose["services"]:
        yield None
        return
    engine()
    project = config.project + ("-" + uuid4().hex[:10] if config.testing else "")
    assert_owned(project)
    with tempfile.TemporaryDirectory(prefix="kit-local-") as tmp:
        path = Path(tmp)
        spec = path / "compose.json"
        spec.write_text(json.dumps(rendered(config, path, project)), encoding="utf-8")
        (path / ".env").touch()

        def invoke(*args, check=True, timeout=90):
            return docker(
                [
                    "compose",
                    "--ansi",
                    "never",
                    "-p",
                    project,
                    "--project-directory",
                    str(path),
                    "--env-file",
                    str(path / ".env"),
                    "-f",
                    str(spec),
                    *args,
                ],
                check=check,
                timeout=timeout,
                reason="O Compose não concluiu "
                + args[0]
                + ". Confira as imagens, a configuração local e kit logs.",
            )

        invoke("config", "-q")
        try:
            yield invoke
        finally:
            if config.testing:
                assert_owned(project)
                invoke(
                    "down",
                    "--volumes",
                    "--timeout",
                    "4",
                )
                release_builds(config.compose, project)


def local_addresses(states, dependencies):
    result = {}
    for key in dependencies:
        for port, host in states.get(key, {}).get("ports", {}).items():
            variable = "KIT_" + key.upper().replace("-", "_") + "_" + port
            if variable in result:
                raise Blocked("Nomes de serviço ambíguos para acesso híbrido.")
            result[variable] = "127.0.0.1:" + host
    return result


def statuses(config, invoke, keys):
    output = {}
    if invoke:
        ids = invoke("ps", "--all", "--quiet").stdout.split()
        if ids:
            details = docker(["inspect", *ids]).stdout
            for info in json.loads(details):
                labels = info["Config"]["Labels"]
                key = labels["com.docker.compose.service"]
                if (
                    key in keys
                    and labels.get("com.docker.compose.oneoff", "False").lower()
                    != "true"
                ):
                    output[key] = inspect_service(info)
    for key in keys:
        if key in config.native:
            links = local_addresses(output, config.meta[key].get("depends_on", []))
            output[key] = native.status(config, key, links)
    for key, row in output.items():
        if key in config.native:
            continue
        exposed = {
            p.split(":")[-1] for p in config.compose["services"][key].get("ports", [])
        }
        if row["state"] in ("healthy", "running") and not exposed.issubset(
            row["ports"]
        ):
            row["state"] = "unpublished"
    return output


def wait(config, invoke, keys, timeout):
    until = time.monotonic() + timeout
    while True:
        result = readiness(keys, statuses(config, invoke, keys))
        if not result["pending"]:
            return result
        if time.monotonic() >= until or any(
            row["state"] in ("unhealthy", "exited", "dead", "unpublished", "stale")
            for row in result["services"].values()
        ):
            raise Blocked(
                "Serviço sem saúde confirmada: "
                + ", ".join(result["pending"])
                + ". Confira kit logs. O estado foi preservado."
            )
        time.sleep(1)


def start(config, invoke, keys, timeout):
    requested = [k for k in keys if k not in config.native]
    if requested:
        before = statuses(config, invoke, requested)
        owned = {
            (key, host, port)
            for key, row in before.items()
            for port, host in row["ports"].items()
        }
        config.check_ports(owned)
        invoke("up", "--build", "-d", *requested, timeout=max(timeout, 600))
    if (any(k in config.native for k in keys) and requested) and (
        not wait(config, invoke, requested, timeout)["ready"]
    ):
        raise Blocked(
            "Confira a saúde das dependências Docker antes de iniciar processos locais."
        )
    for key in keys:
        if key in config.native:
            links = local_addresses(
                statuses(config, invoke, requested),
                config.meta[key].get("depends_on", []),
            )
            native.start(config, key, links)
            if not wait(config, invoke, execution_order(config, [key]), timeout)[
                "ready"
            ]:
                raise Blocked(f"Declare uma verificação de saúde para {key}.")
    result = wait(config, invoke, keys, timeout)
    for key in keys:
        if (
            "smoke" in config.meta[key] and config.meta[key].get("role") != "database"
        ) and (not task(config, invoke, key, "smoke")["ok"]):
            raise Blocked(
                f"Falha de comunicação em {key}. Confira as dependências locais."
            )
    return result


def service_tests(cmd, output):
    # Tarefas de serviço não são gates. Recusar uma suíte reconhecida sem resumo ou com pulos.
    text = sanitize(output)
    vitest_summary = re.findall(r"(?m)^\s*Tests\s+(.+)$", text)
    if vitest_summary:
        text = vitest_summary[-1]
    pytest_run = any(Path(part).stem in ("pytest", "py.test") for part in cmd)
    vitest_run = any(Path(part).stem == "vitest" for part in cmd)
    if not (
        pytest_run
        or vitest_run
        or re.search(r"(?m)^.*\b\d+ (passed|skipped|failed)\b", text)
    ):
        return None
    stats = {
        key: sum(map(int, re.findall(r"\b(\d+) " + key + r"\b", text)))
        for key in ("passed", "skipped", "failed", "deselected")
    }
    stats["complete"] = bool(
        stats["passed"]
        and not (stats["failed"] or stats["skipped"] or stats["deselected"])
    )
    return stats


def task(config, invoke, key, action):
    start = time.monotonic()
    cmd = stack.command(config.meta[key].get(action))
    if key in config.native:
        if action in {"migrate", "seed"}:
            raise Blocked(
                "Use um serviço de banco isolado no Docker para migrations e dados sintéticos."
            )
        cwd = config.paths[key]
        proc = run(cmd, cwd=cwd, env=native.native_env(cwd), check=False, timeout=1200)
    elif action in TESTS:
        proc = invoke(
            "run", "--rm", "-T", "--no-deps", key, *cmd, check=False, timeout=1200
        )
    else:
        spec = config.compose["services"][key]
        if action in {"migrate", "seed"}:
            if config.meta[key]["role"] != "database" or not spec.get(
                "image", ""
            ).startswith(("postgres:", "mysql:", "mariadb:")):
                raise Blocked("A carga exige um banco local identificado.")
            if cmd[0] not in ("psql", "mysql", "mariadb") or any(
                p.startswith(("-h", "--host", "--service")) or "://" in p for p in cmd
            ):
                raise Blocked("Use somente a conexão local do banco.")
        proc = invoke("exec", "-T", key, *cmd, check=False, timeout=180)
    counts = (
        service_tests(cmd, proc.stdout + "\n" + proc.stderr)
        if action in TESTS
        else None
    )
    return {
        "service": key,
        "seconds": round(time.monotonic() - start, 3),
        "test_summary": counts,
        "ok": proc.returncode == 0 and (counts is None or counts["complete"]),
        "code": proc.returncode,
        "coverage": [
            line.strip()[:100]
            for line in sanitize(proc.stdout).splitlines()
            if line.strip().startswith("Coverage:")
        ][:2],
    }


def tasks(config, invoke, keys, action, timeout):
    selected = [k for k in keys if action in config.meta[k]]
    if not selected:
        raise Blocked(
            f"Nenhum serviço declara {action}. Configure a tarefa no kit.toml."
        )
    if action in TESTS and invoke:
        deps = set()
        for key in selected:
            if key in config.native and config.meta[key].get("depends_on"):
                raise Blocked(
                    "Use um perfil Docker para testar com dependências descartáveis. O teste nativo não deve apontar para a base de desenvolvimento."
                )
            if key not in config.native:
                deps.update(order(config.compose["services"], [key])[:-1])
        if deps:
            invoke("up", "--build", "-d", *sorted(deps), timeout=600)
            if not wait(config, invoke, sorted(deps), timeout)["ready"]:
                raise Blocked(
                    "Defina a verificação de saúde de cada dependência dos testes."
                )
        builds = [
            k for k in selected if "build" in config.compose["services"].get(k, {})
        ]
        if builds:
            invoke("build", *builds, timeout=600)
    rows = [task(config, invoke, k, action) for k in selected]
    return {"ok": all(row["ok"] for row in rows), "tasks": rows}


def execute(env, action, *, services=(), trust=False, confirm=None, timeout=60):
    if action not in ACTIONS or not 1 <= timeout <= 1800:
        raise Blocked("Operação ou limite de tempo inválido.")
    if action in {"reset", "seed", "migrate"} and confirm != env["client"]:
        raise Blocked(
            "Confira o destino e confirme com --confirm seguido do apelido do cliente."
        )
    config = stack.plan(
        env, testing=action in TESTS, stopping=action in ("down", "clean", "reset")
    )
    if set(services) - config.meta.keys():
        raise Blocked("Serviço fora do ambiente selecionado.")
    if services and action in ("down", "reset", "clean", "restart"):
        raise Blocked("Esta operação abrange todo o ambiente. Confira o cliente.")
    if action not in ("down", "clean", "reset"):
        config.authorize(trust)
    keys = list(services or config.meta)
    ordered = execution_order(config, keys)
    with compose(config) as invoke:
        if action in ("down", "restart", "clean", "reset"):
            for key in reversed(ordered):
                if key in config.native:
                    native.stop(config, key)
            if invoke:
                invoke(
                    "down",
                    "--timeout",
                    "5",
                    *(["--volumes"] if action == "reset" else []),
                )
                if action in ("reset", "clean"):
                    release_builds(config.compose, config.project)
            if action != "restart":
                return {"ok": True, "persistent_volumes_preserved": action != "reset"}
        if action in ("up", "restart"):
            return start(config, invoke, ordered, timeout)
        if action == "status":
            return readiness(ordered, statuses(config, invoke, ordered))
        if action == "logs":
            if not invoke:
                raise Blocked("Consulte os logs locais da aplicação nativa.")
            logs = invoke(
                "logs",
                "--no-color",
                "--tail",
                "30",
                *([k for k in keys if k not in config.native]),
            ).stdout
            return {"logs": sanitize(logs)[-5000:]}
        if action == "stats":
            ids = invoke("ps", "-q").stdout.split() if invoke else []
            return {
                "usage": docker(
                    [
                        "stats",
                        "--no-stream",
                        "--format",
                        "{{.Name}} {{.CPUPerc}} {{.MemUsage}}",
                        *ids,
                    ]
                ).stdout.splitlines()
                if ids
                else [],
                "native": {k: native.status(config, k) for k in config.native},
            }
        return tasks(config, invoke, keys, action, timeout)
