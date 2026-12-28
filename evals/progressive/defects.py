"""Métricas por defeito. O gabarito nunca entra na requisição dos revisores."""

from collections import Counter, defaultdict
from statistics import median

from quality_gates import benchmark_metrics as scores
from quality_gates.history_metrics import usage

from evals.progressive import compare

STAGES = {
    "candidates": lambda f: True,
    "judged": lambda f: f.get("judge_decision") == "confirmed",
    "confirmed": lambda f: f["decision"] == "confirmed",
    "suppressed": lambda f: f.get("route") == "duplicate",
}


def labels(case):
    for i, label in enumerate(case["expected"]):
        yield label.get("id", str(i)), label


def identity(case, key):
    return (
        case["id"] + "/" + key
        if any("id" in v for v in case["expected"])
        else case["id"]
    )


def stage(cases, rows, kind, module=None):
    hits, missed, critical = [], [], []
    ambiguous, fp, duplicates = [], [], 0
    complete = 0
    for case, row in zip(cases, rows, strict=True):
        group = [
            f
            for f in row["findings"]
            if STAGES[kind](f) and (not module or module == f["module"])
        ]
        m = scores.match(case, group)
        hits.extend(identity(case, k) for k in m["hits"])
        missed.extend(identity(case, k) for k in m["missed"])
        critical.extend(identity(case, k) for k in m["critical_missed"])
        duplicates += len(m["duplicates"])
        ambiguous.extend([case["id"]] * len(m["ambiguous"]))
        fp.extend([case["id"]] * len(m["unmatched"]))
        complete += bool(case["expected"]) and not m["missed"]
    return {
        **scores.metrics(len(hits), len(fp), len(missed), len(critical)),
        "hits": sorted(hits),
        "missed": sorted(missed),
        "critical": sorted(critical),
        "false_alarms": sorted(fp),
        "duplicates": duplicates,
        "ambiguous": sorted(ambiguous),
        "complete_cases": complete,
    }


def summarize(cases, pairs, rates=None):
    if (
        not cases
        or len(cases) != len(pairs)
        or any(set(p) != set(compare.FULL) for p in pairs)
    ):
        raise ValueError("Amostra incompleta.")
    critical = {
        identity(c, k) for c in cases for k, label in labels(c) if label["critical"]
    }
    result = {
        "cases": len(cases),
        "positives": sum(bool(c["expected"]) for c in cases),
        "defects": sum(len(c["expected"]) for c in cases),
        "critical": sorted(critical),
    }
    for mode in compare.FULL:
        rows = [p[mode] for p in pairs]
        if any(
            r["status"] != "completed" or r["id"] != c["id"]
            for c, r in zip(cases, rows, strict=True)
        ):
            raise ValueError("Resultado incompleto ou fora de ordem.")
        report = {name: stage(cases, rows, name) for name in STAGES}
        calls = [c for r in rows for c in r["calls"]]
        roles = defaultdict(Counter)
        causes = Counter()
        case_losses = defaultdict(Counter)
        attempts = []
        for call in calls:
            roles[call.get("reviewer_id") or call["role"]][call["provider"]] += 1
            if call.get("retry"):
                attempts.append(call)
        for r in rows:
            for f in r["findings"]:
                if f["decision"] == "inconclusive":
                    reason = (
                        f.get("stage", "unknown") + "/" + (f.get("cause") or "unknown")
                    )
                    case_losses[r["id"]][reason] += 1
                    causes[
                        f.get("stage", "unknown") + "/" + (f.get("cause") or "unknown")
                    ] += 1
        priced = [
            {**c, "tokens": c.get("tokens") or {}, "model": c.get("model") or "unknown"}
            for c in calls
        ]
        report.update(
            usage=usage(priced, rates or {}),
            providers_by_role=dict(roles),
            median_case_ms=median(
                sum(c["duration_ms"] for c in r["calls"]) for r in rows
            ),
            accumulated_ms=sum(c["duration_ms"] for c in calls),
            inconclusive=dict(causes),
            inconclusive_by_case={
                key: dict(value) for key, value in case_losses.items()
            },
            unconfirmed_after_suppression=sorted(
                set(report["suppressed"]["hits"]) - set(report["confirmed"]["hits"])
            ),
            retries=len(attempts),
            retry_ms=sum(c["duration_ms"] for c in attempts),
            recovered=sum(
                bool(f.get("initial_cause")) and f["decision"] == "confirmed"
                for r in rows
                for f in r["findings"]
            ),
            lost_after_detection=sorted(
                set(report["candidates"]["hits"]) - set(report["confirmed"]["hits"])
            ),
            lost_after_vote=sorted(
                set(report["judged"]["hits"]) - set(report["confirmed"]["hits"])
            ),
        )
        result[mode] = report
        baseline = result["general"]
        report["additional_detections"] = sorted(
            set(report["candidates"]["hits"]) - set(baseline["candidates"]["hits"])
        )
        report["additional_confirmations"] = sorted(
            set(report["confirmed"]["hits"]) - set(baseline["confirmed"]["hits"])
        )
        report["specialists"] = {}
        for name in compare.v2.NAMES:
            if name not in roles:
                continue
            detections = stage(cases, rows, "candidates", name)
            confirmed = stage(cases, rows, "confirmed", name)
            report["specialists"][name] = {
                "new_candidates": sorted(
                    set(detections["hits"]) - set(baseline["candidates"]["hits"])
                ),
                "recovered_confirmations": sorted(
                    (set(confirmed["hits"]) & set(baseline["candidates"]["hits"]))
                    - set(baseline["confirmed"]["hits"])
                ),
                "false_alarms": confirmed["false_alarms"],
                "calls": sum(roles[name].values()),
            }
        if mode.startswith("progressive"):
            audit = compare.audit(result["auto"], report, critical)
            audit["needs_adjudication"] = any(
                x[s]["ambiguous"]
                for x in (result["auto"], report)
                for s in ("candidates", "confirmed")
            )
            audit["lost_candidates"] = sorted(
                set(result["auto"]["candidates"]["hits"])
                - set(report["candidates"]["hits"])
            )
            if (
                audit["needs_adjudication"]
                or audit["lost_candidates"]
                or report["unconfirmed_after_suppression"]
            ):
                audit["meets_targets"] = False
            report["audit"] = audit
    return result


def variation(rounds):
    """As direções e os modos ficam separados. Sem decisões automáticas de promoção."""
    output = {}
    for key in rounds[0]:
        output[key] = {}
        for mode in compare.FULL:
            entries = [r[key]["total"][mode] for r in rounds]
            observed = [set(e["confirmed"]["hits"]) for e in entries]
            output[key][mode] = {
                "unstable": sorted(set.union(*observed) - set.intersection(*observed)),
                "calls": [e["usage"]["calls"] for e in entries],
                "median_case_ms": [e["median_case_ms"] for e in entries],
                "confirmed": [e["confirmed"]["tp"] for e in entries],
            }
    return output
