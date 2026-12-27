"""Compara as duas configurações com o mesmo generalista, sem expor o gabarito."""

from __future__ import annotations

import json
import os
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "gates"))
from quality_gates import benchmark, semantic_dedup
from quality_gates.benchmark_metrics import score
from quality_gates.cross_review import review_diff
from quality_gates.redaction import sanitize
from quality_gates.review_cli import CLI

DATASET = ROOT / "benchmarks" / "logic_specialist_cases.json"


def _clean(value):
    if isinstance(value, list):
        return [_clean(v) for v in value]
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items()}
    return sanitize(value) if isinstance(value, str) else value


class PairedClient:
    """Cada execução reutiliza apenas requisições idênticas da outra condição do mesmo caso."""

    def __init__(self, records, client):
        self.records = records
        self.client = client
        self.provider = client.provider if client else records["provider"]
        self.model = client.model if client else records["model"]
        self.observed_model = None
        self.usage = {}
        self.durations = []
        self.occurrences = Counter()

    def __call__(self, instruction, payload, schema):
        digest = benchmark.digest([instruction, payload, schema])
        self.occurrences[digest] += 1
        key = f"{digest}-{self.occurrences[digest]}"
        if key not in self.records["responses"]:
            if self.client is None:
                raise ValueError("Resposta ausente ou entrada diferente da referência.")
            start = time.monotonic()
            answer = self.client(instruction, payload, schema)
            self.records["responses"][key] = {
                "duration_ms": round((time.monotonic() - start) * 1000),
                "answer": _clean(answer),
                "tokens": self.client.usage.copy(),
                "model": self.client.observed_model,
            }
        record = self.records["responses"][key]
        self.usage = record["tokens"]
        self.observed_model = record["model"]
        self.durations.append(record["duration_ms"])
        return record["answer"]


def _run(case, client, names, *, apply=False):
    audit = {"reviewer": client.provider, "calls": [], "decisions": [], "counts": Counter()}
    if apply:
        audit["semantic_dedup"] = {
            "mode": "apply",
            "prompt": semantic_dedup.PROMPT_ID,
            "status": "not_run",
            "pairs": [],
            "proposed": {},
            "applied": {},
        }
    review_diff(benchmark._diff(case), case["spec"], audit, client, client, gates=[], specialists=names)
    if apply and audit["semantic_dedup"]["status"] == "fallback":
        raise ValueError("Faltou uma comparação semântica válida para a medição.")
    for call, ms in zip(audit["calls"], client.durations, strict=True):
        call["duration_ms"] = ms
    owners = {key: r["id"] for r in audit["reviewers"] for key in r["finding_ids"]}
    decisions = {d["finding_id"]: d for d in audit["decisions"]}
    findings = [
        {**f, **decisions[f["finding_id"]], "module": owners[f["finding_id"]]}
        for f in audit["original"]["findings"]
    ]
    return {"id": case["id"], "status": "completed", "calls": audit["calls"], "findings": findings}


def compare_case(case, records, client=None):
    """Sem cliente, a execução é estritamente offline e falha se faltar uma resposta."""
    if client is not None:
        if records:
            raise ValueError("Use uma captura nova por caso.")
        records.update(provider=client.provider, model=client.model, responses={})
    if not records.get("provider") or not isinstance(records.get("responses"), dict):
        raise ValueError("Referência inválida.")
    base = _run(case, PairedClient(records, client), ())
    combined = _run(case, PairedClient(records, client), ("logic",))
    return base, combined


def with_dedup(case, records, client=None):
    """Mesmas respostas da dupla com a comparação da etapa 10 habilitada."""
    return _run(case, PairedClient(records, client), ("logic",), apply=True)


def call_api(prompt, options, context):
    cases = json.loads(DATASET.read_text(encoding="utf-8"))
    benchmark.validate(cases)
    (case,) = [case for case in cases if case["id"] == prompt.strip()]
    client = CLI(provider=os.getenv("REVIEW_CLI", "codex"), model=os.getenv("REVIEW_MODEL"), timeout=180)
    records = {}
    _, combined = compare_case(case, records, client)
    with_dedup(case, records, client)
    logic = [f for f in combined["findings"] if f["module"] == "logic"]
    _, fp, fn, _ = score(case, logic)
    result = {"id": case["id"], "logic_ok": not (fp or fn), "records": records}
    return {"output": json.dumps(result, ensure_ascii=False)}
