"""Acompanhamento por repositório. Não armazena nomes, URLs ou conteúdo do PR."""

import sqlite3
from contextlib import closing
from datetime import UTC, date, datetime, timedelta
from hashlib import sha256
from pathlib import Path

from quality_gates import history, history_metrics

STATES = ("alerts", "silent", "missed", "failed")


def record(
    path: Path, pr: str, day: date, eligible: bool, status: str, omissions: int | None
):
    if not pr.strip() or len(pr) > 120 or status not in STATES:
        raise ValueError("Informe o identificador local e o resultado do PR.")
    if omissions is not None and (
        status != "silent"
        or not eligible
        or type(omissions) is not int
        or omissions < 0
    ):
        raise ValueError(
            "Conte omissões somente após examinar um PR elegível sem alerta."
        )
    if not eligible and status != "missed":
        raise ValueError("Para um PR inelegível use missed sem contagem de omissões.")
    key = sha256(pr.strip().encode()).digest()
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS pilot (id BLOB PRIMARY KEY,day TEXT,eligible INTEGER,state TEXT,omissions INTEGER)"
        )
        conn.execute(
            """INSERT INTO pilot VALUES (?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET
                     eligible=excluded.eligible,state=excluded.state,
                     omissions=CASE WHEN excluded.state='silent' THEN coalesce(excluded.omissions,pilot.omissions) END""",
            (key, day.isoformat(), int(eligible), status, omissions),
        )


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
