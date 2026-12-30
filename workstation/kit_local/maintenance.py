"""Adapta o instalador do kit. Diário local de escritas com desfazer verificável."""

from __future__ import annotations

import base64
import io
import os
import time
import tomllib
from contextlib import contextmanager, redirect_stderr
from pathlib import Path

from quality_gates import VERSION
from quality_gates.adoption import doctor, install
from quality_gates.adoption.commands import parser_for
from quality_gates.adoption.files import digest, read, state
from quality_gates.adoption.index import synchronize

from .core import Blocked, contained, home, load, name, write
from .projects import check_credentials, describe, verified
from .readiness import index_check


@contextmanager
def inside(folder):
    previous = Path.cwd()
    try:
        os.chdir(folder)
        yield
    finally:
        os.chdir(previous)


def profile_path(root):
    # Separado por caminho do clone. A política versionada sempre prevalece.
    return contained(home(), "profiles", digest(os.fsencode(root.resolve())) + ".toml")


def policy_bytes(root):
    raw = read(root, "kit.toml")
    if raw is not None:
        return raw
    path = profile_path(root)
    if not path.exists():
        return b""
    if not path.is_file() or path.stat().st_size > 128000:
        raise Blocked("Perfil local inválido.")
    return path.read_bytes()


def policy(root):
    return parse_policy(policy_bytes(root))


def parse_policy(raw):
    try:
        data = tomllib.loads(raw.decode("utf-8-sig"))
    except ValueError as exc:
        raise Blocked("Confira o formato do arquivo kit.toml.") from exc
    if data.keys() - {"kit", "services"} or not all(
        isinstance(v, dict) for v in data.values()
    ):
        raise Blocked("O arquivo kit.toml aceita apenas [kit] e [services].")
    fields = {
        "language",
        "source",
        "tier",
        "agent",
        "forbid",
        "version",
        "branch",
        "mode",
        "compose",
        "hashes",
        "base",
        "library",
        "tools",
        "validation",
        "validate_on_start",
        "index",
        "ci",
        "ref",
        "review",
    }
    if data.get("kit", {}).keys() - fields:
        raise Blocked(
            "Há opções desconhecidas em [kit]. Confira a política versionada."
        )
    settings = data.get("kit", {})
    required = settings.get("validation", ["test"])
    tools = settings.get("tools", [])
    hashes = settings.get("hashes", {})
    if (
        not isinstance(required, list)
        or not required
        or any(key not in ("test", "check", "quick") for key in required)
        or not isinstance(tools, list)
        or any(
            key not in ("git", "npm", "npx", "node", "codegraph", "claude", "codex")
            for key in tools
        )
        or type(settings.get("index", True)) is not bool
        or type(settings.get("validate_on_start", False)) is not bool
        or not isinstance(settings.get("library", False), bool)
        or not isinstance(settings.get("review", False), bool)
        or ("ci" in settings) != ("ref" in settings)
        or not isinstance(hashes, dict)
        or any(not isinstance(v, str) or len(v) != 64 for v in hashes.values())
        or settings.get("ci", "github") not in ("github", "azure")
        or any(
            not isinstance(v, str) or not v or v.startswith("-")
            for k, v in settings.items()
            if k
            not in (
                "tools",
                "validation",
                "validate_on_start",
                "index",
                "library",
                "hashes",
                "review",
            )
        )
    ):
        raise Blocked(
            "Revise os tipos e as opções de [kit]. A política contém valores incompatíveis."
        )
    return data


def compatible(root, env, action):
    check_credentials(root)
    settings = policy(root).get("kit", {})
    old = state(root)
    if settings.get("version", VERSION) != VERSION:
        raise Blocked(
            "A versão de gates está fixada pelo projeto. Instale a versão indicada em kit.toml."
        )
    if settings.get("mode", env["mode"]) != env["mode"]:
        raise Blocked("O modo de execução diverge da política do cliente.")
    if audit(root, settings):
        raise Blocked(
            "Divergência na política do projeto. Compare kit.toml e os arquivos locais. As personalizações foram preservadas."
        )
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


def configure(env, alias, *, action="init", apply=False, index=False, auth=False):
    root = verified(env)[alias]
    settings = compatible(root, env, action)
    log = journal(env, alias)
    if (log / "pending.json").exists():
        raise Blocked(
            "Operação interrompida. Execute kit rollback para recuperar os arquivos antes de continuar."
        )
    workflow = "update" if action in ("update", "repair") else "init"
    argv = []
    if workflow == "init":
        for field in ("language", "source", "tier", "agent", "forbid", "ci", "ref"):
            if field in settings:
                argv.extend(["--" + field, str(settings[field])])
        if settings.get("review"):
            argv.append("--with-review")
        if index:
            argv.append("--index")
    else:
        current = state(root)
        if index and not (root / ".codegraph").is_dir():
            raise Blocked(
                "Use kit install --index para criar o índice e as regras de exclusão antes da sincronização."
            )
        if any(
            field in settings and settings[field] != current.get(field)
            for field in ("tier", "agent")
        ):
            raise Blocked(
                "Mudança de perfil detectada. Confira kit install antes de atualizar."
            )
    if not apply:
        argv.append("--dry-run")
    with inside(root):
        try:
            with redirect_stderr(io.StringIO()):
                args = parser_for(workflow).parse_args(argv)
        except SystemExit as exc:
            raise Blocked(
                "Confira language, tier, agent e os demais argumentos em kit.toml."
            ) from exc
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
            if not (root / ".codegraph").is_dir() and workflow == "update":
                raise Blocked(
                    "Use kit install --index para criar o índice e as regras de exclusão antes da sincronização."
                )
            if (
                not (root / ".codegraph").is_dir()
                or index_check(root, True)["status"] != "ok"
            ):
                synchronize(root)
            if index_check(root, True)["status"] != "ok":
                raise Blocked("Índice não verificado. Repita a preparação.")
        summary["verification"] = diagnose(
            root, auth=auth, docker_mode=env["mode"] == "docker"
        )
        return summary


def container_runtime(report):
    for check in report["checks"]:
        if check["id"] == "node" and check["status"] == "error":
            check.update(
                status="warning",
                message="Node local não será usado pelos gates Docker. Validar o runtime da imagem.",
            )
    status = report.setdefault("readiness", {})
    status["gates"] = all(c["status"] != "error" for c in report["checks"])
    report["ready"] = status["environment"] = status["gates"] and (
        not status.get("review_required") or status.get("review", False)
    )


def diagnose(root, *, auth=False, docker_mode=False):
    with inside(root):
        settings = policy(root).get("kit", {})
        result = doctor.diagnose(
            root,
            settings.get("base", "origin/main"),
            **({"auth": auth} if auth else {}),
        )
        if docker_mode:
            container_runtime(result)
        drift = audit(root, settings)
        try:
            result["credential_check"] = check_credentials(root)
        except Blocked as exc:
            result.update(
                reason="credentials",
                message=str(exc),
                findings=getattr(exc, "findings", []),
            )
            drift.append("credentials")
            result["checks"].append(doctor.check("credentials", False, str(exc)))
        if (root / ".codegraph").is_dir():
            row = index_check(root, "codegraph" in settings.get("tools", []))
            result["checks"].append(row)
            if row["status"] == "error":
                result["ready"] = False
                result["reason"] = row["reason"]
                result["message"] = row["message"]
        elif "codegraph" in settings.get("tools", []):
            drift.append("index")
        if settings.get("version", VERSION) != VERSION:
            drift.append("version")
        if settings.get("branch") and settings["branch"] != describe(root)["branch"]:
            drift.append("branch")
        if drift:
            result["checks"].append(
                doctor.check(
                    "policy",
                    False,
                    "Há divergências na política versionada. Compare kit.toml com o checkout.",
                )
            )
            result["ready"] = False
        if "readiness" in result:
            result["readiness"]["environment"] = result["ready"]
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
