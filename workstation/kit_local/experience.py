"""Métricas locais opt-in e retomada por cliente. Nada é transmitido."""

from __future__ import annotations

import os
import platform
from collections import Counter, defaultdict
from datetime import UTC, datetime
from hashlib import sha256
from statistics import median

from .core import Blocked, contained, home, load, name, write
from .projects import describe, verified

GROUPS = {
    "agent": {"claude", "codex", "terminal"},
    "platform": {"macos", "windows", "linux"},
    "version": {"baseline", "candidate"},
}
COUNTS = (
    "configuration_errors",
    "interventions",
    "recovered",
    "repairable",
    "false_blocks",
    "checked_blocks",
    "consents",
    "logins",
    "business_decisions",
    "prevented",
    "tool_errors",
    "recovered_installs",
    "lost_work",
    "mixed_data",
    "false_ready",
    "inconclusive_blocks",
)
TIMES = ("pr_s", "first_test_s", "access_wait_s", "download_s", "interrupted_s")
FLAGS = ("first", "installed", "support")
STEPS = (
    "install",
    "clone",
    "config",
    "services",
    "testing",
    "review",
    "pr",
    "recovery",
    "none",
)
DECISIONS = ("none", "access", "policy", "scope", "environment", "review")
OUTCOMES = ("unknown", "pending", "passed", "failed", "blocked")


def validate(row):
    if not isinstance(row, dict) or row.keys() - (
        GROUPS.keys()
        | set(
            COUNTS
            + TIMES
            + FLAGS
            + ("rating", "difficulty", "help_at", "scenario", "verified")
        )
    ):
        raise Blocked(
            "Use apenas os campos agregados do roteiro de usabilidade, sem texto livre."
        )
    if any(row.get(k) not in v for k, v in GROUPS.items()) or any(
        type(row.get(k)) is not bool for k in FLAGS
    ):
        raise Blocked(
            "Preencha agente, plataforma, versão, primeiro uso, instalação e ajuda."
        )
    if (
        row.get("scenario", "onboarding")
        not in ("onboarding", "repair", "switch", "feature", "bugfix", "update")
        or type(row.get("verified", False)) is not bool
    ):
        raise Blocked(
            "Indique uma categoria de ensaio válida e se o resultado foi conferido."
        )
    if (
        row.get("recovered_installs", 0) not in (0, 1)
        or row["installed"]
        and row.get("recovered_installs", 0)
    ):
        raise Blocked(
            "Uma instalação recuperada não conta como sucesso na primeira tentativa."
        )
    for key in COUNTS + TIMES:
        value = row.get(key, 0)
        if key in TIMES and value is None:
            continue
        if type(value) is not int or not 0 <= value <= 31536000:
            raise Blocked(
                "Use contagens e tempos inteiros não negativos. Use null para tempos desconhecidos."
            )
    if (
        row.get("pr_s") is not None
        and row.get("first_test_s") is not None
        and row["pr_s"] < row["first_test_s"]
    ):
        raise Blocked(
            "A abertura do PR do ensaio deve vir após o primeiro teste aprovado."
        )
    if row.get("rating") is not None and (
        type(row["rating"]) is not int or not 1 <= row["rating"] <= 5
    ):
        raise Blocked("A nota deve estar entre 1 e 5.")
    if any(row.get(k, "none") not in STEPS for k in ("difficulty", "help_at")):
        raise Blocked("Indique apenas a categoria da dificuldade.")
    for num, den in (("recovered", "repairable"), ("false_blocks", "checked_blocks")):
        if row.get(num, 0) > row.get(den, 0):
            raise Blocked("O numerador não pode superar o total avaliado.")


def ratio(n, d):
    return n / d if d else None


def summarize(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[
            (*[row[k] for k in (*GROUPS, "first")], row.get("scenario", "onboarding"))
        ].append(row)
    result = []
    for key, items in sorted(groups.items()):
        n = len(items)
        counts = {k: sum(r.get(k, 0) for r in items) for k in COUNTS}
        data = {
            **dict(zip((*GROUPS, "first", "scenario"), key, strict=True)),
            "verified": sum(i.get("verified", False) for i in items),
            "sessions": n,
            **counts,
            "no_pr": sum(i.get("pr_s") is None for i in items),
            "unassisted": sum(
                i.get("pr_s") is not None and not i["support"] for i in items
            )
            / n,
            "support_rate": sum(i["support"] for i in items) / n,
            "first_install_rate": sum(i["installed"] for i in items) / n,
            "errors_per_session": counts["configuration_errors"] / n,
            "auto_recovery": ratio(counts["recovered"], counts["repairable"]),
            "false_block_rate": ratio(counts["false_blocks"], counts["checked_blocks"]),
        }
        for col in TIMES:
            values = [i[col] for i in items if i.get(col) is not None]
            data["median_" + col] = median(values) if values else None
            data[col + "_n"] = len(values)
        for col in ("rating", "help_at", "difficulty"):
            data[col] = dict(
                Counter(str(i[col]) for i in items if i.get(col) is not None)
            )
        result.append(data)
    return result


def metrics(client, *, record=None, session=None):
    path = contained(home(), "metrics", name(client) + ".json")
    rows = load(path, {})
    if record is not None:
        validate(record)
        if not session:
            raise Blocked("Identifique o ensaio com --session e um código anônimo.")
        rows[sha256(session.encode()).hexdigest()] = record
        write(path, rows)
    return summarize(rows.values())


def track(client, action, duration, state):
    if os.environ.get("KIT_METRICS") != "1":
        return
    location = contained(home(), "metrics", name(client) + ".times.json")
    rows = load(location, [])
    rows.append(
        {
            "operation": action,
            "elapsed_ms": round(duration * 1000),
            "state": state,
            "platform": platform.system(),
            "at": datetime.now(UTC).date().isoformat(),
        }
    )
    write(location, rows[-1000:])


def timings(client):
    samples = load(contained(home(), "metrics", name(client) + ".times.json"), [])
    result = {}
    for key in sorted({c["operation"] for c in samples}):
        rows = [c for c in samples if c["operation"] == key]
        result[key] = {
            "total": len(rows),
            "states": dict(Counter(c["state"] for c in rows)),
            "median_ms": median(c["elapsed_ms"] for c in rows),
        }
    return result


def snapshot(env):
    return {
        k: {field: row[field] for field in ("branch", "commit", "dirty")}
        for k, root in verified(env).items()
        for row in [describe(root)]
    }


def remember(env, *, pr=None, ci=None, decision=None, tests=None):
    if pr is not None and pr <= 0:
        raise Blocked("Informe somente o número do PR.")
    path = contained(home(), "context", name(env["client"]) + ".json")
    old = load(path, {})
    now = snapshot(env)
    if old.get("git") != now or any(k["dirty"] for k in now.values()):
        old = {}
    saved = {
        "git": now,
        "time": datetime.now(UTC).isoformat(),
        "pr": pr if pr is not None else old.get("pr"),
        "ci": ci or old.get("ci", "unknown"),
        "tests": tests or old.get("tests", "unknown"),
        "decision": decision or old.get("decision", "none"),
    }
    write(path, saved)
    return saved


def resume(env):
    path = contained(home(), "context", name(env["client"]) + ".json")
    latest = load(path, {})
    current = snapshot(env)
    changed = latest.get("git") != current or any(
        row["dirty"] for row in current.values()
    )
    return {
        "git": current,
        "changed": changed,
        "ci": "unknown" if changed else latest.get("ci", "unknown"),
        "last_observed": latest.get("time"),
        "tests": "unknown" if changed else latest.get("tests", "unknown"),
        "pr": latest.get("pr"),
        "decision": latest.get("decision", "none"),
    }


def guidance(env, action=None):
    path = contained(home(), "guide", name(env["client"]) + ".json")
    saved = load(path, {})
    skipped = saved.get("skipped", False)
    if action:
        skipped = action == "skip"
        write(path, {"skipped": skipped})
    from .maintenance import policy

    repos = {}
    for key, root in verified(env).items():
        settings = policy(root).get("kit", {})
        repos[key] = {
            **describe(root),
            "rules": {
                k: settings[k]
                for k in (
                    "language",
                    "source",
                    "tier",
                    "forbid",
                    "branch",
                    "mode",
                    "validation",
                )
                if k in settings
            },
        }
    state = resume(env)
    steps = [
        "Confira cliente, branch e regras de arquitetura.",
        "Use kit prepare e confira a prévia antes de autorizar a execução.",
        "Faça uma pequena mudança com teste. Valide com kit test e kit check.",
        "Confira o resultado de kit gates e da revisão. Verifique o CI no PR.",
    ]
    index = (
        0
        if not all(r["installed"] for r in repos.values())
        else 1
        if state["changed"]
        else 2
        if state["tests"] != "passed"
        else 3
    )
    return {
        "first_use": not saved and not state["last_observed"],
        "skipped": skipped,
        "repositories": repos,
        "next": steps[index]
        if not skipped
        else "Para retomar, use kit guide --resume --apply.",
        "steps": [] if skipped else steps[index:],
    }


def assessment(sessions):
    """Os números apoiam uma decisão humana. Não existe promoção automática."""
    current = [r for r in sessions if r["version"] == "candidate"]
    risks = {
        k: sum(r.get(k, 0) for r in current)
        for k in ("mixed_data", "lost_work", "false_ready")
    }

    def group(row):
        return tuple(row[k] for k in ("agent", "platform", "scenario", "first"))

    baseline = {
        group(r)
        for r in sessions
        if r["version"] == "baseline" and r["sessions"] == r["verified"]
    }
    comparable = sum(
        group(r) in baseline
        and r["verified"] == r["sessions"]
        and r["first_test_s_n"] > 0
        and r["pr_s_n"] > 0
        for r in current
    )
    decision = (
        "blocked"
        if any(risks.values())
        else "manual_review"
        if current and comparable == len(current)
        else "insufficient"
    )
    return {
        "decision": decision,
        "blocking_events": risks,
        "candidate_groups": len(current),
        "comparable_groups": comparable,
        "automatic_release": False,
    }
