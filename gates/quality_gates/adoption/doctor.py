"""Diagnóstico local sem instalar dependências, buscar referências ou chamar agentes."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import tomllib
from importlib import metadata

from .. import VERSION
from ..cli import assemble_gates, load_config
from ..common import CONFIG_FILE, run
from ..cross_review import Policy
from ..executables import front_compatible, locate, missing_flags, probe
from ..graph_context import VERSION as INDEX_VERSION
from .agents import DESTINATIONS, clients
from .files import STATE, digest, read, state, target
from .install import folder, has_architecture


def check(key, ok, hint, *, optional=False):
    status = "ok" if ok else ("warning" if optional else "error")
    return {"id": key, "status": status, "message": hint if not ok else "Disponível"}


def dependencies():
    missing = []
    for package in (
        "ruff",
        "import-linter",
        "vulture",
        "lizard",
        "diff-cover",
        "pytest-cov",
        "pytest",
    ):
        try:
            metadata.version(package)
        except metadata.PackageNotFoundError:
            missing.append(package)
    return check(
        "dependencies",
        not missing,
        "Reinstale o kit no ambiente atual. Faltam " + ", ".join(missing) + ".",
    )


def test_check(root, config, language):
    if not config.get("test_command"):
        return check("tests", False, "Configure test_command com geração de cobertura.")
    if language == "typescript" and config["test_command"] == "npm run test:coverage":
        folder_name = config.get("project_dir", "")
        name = (folder_name + "/" if folder_name else "") + "package.json"
        package = json.loads(read(root, name) or b"{}")
        return check(
            "tests",
            bool(package.get("scripts", {}).get("test:coverage")),
            "Defina o script test:coverage com LCOV ou ajuste test_command.",
        )
    if "{tests}" in config["test_command"]:
        tests = config.get("tests", "tests")
        return check(
            "tests",
            bool(tests) and (root if tests == "." else target(root, tests)).exists(),
            "Confira o diretório ou arquivo em tests.",
        )
    return check("tests", True, "")


def agent_check(client):
    path = locate(client)
    if not path:
        return check(
            client, False, f"Instale o CLI {client} se for usá-lo.", optional=True
        )
    missing = missing_flags(path, client)
    if missing is None:
        return check(
            client,
            False,
            f"Não foi possível verificar as opções de {client}. Confira --help.",
            optional=True,
        )
    if missing:
        return check(
            client,
            False,
            f"CLI incompatível. Atualize {client} e confira as opções ausentes: "
            + ", ".join(missing),
            optional=True,
        )
    return {
        "id": client,
        "status": "ok",
        "message": "Opções disponíveis. Login não verificado.",
    }


def node_check(language):
    node = locate("node")
    if not node or not locate("npx"):
        return check("node", False, "Instale Node.js e npx. Use Node 22 para o front.")
    if language == "typescript" and not front_compatible(probe(node, "--version")):
        return check(
            "node",
            False,
            "Node incompatível ou indisponível para a arquitetura. Use Node 22 e repita o diagnóstico.",
        )
    return check("node", True, "")


def graph_check():
    path = locate("codegraph")
    if not path:
        return check(
            "codegraph",
            False,
            f"Instale CodeGraph {INDEX_VERSION} no PATH para seleção por impacto.",
            optional=True,
        )
    return check(
        "codegraph",
        probe(path, "--version") == INDEX_VERSION,
        f"CodeGraph incompatível ou sem resposta. Confira a versão {INDEX_VERSION} no PATH.",
        optional=True,
    )


def integrations(root, manifest, review):
    tools = {}
    agent = manifest.get("agent", "both")
    for client in clients(agent):
        tools[client] = agent_check(client)
        yield tools[client]
        dest = DESTINATIONS[client]
        if manifest.get("tier") in ("recomendado", "completo"):
            ok = all(
                target(root, f"{dest}/{name}/SKILL.md").is_file()
                for name in ("entrega", "tdd", "code-review", "rodada")
            )
            yield check(
                client + "_skills",
                ok,
                "Confira as skills com quality-gates update --dry-run.",
                optional=True,
            )
        if client == "codex":
            raw = read(root, ".codex/config.toml") or b""
            servers = tomllib.loads(raw.decode("utf-8")).get("mcp_servers", {})
        else:
            servers = json.loads(read(root, ".mcp.json") or b"{}").get("mcpServers", {})
        yield check(
            client + "_mcp",
            isinstance(servers, dict) and {"codegraph", "jscpd"} <= servers.keys(),
            "Verifique a configuração local dos dois servidores MCP.",
            optional=True,
        )
    if review:
        yield check(
            "review_tools",
            all(
                (tools.get(c) or agent_check(c))["status"] == "ok"
                for c in ("codex", "claude")
            ),
            "A revisão cruzada requer dois CLIs compatíveis.",
            optional=True,
        )
    if manifest:
        yield check(
            "version",
            manifest.get("kit_version") == VERSION,
            "Use quality-gates update --dry-run.",
            optional=True,
        )
        for name, expected in manifest["files"].items():
            blob = read(root, name)
            if blob is None or digest(blob) != expected:
                yield check(
                    "drift",
                    False,
                    f"{name} ausente ou personalizado. Confira update --dry-run.",
                    optional=True,
                )


def login(client):
    """Somente sob --auth. Nunca registra a saída dos CLIs."""
    path = locate(client)
    if not path:
        return "absent"
    flags = ["login", "status"] if client == "codex" else ["auth", "status", "--json"]
    try:
        with tempfile.TemporaryDirectory(prefix="kit-auth-") as folder:
            result = subprocess.run(
                [path, *flags],
                cwd=folder,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                encoding="utf-8",
                timeout=10,
                check=False,
            )
        if result.returncode:
            return "login_required" if result.returncode == 1 else "unknown"
        if client == "claude":
            data = json.loads(result.stdout)
            if not isinstance(data, dict) or type(data.get("loggedIn")) is not bool:
                return "unknown"
            if not data["loggedIn"]:
                return "login_required"
        return "active"
    except (OSError, subprocess.SubprocessError, ValueError):
        return "unknown"


def readiness(checks, review, required, auth):
    gates = not any(c["status"] == "error" for c in checks)
    tools = review and any(
        c["id"] == "review_tools" and c["status"] == "ok" for c in checks
    )
    logins = (
        {
            c: (
                auth.get(c, "unknown")
                if isinstance(auth, dict)
                else login(c)
                if auth
                else "unknown"
            )
            for c in ("claude", "codex")
        }
        if review
        else {}
    )
    ready = tools and all(x == "active" for x in logins.values())
    if required or (review and auth):
        hint = (
            "A revisão exige dois CLIs compatíveis. Confira as opções e repita doctor --auth."
            if not tools
            else "Verifique o login de Claude e Codex e repita doctor --auth."
        )
        checks.append(check("review_ready", ready, hint, optional=not required))
    return {
        "gates": gates,
        "review": ready,
        "review_required": required,
        "review_tools": tools,
        "login": logins,
        "environment": gates and (ready or not required),
    }


def diagnose(root, base, *, auth=False):
    manifest = state(root)
    if read(root, CONFIG_FILE) is None:
        raise ValueError(
            "Falta quality-gates.toml. Execute quality-gates init --dry-run."
        )
    tier = manifest.get("tier", "manual")
    config, profile = load_config(root)
    assemble_gates(config, profile)
    language = profile.NAME if profile else "core"
    folder(root, config["source"])
    raw = tomllib.loads(read(root, CONFIG_FILE).decode("utf-8"))
    review = "cross_review" in raw and tier != "essencial"
    required = "cross_review" in raw and Policy.load(root / CONFIG_FILE).required
    if base.startswith("-"):
        raise ValueError("Base Git inválida.")
    merge = run(["git", "merge-base", base, "HEAD"])
    checks = [
        check("config", True, ""),
        dependencies(),
        check(
            "base",
            merge.returncode == 0,
            "Confira o histórico e informe --base com uma referência local.",
        ),
        node_check(language),
        test_check(root, config, language),
        check(
            "architecture",
            not profile or has_architecture(root, language),
            "Declare a arquitetura do projeto ou use init --forbid origem:destino.",
        ),
        check(
            "manifest",
            manifest,
            f"Sem {STATE}. Use quality-gates init --dry-run.",
            optional=True,
        ),
        check(
            "index",
            target(root, ".codegraph").is_dir(),
            "Inicialize o índice local se necessário.",
            optional=True,
        ),
    ]
    checks.append(graph_check())
    if language in ("python", "datascience"):
        for tool in ("ruff", "lint-imports", "vulture", "diff-cover", "lizard"):
            checks.append(
                check(
                    tool,
                    shutil.which(tool),
                    f"Ative o ambiente do kit e verifique {tool}.",
                )
            )
    checks.extend(integrations(root, manifest, review))
    status = readiness(checks, review, required, auth)
    if auth and review:
        for c in checks:
            client = c["id"]
            if client in status["login"] and c["status"] == "ok":
                c["message"] = (
                    "Opções disponíveis. Login "
                    + {
                        "active": "ativo",
                        "absent": "indisponível",
                        "login_required": "necessário",
                    }.get(status["login"][client], "desconhecido")
                    + "."
                )
    return {
        "kit_version": VERSION,
        "python": sys.version.split()[0],
        "language": language,
        "tier": tier,
        "capabilities": {
            "review": review,
            "calibration": tier == "completo",
            "quick": True,
        },
        "checks": checks,
        "readiness": status,
        "ready": status["environment"],
    }
