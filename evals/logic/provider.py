"""Exercita os prompts reais em casos sintéticos pelo Ollama local."""

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "gates"))
from quality_gates.logic_review import Ollama, review

DIFF = """--- a/shop.py
+++ b/shop.py
@@ -1,2 +1,2 @@
 def free(total):
-    return total >= 100
+    return total > 100
"""


def call_api(prompt, options, context):
    """Executa o fluxo ou testa o juiz com uma hipótese fixa."""
    model = Ollama(model=os.environ.get("LOGIC_MODEL", "llama3:latest"))
    spec = context["vars"]["spec"]
    if prompt.strip() == "judge":
        case = {"file": "shop.py", "line": 2, "evidence": "Total 100 perdeu o frete grátis."}

        def fixed(*_):
            return {"findings": [dict(case, severity="high")], "check": "Candidato de teste"}

        vote = review(DIFF, spec, reviewer=fixed, judge=model).decisions[0]
        data = {"decision": vote.decision, "reason": vote.reason, "judge": vote.judge_decision}
    else:
        result = review(DIFF, spec, reviewer=model, judge=model)
        data = {
            "count": len(result.original.findings),
            "confirmed": len(result.confirmed.findings),
            "reasons": [vote.reason for vote in result.decisions],
        }
    return {"output": json.dumps(data, ensure_ascii=False)}
