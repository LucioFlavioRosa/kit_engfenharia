"""Operações opcionais sobre PostgreSQL de teste. Nunca carregar backups ou chamar scripts do projeto."""

from __future__ import annotations

import re

from .core import Blocked, contained
from .own_stack import sql

ID = r"[a-z_][a-z_0-9]{0,62}"
TYPE = r"(?:integer|bigint|boolean|text|date|timestamp)"
COLUMN = rf"{ID}\s+{TYPE}"
ADD = re.compile(rf"ALTER TABLE ({ID}) ADD COLUMN {COLUMN}", re.IGNORECASE | re.ASCII)
CREATE = re.compile(
    rf"CREATE TABLE ({ID})\s*\(\s*{COLUMN}(?:\s*,\s*{COLUMN})*\s*\)",
    re.IGNORECASE | re.ASCII,
)
ATOM = r"(?:NULL|TRUE|FALSE|-?[0-9]+(?:[.][0-9]+)?|'[\w .,!?-]{0,180}')"
INSERT = re.compile(
    rf"INSERT INTO ({ID})\s*\(\s*{ID}(?:\s*,\s*{ID})*\s*\)\s+VALUES\s*\(\s*{ATOM}(?:\s*,\s*{ATOM})*\s*\)",
    re.IGNORECASE | re.ASCII,
)


def statements(source, sample=False):
    if len(source) > 12000 or not source.strip().endswith(";"):
        raise Blocked(
            "Formato SQL não suportado. Peça à equipe de dados um procedimento local revisado."
        )
    rows = []
    for statement in source.strip()[:-1].split(";"):
        value = statement.strip()
        match = (
            INSERT.fullmatch(value)
            if sample
            else ADD.fullmatch(value) or CREATE.fullmatch(value)
        )
        if not match:
            raise Blocked(
                "Só aceito exemplos com valores literais ou migrações aditivas simples. Confirme a mudança com a equipe de dados."
            )
        rows.append((match[1].lower(), value))
    return rows


def database(ticket):
    launch = ticket["launch"]
    if "database" in launch:
        service = ticket["name"] + "-postgres0"
        user = "postgres"
        database = launch["database"]
    else:
        if len(launch["db"]) != 1:
            raise Blocked("Escolha um único PostgreSQL privado para esta operação.")
        key, entry = next(iter(launch["db"].items()))
        service = ticket["name"] + "-own-" + key
        user = entry["environment"].get("POSTGRES_USER") or "postgres"
        database = entry["environment"].get("POSTGRES_DB") or user
    if not all(re.fullmatch(ID, s) for s in (user, database)):
        raise Blocked("Confira o usuário e o banco de testes da sessão.")
    return ticket["ids"][service][0], user, database


def plan(roots, entries, sample):
    rows = []
    for alias, relative in entries:
        data = contained(roots[alias], relative).read_text(encoding="utf-8-sig")
        rows.extend(statements(data, sample))
    if not rows or sum(len(value) for _, value in rows) > 12000:
        raise Blocked("Selecione uma operação local pequena e revisada.")
    return rows


def apply(ticket, rows, sample):
    """Travar as tabelas antes de conferir se já têm dados. Falha reverte todo o lote."""
    target = database(ticket)
    commands = [
        "BEGIN",
        "SET LOCAL lock_timeout = '3s'",
        "SET LOCAL statement_timeout = '10s'",
        "SET LOCAL search_path = public",
    ]
    names = sorted({name for name, _ in rows})
    if sample:
        for name in names:
            commands.extend(
                [
                    f"LOCK TABLE {name} IN EXCLUSIVE MODE",
                    f"DO $$ BEGIN IF EXISTS (SELECT 1 FROM {name} LIMIT 1) THEN RAISE EXCEPTION 'not empty'; END IF; END $$",
                ]
            )
    commands.extend(value for _, value in rows)
    commands.append("COMMIT")
    result = sql(
        *target,
        "psql",
        "-X",
        "-v",
        "ON_ERROR_STOP=1",
        "-c",
        ";".join(commands),
        check=False,
    )
    if result.returncode:
        raise Blocked(
            "A operação no banco privado foi recusada. Confira dados existentes, permissões e migrações antes de repetir."
        )
    return {
        "kind": "sample" if sample else "migration",
        "tables": len(names),
        "statements": len(rows),
        "status": "applied",
    }
