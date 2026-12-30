"""Confere o índice e a cópia em disco. Nenhum fragmento entra no diagnóstico."""

from __future__ import annotations

import re
from pathlib import PurePosixPath

from .core import Blocked, contained

PATTERNS = {
    "private_key": r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----",
    "token": r"(gh[pousr]_|github_pat_|npm_)[A-Za-z0-9_]{20,}",
    "access_key": r"(AKIA|ASIA)[A-Z0-9]{16}",
    "url": r"https?://[^/ @:]+:[^/ @]+@",
}
SIGNATURE = "|".join(PATTERNS.values())
CHECKS = {k: re.compile(v, re.IGNORECASE | re.ASCII) for k, v in PATTERNS.items()}

# A exceção exige simultaneamente um contexto de exemplo, par literal e host
# fictício. Nunca liberar toda uma extensão, pasta, domínio ou linha.
PAIRS = {
    "user:pass",
    "u:p",
    "user:senha",
    "fulano:segredo",
    "usuario:exemplo",
    "user:password",
    "ana:segredo",
    "usuario:senha",
}
HOST = re.compile(
    r"(?:host|wiki|(?:[A-Za-z0-9-]+\.)*(?:example|exemplo)\.(?:invalid|test)|(?:[A-Za-z0-9-]+\.)+(?:example|exemplo)|example\.(?:org|net|com))"
    r"(?=$|[/\s'\"<>)}\x60\],])"
)


JS = {".js", ".jsx", ".mjs", ".ts", ".tsx", ".mts"}


def source_lines(root, git, path, location):
    # Cada ocorrência deve ser explicada pela mesma revisão que o git grep leu.
    try:
        if location == "index":
            result = git(root, "cat-file", "blob", ":" + path, check=False)
            if result.returncode:
                return []
            source = result.stdout
        else:
            source = contained(root, path).read_text(encoding="utf-8")
        return source.split("\n")
    except (OSError, UnicodeError, Blocked):
        return []


def in_comment(lines, number, text, start):
    """Aceitar apenas um bloco fechado. Marcadores em strings e após // não abrem blocos."""
    if number > len(lines) or lines[number - 1] != text:
        return False
    state = ""
    for i, line in enumerate(lines[:number], 1):
        limit = start if i == number else len(line)
        j = 0
        while j < limit:
            if state == "/*":
                end = line.find("*/", j, limit)
                if end < 0:
                    break
                j = end + 2
                state = ""
            elif state:
                if line[j] == "\\":
                    j += 2
                    continue
                if line[j] == state:
                    state = ""
                j += 1
            elif line.startswith("//", j):
                break
            elif line.startswith("/*", j):
                state = "/*"
                j += 2
            else:
                if line[j] in ("'", '"', "\x60"):
                    state = line[j]
                j += 1
    return state == "/*" and (
        "*/" in text[start:] or any("*/" in line for line in lines[number:])
    )


def illustrative(path, text, match, block=None):
    authority = match.group().split("://", 1)[1][:-1]
    if authority not in PAIRS or not HOST.match(text, match.end()):
        return False
    p = PurePosixPath(path.lower())
    if p.suffix in (".md", ".mdx", ".rst"):
        return True
    if p.suffix not in (
        ".py",
        ".js",
        ".mjs",
        ".jsx",
        ".ts",
        ".tsx",
        ".mts",
        ".cs",
        ".go",
        ".java",
        ".rb",
        ".php",
    ):
        return False
    if set(p.parts[:-1]) & {"tests", "test", "__tests__", "spec", "e2e"} or re.search(
        r"^test_|[._](test|spec)\.", p.name
    ):
        return True
    line = text.lstrip()
    if line.startswith(("#", "//")):
        return True
    if line.startswith("/*"):
        return "*/" not in text[: match.start()] and (
            p.suffix not in JS or (block is not None and block(match.start()))
        )
    if p.suffix in JS and line.startswith("* "):
        left = text[: match.start()]
        return (
            left.endswith("\x60")
            and left.count("\x60") % 2 == 1
            and re.match(r"[^\s\x60]*\x60", text[match.end() :]) is not None
            and block is not None
            and block(match.start())
        )
    # Exemplo no início de docstring Python (inclusive o validador de URLs).
    return (
        p.suffix == ".py"
        and line.startswith(('"""', "'" * 3))
        and ("\x60" in text[: match.start()] or "credenciais" in text[: match.start()])
    )


def display_path(path):
    if (
        not re.fullmatch(r"[\w./ -]{1,190}", path)
        or re.search(r"[A-Za-z0-9_-]{32,}", path)
        or any(p.search(path) for p in CHECKS.values())
    ):
        return "[arquivo omitido]"
    return path


class CredentialBlock(Blocked):
    def __init__(self, findings):
        self.findings = findings
        item = findings[0]
        where = "índice" if item["location"] == "index" else "disco"
        super().__init__(
            f"Possível credencial em arquivo rastreado ({item['kind']}, {where}) "
            f"em {item['path']}, linha {item['line']}. Confira localmente. Conteúdo omitido."
        )


def scan(root, git):
    examples = set()
    findings = []
    for location, mode in (("index", ["--cached"]), ("worktree", [])):
        result = git(
            root,
            "grep",
            "--no-color",
            "--no-textconv",
            "-n",
            "-z",
            "-I",
            "-i",
            "-E",
            *mode,
            "-e",
            SIGNATURE,
            "--",
            check=False,
        )
        if result.returncode == 1:
            continue
        if result.returncode or not result.stdout:
            raise Blocked(
                "Não foi possível conferir os arquivos rastreados. Confira o Git local."
            )
        cache = {}
        for row in result.stdout.split("\n"):
            if not row:
                continue
            fields = row.split("\0", 2)
            if len(fields) != 3 or not fields[1].isdecimal():
                raise Blocked(
                    "Resultado de verificação incompleto. Confira o Git local."
                )
            path, number, content = fields

            def block(
                start,
                path=path,
                content=content,
                number=int(number),
                cache=cache,
                location=location,
            ):
                if path not in cache:
                    cache[path] = source_lines(root, git, path, location)
                return in_comment(cache[path], number, content, start)

            matches = False
            for kind, pattern in CHECKS.items():
                for match in pattern.finditer(content):
                    matches = True
                    if kind == "url" and illustrative(path, content, match, block):
                        examples.add((path, int(number), match.start()))
                    elif len(findings) < 20:
                        findings.append(
                            {
                                "path": display_path(path),
                                "line": int(number),
                                "kind": kind,
                                "location": location,
                            }
                        )
            if not matches:
                raise Blocked(
                    "Assinatura não classificada. Confira localmente os arquivos rastreados."
                )
    if findings:
        raise CredentialBlock(findings)
    return {"examples": len(examples)}
