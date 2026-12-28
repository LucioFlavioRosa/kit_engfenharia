"""Comparação pareada com reaproveitamento de requisições idênticas por caso."""

from __future__ import annotations

import time
from collections import Counter

from quality_gates import benchmark, semantic_dedup
from quality_gates.benchmark_metrics import score
from quality_gates.cross_review import review_diff
from quality_gates.redaction import sanitize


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
        self.protocol = records.get("pipeline", 1)
        self.client = client
        self.retry_format = records.get("retry_format", False)
        self.timeout = 180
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
            if self.retry_format:
                self.client.timeout = self.timeout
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


def _run(case, client, names, *, apply=False, auto=(), risk="critical", legacy=None,
         progressive=False, judge=None):
    judge = judge or client
    start, other_start = len(client.durations), len(judge.durations)
    audit = {"reviewer": client.provider, "calls": [], "decisions": [], "counts": Counter()}
    audit["risk"] = risk
    if apply:
        audit["semantic_dedup"] = {
            "mode": "apply",
            "prompt": semantic_dedup.PROMPT_ID,
            "status": "not_run",
            "pairs": [],
            "proposed": {},
            "applied": {},
        }
    review_diff(
        benchmark._diff(case),
        case["spec"],
        audit,
        client,
        judge,
        progressive=progressive,
        gates=case.get("gates", []),
        specialists=names,
        auto_specialists=auto,
        legacy=client.records.get("pipeline", 1) == 1 if legacy is None else legacy,
    )
    if apply and audit["semantic_dedup"]["status"] == "fallback":
        raise ValueError("Faltou uma comparação semântica válida para a medição.")
    durations = {client.provider: iter(client.durations[start:])}
    if client is not judge:
        if client.provider == judge.provider:
            raise ValueError("Use a mesma captura para um único provedor.")
        durations[judge.provider] = iter(judge.durations[other_start:])
    for call in audit["calls"]:
        ms = next(durations[call["provider"]], None)
        if type(ms) is not int or ms < 0:
            raise ValueError("Duração ausente ou inválida.")
        call["duration_ms"] = ms
    if any(list(times) for times in durations.values()):
        raise ValueError("Durações sem chamada correspondente.")
    owners = {key: r["id"] for r in audit["reviewers"] for key in r["finding_ids"]}
    decisions = {d["finding_id"]: d for d in audit["decisions"]}
    findings = [
        {**f, **decisions[f["finding_id"]], "module": owners[f["finding_id"]]}
        for f in audit["original"]["findings"]
    ]
    return {"id": case["id"], "status": "completed", "calls": audit["calls"], "findings": findings}


def compare_case(case, records, client=None, *, module="logic"):
    """Sem cliente, a execução é estritamente offline e falha se faltar uma resposta."""
    if client is not None:
        if records:
            raise ValueError("Use uma captura nova por caso.")
        records.update(provider=client.provider, model=client.model, responses={}, pipeline=3)
    if not records.get("provider") or not isinstance(records.get("responses"), dict):
        raise ValueError("Referência inválida.")
    base = _run(case, PairedClient(records, client), ())
    combined = _run(case, PairedClient(records, client), (module,))
    return base, combined


def with_dedup(case, records, client=None, *, module="logic"):
    """Mesmas respostas da dupla com a comparação da etapa 10 habilitada."""
    return _run(case, PairedClient(records, client), (module,), apply=True)


def collect_case(case, client, module, flag):
    """Coleta as três condições e só depois aplica o gabarito aos candidatos."""
    records = {}
    _, combined = compare_case(case, records, client, module=module)
    with_dedup(case, records, client, module=module)
    findings = [f for f in combined["findings"] if f["module"] == module]
    _, fp, fn, _ = score(case, findings)
    return {"id": case["id"], flag: not (fp or fn), "records": records}
