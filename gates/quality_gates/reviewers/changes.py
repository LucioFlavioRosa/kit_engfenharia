"""Sinais locais de mudança de comportamento e de dependência, por trecho do diff."""

from __future__ import annotations

import re
from collections import defaultdict

# Apenas imports simples de uma linha. Uma chamada depois do import não é um import puro.
IMPORTS = (
    re.compile(r"from\s+([\w.]+)\s+import\s+[\w *,]+"),
    re.compile(r"import\s+([\w.]+)(?:\s+as\s+\w+)?"),
    re.compile(r"""import\s+(?:[\w{},* ]{1,512}\s+from\s+)?['"]([^'"]+)['"];?"""),
    re.compile(
        r"""(?:const|let|var)\s+[\w{}, ]{1,512}\s*=\s*require\(\s*['"]([^'"]+)['"]\s*\);?"""
    ),
)
GUARD = re.compile(
    r"\b(?:owner|is_owner|internal|is_internal|staff|is_staff|is_public|scope|level|"
    r"permissions?|roles?|is_admin|organization_id|tenant_id)\b",
    re.IGNORECASE,
)
BOUND = re.compile(r"(?<![<>])([<>]=?)\s*(\d+|\w+)\b")
SPREAD = re.compile(r"(?:\*\*|\.\.\.)\s*(\w+)")
SEQUENCE = re.compile(r"\b(?:max|len)\(\s*(\w+)\s*\)\s*\+\s*1\b")
MATERIALIZE = re.compile(r"\b(?:list|tuple|sorted)\([^()]+\)\s*\[.*:")


def _module(line: str) -> str | None:
    for pattern in IMPORTS:
        if found := pattern.fullmatch(line):
            return found[1]
    return None


def _behavior(old: str, new: str) -> set[str]:
    found = set()
    if (GUARD.search(old) or GUARD.search(new)) and re.search(
        r"\b(?:if|unless|while)\b|\?", old + " " + new
    ):
        found.add("access_guard")
    elif (before := BOUND.search(old)) and (after := BOUND.search(new)):
        if before[1] != after[1]:
            found.add("condition")
        elif before[2] != after[2] and before[2].isdigit() and after[2].isdigit():
            found.add("threshold")
    if re.search(r"\b(?:raise|throw)\b", old) and re.search(r"\breturn\b", new):
        found.add("condition")
    return found | _data_changes(old, new)


def _data_changes(old: str, new: str) -> set[str]:
    found = set()
    if MATERIALIZE.search(new) and not MATERIALIZE.search(old):
        found.add("materialization")
    a, b = SPREAD.findall(old), SPREAD.findall(new)
    if len(a) > 1 and a != b and sorted(a) == sorted(b):
        found.add("merge_order")
    before, after = SEQUENCE.search(old), SEQUENCE.search(new)
    if (
        before
        and after
        and before[1] == after[1]
        and before[0].startswith("max") != after[0].startswith("max")
    ):
        found.add("allocation")
    return found


def refine(changes: list[tuple[int, str, str]], matched: set[str]) -> set[str]:
    """Só compara trechos do mesmo arquivo. Sinais explícitos de segurança prevalecem."""
    groups = defaultdict(lambda: {"-": [], "+": []})
    for hunk, side, text in changes:
        groups[hunk][side].append(text)
    pure_imports = True
    extra = set()
    for group in groups.values():
        old, new = group["-"], group["+"]
        removed, added = set(map(_module, old)), set(map(_module, new))
        if None in removed or None in added:
            pure_imports = False
        if removed - added - {None} and added - removed - {None}:
            extra.add("module_change")
        if len(old) == len(new) == 1:
            extra.update(_behavior(old[0], new[0]))
    if pure_imports and "module_change" in extra:
        matched = matched - {"business", "payments"}
    # Nos arquivos de acesso, a troca do comparador já tem especialista específico.
    if "access" in matched:
        extra -= {"condition", "threshold"}
    return matched | extra
