"""Avalia apenas a equivalência de pares sintéticos, sem enviar os rótulos ao CLI."""

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "gates"))
from quality_gates.ai_review import AIReview, Finding
from quality_gates.cross_review import Tracked
from quality_gates.review_cli import CLI
from quality_gates.semantic_dedup import plan


def evaluate(rows, client):
    """Cada par tem o próprio arquivo para evitar comparações entre exemplos."""
    findings, diff = [], []
    for index, row in enumerate(rows):
        path = f"sample{index}.py"
        diff.append(
            f"diff --git a/{path} b/{path}\n+++ b/{path}\n@@ -0,0 +1 @@\n+{row['code']}"
        )
        for side in ("a", "b"):
            findings.append(
                Finding(
                    finding_id=f"{row['id']}-{side}",
                    reviewer="sample",
                    severity="high",
                    file=path,
                    line=1,
                    evidence=row[side],
                    category="functional",
                )
            )
    routes = {f.finding_id: "judge" for f in findings}
    info = {"mode": "observe"}
    audit = {"calls": [], "semantic_dedup": info}
    plan(
        audit,
        AIReview(findings=tuple(findings)),
        routes,
        "\n".join(diff),
        "Cada par descreve um ponto do código de exemplo. Compare os dois relatos.",
        Tracked(client, audit["calls"], "semantic"),
    )
    if info["status"] != "completed" or len(info["pairs"]) != len(rows):
        raise ValueError(f"Comparação incompleta: {info['status']}")
    actual = [row["id"] for row in rows if f"{row['id']}-b" in info["proposed"]]
    return {"merged": actual, "pairs": info["pairs"], "call": audit["calls"][0]}


def call_api(prompt, options, context):
    dataset = json.loads(
        (ROOT / "benchmarks/semantic_pairs.json").read_text(encoding="utf-8")
    )
    rows = [row for row in dataset if row["batch"] == prompt.strip()]
    client = CLI(provider=os.getenv("REVIEW_CLI", "codex"), model=None, timeout=180)
    return {"output": json.dumps(evaluate(rows, client), ensure_ascii=False)}
