"""Pontuação por localização e evidência. Cada defeito recebe no máximo um acerto."""

from __future__ import annotations

import ast
import itertools
import re
from collections import Counter, defaultdict
from statistics import median

SCORING_VERSION = 2
STAGES = ("candidates", "forwarded", "judged", "confirmed")
DECISIONS = {"skipped", "inconclusive", "confirmed", "rejected"}


_SECTIONS = re.compile(
    r"^\s*\[causa\]\s*(.+?)\[exemplo\]\s*(.+?)\[impacto\]\s*(.+)$", re.DOTALL
)
_ARGUMENTS = re.compile(r"\b\w+\s*\(([^()]{1,256})\)")


def _focused(candidates, labels, evidence):
    """O impacto pode citar outra regra. Exigir uma única causa ou uma testemunha inequívoca."""
    sections = _SECTIONS.fullmatch(evidence)
    if not sections or len(candidates) <= 1:
        return candidates
    cause, example, _ = sections.groups()
    primary = [
        k
        for k in candidates
        if any(term.casefold() in cause for term in labels[k]["terms"])
    ]
    # Só uma chamada com argumentos completos pode resolver uma expressão
    # composta. Um número solto (por exemplo, o valor cobrado) não é um vínculo.
    calls = {re.sub(r"\s+", "", args) for args in _ARGUMENTS.findall(example)}
    witnesses = [
        k
        for k in candidates
        if any(
            "," in term and re.sub(r"\s+", "", term.casefold()) in calls
            for term in labels[k]["terms"]
        )
    ]
    if witnesses:
        if len(witnesses) == 1 and (not primary or witnesses[0] in primary):
            return witnesses
        return candidates
    return primary if len(primary) == 1 else candidates


def _returns(source):
    """Apenas atribuição simples e retorno imediatamente seguinte no mesmo bloco."""
    if not source or len(source) > 100_000:
        return {}
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError):
        return {}
    links = {}
    for node in ast.walk(tree):
        block = getattr(node, "body", None)
        if not isinstance(block, list):
            continue
        for first, second in itertools.pairwise(block):
            if (
                not isinstance(first, ast.Assign)
                or len(first.targets) != 1
                or not isinstance(first.targets[0], ast.Name)
                or not isinstance(second, ast.Return)
                or not isinstance(second.value, (ast.BinOp, ast.Name))
                or first.end_lineno + 1 != second.lineno
            ):
                continue
            name = first.targets[0].id
            if any(
                isinstance(v, ast.Name) and v.id == name for v in ast.walk(second.value)
            ):
                links[second.lineno] = (first.lineno, name)
    return links


def _consequence(finding, findings, hits, labels, case, links):
    path = finding["file"]
    if not path.endswith(".py") or not hits:
        return False
    if path not in links:
        source = next(
            (
                f.get("after", "")
                for f in (case, *case.get("files", []))
                if f["file"] == path
            ),
            "",
        )
        links[path] = _returns(source)
    origin = links[path].get(finding["line"])
    if not origin:
        return False
    line, symbol = origin
    text = finding["evidence"].casefold()
    if not re.search(r"(?<!\w)" + re.escape(symbol.casefold()) + r"(?!\w)", text):
        return False
    related = []
    for key, index in hits.items():
        root = findings[index]
        if root["file"] != path or root["line"] != line:
            continue
        shared = any(
            term.casefold() in text and term.casefold() in root["evidence"].casefold()
            for term in labels[key]["terms"]
            if not term.strip().isdigit()
        )
        same_result = all(
            root.get(k) not in (None, "", "?") and root[k] == finding.get(k)
            for k in ("actual", "expected")
        )
        if shared or same_result:
            related.append(key)
    return len(related) == 1


def match(case: dict, findings: list[dict], *, version=SCORING_VERSION) -> dict:
    """Um relato sustenta no máximo uma confirmação. A versão 1 permite auditoria histórica."""
    if version not in (1, SCORING_VERSION):
        raise ValueError("Versão de pontuação desconhecida.")
    labels = {item.get("id", str(i)): item for i, item in enumerate(case["expected"])}
    if len(labels) != len(case["expected"]):
        raise ValueError("Identificadores de defeito repetidos.")
    hits, duplicates, ambiguous, unmatched = {}, [], [], []
    for i, finding in enumerate(findings):
        evidence = finding["evidence"].casefold()
        candidates = [
            key
            for key, label in labels.items()
            if label.get("file", case["file"]) == finding["file"]
            and label["line"] <= finding["line"] <= label.get("end_line", label["line"])
            and any(term.casefold() in evidence for term in label["terms"])
        ]
        if version == SCORING_VERSION:
            candidates = _focused(candidates, labels, evidence)
        if not candidates:
            unmatched.append(i)
        elif len(candidates) > 1:
            ambiguous.append(i)
        elif candidates[0] in hits:
            duplicates.append(i)
        else:
            hits[candidates[0]] = i
    if version == SCORING_VERSION and len(labels) > 1:
        links = {}
        remaining = []
        for i in unmatched:
            target = (
                duplicates
                if _consequence(findings[i], findings, hits, labels, case, links)
                else remaining
            )
            target.append(i)
        unmatched = remaining
        duplicates.sort()
    missed = sorted(labels.keys() - hits.keys())
    return {
        "hits": hits,
        "missed": missed,
        "critical_missed": [k for k in missed if labels[k]["critical"]],
        "duplicates": duplicates,
        "unmatched": unmatched,
        "ambiguous": ambiguous,
    }


def score(case: dict, findings: list[dict]) -> tuple[int, int, int, int]:
    """Na série histórica todo relato além de um acerto por defeito é extra."""
    result = match(case, findings)
    hits = len(result["hits"])
    return (
        hits,
        len(findings) - hits,
        len(result["missed"]),
        len(result["critical_missed"]),
    )


def metrics(tp: int, fp: int, fn: int, critical_missed: int) -> dict:
    """Calcula as razões sobre as contagens agregadas, sem atribuir nota a denominador zero."""
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "critical_missed": critical_missed,
        "precision": tp / (tp + fp) if tp + fp else None,
        "recall": tp / (tp + fn) if tp + fn else None,
        "f1": 2 * tp / (2 * tp + fp + fn) if tp + fp + fn else None,
    }


def _stages(case: dict, findings: list[dict]) -> dict:
    forwarded = [f for f in findings if f["decision"] != "skipped"]
    judged = [
        f for f in forwarded if f.get("judge_decision", f["decision"]) == "confirmed"
    ]
    confirmed = [f for f in forwarded if f["decision"] == "confirmed"]
    return {
        name: score(case, group)
        for name, group in zip(
            STAGES, (findings, forwarded, judged, confirmed), strict=True
        )
    }


def _aggregate(rows: list[dict]) -> dict:
    return {
        stage: metrics(*(sum(row[stage][i] for row in rows) for i in range(4)))
        for stage in STAGES
    }


def _usage(calls: list[dict]) -> dict:
    tokens = Counter()
    for call in calls:
        tokens.update(call["tokens"] or {})
    return {
        "calls": len(calls),
        "duration_ms": sum(c["duration_ms"] for c in calls),
        "tokens": dict(tokens) or None,
        "missing_usage": sum(c["tokens"] is None for c in calls),
    }


def _index(cases: list[dict], rows: list[dict]) -> dict:
    by_id = {row["id"]: row for row in rows}
    if len(rows) != len(by_id) or set(by_id) != {case["id"] for case in cases}:
        raise ValueError("Execuções repetidas, ausentes ou desconhecidas.")
    for row in rows:
        if row["status"] not in ("completed", "incomplete"):
            raise ValueError("Status inválido.")
        if row["status"] == "completed" and any(
            f["decision"] not in DECISIONS for f in row["findings"]
        ):
            raise ValueError("Decisão inválida.")
    return by_id


def summarize(cases: list[dict], rows: list[dict]) -> dict:
    """Separa execuções incompletas de revisões que terminaram sem achados."""
    by_id = _index(cases, rows)
    by_category = defaultdict(list)
    by_language = defaultdict(list)
    per_case = {}
    decisions = Counter()
    routes = Counter()
    failed = []
    times = []
    calls = []
    for case in cases:
        row = by_id[case["id"]]
        for attempt in row.get("attempts", []):
            calls.extend(attempt["calls"])
        calls.extend(row["calls"])
        if row["status"] == "incomplete":
            failed.append(case["id"])
            continue
        times.append(sum(c["duration_ms"] for c in row["calls"]))
        decisions.update(f["decision"] for f in row["findings"])
        routes.update(f.get("route", "unknown") for f in row["findings"])
        scores = _stages(case, row["findings"])
        per_case[case["id"]] = scores
        by_category[case["category"]].append(scores)
        by_language[case["file"].rsplit(".", 1)[-1]].append(scores)
    return {
        "evaluated": len(per_case),
        "failed": failed,
        "decisions": dict(decisions),
        "routes": dict(routes),
        "overall": _aggregate(list(per_case.values())),
        "by_category": {key: _aggregate(group) for key, group in by_category.items()},
        "by_language": {key: _aggregate(group) for key, group in by_language.items()},
        "sample_sizes": {key: len(group) for key, group in by_category.items()},
        "by_case": per_case,
        "median_case_ms": median(times) if times else None,
        "usage": {
            role: _usage([c for c in calls if c["role"] == role])
            for role in ("reviewer", "judge", "probe")
        },
    }
