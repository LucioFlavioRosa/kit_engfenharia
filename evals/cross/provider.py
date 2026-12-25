"""Promptfoo com dados sintéticos e um CLI autenticado, fora do CI padrão."""

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "gates"))
from quality_gates.cross_review import PROMPT, SCHEMA, _parse
from quality_gates.review_cli import CLI


def call_api(prompt, options, context):
    """Avalia só o revisor cruzado. Os testes de lógica cobrem Judge e simulação."""
    client = CLI(provider=os.environ.get("REVIEW_CLI", "codex"), model=None, timeout=180)
    added = {"cart.py": [2]}
    payload = {
        "spec": prompt,
        "previous": "def price(amount):\n    return amount * 2",
        "NEW": "def price(amount):\n    return amount + 2",
        "added_lines": added,
        "gates": [],
    }
    answer = client(PROMPT, payload, SCHEMA)
    review = _parse(answer, added, client.provider)
    return {"output": json.dumps(review.to_dict(), ensure_ascii=False)}
