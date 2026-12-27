"""Diagnóstico local sem instalar dependências, buscar referências ou chamar agentes."""

from __future__ import annotations

import json
import shutil
import sys
import tomllib
from importlib import metadata

from .. import VERSION
from ..cli import assemble_gates, load_config
from ..common import CONFIG_FILE, run
from ..cross_review import Policy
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


def integrations(root, manifest, review):
    agent = manifest.get("agent", "both")
    for client in clients(agent):
        yield check(
            client,
            shutil.which(client),
            f"Instale o CLI {client} se for usá-lo.",
            optional=True,
        )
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
            shutil.which("codex") and shutil.which("claude"),
            "A revisão cruzada requer ambos os CLIs. A autenticação não foi consultada.",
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


def diagnose(root, base):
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
    if "cross_review" in raw:
        Policy.load(root / CONFIG_FILE)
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
        check(
            "node",
            shutil.which("node") and shutil.which("npx"),
            "Instale Node.js e npx. Use Node 22 para o front.",
        ),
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
    checks.append(
        check(
            "codegraph",
            shutil.which("codegraph"),
            "Instale CodeGraph 1.6.7 no PATH para seleção por impacto.",
            optional=True,
        )
    )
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
        "ready": not any(c["status"] == "error" for c in checks),
    }
