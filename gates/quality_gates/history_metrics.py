"""Métricas descritivas. Não infere respostas nem estima recall de PRs reais."""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from statistics import median

from .history import STATES

FIELDS = ("useful", "false_positive", "duplicate", "addressed")


def price(call, rates):
    counts = call["tokens"].copy()
    tariff = rates.get(call["provider"] + "/" + call["model"])
    if not tariff or not {"input_tokens", "output_tokens"} <= counts.keys():
        return None
    if call["provider"] == "codex":
        counts["input_tokens"] -= counts.get("cached_input_tokens", 0)
    total = 0
    for key, count in counts.items():
        if not count:
            continue
        rate = tariff.get(key)
        if rate is None or count < 0:
            return None
        if type(rate) not in (int, float) or not math.isfinite(rate) or rate < 0:
            raise ValueError("Tarifa inválida.")
        total += count * rate
    return total / 1_000_000


def token_breakdown(calls):
    """Entrada sem sobreposição de cache. Mantém as unidades brutas em usage.tokens."""
    groups = defaultdict(Counter)
    for call in calls:
        provider = call["provider"]
        key = provider + "/" + (call.get("model") or "unknown")
        total = groups[key]
        total["calls"] += 1
        tokens = call.get("tokens") or {}
        if not {"input_tokens", "output_tokens"} <= tokens.keys():
            total["missing"] += 1
            continue
        cached = tokens.get("cached_input_tokens", 0) if provider == "codex" else 0
        if cached > tokens["input_tokens"]:
            total["invalid"] += 1
            continue
        total["uncached_input"] += tokens["input_tokens"] - cached
        total["cache_read"] += cached + tokens.get("cache_read_input_tokens", 0)
        total["cache_created"] += tokens.get("cache_creation_input_tokens", 0)
        total["output"] += tokens["output_tokens"]
    return {k: dict(v) for k, v in groups.items()}


def usage(calls, rates):
    costs = [price(c, rates) for c in calls]
    tokens = Counter()
    for call in calls:
        tokens.update(call["tokens"])
    return {
        "calls": len(calls),
        "tokens": dict(tokens),
        "token_breakdown": token_breakdown(calls),
        "unpriced": costs.count(None),
        "usd": sum(costs) if costs and None not in costs else None,
    }


def conversations(rows):
    # Atribui a conversa à última revisão em que apareceu. A resposta pode ter
    # sido coletada em outra execução da mesma janela.
    latest = {}
    owners = {}
    for row in rows:
        for issue in row["issues"]:
            thread = issue.get("thread")
            if not thread:
                continue
            owners[thread] = issue
            if issue["flags"] is not None and issue["observed"] >= latest.get(thread, (-1,))[0]:
                latest[thread] = (issue["observed"], issue["flags"])
    return {id(issue): latest.get(key, (None, {}))[1] for key, issue in owners.items()}


def responses(issues, owners):
    votes = [owners[id(item)] for item in issues if id(item) in owners]
    count = sum(bool(v) for v in votes)
    result = {"published": len(votes), "responses": count, "response": count / len(votes) if votes else None}
    for field in FIELDS:
        answers = [v[field] for v in votes if field in v]
        result[field + "_n"] = len(answers)
        result[field] = sum(answers) / len(answers) if answers else None
    return result


def metrics(group, owners, rates):
    rows = [row for row, _ in group]
    issues = [item for _, items in group for item in items]
    calls = [c for row in rows for c in row["calls"]]
    times = [r["ms"] for r in rows if r["status"] == "completed"]
    decisions = Counter(i["decision"] for i in issues)
    return {
        "reviews": len(rows),
        **{s: sum(row["status"] == s for row in rows) for s in STATES},
        "median_ms": median(times) if times else None,
        "candidates": len(issues),
        "format_retries": sum(c.get("retry", False) for c in calls),
        "recovered_confirmations": sum(
            bool(i.get("initial_cause")) and i["decision"] == "confirmed"
            for i in issues
        ),
        "inconclusive_by_cause": dict(
            Counter(
                i.get("cause", "unknown")
                for i in issues
                if i["decision"] == "inconclusive"
            )
        ),
        "confirmed_by_judge": sum(
            i.get("judge_decision") == "confirmed" for i in issues
        ),
        "operational_failures": sum(
            c.get("status") in ("timeout", "unavailable") for c in calls
        ),
        "confirmed": decisions["confirmed"],
        "semantic_proposed": sum(i.get("semantic_proposed", False) for i in issues),
        "semantic_applied": sum(i.get("semantic_applied", False) for i in issues),
        "decisions": dict(decisions),
        "routes": dict(Counter(i["route"] for i in issues)),
        **responses(issues, owners),
        **usage(calls, rates),
    }


def suggestions(categories):
    messages = []
    for key, values in categories.items():
        if values["false_positive_n"] >= 10 and values["false_positive"] >= 0.30:
            messages.append(f"{key} — inspecionar os falsos positivos e testar evidência mais específica.")
        if values["duplicate_n"] >= 10 and values["duplicate"] >= 0.30:
            messages.append(f"{key} — conferir duplicatas antes de propor mudanças no agrupamento.")
        if values["published"] >= 10 and values["response"] < 0.20:
            messages.append(f"{key} — recolher mais respostas antes de ajustar os filtros.")
    return messages


def issue_groups(row):
    grouped = defaultdict(lambda: defaultdict(list))
    for item in row["issues"]:
        for field in ("category", "language"):
            grouped[field][item[field]].append(item)
        segment = "/".join([row["reviewer"], item["category"], item["language"], row["risk"]])
        grouped["segment"][segment].append(item)
    return grouped


def _review_modules(rows, rates):
    """Atribui apenas a chamada de geração ao módulo, sem repetir custos do Judge."""
    states, calls, issues = defaultdict(Counter), defaultdict(list), defaultdict(list)
    signals, reasons = defaultdict(Counter), defaultdict(Counter)
    for row in rows:
        for key, entry in row.get("reviewers", {}).items():
            states[key][entry["status"]] += 1
            signals[key].update(entry.get("signals", []))
            if "reason" in entry:
                reasons[key][entry["reason"]] += 1
        for item in row["issues"]:
            if "reviewer_id" in item:
                issues[item["reviewer_id"]].append(item)
        for call in row["calls"]:
            if "reviewer_id" in call:
                calls[call["reviewer_id"]].append(call)
    return {
        key: {
            **{s: counts[s] for s in (*STATES, "not_run")},
            "signals": dict(signals[key]),
            "skip_reasons": dict(reasons[key]),
            "generation_ms": sum(c["ms"] for c in calls[key]),
            "candidates": len(issues[key]),
            "confirmed": sum(i["decision"] == "confirmed" for i in issues[key]),
            "duplicates": sum(i["route"] == "duplicate" for i in issues[key]),
            **usage(calls[key], rates),
        }
        for key, counts in states.items()
    }


def _groups(rows):
    groups = defaultdict(lambda: defaultdict(list))
    by_role = defaultdict(list)
    for row in rows:
        calls = row["calls"]
        for call in calls:
            by_role[call["role"] + "/" + call["provider"] + "/" + call["model"]].append(call)
        model = next((c["model"] for c in calls if c["role"] == "reviewer"), "unknown")
        keys = {k: row[k] for k in ("reviewer", "author", "risk")}
        if "protocol" in row:
            keys["protocol"] = str(row["protocol"])
        keys["direction"] = row["reviewer"] + "_reviews_" + row["author"]
        keys["model"] = row["reviewer"] + "/" + model
        keys["version"] = "/".join(
            [
                row["kit"],
                str(row["filter"]),
                *(row["prompts"][k][:12] for k in ("reviewer", "judge", "probe")),
            ]
        )
        if "semantic_mode" in row:
            keys["version"] += f"/{row['semantic_mode']}/{row['prompts']['semantic'][:12]}"
        if "selection" in row:
            keys["selection"] = row["selection"]
            keys["version"] += f"/selection-{row['selection_version']}"
        for module, entry in sorted(row.get("reviewers", {}).items()):
            if entry.get("selection") != "disabled":
                mode = entry.get("selection", "")
                keys["version"] += f"/{mode + '-' if mode else ''}{module}/{entry['version'][:12]}"
        for name, key in keys.items():
            groups[name][key].append((row, row["issues"]))
        for name, by_key in issue_groups(row).items():
            for key, issues in by_key.items():
                groups[name][key].append((row, issues))
    return groups, by_role


def summarize(rows, rates):
    owners = conversations(rows)
    groups, by_role = _groups(rows)
    result = {
        name: {k: metrics(group, owners, rates) for k, group in values.items()}
        for name, values in groups.items()
    }
    result["total"] = metrics([(r, r["issues"]) for r in rows], owners, rates)
    result["roles"] = {
        k: {**usage(calls, rates), "median_ms": median(c["ms"] for c in calls)}
        for k, calls in by_role.items()
    }
    result["review_modules"] = _review_modules(rows, rates)
    result["suggestions"] = suggestions(result.get("category", {}))
    return result
