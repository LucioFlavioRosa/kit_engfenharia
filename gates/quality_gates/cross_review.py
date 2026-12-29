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

from . import VERSION, graph_context, history, reviewers, semantic_dedup
from . import typed_review as typed
from .ai_review import AIReview, Finding, read_ai_review
from .common import CONFIG_FILE, SetupError
from .logic_review import (
    BLIND,
    CASE_BLIND,
    CASE_PROBE,
    CASE_VERDICT,
    PROBE,
    PROBE_V1,
    VERDICT,
    _added_lines,
    _diff,
    _judge,
    change_context,
)
from .redaction import MASK, sanitize
from .review_cli import CLI
from .review_filters import POLICY_VERSION, duplicates, occurrences
from .reviewers import selection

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
    auto_specialists: tuple[str, ...] = ()
    progressive: bool = False
    required: bool = False
    protocol: int = 3
    retry_format: bool = False
    codegraph_paths: tuple[str, ...] = ()
    codegraph_bytes: int = 6000

    def __post_init__(self) -> None:
        if type(self.required) is not bool or type(self.retry_format) is not bool:
            raise ValueError("required e retry_format devem ser booleanos.")
        if (
            type(self.protocol) is not int
            or self.protocol not in (3, 4)
            or (self.retry_format and self.protocol != 4)
        ):
            raise ValueError("Use protocolo 3 ou 4. A recuperação exige o protocolo 4.")
        if type(self.progressive) is not bool:
            raise ValueError("progressive deve ser booleano.")
        if type(self.timeout) is not int or not 1 <= self.timeout <= 1800 or type(self.judge) is not bool:
            raise ValueError("Política inválida.")
        if self.semantic_dedup not in semantic_dedup.MODES:
            raise ValueError("semantic_dedup deve ser off, observe ou apply.")
        reviewers.REGISTRY.select(self.specialists)
        reviewers.REGISTRY.select(self.auto_specialists)
        graph_context.validate(self.codegraph_paths, self.codegraph_bytes)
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
        for key in ("specialists", "auto_specialists", "codegraph_paths"):
            if key in options:
                if not isinstance(options[key], list):
                    raise ValueError(f"{key} deve ser uma lista.")
                options[key] = tuple(options[key])
        return cls(**options)

    def client(self, provider: str) -> CLI:
        """Cria o cliente correspondente ao papel."""
        name = self.codex_model if provider == "codex" else self.claude_model
        return CLI(
            provider=provider,
            model=name,
            timeout=self.timeout,
            protocol=self.protocol,
            retry_format=self.retry_format,
        )


@dataclass(slots=True)
class Tracked:
    """Mede cada chamada sem guardar prompt, credenciais, stdout ou stderr."""

    client: CLI
    calls: list[dict]
    role: str
    finding_id: str | None = None
    reviewer_id: str | None = None

    @property
    def protocol(self):
        return getattr(self.client, "protocol", 3)

    def repeat_once(self, instruction, payload, schema, cause):
        if getattr(self.client, "retry_format", False) is not True or any(
            c.get("retry") for c in self.calls
        ):
            return None
        # Uma tentativa por revisão inteira, inclusive a avaliação progressiva.
        old = self.client.timeout
        self.client.timeout = min(old, 30)
        try:
            return self(instruction, payload, schema)
        finally:
            self.client.timeout = old
            self.calls[-1].update(
                retry=True, initial_cause=cause, initial_decision="inconclusive"
            )

    def __call__(self, instruction: str, payload: dict, schema: dict) -> dict:
        entry = {
            "provider": self.client.provider,
            "role": "probe"
            if instruction in (PROBE, PROBE_V1, CASE_PROBE, typed.PROBE)
            else self.role,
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
            # Adaptadores antigos sem campos de associação só podem comparar escalares.
            accepted = [schema["properties"].keys()]
            if schema is CASE_VERDICT:
                accepted.append(VERDICT["properties"].keys())
            if schema is CASE_BLIND:
                accepted.append(BLIND["properties"].keys())
            if not isinstance(result, dict) or result.keys() not in accepted:
                if schema is typed.VERDICT or schema is typed.BLIND:
                    raise typed.Invalid()
                raise ValueError("Resposta inválida.")
            entry["status"] = "completed"
            return result
        except typed.Invalid:
            # A resposta chegou, porém sua representação falhou no contrato.
            entry["status"] = "invalid"
            entry["cause"] = "format"
            raise
        except (OSError, subprocess.SubprocessError) as exc:
            entry["status"] = (
                "timeout"
                if isinstance(exc, subprocess.TimeoutExpired)
                else "unavailable"
            )
            raise
        finally:
            entry["duration_ms"] = round((time.monotonic() - start) * 1000)
            entry["tokens"] = self.client.usage.copy() or None
            entry["model"] = self.client.observed_model or entry["model"]


def diagnostics(audit):
    """Somente contagens. Mantém separado o voto original e a decisão final."""
    from collections import Counter

    counts = Counter()
    for item in audit["decisions"]:
        counts[
            (
                item.get("stage", "filter"),
                item.get("judge_decision", "skipped"),
                item["decision"],
                item.get("cause") or item["route"],
            )
        ] += 1
    for call in audit["calls"]:
        if call["status"] in ("unavailable", "timeout"):
            counts[(call["role"], "unknown", "incomplete", "operational")] += 1
    return [
        {
            "stage": key[0],
            "vote": key[1],
            "decision": key[2],
            "cause": key[3],
            "count": n,
        }
        for key, n in sorted(counts.items())
    ]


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


def _probe_owners(audit: dict) -> dict[str, str]:
    if "semantic_dedup" in audit or audit["selection"]["mode"] not in ("auto", "mixed"):
        return {}
    return {
        key: entry["id"] for entry in audit["reviewers"] if entry["selection"] in ("default", "auto")
        for key in entry["finding_ids"]
    }


def _assess(item: Finding, route: str, judge: Tracked | None, context: dict, has_spec: bool,
            *, legacy: bool, owner: str | None, probes: dict) -> dict:
    if route in ("judge", "disputed") and judge is not None:
        judge.finding_id = item.finding_id
        if route == "disputed" or item.severity == "critical" or item.category in ("security", "contract"):
            owner = None
        return asdict(_judge(judge, context, item, has_spec, legacy=legacy, owner=owner, probes=probes))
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
    *, legacy: bool,
    first_vote: dict | None = None,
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
    owners, probes = _probe_owners(audit), {}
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
        if first_vote and key == first_vote["finding_id"] and route == "judge":
            entry = first_vote
        else:
            entry = _assess(item, route, judge, context, has_spec, legacy=legacy, owner=owners.get(key), probes=probes)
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


def _report_diff(data: dict) -> str:
    if data.get("worktree_dirty") is not False or data.get("error") is not None:
        raise ValueError("Relatório não reproduzível.")
    return _diff(data.get("base_sha"), data.get("head_sha"))


def _execute(data: dict, audit: dict, spec: str, policy: Policy, disputes: tuple[str, ...]) -> None:
    diff = _report_diff(data)
    result = review_diff(diff, spec, audit, policy.client(audit["reviewer"]),
                         policy.client(audit["author"]) if policy.judge else None,
                         gates=_diagnostics(data), disputes=disputes, specialists=policy.specialists,
                         auto_specialists=policy.auto_specialists, progressive=policy.progressive,
                         graph_policy=policy, head=data["head_sha"])
    data["ai_review"] = result.to_dict()
    audit["status"] = "completed"


def _module_audit(audit: dict, choices: tuple[selection.Choice, ...], *, legacy=False, conditional=None) -> None:
    audit["selection"] = selection.summary(choices, legacy=legacy, conditional=conditional)
    audit["reviewers"] = [
        {**choice.describe(), "version": choice.module.version,
         "status": "skipped" if choice.reason == "risk" else "not_run", "finding_ids": []}
        for choice in choices
    ]


def _first_vote(result, audit, judge_client, context, *, legacy):
    """Só uma confirmação com contraprova independente pode dispensar uma segunda geração."""
    if len(result.findings) != 1:
        return None
    item = result.findings[0]
    if (item.category != "functional" or item.severity not in ("medium", "high")
            or result.rows[0]["gate_rule"] or MASK in item.evidence):
        return None
    judge = Tracked(judge_client, audit["calls"], "judge")
    return _assess(item, "judge", judge, context, True, legacy=legacy, owner=None, probes={})


def _collect(source: reviewers.ReviewInput, audit: dict, client: CLI,
             choices: tuple[selection.Choice, ...], *, legacy=False, conditional=None,
             judge_client=None, context=None) -> tuple[AIReview, list[dict], dict | None]:
    """Mantém a autoria. O voto antecipado vale só para a mesma ocorrência e revisão."""
    _module_audit(audit, choices, legacy=legacy, conditional=conditional)
    first_vote = None
    findings, rows, owners = [], [], []
    try:
        for choice, entry in zip(choices, audit["reviewers"], strict=True):
            if choice.reason:
                entry["status"] = "skipped"
                continue
            module = choice.module
            if first_vote and first_vote["decision"] == "confirmed" and module.id in conditional:
                entry.update(status="skipped", reason="confirmed_general")
                audit["selection"]["planned_calls"] -= 1
                continue
            entry["status"] = "incomplete"
            reviewer = Tracked(client, audit["calls"], "reviewer", reviewer_id=module.id)
            prompt = module.prompt + typed.REVIEW if reviewer.protocol == 4 else module.prompt
            answer = reviewer(prompt, source.payload(module.inputs), module.schema)
            result = module.parse(answer, source, audit["reviewer"])
            entry.update(status="completed", check=result.check)
            if module is reviewers.GENERAL:
                audit["check"] = result.check
            findings.extend(result.findings)
            rows.extend(result.rows)
            owners.extend([entry] * len(result.findings))
            if conditional and module is reviewers.GENERAL:
                first_vote = _first_vote(result, audit, judge_client, context, legacy=legacy)
    finally:
        original = occurrences(findings)
        for item, owner in zip(original.findings, owners, strict=True):
            owner["finding_ids"].append(item.finding_id)
        audit["original"] = original.to_dict()
        audit["counts"]["candidates"] = len(original.findings)
    return original, rows, first_vote


def _inputs(diff: str, spec: str, gates: list[dict]) -> tuple[str, dict, reviewers.ReviewInput]:
    clean_diff = sanitize(diff)
    added = _added_lines(clean_diff)
    if not added:
        raise ValueError("Sem linhas adicionadas.")
    context = change_context(diff, spec)
    source = reviewers.ReviewInput(
        previous=context["previous"], new=context["NEW"], spec=context["spec"], has_spec=bool(spec.strip()),
        added_lines=added, gates=gates,
    )
    return clean_diff, context, source


def review_diff(diff: str, spec: str, audit: dict, reviewer_client: CLI, judge_client: CLI | None,
                *, gates: list[dict], disputes: tuple[str, ...] = (),
                specialists: tuple[str, ...] = (), auto_specialists: tuple[str, ...] = (),
                graph_policy: Policy | None = None, head: str = "", legacy: bool = False,
                progressive: bool = False) -> AIReview:
    """Executa a mesma revisão nos commits reais e nos cenários do benchmark."""
    clean_diff, context, source = _inputs(diff, spec, gates)
    choices = selection.plan(specialists, auto_specialists, critical=audit.get("risk") == "critical",
                             source=source, diff=clean_diff, legacy=legacy)
    if graph_policy and graph_policy.codegraph_paths:
        related, audit["codegraph"] = graph_context.load(
            head, source.added_lines, graph_policy.codegraph_paths, graph_policy.codegraph_bytes
        )
        if related:
            source = replace(source, related=related)
            context["related"] = related
    conditional = selection.conditional(
        choices, source, clean_diff, disputes, judge_client is not None, audit.get("semantic_dedup", {}).get("mode")
    ) if progressive else None
    original, rows, first_vote = _collect(
        source, audit, reviewer_client, choices, legacy=legacy, conditional=conditional,
        judge_client=judge_client, context=context,
    )
    seen = {f"{item.file}:{item.line}" for item in original.findings}
    audit["unmatched_disputes"] = [sanitize(loc) for loc in disputes if loc not in seen]
    return _evaluate(audit, context, original, rows, gates, disputes, judge_client, source.has_spec,
                     clean_diff, legacy=legacy, first_vote=first_vote)


def _load(path: Path, output: Path | None, author: str, risk: str, disputes: tuple[str, ...]) -> dict:
    if output is not None and output.exists():
        raise FileExistsError(output)
    data = json.loads(path.read_text(encoding="utf-8"))
    if read_ai_review(data) is not None or "cross_review" in data or "logic_audit" in data:
        raise ValueError("Já revisado.")
    if any(not re.fullmatch(r".+:[1-9][0-9]*", loc) for loc in disputes):
        raise ValueError("Divergência deve usar arquivo:linha.")
    if author not in OTHER or risk not in ("light", "normal", "critical"):
        raise ValueError("Autor ou risco inválido.")
    return data


def _skip(risk: str, grave: bool, disputes: tuple[str, ...]) -> bool:
    return risk == "light" or (risk == "normal" and not grave and not disputes)


def preview(path: Path, spec: str, *, author: str, risk: str, grave: bool = False,
            disputes: tuple[str, ...] = (), policy: Policy = Policy()) -> dict:
    """A mesma seleção, sem cliente, revisão, persistência ou envio dos trechos."""
    data = _load(path, None, author, risk, disputes)
    diff, source = "", None
    if not _skip(risk, grave, disputes):
        diff, _, source = _inputs(_report_diff(data), spec, _diagnostics(data))
    choices = selection.plan(policy.specialists, policy.auto_specialists, critical=risk == "critical",
                             source=source, diff=diff)
    details = {}
    if source and policy.codegraph_paths:
        _, details["codegraph"] = graph_context.load(
            data["head_sha"], source.added_lines, policy.codegraph_paths, policy.codegraph_bytes
        )
    conditional = selection.conditional(
        choices, source, diff, disputes, policy.judge, policy.semantic_dedup
    ) if policy.progressive else None
    return {
        **details, "risk": risk, "reviewer": OTHER[author], "selection": selection.summary(choices, conditional=conditional),
        "reviewers": [{**c.describe(), "selected": c.reason is None} for c in choices],
    }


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
        **history.stamp(sample, protocol=policy.protocol),
        "protocol": policy.protocol,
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
        "counts": dict.fromkeys(
            ("candidates", "confirmed", "rejected", "skipped", "inconclusive"), 0
        ),
    }
    if policy.semantic_dedup != "off":
        audit["semantic_dedup"] = {
            "mode": policy.semantic_dedup, "prompt": semantic_dedup.PROMPT_ID, "status": "not_run",
            "pairs": [], "proposed": {}, "applied": {},
        }
    started = time.monotonic()
    data["cross_review"] = audit
    if _skip(risk, grave, disputes):
        audit.update(status="skipped", reason="risk")
        _module_audit(audit, selection.plan(policy.specialists, policy.auto_specialists, critical=False),
                      conditional=[] if policy.progressive else None)
    else:
        try:
            _execute(data, audit, spec, policy, disputes)
        except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, SetupError) as exc:
            audit.update(status="incomplete", reason=type(exc).__name__)
            if audit["calls"] and audit["calls"][-1]["status"] == "completed":
                audit["calls"][-1]["status"] = "invalid"
    audit["diagnostics"] = diagnostics(audit)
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
    parser.add_argument("output", type=Path, nargs="?")
    parser.add_argument("--plan", action="store_true", help="prever módulos e chamadas de geração sem usar IA")
    parser.add_argument("--spec", required=True, type=Path)
    parser.add_argument("--author", choices=OTHER, required=True)
    parser.add_argument("--risk", choices=("light", "normal", "critical"), required=True)
    parser.add_argument("--sample", action="store_true", help="excluir simulações do histórico")
    parser.add_argument("--grave", action="store_true")
    parser.add_argument("--dispute", action="append", default=[])
    args = parser.parse_args()
    if args.plan == (args.output is not None):
        parser.error("Use um arquivo de saída para revisar ou --plan sozinho para a prévia.")
    try:
        config = Path(CONFIG_FILE)
        policy = Policy.load(config) if config.exists() else Policy()
        spec = args.spec.read_text(encoding="utf-8")
        options = {
            "author": args.author, "risk": args.risk, "grave": args.grave,
            "disputes": tuple(args.dispute), "policy": policy,
        }
        if args.plan:
            print(json.dumps(preview(args.report, spec, **options), ensure_ascii=False, indent=2))
            return
        code = run(args.report, args.output, spec, sample=args.sample, **options)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(2, f"Entradas ou destino inválidos ({type(exc).__name__}).\n")
    if code:
        parser.exit(2, "Revisão incompleta. Confira cross_review no arquivo de saída.\n")


if __name__ == "__main__":
    main()
