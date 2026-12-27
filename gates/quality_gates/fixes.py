"""Reavalia achados confirmados em um descendente, preservando os dois relatórios."""

from __future__ import annotations

import re
import subprocess
import time
from pathlib import Path

from . import regression as reg
from . import regression_runner as runner
from .ai_review import read_ai_review
from .common import SetupError, git, git_blob


def _sha(sha):
    if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", sha):
        raise ValueError("SHA inválido.")
    return sha


def _pair(old, new):
    for report in (old, new):
        if report.get("worktree_dirty") is not False or report.get("error") is not None:
            raise ValueError("Use relatórios de commits limpos.")
    start, end = _sha(old["head_sha"]), _sha(new["head_sha"])
    base = _sha(old["base_sha"])
    if start == end or new["base_sha"] != base or "fix_verification" in new:
        raise ValueError("Use o relatório novo da mesma base.")
    if (
        git("merge-base", start, end).strip() != start
        or git("merge-base", base, start).strip() != base
    ):
        raise ValueError("O commit novo precisa descender do revisado.")
    review = read_ai_review(old)
    if (
        review is None
        or old.get("cross_review", {}).get("status", "completed") != "completed"
    ):
        raise ValueError("Revisão original ausente ou incompleta.")
    return {
        f.finding_id: f
        for f in review.findings
        if f.decision == "confirmed" and f.introduced_by_change is not False
    }


def _validate(plans, items, old, spec):
    by_id = {}
    for plan in plans:
        key = plan["finding_id"]
        if key in by_id or key not in items:
            raise ValueError("Plano sem achado correspondente ou repetido.")
        if plan != reg.generate(old, key, spec, example=plan["example"]):
            raise ValueError("Plano ou especificação divergente.")
        by_id[key] = plan
    return by_id


def _repeated(item, review):
    if not review or not item.file:
        return False
    return any(
        f.decision == "confirmed"
        and f.introduced_by_change is not False
        and (f.file, f.category, f.evidence.strip())
        == (item.file, item.category, item.evidence.strip())
        for f in review.findings
    )


def _verdict(row):
    if "test_sha256" in row:
        if not re.fullmatch(r"[0-9a-f]{64}", row["test_sha256"]) or not re.fullmatch(
            r"sha256:[0-9a-f]{64}", row["image"]
        ):
            raise ValueError("Evidência sem identidade de teste ou de imagem.")
        if runner.verdict(row["base"], row["original"]) == "reproduced":
            status = runner.verdict(row["base"], row["current"])
            if status == "not_reproduced":
                return "inconclusive" if row["repeated"] else "resolved"
            if status == "reproduced":
                return "pending"
    return "pending" if row["repeated"] else "inconclusive"


def _prove(row, old, head, plan, spec):
    item_id = plan["finding_id"]
    try:
        result = reg.check(old, plan, spec)["regression"][item_id]
        if result["status"] != "reproduced":
            row["reason"] = result["status"]
            return
        source = git_blob(head, plan["file"])
        suffix = Path(plan["file"]).suffix
        current = [
            runner.execute(source, plan["test"], suffix, result["image"])
            for _ in range(runner.REPEATS)
        ]
        row.update(
            base=result["base"],
            original=result["head"],
            current=current,
            image=result["image"],
            test_sha256=result["test_sha256"],
            reason="test",
        )
    except (subprocess.SubprocessError, SetupError, ValueError, OSError):
        row["reason"] = "unavailable"


def verify(old, new, spec, plans):
    """Verifica todos os confirmados. O silêncio de uma segunda revisão é inconclusivo."""
    started = time.monotonic()
    items = _pair(old, new)
    by_id = _validate(plans, items, old, spec)
    review = read_ai_review(new)
    if new.get("cross_review", {}).get("status", "completed") != "completed":
        review = None
    rows = {}
    for key, item in items.items():
        repeated = _repeated(item, review)
        row = {
            "declared": item.feedback.addressed if item.feedback else None,
            "repeated": repeated,
            "evidence_sha256": reg.digest(item.evidence),
            "file": item.to_dict().get("file"),
            "reason": "review" if repeated else "no_test",
        }
        if key in by_id:
            _prove(row, old, new["head_sha"], by_id[key], spec)
        row["status"] = _verdict(row)
        rows[key] = row
    proof = {
        "version": 1,
        "base_sha": old["base_sha"],
        "source_sha": old["head_sha"],
        "head_sha": new["head_sha"],
        "spec_sha256": reg.digest(spec),
        "items": rows,
        "duration_ms": round((time.monotonic() - started) * 1000),
    }
    return {**new, "fix_verification": proof}


def checked(data):
    """Valida vínculo e recalcula o estado antes de exibir uma correção como comprovada."""
    if "fix_verification" not in data:
        return {}
    proof = data["fix_verification"]
    if (
        proof["version"] != 1
        or _sha(proof["base_sha"]) != data["base_sha"]
        or _sha(proof["head_sha"]) != data["head_sha"]
        or _sha(proof["source_sha"]) == data["head_sha"]
    ):
        raise ValueError("Verificação de outro commit.")
    for row in proof["items"].values():
        if type(row["repeated"]) is not bool or row["status"] != _verdict(row):
            raise ValueError("Verificação de correção inconsistente.")
    return proof["items"]


def outcome(report):
    states = {item["status"] for item in checked(report).values()}
    if not states or "inconclusive" in states:
        return "inconclusive"
    return "pending" if "pending" in states else "resolved"
