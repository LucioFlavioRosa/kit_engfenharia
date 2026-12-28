"""Registro local de metadados de revisão. Sem código, prompts, caminhos ou texto livre."""

from __future__ import annotations

import json
import os
import re
import sqlite3
import sys
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from .ai_review import read_ai_review
from .common import SetupError, git
from .redaction import sanitize
from .reviewers import selection

LANGUAGES = {
    ".py": "Python",
    ".pyi": "Python",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".go": "Go",
    ".rs": "Rust",
    ".java": "Java",
    ".cs": "C#",
    ".sql": "SQL",
    ".rb": "Ruby",
    ".kt": "Kotlin",
}
TOKENS = (
    "input_tokens",
    "output_tokens",
    "cached_input_tokens",
    "cache_read_input_tokens",
    "cache_creation_input_tokens",
)
STATES = ("completed", "incomplete", "skipped")


def location():
    return Path(git("rev-parse", "--git-common-dir").strip()) / "quality-history.sqlite3"


def stamp(sample, *, protocol=3):
    from .benchmark import versions

    return {
        "run_id": uuid4().hex,
        "started_at": datetime.now(UTC).isoformat(),
        "source": "sample" if sample else "live",
        "prompts": versions(protocol=protocol),
    }


def _instant(raw):
    value = datetime.fromisoformat(raw)
    if value.tzinfo is None:
        raise ValueError("Data sem fuso.")
    return value.timestamp()


def _num(n):
    if type(n) is not int or n < 0:
        raise ValueError("Contagem inválida.")
    return n


def _label(text):
    if not isinstance(text, str) or not re.fullmatch(r"[A-Za-z0-9._:/-]{1,120}", text):
        raise ValueError("Identificador inválido.")
    return sanitize(text)


def _call(call):
    tokens = call.get("tokens") or {}
    return {
        "model": _label(call.get("model") or "unknown"),
        **{key: _label(call[key]) for key in ("role", "provider", "status")},
        "ms": _num(call["duration_ms"]),
        **({"retry": True} if call.get("retry") is True else {}),
        "tokens": {k: _num(tokens[k]) for k in TOKENS if k in tokens},
    }


def _issue(item, decision):
    return {
        "category": _label(item.category),
        "severity": item.severity,
        "language": LANGUAGES.get(Path(item.file or "").suffix.lower(), "Outra"),
        "route": _label(decision["route"]),
        "decision": _label(decision["decision"]),
        **{
            key: _label(decision[key])
            for key in ("cause", "stage", "judge_decision", "initial_cause")
            if isinstance(decision.get(key), str)
            and decision.get(key)
            in {
                "format",
                "insufficient",
                "refuted",
                "no_difference",
                "unbound_input",
                "disagreement",
                "redacted",
                "missing_evidence",
                "missing_spec",
                "judge",
                "probe",
                "invalid",
                "confirmed",
                "inconclusive",
                "rejected",
            }
        },
    }


def _issues(audit, data):
    if audit["status"] != "completed":
        return [], {}
    original = read_ai_review({"schema_version": 1, "ai_review": audit["original"]})
    review = read_ai_review(data)
    if review is None or original is None:
        raise ValueError("Revisão incompleta.")
    votes = {d["finding_id"]: d for d in audit["decisions"]}
    issues = [_issue(f, votes[f.finding_id]) for f in original.findings]
    if "semantic_dedup" in audit:
        info = audit["semantic_dedup"]
        for item, issue in zip(original.findings, issues, strict=True):
            for field in ("proposed", "applied"):
                issue["semantic_" + field] = item.finding_id in info[field]
    indices = {
        f.finding_id: i
        for i, f in enumerate(original.findings)
        if votes[f.finding_id]["decision"] == "confirmed"
    }
    if set(indices) != {f.finding_id for f in review.findings}:
        raise ValueError("Achados inconsistentes.")
    return issues, {indices[f.finding_id]: f for f in review.findings}


def _selection(entry, audit):
    """Permite apenas códigos fechados do seletor, inclusive nas importações."""
    if "selection" not in audit:
        return {}
    origin, signals = entry["selection"], entry["signals"]
    if origin not in selection.SOURCES or not isinstance(signals, list):
        raise ValueError("Seleção inválida.")
    if any(signal not in selection.RULES for signal in signals) or signals != sorted(set(signals)):
        raise ValueError("Sinais inválidos.")
    result = {"selection": origin, "signals": signals}
    if entry["status"] == "skipped":
        if entry["reason"] not in selection.REASONS or (
            entry["reason"] == "confirmed_general" and
            (origin != "auto" or audit["selection"]["version"] != selection.PROGRESSIVE_VERSION)
        ):
            raise ValueError("Motivo de dispensa inválido.")
        result["reason"] = entry["reason"]
    return result


def _selection_metadata(audit, metrics):
    if "selection" in audit:
        plan = audit["selection"]
        versions = (1, selection.VERSION, selection.PROGRESSIVE_VERSION)
        if plan["mode"] not in selection.MODES or _num(plan["version"]) not in versions:
            raise ValueError("Política de seleção inválida.")
        metrics["selection"] = plan["mode"]
        metrics["selection_version"] = plan["version"]
        metrics["planned_calls"] = _num(plan["planned_calls"])


def _reviewers(audit, metrics):
    """Salva só identificadores e estados. Nunca persiste check, caminhos ou IDs de achados."""
    modules, owners = {}, {}
    _selection_metadata(audit, metrics)
    for entry in audit["reviewers"]:
        key, version, state = entry["id"], entry["version"], entry["status"]
        if not re.fullmatch("[a-z][a-z0-9_]{0,39}", key) or key in modules:
            raise ValueError("ID de revisor inválido ou repetido.")
        if not re.fullmatch("[a-f0-9]{64}", version) or state not in (*STATES, "not_run"):
            raise ValueError("Versão ou estado do revisor inválido.")
        modules[key] = {"version": version, "status": state, **_selection(entry, audit)}
        for finding in entry["finding_ids"]:
            if finding in owners or state != "completed":
                raise ValueError("Origem de achado inconsistente.")
            owners[finding] = key
    for raw, call in zip(audit["calls"], metrics["calls"], strict=True):
        if call["role"] == "reviewer":
            if raw["reviewer_id"] not in modules:
                raise ValueError("Chamada sem revisor.")
            call["reviewer_id"] = raw["reviewer_id"]
    if audit["status"] == "completed":
        for item, issue in zip(audit["original"]["findings"], metrics["issues"], strict=True):
            issue["reviewer_id"] = owners.pop(item["finding_id"])
        if owners:
            raise ValueError("Origem sem achado correspondente.")
    metrics["reviewers"] = modules


def _record(data):
    audit = data.get("cross_review") or {}
    if data.get("schema_version") != 1 or audit.get("schema_version") != 1 or audit.get("source") != "live":
        raise ValueError("Use uma revisão cruzada real da etapa 7.")
    key = audit["run_id"]
    if not re.fullmatch("[a-f0-9]{32}", key) or audit["status"] not in STATES:
        raise ValueError("Execução inválida.")
    issues, confirmed = _issues(audit, data)
    metrics = {
        "kit": _label(audit.get("kit_version", data["kit_version"])),
        "filter": _num(audit.get("filter_version", 0)),
        "prompts": {
            k: _label(audit["prompts"][k]) for k in ("reviewer", "judge", "probe")
        },
        **{k: _label(audit[k]) for k in ("author", "reviewer", "risk", "status")},
        "ms": _num(audit["duration_ms"]),
        "calls": [_call(c) for c in audit["calls"]],
        "issues": issues,
        **(
            {"protocol": audit["protocol"]}
            if type(audit.get("protocol")) is int and audit["protocol"] in (1, 2, 3, 4)
            else {}
        ),
    }
    if "semantic_dedup" in audit:
        info = audit["semantic_dedup"]
        if info["mode"] not in ("observe", "apply") or not re.fullmatch("[0-9a-f]{64}", info["prompt"]):
            raise ValueError("Configuração semântica inválida.")
        metrics["semantic_mode"] = info["mode"]
        metrics["prompts"]["semantic"] = info["prompt"]
    if "reviewers" in audit:
        _reviewers(audit, metrics)
    return (key, _instant(audit["started_at"]), json.dumps(metrics, sort_keys=True)), confirmed


def _observe(conn, key, confirmed, comments):
    if comments.get("mode") not in ("publish", "feedback"):
        return
    for index, item in confirmed.items():
        thread = comments.get("threads", {}).get(item.finding_id)
        if not thread:
            continue
        if not re.fullmatch("[a-f0-9]{64}", thread):
            raise ValueError("Conversa inválida.")
        prior = conn.execute("SELECT thread FROM observations WHERE run=? AND idx=?", (key, index)).fetchone()
        if prior and prior[0] != thread:
            raise ValueError("Outra conversa para o mesmo achado.")
        at = _instant(comments["observed_at"])
        flags = item.to_dict().get("feedback", {}) if comments["mode"] == "feedback" else None
        conn.execute(
            """INSERT INTO observations VALUES (?,?,?,?,?)
            ON CONFLICT(run,idx) DO UPDATE SET
            observed=excluded.observed, flags=excluded.flags
            WHERE excluded.flags IS NOT NULL AND (observations.flags IS NULL OR excluded.observed>=observations.observed)
            AND observations.thread=excluded.thread""",
            (key, index, thread, at, json.dumps(flags) if flags is not None else None),
        )


def save(path, data):
    if data.get("cross_review", {}).get("source") == "sample":
        return False
    record, confirmed = _record(data)
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute("CREATE TABLE IF NOT EXISTS reviews (run TEXT PRIMARY KEY, started REAL, metrics TEXT)")
        conn.execute("""CREATE TABLE IF NOT EXISTS observations
                     (run TEXT, idx INTEGER, thread TEXT, observed REAL, flags TEXT, PRIMARY KEY(run,idx))""")
        conn.execute("INSERT OR IGNORE INTO reviews VALUES (?,?,?)", record)
        if conn.execute("SELECT * FROM reviews WHERE run=?", (record[0],)).fetchone() != record:
            raise ValueError("ID reutilizado para outra revisão.")
        _observe(conn, record[0], confirmed, data.get("pr_comments", {}))
    return True


def load(path, start, end):
    if not path.exists():
        return []
    rows = []
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        for key, at, raw in conn.execute(
            "SELECT * FROM reviews WHERE started BETWEEN ? AND ? ORDER BY started,run",
            (start.timestamp(), end.timestamp()),
        ):
            row = json.loads(raw)
            row["started"] = at
            for idx, thread, observed, flags in conn.execute(
                "SELECT idx,thread,observed,flags FROM observations WHERE run=?", (key,)
            ):
                row["issues"][idx].update(
                    thread=thread, observed=observed, flags=json.loads(flags) if flags else None
                )
            rows.append(row)
    return rows


def automatic(data):
    audit = data.get("cross_review") or {}
    if os.getenv("QUALITY_HISTORY") == "off" or audit.get("source") != "live" or not audit.get("run_id"):
        return
    try:
        save(location(), data)
    except (sqlite3.Error, SetupError, ValueError, TypeError, KeyError, OSError, AttributeError) as exc:
        print(f"Histórico não salvo ({type(exc).__name__}). Preserve o JSON para importar.", file=sys.stderr)
