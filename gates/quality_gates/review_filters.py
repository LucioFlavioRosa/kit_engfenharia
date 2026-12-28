"""Filtros locais de revisão. Não alteram os achados recebidos nem chamam modelos."""

from __future__ import annotations

import io
import json
import tokenize
from collections import Counter
from dataclasses import replace

from .ai_review import AIReview, Finding

POLICY_VERSION = 1
SEVERITIES = ("low", "medium", "high", "critical")


def occurrences(items: list[Finding]) -> AIReview:
    """Preserva o ID da primeira ocorrência e atribui sufixos às demais."""
    counts = Counter()
    result = []
    for item in items:
        key = item.finding_id
        counts[key] += 1
        if counts[key] > 1:
            item = replace(item, finding_id=f"{key}-{counts[key]}")
        result.append(item)
    return AIReview(findings=tuple(result))


def duplicates(original: AIReview, rows: list[dict]) -> dict[str, str]:
    """Compara evidência antes da sanitização para não fundir valores mascarados."""
    groups = {}
    for item, row in zip(original.findings, rows, strict=True):
        key = (item.file, item.line, item.category, row["evidence"].strip())
        rank = SEVERITIES.index(item.severity)
        groups.setdefault(key, []).append((rank, item.finding_id))
    result = {}
    for group in groups.values():
        _, kept = max(group, key=lambda pair: pair[0])
        result.update({key: kept for _, key in group if key != kept})
    return result


def _unique_object(pairs: list) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Chave ambígua.")
    return result


def _invalid_constant(value: str):
    raise ValueError(value)


def _parse(value: str):
    # Tuplas distinguem números de booleanos e preservam precisão e grafia.
    return json.loads(
        value,
        object_pairs_hook=_unique_object,
        parse_constant=_invalid_constant,
        parse_int=lambda n: ("int", n),
        parse_float=lambda n: ("float", n),
    )


def equivalent(left: str, right: str) -> bool:
    """Mantém comparação textual para respostas livres ou JSON ambíguo."""
    if left == right:
        return True
    try:
        return _parse(left) == _parse(right)
    except (ValueError, RecursionError):
        return False


def _container(value: str) -> str:
    """Aceita aspas simples em coleções pequenas, sem executar expressões."""
    if len(value) > 8192 or not value.startswith(("[", "{")) or "'" not in value:
        return value
    parts = []
    for token in tokenize.generate_tokens(io.StringIO(value).readline):
        raw = token.string
        if token.type == tokenize.STRING and raw.startswith("'"):
            if "\\" in raw or raw.startswith("'" * 3) or "\n" in raw:
                raise ValueError("Literal ambíguo.")
            raw = json.dumps(raw[1:-1])
        parts.append(token._replace(string=raw))
    return tokenize.untokenize(parts)


def same_result(left: str, right: str) -> bool:
    """Preserva ordem de listas, tipos, precisão e a estrutura inteira do resultado."""
    if equivalent(left, right):
        return True
    if not all(v.startswith(("[", "{")) for v in (left, right)):
        return False
    try:
        return _parse(_container(left)) == _parse(_container(right))
    except (ValueError, RecursionError, tokenize.TokenError, SyntaxError):
        return False
