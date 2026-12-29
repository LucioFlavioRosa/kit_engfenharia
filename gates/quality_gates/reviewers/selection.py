"""Seleção local dos revisores por sinais do diff. Nenhuma instrução vem do projeto."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import PurePosixPath

from .. import reviewers
from ..logic_review import _diff_rows
from ..redaction import MASK
from .changes import refine
from .contract import Reviewer, ReviewInput

VERSION = 2
PROGRESSIVE_VERSION = 3
MODES = ("general", "manual", "auto", "mixed")
SOURCES = ("default", "manual", "auto", "disabled")
REASONS = (
    "risk",
    "missing_spec",
    "missing_gates",
    "policy",
    "no_match",
    "critical_only",
    "confirmed_general",
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Rule:
    direct: tuple[str, ...]
    critical: tuple[str, ...] = ()


# Os sinais secundários complementam os principais apenas no risco crítico.
RULES = {
    "module_change": Rule(direct=("architecture",)),
    "access_guard": Rule(direct=("security",)),
    "merge_order": Rule(direct=("data_integrity",)),
    "allocation": Rule(direct=("data_integrity",)),
    "materialization": Rule(direct=("performance",)),
    "condition": Rule(direct=("logic",)),
    "threshold": Rule(direct=(), critical=("logic",)),
    "business": Rule(direct=("logic",)),
    "payments": Rule(direct=("logic", "data_integrity"), critical=("security",)),
    "transaction": Rule(direct=("data_integrity",)),
    "sql": Rule(direct=("data_integrity", "performance")),
    "access": Rule(direct=("security",)),
    "endpoint": Rule(direct=("contracts", "security"), critical=("tests",)),
    "interface": Rule(direct=("contracts",)),
    "response_shape": Rule(direct=(), critical=("contracts",)),
    "test": Rule(direct=("tests",)),
    "react": Rule(direct=("tests",)),
    "infrastructure": Rule(direct=("architecture", "security")),
    "dependency": Rule(direct=("architecture",)),
    "resources": Rule(direct=("performance",)),
    "telemetry": Rule(direct=("observability",)),
    "ai": Rule(direct=("ai_engineering",)),
}
# Identificadores delimitados, inclusive em nomes como payment_service e test_cart.
PATHS = {
    "business": r"rules?|pricing|discounts?|regras?|precos?",
    "payments": r"payments?|billing|charges?|refunds?|pagamentos?|cobranca",
    "transaction": r"transactions?|idempotency|transacoes|repositories|repository",
    "sql": r"migrations?|alembic|sql",
    "access": r"auth|authn|authz|permissions?|security|rbac|policies|acl|permissoes",
    "endpoint": r"api|routers?|routes?|endpoints?|controllers?|rotas?",
    "interface": r"openapi|swagger|schemas?|contracts?|events?|protobuf|proto|graphql|contratos?|dto|serializers?",
    "react": r"react",
    "dependency": r"adrs?|architecture|arquitetura",
    "resources": r"performance|cache|pagination",
    "telemetry": r"telemetry|observability|tracing|metrics|logging|otel|observabilidade",
    "ai": r"prompts?|promptfoo(?:config)?|evals?|agents?|llms?|agentes?",
}
PATH_PATTERNS = {
    k: re.compile(r"(?:^|[./_-])(?:" + p + r")(?=$|[./_-])") for k, p in PATHS.items()
}
TEST_PATH = re.compile(r"(?:^|[./_-])(?:tests?|spec|specs|__tests__)(?=$|[./_-])")
INFRA = re.compile(
    r"(?:^|/)(?:infra|terraform|k8s|kubernetes|helm|\.github/workflows|dockerfile)(?:[./]|$)"
)
TEXT = {".md", ".mdx", ".rst", ".txt", ".css", ".scss", ".svg", ".lock"}
# Examina cada linha alterada isoladamente. Não pesquisa o texto da especificação.
CODE = {
    "payments": r"\b(?:charge|refund|issue_refund|capture_payment|process_payment|create_payment_intent)\s*\(",
    "business": r"\b(?:subtotal|discount|apply_discount|shipping_fee|tax_rate|transition_to|next_state)\b",
    "transaction": r"\b(?:commit|rollback|atomic|begin_transaction|idempotency_key|select_for_update)\b",
    "sql": r"\b(?:select\b.{1,512}\bfrom|insert\s+into|update\s+\w+\s+set|delete\s+from|(?:alter|create|drop)\s+table)\b",
    "access": r"\b(?:role|permissions?|has_permission|authorize|is_admin|organization_id|tenant_id|require_auth)\b",
    "endpoint": r"\b(?:router|app|server)\.(?:get|post|put|patch|delete|route)\s*\(",
    "interface": r"\b(?:response_model|openapi|json_schema|status_code|requestbody|serializ(?:e|er))\b",
    "test": r"\b(?:assert|assert\w+|expect|pytest|unittest|describe|test_\w+)\b",
    "dependency": r"\b(?:from|import)\s+[.\w/]*(?:adapters?|ports?|infrastructure)\b|\bnew\s+\w*client\s*\(",
    "resources": r"\b(?:prefetch_related|select_related|fetchall|array\.from|batch|bulk_create|page_size|cache)\b",
    "telemetry": r"\b(?:logging|logger|metrics?|tracer|span|trace|trace_id|request_id|elapsed_ms|opentelemetry)\b",
    "ai": r"\b(?:prompt|system_prompt|assistant_prompt|llm|tool_calls?|promptfoo|chat\.completions|max_tokens)\b",
}
CODE_PATTERNS = {k: re.compile(pattern, re.IGNORECASE) for k, pattern in CODE.items()}


CHAT_ROLE = re.compile(
    r"""(?:['"]role['"]\s*:|\brole\s*=)\s*['"](?:system|assistant|user|tool|developer)['"]"""
)


def _code_signals(line: str) -> set[str]:
    found = set()
    if CHAT_ROLE.search(line) and re.search(r"\bcontent\b", line):
        line = CHAT_ROLE.sub("", line)
        found.add("ai")
    return found | {
        key for key, pattern in CODE_PATTERNS.items() if pattern.search(line)
    }


RETURN_KEY = re.compile(r"""(?:[,{])\s*['"]?([a-zA-Z_][a-zA-Z_0-9-]*)['"]?\s*:""")


def _new_shape(changes: list[tuple[int, str, str]]) -> bool:
    """Compara as chaves explícitas em retornos de objetos simples no mesmo trecho."""
    shapes = {}
    for hunk, side, line in changes:
        if re.match(r"return\s*\{[^{}]*\}", line):
            keys = shapes.setdefault(hunk, {"-": set(), "+": set()})
            keys[side].update(RETURN_KEY.findall(line))
    return any(k["-"] and k["+"] and k["-"] != k["+"] for k in shapes.values())


def _signals(path: str, changes: list[tuple[int, str, str]], *, legacy: bool) -> set[str]:
    name = path.lower()
    suffix = PurePosixPath(name).suffix
    matched = {code for code, pattern in PATH_PATTERNS.items() if pattern.search(name)}
    if suffix in TEXT:
        return (
            matched & {"ai", "dependency"}
            if suffix in {".md", ".txt", ".mdx"}
            else set()
        )
    if not changes:
        return set()
    if TEST_PATH.search(name):
        return {"test"}
    if suffix in {".jsx", ".tsx"}:
        matched.add("react")
    if INFRA.search(name) or suffix in {".tf", ".tfvars"}:
        matched.add("infrastructure")
    if _new_shape(changes):
        matched.add("response_shape")
    for _, _, line in changes:
        matched.update(_code_signals(line))
    return matched if legacy else refine(changes, matched)


def signals(diff: str, source: ReviewInput, *, legacy=False) -> set[str]:
    """Ignora contexto e arquivos sem linha nova onde ancorar um achado."""
    files: dict[str, list[tuple[int, str, str]]] = {
        path: [] for path in source.added_lines
    }
    for path, _, hunk, code, side in _diff_rows(diff):
        if path not in files or side == " ":
            continue
        text = code.strip()
        if text and not text.startswith(("#", "//", "-- ", "/*", "* ")):
            files[path].append((hunk, side, text))
    return {key for name, lines in files.items() for key in _signals(name, lines, legacy=legacy)}


@dataclass(frozen=True, slots=True, kw_only=True)
class Choice:
    module: Reviewer
    selection: str
    signals: tuple[str, ...] = ()
    reason: str | None = None

    def describe(self) -> dict:
        result = {
            "id": self.module.id,
            "selection": self.selection,
            "signals": list(self.signals),
        }
        if self.reason:
            result["reason"] = self.reason
        return result


def _choose(
    module: Reviewer,
    origin: str,
    found: set[str],
    critical: bool,
    source: ReviewInput | None,
) -> Choice:
    matched = ()
    reason = None
    if source is None:
        reason = "risk"
    elif origin == "disabled":
        reason = "policy"
    elif origin == "auto":
        matched = tuple(
            k for k in sorted(found) if module.id in RULES[k].direct + RULES[k].critical
        )
        if not matched:
            reason = "no_match"
        elif not critical and not any(module.id in RULES[k].direct for k in matched):
            reason = "critical_only"
    if source is not None and not reason:
        reason = module.skip_reason(source)
    return Choice(module=module, selection=origin, signals=matched, reason=reason)


def plan(
    manual: tuple[str, ...],
    auto: tuple[str, ...],
    *,
    critical: bool,
    source: ReviewInput | None = None,
    diff: str = "",
    legacy: bool = False,
) -> tuple[Choice, ...]:
    """A lista manual tem precedência. Uma dispensa por risco não precisa ler o diff."""
    registry = reviewers.REGISTRY
    fixed = registry.select(manual)
    origins = {m.id: "auto" for m in registry.select(auto)}
    origins.update({m.id: "manual" for m in fixed})
    origins[reviewers.GENERAL.id] = "default"
    modules = (reviewers.GENERAL, *registry.specialists) if auto else fixed
    found = signals(diff, source, legacy=legacy) if auto and source else set()
    return tuple(
        _choose(m, origins.get(m.id, "disabled"), found, critical, source)
        for m in modules
    )


def _single_edit(diff: str) -> bool:
    changed = [(path, hunk, side) for path, _, hunk, _, side in _diff_rows(diff) if side != " "]
    return (diff.count("diff --git ") <= 1 and len(changed) == 2 and changed[0][:2] == changed[1][:2]
            and [c[2] for c in changed] == ["-", "+"])


def conditional(choices: tuple[Choice, ...], source: ReviewInput | None, diff: str,
                disputes: tuple[str, ...], judge: bool, semantic: str | None) -> list[str]:
    """Apenas uma edição localizada com um único perfil complementar pode encurtar o plano."""
    if (not source or not source.has_spec or disputes or not judge or semantic == "observe"
            or source.gates or len(source.added_lines) != 1 or MASK in diff or MASK in source.spec):
        return []
    active = [c for c in choices[1:] if c.reason is None]
    if len(active) != 1 or active[0].selection != "auto":
        return []
    candidate = active[0].module.id
    if candidate not in ("logic", "tests", "observability", "performance", "ai_engineering"):
        return []
    protected = {"security", "data_integrity", "architecture", "contracts"}
    if any(protected.intersection(RULES[key].direct + RULES[key].critical)
           for key in signals(diff, source)):
        return []
    return [candidate] if _single_edit(diff) else []


def summary(choices: tuple[Choice, ...], *, legacy=False, conditional=None) -> dict:
    origins = {c.selection for c in choices}
    if "auto" in origins:
        mode = "mixed" if "manual" in origins else "auto"
    else:
        mode = "manual" if "manual" in origins else "general"
    result = {
        "version": 1 if legacy else VERSION,
        "mode": mode,
        "planned_calls": sum(c.reason is None for c in choices),
    }
    if conditional is not None:
        result.update(version=PROGRESSIVE_VERSION, conditional=conditional)
    return result
