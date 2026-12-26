"""Cenários sintéticos da geração de exemplos. O provedor não executa o código do PR."""

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "gates"))
from quality_gates.regression import PROMPT, SCHEMA, validate
from quality_gates.review_cli import CLI


def call_api(prompt, options, context):
    client = CLI(provider=os.environ.get("REVIEW_CLI", "codex"), model=None, timeout=180)
    payload = {
        "spec": prompt,
        "previous": "def price(n):\n    return n * 2",
        "NEW": "def price(n):\n    return n + 2",
        "hypothesis": {"file": "cart.py", "line": 2, "evidence": "price(5) retorna 7 em vez de 10."},
    }
    result = client(PROMPT, payload, SCHEMA)
    validate(result, prompt)
    return {"output": json.dumps(result, ensure_ascii=False)}
