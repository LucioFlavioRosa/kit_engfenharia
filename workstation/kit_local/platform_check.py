"""Pré-voo local sem consultar contas, modelos ou repositórios remotos."""

from __future__ import annotations

import json
import os
import platform
import re
import shutil
import sys
from pathlib import Path

from quality_gates.executables import front_compatible, locate, missing_flags, probe

from .core import Blocked, home, run
from . import private_node

MATRIX = json.loads(
    Path(__file__).with_name("compatibility.json").read_text(encoding="utf-8")
)
MODES = ("docker", "hybrid", "native")
TOOLS = {
    "git": ("Git.Git", "git", "git"),
    "node": ("OpenJS.NodeJS.22", "node@22", "nodejs"),
    "docker": ("Docker.DockerDesktop", "docker", "docker.io"),
    "codex": ("OpenAI.Codex", "codex", None),
    "claude": ("Anthropic.ClaudeCode", "claude-code", None),
}


def local_endpoint():
    selected = os.getenv("DOCKER_HOST")
    if not selected or os.getenv("DOCKER_CONTEXT"):
        selected = run(
            ["docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}"],
            timeout=8,
            reason="Selecione o contexto Docker local da máquina.",
        ).stdout.strip()
    safe = {
        "unix:///var/run/docker.sock",
        "npipe:////./pipe/docker_engine",
        "npipe:////./pipe/dockerDesktopLinuxEngine",
        f"unix://{Path.home()}/.docker/run/docker.sock",
        f"unix://{Path.home()}/.docker/desktop/docker.sock",
        f"unix:///run/user/{getattr(os, 'getuid', lambda: 0)()}/docker.sock",
    }
    if selected not in safe:
        raise Blocked(
            "O contexto Docker não é local reconhecido. Selecione o contexto local e confira DOCKER_HOST."
        )
    return selected


def docker(args, *, check=True, timeout=30, reason=None):
    endpoint = local_endpoint()
    # Docker Desktop busca o plugin Compose na instalação do Windows.
    windows = platform.system() == "Windows"
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper()
        in {
            "PATH",
            "HOME",
            "USERPROFILE",
            "SYSTEMROOT",
            "TEMP",
            "TMP",
            "TMPDIR",
            "APPDATA",
            "LOCALAPPDATA",
            "DOCKER_CONFIG",
            "COMSPEC",
            "PATHEXT",
        }
        or (windows and k.upper() == "PROGRAMFILES")
    }
    return run(
        ["docker", "--host", endpoint, *args],
        check=check,
        timeout=timeout,
        env=env,
        reason=reason
        or "Falha no Docker local. Confira o serviço e execute kit doctor.",
    )


def engine():
    version = docker(
        ["version", "--format", "{{.Server.Version}}"], timeout=10
    ).stdout.strip()
    compose = docker(
        ["compose", "version", "--short"],
        timeout=10,
        reason="O Docker respondeu, mas o Docker Compose não está disponível. Confira docker compose version no mesmo ambiente.",
    ).stdout.strip()
    if not version or not re.match(r"^v?(?:[2-9]|[1-9]\d+)\.", compose):
        raise Blocked("Instale Docker Compose v2 ou superior pelo canal autorizado.")
    stats = docker(
        ["info", "--format", "{{.Architecture}} {{.NCPU}} {{.MemTotal}}"], timeout=10
    ).stdout.split()
    return {"engine": version, "compose": compose, "resources": stats}


def software(tool):
    path = locate(tool)
    if not path:
        return None
    if tool in ("codex", "claude"):
        flags = missing_flags(path, tool)
        if flags is None:
            return "ajuda indisponível"
        if flags:
            return "incompatível (" + flags[0] + ")"
    version = probe(path, "--version")
    match = re.search(r"\b[vV]?(\d+\.\d+(?:\.\d+)?)", version)
    return match[1] if match else "versão não verificada"


def compatible(tool, version):
    if not version or not re.fullmatch(r"\d+\.\d+(?:\.\d+)?", version):
        return False
    if tool == "codegraph":
        return version == MATRIX["codegraph"]
    if tool == "node":
        return front_compatible(version)
    if tool == "git":
        return tuple(map(int, version.split(".")[:2])) >= (2, 28)
    return True


def diagnose(mode="docker", required=()):
    if mode not in MODES:
        raise Blocked("Escolha docker, hybrid ou native.")
    required = set(required) | {"git"}
    issues = []
    notices = []
    info = {}
    tools = ("git", "node", "npm", "npx", "codegraph", "codex", "claude")
    if required - set(tools):
        raise Blocked("A política exige uma ferramenta desconhecida.")
    for key in tools:
        version = software(key)
        info[key] = version
        if not compatible(key, version):
            msg = f"{key} ausente ou incompatível. Confira kit dependencies {key if key not in ('npm', 'npx') else 'node'}."
            if key == "node":
                msg = "Node local incompatível. Prefira Node 22 no container ou instale uma versão compatível em ambiente isolado."
            (issues if key in required else notices).append(msg)
    if mode != "native":
        try:
            if not locate("docker"):
                raise Blocked(
                    "Instale ou inicie o Docker local e confirme o licenciamento com o cliente."
                )
            info["docker"] = engine()
        except (Blocked, OSError) as e:
            issues.append(
                str(e)
                if isinstance(e, Blocked)
                else "Docker indisponível. Confira as permissões."
            )
    root = home()
    while not root.exists():
        root = root.parent
    if not os.access(root, os.W_OK):
        issues.append(
            "Sem permissão para o diretório do kit. Escolha uma pasta do usuário."
        )
    return {
        "state": "bloqueado" if issues else "parcial" if notices else "pronto",
        "system": platform.system(),
        "architecture": platform.machine(),
        "mode": mode,
        "python": platform.python_version(),
        "shell": Path(os.getenv("SHELL") or os.getenv("COMSPEC") or "unknown").name,
        "python_env": sys.prefix != sys.base_prefix,
        "previous_install": (home() / "current").exists(),
        "managers": [
            tool
            for tool in ("brew", "winget", "apt-get", "uv", "npm", "pip")
            if locate(tool)
        ],
        "free_bytes": shutil.disk_usage(root).free,
        "tools": info,
        "authentication": "não consultada",
        "issues": issues,
        "warnings": notices,
        "matrix": MATRIX,
    }


def dependency_command(key):
    os_name = platform.system()
    if key == "node":
        return [
            "node-portable",
            private_node.artifact(),
            "SHA-256",
            private_node.HASHES[private_node.artifact()],
        ]
    if key == "codegraph":
        return [
            "npm",
            "install",
            "--no-audit",
            "--no-fund",
            "--prefix",
            str(home() / "tools"),
            "--ignore-scripts",
            "--save-exact",
            "@colbymchenry/codegraph@" + MATRIX["codegraph"],
        ]
    if key not in TOOLS:
        raise Blocked("Dependência fora do catálogo.")
    win, mac, linux = TOOLS[key]
    if os_name == "Windows":
        return ["winget", "install", "--id", win, "--exact"]
    if os_name == "Darwin":
        return [
            "brew",
            "install",
            *(["--cask"] if key in ("docker", "codex", "claude") else []),
            mac,
        ]
    if not linux:
        raise Blocked("Instale a ferramenta pelo canal aprovado e repita kit doctor.")
    return [
        "apt-get",
        "install",
        linux,
        *(["docker-compose-v2"] if key == "docker" else []),
    ]


def usable(key):
    return compatible(key, software(key)) and (
        key != "node" or all(compatible(x, software(x)) for x in ("npm", "npx"))
    )


def dependencies(keys, *, apply=False):
    result = []
    for key in dict.fromkeys(keys):
        if key not in TOOLS and key != "codegraph":
            raise Blocked("Dependência fora do catálogo.")
        if usable(key):
            result.append(
                {"tool": key, "command": [], "applied": False, "verified": True}
            )
            continue
        cmd = dependency_command(key)
        applied = False
        if apply and key == "node":
            private_node.install()
            applied = True
        elif apply:
            if cmd[0] != "npm" and locate(key):
                raise Blocked(
                    "Versão existente incompatível. Isole a versão no projeto ou confirme a atualização fora do kit."
                )
            run(
                cmd,
                cwd=home().parent if cmd[0] == "npm" else None,
                timeout=1200,
                reason="O gerenciador não concluiu a instalação. Confira permissões e o canal aprovado antes de repetir.",
            )
            if cmd[0] == "npm":
                tools = home() / "tools" / "node_modules" / ".bin"
                os.environ["PATH"] = (
                    str(tools) + os.pathsep + os.environ.get("PATH", "")
                )
            applied = True
        result.append(
            {
                "tool": key,
                "command": cmd,
                "applied": applied,
                "verified": usable(key) if apply else None,
            }
        )
    return result


def ensure_node():
    if not usable("node"):
        if not dependencies(["node"], apply=True)[0]["verified"]:
            raise Blocked(
                "O Node privado não passou na verificação de node, npm e npx."
            )


def authentication():
    result = {}
    for tool, cmd in (
        ("codex", ["login", "status"]),
        ("claude", ["auth", "status", "--json"]),
    ):
        path = locate(tool)
        if not path:
            result[tool] = "absent"
            continue
        try:
            answer = run([path, *cmd], cwd=Path.home(), timeout=10, check=False)
            active = answer.returncode == 0
            if tool == "claude" and active:
                active = json.loads(answer.stdout).get("loggedIn") is True
            result[tool] = "active" if active else "login_required"
        except (ValueError, OSError):
            result[tool] = "unknown"
    return result


def missing(mode, *, index=False):
    """Requisitos do comando e dos gates. Os agentes são sempre opt-in."""
    tools = []
    if not compatible("git", software("git")):
        tools.append("git")
    if (mode != "docker" or (index and not usable("codegraph"))) and not all(
        compatible(key, software(key)) for key in ("node", "npm", "npx")
    ):
        tools.append("node")
    if mode != "native" and not compatible("docker", software("docker")):
        tools.append("docker")
    if index and not compatible("codegraph", software("codegraph")):
        tools.append("codegraph")
    return tools
