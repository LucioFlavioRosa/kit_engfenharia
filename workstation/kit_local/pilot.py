"""Acompanhamento por repositório. Não armazena nomes, URLs ou conteúdo do PR."""

import sqlite3
from contextlib import closing
from datetime import UTC, date, datetime, timedelta
from hashlib import sha256
from pathlib import Path

from quality_gates import history, history_metrics
from quality_gates.ai_review import read_ai_review

from .core import Blocked

STATES = ("alerts", "silent", "missed", "failed", "inconclusive")
SCHEMA = "CREATE TABLE IF NOT EXISTS pilot (id BLOB PRIMARY KEY,day TEXT,eligible INTEGER,state TEXT,omissions INTEGER)"


def today():
    return datetime.now(UTC).date()


def outcome(data):
    """Somente relatórios produzidos nesta execução real da revisão."""
    audit = data["cross_review"]
    if audit["source"] != "live":
        raise Blocked("Simulações não entram no piloto.")
    if audit["status"] == "skipped":
        return "missed"
    if audit["status"] == "incomplete":
        return "failed"
    review = read_ai_review(data)
    counts = audit["counts"]
    if (
        audit["status"] != "completed"
        or review is None
        or any(
            type(counts[k]) is not int or counts[k] < 0
            for k in ("confirmed", "inconclusive")
        )
        or len(review.findings) != counts["confirmed"]
    ):
        raise Blocked("O relatório de revisão é inconsistente. Confira o resultado.")
    if counts["confirmed"]:
        return "alerts"
    return "inconclusive" if counts["inconclusive"] else "silent"


def sync(path, rows, *, apply=False):
    """Importa primeiro o universo de PRs, sem substituir resultados ou amostras."""
    if not isinstance(rows, list):
        raise Blocked("Informe uma lista JSON de PRs.")
    batch = {}
    now = today()
    for row in rows:
        if not isinstance(row, dict) or row.keys() - {"pr", "day", "eligible"}:
            raise Blocked("Cada PR aceita somente pr, day e eligible.")
        number, eligible = row.get("pr"), row.get("eligible", True)
        if (
            type(number) is not int
            or number <= 0
            or number in batch
            or type(eligible) is not bool
        ):
            raise Blocked("Use números únicos positivos e elegibilidade booleana.")
        try:
            day = date.fromisoformat(row["day"])
            if day > now:
                raise ValueError
        except (KeyError, TypeError, ValueError) as exc:
            raise Blocked(
                "Informe a data de abertura UTC de cada PR até hoje."
            ) from exc
        batch[number] = (
            sha256(str(number).encode()).digest(),
            day.isoformat(),
            int(eligible),
        )
    if apply and batch:
        with closing(sqlite3.connect(path)) as conn, conn:
            conn.execute(SCHEMA)
            # A data de abertura do inventário tem precedência sobre a da revisão.
            # Exclusões posteriores são explícitas, via pilot add --ineligible.
            conn.executemany(
                """INSERT INTO pilot VALUES (?,?,?,'missed',NULL)
                ON CONFLICT(id) DO UPDATE SET day=excluded.day""",
                batch.values(),
            )
    return len(batch)


def record(
    path: Path,
    pr: str,
    day: date,
    eligible: bool,
    status: str,
    omissions: int | None,
    *,
    apply=True,
):
    if not pr.strip() or len(pr) > 120 or status not in STATES:
        raise Blocked("Informe o identificador local e o resultado do PR.")
    if omissions is not None and (
        status != "silent"
        or not eligible
        or type(omissions) is not int
        or omissions < 0
    ):
        raise Blocked("Conte omissões somente após examinar um PR elegível sem alerta.")
    if not eligible and status != "missed":
        raise Blocked("Para um PR inelegível use missed sem contagem de omissões.")
    if not apply:
        return
    key = sha256(pr.strip().encode()).digest()
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute(SCHEMA)
        conn.execute(
            """INSERT INTO pilot VALUES (?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET
                     eligible=excluded.eligible,state=excluded.state,
                     omissions=CASE WHEN excluded.state='silent' THEN coalesce(excluded.omissions,pilot.omissions) END""",
            (key, day.isoformat(), int(eligible), status, omissions),
        )


def attach(path: Path, pr: int, day: date, status: str):
    """Uma nova tentativa interrompida não apaga uma revisão já concluída."""
    if type(pr) is not int or pr <= 0 or status not in STATES:
        raise Blocked("Revise o número e o resultado do PR.")
    key = sha256(str(pr).encode()).digest()
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute(SCHEMA)
        conn.execute("BEGIN IMMEDIATE")
        old = conn.execute(
            "SELECT eligible,state FROM pilot WHERE id=?", (key,)
        ).fetchone()
        if old:
            if not old[0]:
                return "ineligible"
            if old[1] in ("alerts", "silent") and status not in ("alerts", "silent"):
                return "retained"
        conn.execute(
            """INSERT INTO pilot VALUES (?,?,1,?,NULL)
            ON CONFLICT(id) DO UPDATE SET state=excluded.state,
            omissions=CASE WHEN excluded.state='silent' THEN pilot.omissions END""",
            (key, day.isoformat(), status),
        )
    return status


def evaluate(path: Path, start: date, *, asof=None):
    today = asof or datetime.now(UTC).date()
    end = start + timedelta(days=30)
    stop = min(today + timedelta(days=1), end)
    rows = []
    if path.exists():
        with closing(
            sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
        ) as conn:
            rows = conn.execute(
                "SELECT eligible,state,omissions FROM pilot WHERE day>=? AND day<?",
                (start.isoformat(), stop.isoformat()),
            ).fetchall()
    eligible = [(s, n) for e, s, n in rows if e]
    reviewed = sum(s in ("alerts", "silent") for s, _ in eligible)
    silent = [n for s, n in eligible if s == "silent"]
    sample = [n for n in silent if n is not None]
    return {
        "start": start.isoformat(),
        "end_exclusive": end.isoformat(),
        "window_complete": today >= end,
        "registered": len(rows),
        "eligible": len(eligible),
        "reviewed": reviewed,
        "missed": sum(s == "missed" for s, _ in eligible),
        "inconclusive": sum(s == "inconclusive" for s, _ in eligible),
        "failed": sum(s == "failed" for s, _ in eligible),
        "coverage": reviewed / len(eligible) if eligible else None,
        "silent": len(silent),
        "sampled": len(sample),
        "silent_unchecked": len(silent) - len(sample),
        "adoption_evidence": "collecting"
        if today < end
        else ("manual_review" if eligible and reviewed and sample else "insufficient"),
        "omissions": sum(sample),
        "omission_rate": sum(n > 0 for n in sample) / len(sample) if sample else None,
    }


def report(start, rates=None):
    """Mesma janela UTC, denominadores distintos para PRs e revisões reais."""
    now = datetime.now(UTC)
    if start > now.date():
        raise ValueError("A janela ainda não começou.")
    begin = datetime.combine(start, datetime.min.time(), tzinfo=UTC)
    end = min(now, begin + timedelta(days=30) - timedelta(microseconds=1))
    path = history.location()
    result = evaluate(path.with_name("kit-pilot.sqlite3"), start, asof=now.date())
    result["reviews"] = history_metrics.summarize(
        history.load(path, begin, end), rates or {}
    )
    return result
