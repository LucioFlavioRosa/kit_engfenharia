"""Protege a saída publicada pelo Kit antes de formatar ou limitar a evidência."""
from __future__ import annotations

import json
import os
import re
from urllib.parse import quote, quote_plus

MASK = "[REDACTED]"
SECRET_NAME = re.compile(
    r"(?:^|_)(?:auth|password|passwd|pwd|secret|token|credentials?|api_?key|"
    r"access_?key|private_?key|connection_?string|database_url)(?:_|$)", re.IGNORECASE
)
# Variáveis que o nome sugere como segredo, mas cujo valor não é: mascará-las apagaria caminhos
# e palavras comuns da evidência (o PWD é a pasta de trabalho; AUTH_ENABLED=true vira "[REDACTED]").
NOT_SECRET_NAMES = {"PWD", "OLDPWD"}
PLAIN_VALUE = re.compile(r"true|false|none|null|enabled|disabled", re.IGNORECASE)
ANSI = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\))")
PRIVATE_KEY = re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?"
                         r"(?:-----END [A-Z0-9 ]*PRIVATE KEY-----|\Z)")
HEADER = re.compile(
    r"(?im)(?<![\w-])((?:authorization|proxy-authorization|cookie|set-cookie|"
    r"x-api-key)[\"']?[ \t]*[:=][ \t]*)[^\r\n]*(?:\r?\n[ \t]+[^\r\n]*)*"
)
ASSIGNMENT = re.compile(
    r"""(?ix)(?<![\w.-])((?:[\w.-]+[-_.])?(?:password|passwd|pwd|token|secret|
         credential|api[-_]?key|access[-_]?key)[\"']?[ \t]*[:=][ \t]*)
         (?:"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|[^\s,;&]+)"""
)
URL_USERINFO = re.compile(r"(\b[a-z][a-z0-9+.-]*://)[^\s/<>@\"']+:[^\s/<>@\"']+@", re.IGNORECASE)
TOKEN = re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,}|"
                   r"npm_[A-Za-z0-9]{20,}|xox[baprs]-[A-Za-z0-9-]{16,}|"
                   r"(?:AKIA|ASIA)[A-Z0-9]{16}|eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+)\b")
WORKFLOW_COMMAND = re.compile(r"(?im)^([ \t]*)::(?=[\w-]+(?:[ \t]|::))")


def looks_secret(name: str, value: str) -> bool:
    """Variável de nome comum de segredo, cujo valor pode mesmo ser um segredo.

    Ficam de fora a pasta de trabalho, palavras de configuração (`true`, `none`) e valores que são
    uma pasta absoluta existente. Quem quer mascarar uma variável assim a declara em
    `QUALITY_GATES_REDACT_ENV`, que não passa por este filtro.
    """
    if len(value) < 4 or name.upper() in NOT_SECRET_NAMES or not SECRET_NAME.search(name):
        return False
    if PLAIN_VALUE.fullmatch(value):
        return False
    return not (os.path.isabs(value) and os.path.isdir(value))


def sanitize(text: str) -> str:
    """Mascara credenciais conhecidas e neutraliza comandos nos logs do provedor."""
    text = ANSI.sub("", text)
    extra_names = {name.strip() for name in os.environ.get("QUALITY_GATES_REDACT_ENV", "").split(",")}
    values = {
        variant
        for name, value in os.environ.items()
        if name != "QUALITY_GATES_REDACT_ENV" and value
        and (name in extra_names or looks_secret(name, value))
        for variant in (value, json.dumps(value)[1:-1], quote(value, safe="", errors="surrogatepass"),
                        quote_plus(value, errors="surrogatepass"))
    }
    if values:
        known = re.compile("|".join(map(re.escape, sorted(values, key=lambda s: (-len(s), s)))))
        text = MASK.join(known.sub(lambda _: MASK, piece) for piece in text.split(MASK))
    text = PRIVATE_KEY.sub(MASK, text)
    text = HEADER.sub(lambda match: match[1] + MASK, text)
    text = URL_USERINFO.sub(lambda match: match[1] + MASK + "@", text)
    text = ASSIGNMENT.sub(lambda match: match[1] + MASK, text)
    text = TOKEN.sub(MASK, text)
    return WORKFLOW_COMMAND.sub(r"\1: :", text).replace("##vso[", "##vso [").replace("##[", "## [")
