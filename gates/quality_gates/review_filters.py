"""Filtros locais de revisão. Não alteram os achados recebidos nem chamam modelos."""

from __future__ import annotations

import json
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
