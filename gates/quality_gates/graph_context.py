"""Contexto opcional do commit revisado. CodeGraph localiza, Git fornece o texto."""

from __future__ import annotations

import ast
import json
import os
import re
import subprocess
from pathlib import Path, PurePosixPath

from .anti_duplicacao import CODEGRAPH
from .common import SetupError, git, git_blob
from .executables import executable
from .redaction import sanitize

VERSION = CODEGRAPH.rsplit("@", 1)[1]
EXTENSIONS = {".py", ".pyi", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}
MAX_FILES = 6
MAX_SYMBOLS = 3
ERRORS = (
    OSError,
    SetupError,
    ValueError,
    TypeError,
    KeyError,
    IndexError,
    AttributeError,
    RecursionError,
    subprocess.SubprocessError,
)


def validate(paths, limit):
    if type(limit) is not int or not 512 <= limit <= 12000:
        raise ValueError("codegraph_bytes deve estar entre 512 e 12000.")
    if not isinstance(paths, tuple) or len(paths) > 32:
        raise ValueError("Informe até 32 diretórios relativos.")
    for name in paths:
        if not isinstance(name, str) or (
            name != "." and not re.fullmatch(r"[\w-]+(?:/[\w-]+)*", name)
        ):
            raise ValueError("Diretório do CodeGraph inválido.")
    if len(set(paths)) != len(paths):
        raise ValueError("Diretório do CodeGraph repetido.")


def _query(command, *args):
    result = subprocess.run(
        [executable("codegraph"), command, "--json", *args],
        check=True,
        capture_output=True,
        timeout=5,
        env={
            "CODEGRAPH_TELEMETRY": "0",
            **{
                k: os.environ[k]
                for k in ("PATH", "HOME", "USERPROFILE", "SYSTEMROOT", "TMPDIR", "TEMP")
                if k in os.environ
            },
        },
    )
    if len(result.stdout) > 2_000_000:
        raise ValueError("Resposta do índice excedeu o limite.")
    return json.loads(result.stdout)


def _ready(head):
    if git("rev-parse", "HEAD").strip() != head:
        return False
    info = _query("status")
    index = info["index"]
    return (
        info["initialized"] is True
        and info["version"] == VERSION
        and Path(info["projectPath"]).resolve()
        == Path(git("rev-parse", "--show-toplevel").strip()).resolve()
        and not any(info["pendingChanges"].values())
        and not info.get("worktreeMismatch")
        and not info.get("rebuildInProgress")
        and index["state"] == "complete"
        and not index.get("reindexRecommended")
        and not index.get("filesNeedingReindex")
    )


def _allowed(path, roots):
    p = PurePosixPath(path)
    if p.is_absolute() or p.suffix not in EXTENSIONS or str(p) != path:
        return False
    if not re.fullmatch(r"[\w./ -]+", path) or any(
        x.startswith((".", "-")) for x in p.parts
    ):
        return False
    if any(
        x.lower().split(".")[0]
        in ("node_modules", "venv", "vendor", "dist", "build", "secrets", "credentials")
        for x in p.parts
    ):
        return False
    return any(root == "." or path.startswith(root + "/") for root in roots)


def _symbols(text, path, lines):
    if path.endswith((".py", ".pyi")):
        tree = ast.parse(text)
        for node in ast.walk(tree):
            if isinstance(
                node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
            ) and any(node.lineno <= line <= node.end_lineno for line in lines):
                yield node.name
        return
    declaration = re.compile(
        r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?(?:function|class|interface|type|const)\s+(\w+)"
    )
    current = None
    changed = set(lines)
    for number, row in enumerate(text.splitlines(), 1):
        if match := declaration.match(row):
            current = match[1]
        if number in changed and current:
            yield current


def _locate(head, files, added):
    found = []
    tests = _query("affected", "--depth", "3", "--", *files)["affectedTests"]
    found.extend(("test", f, 1) for f in tests[:32])
    symbols = []
    for path in files:
        for name in _symbols(git_blob(head, path), path, added[path]):
            if (name, path) not in symbols:
                symbols.append((name, path))
            if len(symbols) >= MAX_SYMBOLS:
                break
        if len(symbols) >= MAX_SYMBOLS:
            break
    for symbol, path in symbols:
        for action, flag, value, key in (
            ("callers", "--limit", "16", "callers"),
            ("impact", "--depth", "1", "affected"),
        ):
            response = _query(action, symbol, "--file", path, flag, value)
            if response.get("ambiguous") or {
                x["filePath"] for x in response["targets"]
            } != {path}:
                continue
            for row in response[key][:64]:
                target = row["filePath"]
                kind = "caller" if key == "callers" else "impact"
                if re.search(
                    r"(?:^|[/_.-])(?:contracts?|schemas?|types?|interfaces?|dto|ports?)(?:[/_.-]|$)",
                    target,
                    re.IGNORECASE,
                ):
                    kind = "contract"
                found.append((kind, target, row["startLine"]))
    return found


def _size(rows):
    return len(json.dumps(rows, ensure_ascii=False).encode())


def _snippets(head, candidates, added, roots, limit):
    results = []
    seen = set(added)
    priority = ["test", "contract", "caller", "impact"]
    for kind, path, line in sorted(candidates, key=lambda row: priority.index(row[0])):
        if (
            path in seen
            or not _allowed(path, roots)
            or type(line) is not int
            or line < 1
        ):
            continue
        seen.add(path)
        if len(seen) > len(added) + 16:
            break
        try:
            lines = sanitize(git_blob(head, path)).splitlines()
        except ERRORS:
            continue
        start = max(0, line - 3)
        if line > len(lines):
            continue
        row = {
            "kind": kind,
            "file": sanitize(path),
            "start": start + 1,
            "text": "\n".join(lines[start : line + 5]),
        }
        if _size([*results, row]) <= limit:
            results.append(row)
        if len(results) >= MAX_FILES:
            break
    return tuple(results)


def load(head, added, roots, limit):
    """Sem índice confiável ou resultado utilizável, mantenha a revisão pelo diff."""
    validate(roots, limit)
    files = [f for f in added if _allowed(f, roots)][:MAX_FILES]
    rows = ()
    state = "empty"
    try:
        if files and not _ready(head):
            state = "stale"
        elif files:
            rows = _snippets(head, _locate(head, files, added), added, roots, limit)
            if rows:
                state = "included"
    except (*ERRORS, SyntaxError):
        state = "unavailable"
    return rows, {
        "status": state,
        "files": len(rows),
        "bytes": _size(rows) if rows else 0,
        "kinds": [r["kind"] for r in rows],
        "version": VERSION,
    }
