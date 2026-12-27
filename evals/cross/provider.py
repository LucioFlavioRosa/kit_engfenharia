"""Promptfoo com dados sintéticos e um CLI autenticado, fora do CI padrão."""

import json
import os
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "gates"))
from quality_gates.cross_review import review_diff
from quality_gates.review_cli import CLI

DIFF = """--- a/cart.py
+++ b/cart.py
@@ -1,2 +1,2 @@
 def price(amount):
-    return amount * 2
+    return amount + 2
"""


def call_api(prompt, options, context):
    """Avalia os candidatos do revisor geral sem acionar o Judge."""
    client = CLI(provider=os.environ.get("REVIEW_CLI", "codex"), model=None, timeout=180)
    audit = {"reviewer": client.provider, "calls": [], "counts": Counter(), "decisions": []}
    review_diff(DIFF, prompt, audit, client, None, gates=[])
    return {"output": json.dumps(audit["original"], ensure_ascii=False)}
