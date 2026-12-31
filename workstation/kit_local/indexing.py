"""Preparação local dos índices. Independe da propriedade dos contêineres."""

from __future__ import annotations

import sys

from quality_gates.adoption.index import synchronize

from . import maintenance, platform_check, projects
from .core import Blocked, contained
from .readiness import index_check


def progress(text):
    # O protocolo JSON é exclusivo de stdout, inclusive no PowerShell.
    print(f"[kit] {text}", file=sys.stderr, flush=True)


def selected(args, env):
    aliases = []
    for alias, root in projects.verified(env).items():
        settings = maintenance.policy(root).get("kit", {})
        mandatory = "codegraph" in settings.get("tools", [])
        disabled = settings.get("index") is False
        if (mandatory and (disabled or args.no_index)) or (disabled and args.index):
            raise Blocked(
                f"{alias} · A opção de índice diverge da política do cliente."
            )
        if not disabled and not args.no_index:
            aliases.append(alias)
    return aliases


def prepare(args, env, roots, *, tools_only=False):
    targets = selected(args, env)
    for root in roots.values():
        maintenance.compatible(root, env, "prepare")
    for key in targets:
        folder = contained(roots[key], ".codegraph")
        if folder.exists() and not folder.is_dir():
            raise Blocked(f"{key} · Índice local incompatível.")
        if projects.git(roots[key], "ls-files", "-z", "--", ".codegraph").stdout:
            raise Blocked(
                f"{key} · Remova o índice da lista de arquivos versionados antes de sincronizar."
            )
    if (
        args.apply
        and args.trust
        and (
            env["mode"] != "docker"
            or (targets and not platform_check.usable("codegraph"))
        )
    ):
        platform_check.ensure_node()
    if not targets:
        return {}
    if not args.trust:
        raise Blocked("A sincronização de índices requer a prévia e --apply --trust.")
    progress("Conferindo CodeGraph local")
    if not platform_check.usable("codegraph"):
        if not platform_check.software("npm"):
            raise Blocked(
                "O índice precisa de npm. Autorize o provisionamento local e retome a preparação."
            )
        changes = platform_check.dependencies(["codegraph"], apply=True)
        if not changes[0]["verified"]:
            raise Blocked(
                "Instalação do CodeGraph incompleta. Confira a versão local e retome."
            )
    if tools_only:
        return {}
    results = {}
    for key in targets:
        root = roots[key]
        progress(f"Índice local · {key}")
        exists = (root / ".codegraph").is_dir()
        if exists and index_check(root, True)["status"] == "ok":
            results[key] = "current"
            continue
        synchronize(root)
        row = index_check(root, True)
        if row["status"] != "ok":
            raise Blocked(f"{key} · {row['message']}")
        results[key] = "updated" if exists else "created"
    return results
