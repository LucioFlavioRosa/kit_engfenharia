"""Entrega as mesmas skills e servidores locais aos dois clientes."""

from __future__ import annotations

import json
from pathlib import PurePosixPath

from .. import anti_duplicacao as anti
from .files import read, target

DESTINATIONS = {"codex": ".agents/skills", "claude": ".claude/skills"}


def clients(choice):
    return tuple(DESTINATIONS) if choice == "both" else (choice,)


def mcp_toml(servers):
    rows = []
    for name, options in servers.items():
        rows += [
            f"[mcp_servers.{name}]",
            'command = "npx"',
            "args = " + json.dumps(options["args"]),
        ]
        if options.get("env"):
            rows.append(f"[mcp_servers.{name}.env]")
            rows.extend(
                f"{key} = {json.dumps(value)}" for key, value in options["env"].items()
            )
        rows.append("")
    return "\n".join(rows)


def skills(plan, dest, bundle):
    # Uma skill preexistente e sem origem registrada pertence ao consumidor inteiro.
    occupied = set()
    for name in bundle:
        group = dest + "/" + PurePosixPath(name).parts[0]
        if target(plan.root, group).exists() and not any(
            k.startswith(group + "/") for k in plan.owned
        ):
            occupied.add(group)
    for name, text in bundle.items():
        path = dest + "/" + name
        group = dest + "/" + PurePosixPath(name).parts[0]
        if group in occupied:
            if target(plan.root, path).exists():
                plan.preserved.append(path)
            elif group not in plan.preserved:
                plan.preserved.append(group)
        else:
            plan.propose(path, text, managed=True)


def configure(plan, source, language, bundle):
    fmt = anti.LANGUAGES[anti.PROFILE_LANGUAGE[language]][0]
    config = anti.mcp_config(source, fmt)
    plan.propose("AGENTS.md", anti.AGENTS_BLOCK, managed=True)
    for client in clients(plan.agent):
        if client == "claude":
            plan.propose("CLAUDE.md", "@AGENTS.md\n", managed=True)
            plan.propose(".mcp.json", json.dumps(config, indent=2) + "\n", managed=True)
        else:
            plan.propose(
                ".codex/config.toml", mcp_toml(config["mcpServers"]), managed=True
            )
        if plan.tier != "essencial":
            skills(plan, DESTINATIONS[client], bundle["skills"])
    if "AGENTS.md" in plan.preserved:
        plan.notes.append(
            "AGENTS.md local mantido. Confira a integração com anti-duplicacao --dry-run."
        )
    if "CLAUDE.md" in plan.preserved and b"@AGENTS.md" not in read(
        plan.root, "CLAUDE.md"
    ):
        plan.notes.append("Inclua @AGENTS.md no CLAUDE.md local após revisão.")
    if any(p in plan.preserved for p in (".mcp.json", ".codex/config.toml")):
        plan.notes.append(
            "Confira os servidores MCP locais. Nenhuma configuração personalizada foi trocada."
        )
