"""Adapta o instalador do kit. Diário local de escritas com desfazer verificável."""

from __future__ import annotations

import base64
import os
import time
import tomllib
from contextlib import contextmanager
from pathlib import Path

from quality_gates import VERSION
from quality_gates.adoption import doctor, install
from quality_gates.adoption.commands import parser_for
from quality_gates.adoption.files import digest, read, state
from quality_gates.adoption.index import synchronize

from .core import Blocked, contained, home, load, name, write
from .projects import describe, verified


@contextmanager
def inside(folder):
    previous = Path.cwd()
    try:
        os.chdir(folder)
        yield
    finally:
        os.chdir(previous)


def policy(root):
    try:
        data = tomllib.loads((read(root, "kit.toml") or b"").decode("utf-8"))
    except ValueError as exc:
        raise Blocked("Confira o formato do arquivo kit.toml.") from exc
    if data.keys() - {"kit", "services"} or not all(
        isinstance(v, dict) for v in data.values()
    ):
        raise Blocked("O arquivo kit.toml aceita apenas [kit] e [services].")
    return data


def compatible(root, env, action):
    settings = policy(root).get("kit", {})
    old = state(root)
    if settings.get("version", VERSION) != VERSION:
        raise Blocked(
            "A versão de gates está fixada pelo projeto. Instale a versão indicada em kit.toml."
        )
    if settings.get("mode", env["mode"]) != env["mode"]:
        raise Blocked("O modo de execução diverge da política do cliente.")
    if old and old.get("kit_version") != VERSION and action != "update":
        raise Blocked(
            "Migração necessária. Confira kit update sem --apply antes de alterar a versão."
        )
    expected = settings.get("branch")
    if expected and describe(root)["branch"] != expected:
        raise Blocked(
            "Branch diferente da política aprovada. Confira a branch ativa sem descartar trabalho."
        )
    return settings


def managed(root, key):
    if key.startswith(".git/") or ".git" in Path(key).parts:
        raise Blocked("O kit não gerencia arquivos internos do Git.")
    return contained(root, key)


def journal(env, alias):
    return contained(home(), "changes", name(env["client"]), name(alias))


def checksum(blob):
    return None if blob is None else digest(blob)


def audit(root, settings):
    issues = []
    for key, expected in settings.get("hashes", {}).items():
        path = managed(root, key)
        if not path.is_file() or checksum(path.read_bytes()) != expected:
            issues.append(key)
    return issues


def configure(env, alias, *, action="init", apply=False, index=False):
    root = verified(env)[alias]
    settings = compatible(root, env, action)
    log = journal(env, alias)
    if (log / "pending.json").exists():
        raise Blocked(
            "Operação interrompida. Execute kit rollback para recuperar os arquivos antes de continuar."
        )
    if audit(root, settings):
        raise Blocked(
            "Arquivos divergentes da política. Confira kit doctor antes de atualizar."
        )
    workflow = "update" if action in ("update", "repair") else "init"
    argv = []
    for field in ("language", "source", "tier", "agent", "forbid"):
        if field in settings and (workflow == "init" or field in ("tier", "agent")):
            argv.extend(["--" + field, str(settings[field])])
    if index and workflow == "init":
        argv.append("--index")
    if workflow == "init" and not apply:
        argv.append("--dry-run")
    with inside(root):
        args = parser_for(workflow).parse_args(argv)
        plan, summary = install.prepare(root, args)
        summary.update(
            applied=False,
            project=alias,
            action=action,
            kit_version=VERSION,
            dry_run=not apply,
        )
        if not apply:
            return summary
        if plan.edits:
            entries = {}
            for key, (old, blob) in plan.edits.items():
                managed(root, key)
                entries[key] = {
                    "before": None
                    if old is None
                    else base64.b64encode(old).decode("ascii"),
                    "after": checksum(blob),
                }
            # O backup pertence somente a este clone. Nenhum arquivo de aplicação é copiado.
            receipt = {"id": str(time.time_ns()), "root": str(root), "changes": entries}
            write(log / "pending.json", receipt)
            plan.apply()
            if any(checksum(read(root, k)) != v["after"] for k, v in entries.items()):
                raise Blocked("A gravação ficou incompleta. Confira kit rollback.")
            os.replace(log / "pending.json", log / (receipt["id"] + ".json"))
            summary["applied"] = True
        if index:
            synchronize(root)
        summary["verification"] = diagnose(root)
        return summary


def diagnose(root):
    with inside(root):
        settings = policy(root).get("kit", {})
        result = doctor.diagnose(root, settings.get("base", "origin/main"))
        drift = audit(root, settings)
        if settings.get("version", VERSION) != VERSION:
            drift.append("version")
        if drift:
            result["checks"].append(
                doctor.check(
                    "policy",
                    False,
                    "Há divergências na política versionada. Compare kit.toml com o checkout.",
                )
            )
            result["ready"] = False
        result["drift"] = drift
        return result


def undo(env, alias, *, apply=False, all_changes=False):
    root = verified(env)[alias]
    log = journal(env, alias)
    pending = log / "pending.json"
    receipts = ([pending] if pending.exists() else []) + sorted(
        log.glob("[0-9]*.json"), reverse=True
    )
    if not receipts:
        raise Blocked("Este kit não registrou uma instalação para desfazer.")
    if not all_changes:
        receipts = receipts[:1]
    after = {}
    actions = []
    for receipt in receipts:
        row = load(receipt)
        if row["root"] != str(root):
            raise Blocked("A cópia pertence a outro projeto.")
        edits = []
        for key, item in reversed(row["changes"].items()):
            path = managed(root, key)
            before = (
                base64.b64decode(item["before"], validate=True)
                if item["before"] is not None
                else None
            )
            current = after[key] if key in after else read(root, key)
            if checksum(current) not in (item["after"], checksum(before)):
                raise Blocked(
                    "Edição local detectada. Nenhum arquivo foi descartado. Confira as personalizações antes de reverter."
                )
            edits.append((path, current, before))
            after[key] = before
        actions.append((receipt, edits))
    if apply:
        for receipt, edits in actions:
            for path, current, before in edits:
                if current == before:
                    continue
                if read(root, path.relative_to(root).as_posix()) != current:
                    raise Blocked(
                        "O projeto mudou durante a reversão. Confira o diff antes de retomar."
                    )
                if before is None:
                    path.unlink()
                else:
                    write(path, before)
            receipt.unlink()
    return {"project": alias, "changes": sorted(after), "applied": apply}
