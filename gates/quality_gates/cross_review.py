"""Revisão cruzada opcional, com seleção local dos achados que exigem avaliação."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import time
import tomllib
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from . import VERSION, history, reviewers, semantic_dedup
from .ai_review import AIReview, Finding, read_ai_review
from .common import CONFIG_FILE, SetupError
from .logic_review import (
    PROBE,
    _added_lines,
    _diff,
    _judge,
    change_context,
)
from .redaction import sanitize
from .review_cli import CLI
from .review_filters import POLICY_VERSION, duplicates, occurrences

OTHER = {"claude": "codex", "codex": "claude"}
PROMPT = reviewers.GENERAL.prompt
SCHEMA = reviewers.GENERAL.schema


@dataclass(frozen=True, slots=True, kw_only=True)
class Policy:
    """Opções do projeto. Nenhum comando vem do arquivo de configuração."""

    timeout: int = 180
    claude_model: str | None = None
    codex_model: str | None = None
    judge: bool = True
    semantic_dedup: str = "off"
    specialists: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if type(self.timeout) is not int or not 1 <= self.timeout <= 1800 or type(self.judge) is not bool:
            raise ValueError("Política inválida.")
        if self.semantic_dedup not in semantic_dedup.MODES:
            raise ValueError("semantic_dedup deve ser off, observe ou apply.")
        reviewers.REGISTRY.select(self.specialists)
        for value in (self.claude_model, self.codex_model):
            if value is not None and (
                not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._:/-]*", value)
            ):
                raise ValueError("Modelo inválido.")

    @classmethod
    def load(cls, path: Path) -> Policy:
        """Lê apenas a tabela cross_review do TOML."""
        with path.open("rb") as source:
            options = tomllib.load(source).get("cross_review", {})
        if "specialists" in options:
            if not isinstance(options["specialists"], list):
                raise ValueError("specialists deve ser uma lista de IDs.")
            options["specialists"] = tuple(options["specialists"])
        return cls(**options)

    def client(self, provider: str) -> CLI:
        """Cria o cliente correspondente ao papel."""
        name = self.codex_model if provider == "codex" else self.claude_model
        return CLI(provider=provider, model=name, timeout=self.timeout)


@dataclass(slots=True)
class Tracked:
    """Mede cada chamada sem guardar prompt, credenciais, stdout ou stderr."""

    client: CLI
    calls: list[dict]
    role: str
    finding_id: str | None = None
    reviewer_id: str | None = None

    def __call__(self, instruction: str, payload: dict, schema: dict) -> dict:
        entry = {
            "provider": self.client.provider,
            "role": "probe" if instruction == PROBE else self.role,
            "model": sanitize(self.client.model) if self.client.model else None,
            "status": "invalid",
        }
        if self.reviewer_id:
            entry["reviewer_id"] = self.reviewer_id
        if self.finding_id:
            entry["finding_id"] = self.finding_id
        self.calls.append(entry)
        start = time.monotonic()
        try:
            result = self.client(instruction, payload, schema)
            if not isinstance(result, dict) or result.keys() != schema["properties"].keys():
                raise ValueError("Resposta inválida.")
            entry["status"] = "completed"
            return result
        except (OSError, subprocess.SubprocessError) as exc:
            entry["status"] = "timeout" if isinstance(exc, subprocess.TimeoutExpired) else "unavailable"
            raise
        finally:
            entry["duration_ms"] = round((time.monotonic() - start) * 1000)
            entry["tokens"] = self.client.usage.copy() or None
            entry["model"] = self.client.observed_model or entry["model"]


def _diagnostics(data: dict) -> list[dict]:
    return [
        {k: sanitize(str(item[k])) if k != "line" else item[k] for k in ("file", "line", "rule", "message")}
        for gate in data["gates"]
        for item in gate.get("findings", [])
        if all(k in item for k in ("file", "line", "rule", "message"))
    ]


def _route(item: Finding, rule: str, gates: list[dict], disputes: tuple[str, ...]) -> str:
    if f"{item.file}:{item.line}" in disputes:
        return "disputed"
    if item.severity == "critical" or item.category in ("security", "contract"):
        return "judge"
    if rule and any((item.file, item.line, rule) == (g["file"], g["line"], g["rule"]) for g in gates):
        return "gate"
    if item.severity == "low":
        return "low"
    if item.severity == "medium" and item.category in ("standard", "advice"):
        return "advice"
    return "judge"


def _routes(original: AIReview, rows: list[dict], gates: list, disputes: tuple[str, ...],
            repeated: dict[str, str]) -> dict[str, str]:
    """Uma cópia coberta por gate não dispensa outra que exige avaliação."""
    routes = {
        item.finding_id: _route(item, row["gate_rule"], gates, disputes)
        for item, row in zip(original.findings, rows, strict=True)
    }
    for duplicate, kept in repeated.items():
        if routes[duplicate] in ("judge", "disputed"):
            routes[kept] = routes[duplicate]
        routes[duplicate] = "duplicate"
    return routes


def _assess(item: Finding, route: str, judge: Tracked | None, context: dict, has_spec: bool) -> dict:
    if route in ("judge", "disputed") and judge is not None:
        judge.finding_id = item.finding_id
        return asdict(_judge(judge, context, item, has_spec))
    reason = "disabled" if route in ("judge", "disputed") else route
    return {"finding_id": item.finding_id, "decision": "skipped", "reason": reason}


def _evaluate(
    audit: dict,
    context: dict,
    original: AIReview,
    rows: list[dict],
    gates: list,
    disputes: tuple[str, ...],
    judge_client: CLI | None,
    has_spec: bool,
    diff: str,
) -> AIReview:
    judge = Tracked(judge_client, audit["calls"], "judge") if judge_client else None
    repeated = duplicates(original, rows)
    routes = _routes(original, rows, gates, disputes, repeated)
    audit["filter_version"] = POLICY_VERSION
    proposals = {}
    if "semantic_dedup" in audit:
        audit["filter_version"] = semantic_dedup.VERSION
        compare = Tracked(judge_client, audit["calls"], "semantic") if judge_client else None
        proposals = semantic_dedup.plan(audit, original, routes, diff, context["spec"] if has_spec else "", compare)
    confirmed = set()
    # Avalia o representante primeiro. Nunca dispensa um relato por hipótese descartada.
    ordered = sorted(enumerate(original.findings), key=lambda pair: pair[1].finding_id in proposals)
    for index, item in ordered:
        key = item.finding_id
        route = routes[key]
        if proposals.get(key) in confirmed:
            route = "duplicate"
            repeated[key] = proposals[key]
            audit["semantic_dedup"]["applied"][key] = proposals[key]
        entry = _assess(item, route, judge, context, has_spec)
        entry["route"] = route
        if entry["decision"] == "confirmed":
            confirmed.add(key)
        if route == "duplicate":
            entry["duplicate_of"] = repeated[key]
            if key in proposals:
                entry["reason"] = "semantic_duplicate"
        if route == "gate":
            entry["gate_rule"] = sanitize(rows[index]["gate_rule"])
        audit["decisions"].append(entry)
        audit["counts"][entry["decision"]] += 1
    return _finish(audit, original, repeated, confirmed, proposals)


def _finish(audit: dict, original: AIReview, repeated: dict, confirmed: set, proposals: dict) -> AIReview:
    """Restaura a ordem original e vincula as cópias exatas diretamente ao representante."""
    if proposals:
        order = {f.finding_id: i for i, f in enumerate(original.findings)}
        audit["decisions"].sort(key=lambda d: order[d["finding_id"]])
        for entry in audit["decisions"]:
            if entry.get("duplicate_of") in repeated:
                entry["duplicate_of"] = repeated[entry["duplicate_of"]]
    return AIReview(findings=tuple(
        replace(item, decision="confirmed", introduced_by_change=True)
        for item in original.findings if item.finding_id in confirmed
    ))


def _execute(data: dict, audit: dict, spec: str, policy: Policy, disputes: tuple[str, ...]) -> None:
    if data.get("worktree_dirty") is not False or data.get("error") is not None:
        raise ValueError("Relatório não reproduzível.")
    diff = _diff(data.get("base_sha"), data.get("head_sha"))
    result = review_diff(diff, spec, audit, policy.client(audit["reviewer"]),
                         policy.client(audit["author"]) if policy.judge else None,
                         gates=_diagnostics(data), disputes=disputes, specialists=policy.specialists)
    data["ai_review"] = result.to_dict()
    audit["status"] = "completed"


def _module_audit(modules: tuple[reviewers.Reviewer, ...]) -> list[dict]:
    return [
        {"id": module.id, "version": module.version, "status": "not_run", "finding_ids": []}
        for module in modules
    ]


def _collect(source: reviewers.ReviewInput, audit: dict, client: CLI,
             specialists: tuple[str, ...]) -> tuple[AIReview, list[dict]]:
    """Mantém a autoria de cada ocorrência e só libera o lote completo para o Judge."""
    modules = reviewers.REGISTRY.select(specialists)
    audit["reviewers"] = _module_audit(modules)
    findings, rows, owners = [], [], []
    try:
        for module, entry in zip(modules, audit["reviewers"], strict=True):
            if reason := module.skip_reason(source):
                entry.update(status="skipped", reason=reason)
                continue
            entry["status"] = "incomplete"
            reviewer = Tracked(client, audit["calls"], "reviewer", reviewer_id=module.id)
            answer = reviewer(module.prompt, source.payload(module.inputs), module.schema)
            result = module.parse(answer, source, audit["reviewer"])
            entry.update(status="completed", check=result.check)
            if module is reviewers.GENERAL:
                audit["check"] = result.check
            findings.extend(result.findings)
            rows.extend(result.rows)
            owners.extend([entry] * len(result.findings))
    finally:
        original = occurrences(findings)
        for item, owner in zip(original.findings, owners, strict=True):
            owner["finding_ids"].append(item.finding_id)
        audit["original"] = original.to_dict()
        audit["counts"]["candidates"] = len(original.findings)
    return original, rows


def review_diff(diff: str, spec: str, audit: dict, reviewer_client: CLI, judge_client: CLI | None,
                *, gates: list[dict], disputes: tuple[str, ...] = (),
                specialists: tuple[str, ...] = ()) -> AIReview:
    """Executa a mesma revisão nos commits reais e nos cenários do benchmark."""
    clean_diff = sanitize(diff)
    added = _added_lines(clean_diff)
    if not added:
        raise ValueError("Sem linhas adicionadas.")
    context = change_context(diff, spec)
    source = reviewers.ReviewInput(
        previous=context["previous"], new=context["NEW"], spec=context["spec"], has_spec=bool(spec.strip()),
        added_lines=added, gates=gates,
    )
    original, rows = _collect(source, audit, reviewer_client, specialists)
    seen = {f"{item.file}:{item.line}" for item in original.findings}
    audit["unmatched_disputes"] = [sanitize(loc) for loc in disputes if loc not in seen]
    return _evaluate(audit, context, original, rows, gates, disputes, judge_client, source.has_spec, clean_diff)


def _load(path: Path, output: Path, author: str, risk: str, disputes: tuple[str, ...]) -> dict:
    if output.exists():
        raise FileExistsError(output)
    data = json.loads(path.read_text(encoding="utf-8"))
    if read_ai_review(data) is not None or "cross_review" in data or "logic_audit" in data:
        raise ValueError("Já revisado.")
    if any(not re.fullmatch(r".+:[1-9][0-9]*", loc) for loc in disputes):
        raise ValueError("Divergência deve usar arquivo:linha.")
    if author not in OTHER or risk not in ("light", "normal", "critical"):
        raise ValueError("Autor ou risco inválido.")
    return data


def run(
    path: Path,
    output: Path,
    spec: str,
    *,
    author: str,
    risk: str,
    grave: bool = False,
    disputes: tuple[str, ...] = (),
    policy: Policy = Policy(),
    sample: bool = False,
) -> int:
    """Registra inclusive dispensa ou falha, sempre em uma cópia nova."""
    data = _load(path, output, author, risk, disputes)
    audit = {
        **history.stamp(sample),
        "kit_version": VERSION,
        "schema_version": 1,
        "author": author,
        "reviewer": OTHER[author],
        "risk": risk,
        "grave": grave,
        "judge_enabled": policy.judge,
        "disputes": [sanitize(loc) for loc in disputes],
        "calls": [],
        "decisions": [],
        "counts": dict.fromkeys(("candidates", "confirmed", "rejected", "skipped", "inconclusive"), 0),
    }
    if policy.semantic_dedup != "off":
        audit["semantic_dedup"] = {
            "mode": policy.semantic_dedup, "prompt": semantic_dedup.PROMPT_ID, "status": "not_run",
            "pairs": [], "proposed": {}, "applied": {},
        }
    started = time.monotonic()
    data["cross_review"] = audit
    if risk == "light" or (risk == "normal" and not grave and not disputes):
        audit.update(status="skipped", reason="risk")
        audit["reviewers"] = _module_audit(reviewers.REGISTRY.select(policy.specialists))
        for entry in audit["reviewers"]:
            entry.update(status="skipped", reason="risk")
    else:
        try:
            _execute(data, audit, spec, policy, disputes)
        except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, SetupError) as exc:
            audit.update(status="incomplete", reason=type(exc).__name__)
            if audit["calls"] and audit["calls"][-1]["status"] == "completed":
                audit["calls"][-1]["status"] = "invalid"
    audit["duration_ms"] = round((time.monotonic() - started) * 1000)
    raw = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    with output.open("x", encoding="utf-8") as dst:
        dst.write(raw)
    history.automatic(data)
    return 2 if audit["status"] == "incomplete" else 0


def main() -> None:
    """Comando explícito, sem execução de benchmark."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--spec", required=True, type=Path)
    parser.add_argument("--author", choices=OTHER, required=True)
    parser.add_argument("--risk", choices=("light", "normal", "critical"), required=True)
    parser.add_argument("--sample", action="store_true", help="excluir simulações do histórico")
    parser.add_argument("--grave", action="store_true")
    parser.add_argument("--dispute", action="append", default=[])
    args = parser.parse_args()
    try:
        config = Path(CONFIG_FILE)
        policy = Policy.load(config) if config.exists() else Policy()
        code = run(
            args.report,
            args.output,
            args.spec.read_text(encoding="utf-8"),
            author=args.author,
            risk=args.risk,
            grave=args.grave,
            disputes=tuple(args.dispute),
            policy=policy,
            sample=args.sample,
        )
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(2, f"Entradas ou destino inválidos ({type(exc).__name__}).\n")
    if code:
        parser.exit(2, "Revisão incompleta. Confira cross_review no arquivo de saída.\n")


if __name__ == "__main__":
    main()
