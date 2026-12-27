"""Contrato de revisores do kit. Somente o orquestrador escolhe e chama o provedor."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, replace

from ..ai_review import Finding
from ..logic_review import CANDIDATE, TEXT, _candidates, _object, _text

KINDS = ("functional", "uncertain", "advice", "standard", "security", "contract")
OPTIONAL = ("spec", "gates")


def _subset(values: tuple[str, ...], allowed: tuple[str, ...]) -> None:
    if (
        not isinstance(values, tuple)
        or any(v not in allowed for v in values)
        or len(set(values)) != len(values)
    ):
        raise ValueError("Campos ausentes, repetidos ou desconhecidos no revisor.")


@dataclass(frozen=True, slots=True, kw_only=True)
class ReviewInput:
    """Contexto sanitizado. Cada chamada recebe apenas os campos declarados."""

    previous: str
    new: str
    added_lines: dict[str, list[int]]
    spec: str
    has_spec: bool
    gates: list[dict]
    related: tuple[dict, ...] = ()

    def payload(self, inputs: tuple[str, ...]) -> dict:
        data = {"spec": self.spec} if "spec" in inputs else {}
        data.update(NEW=self.new, previous=self.previous, added_lines=self.added_lines)
        if "gates" in inputs:
            data["gates"] = self.gates
        if self.related:
            data["related"] = self.related
        return data


@dataclass(frozen=True, slots=True, kw_only=True)
class ReviewResult:
    """Achados validados e linhas brutas usadas apenas pelo filtro exato em memória."""

    check: str
    findings: tuple[Finding, ...]
    rows: tuple[dict, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Reviewer:
    """Definição estática e versionada de um papel de revisão."""

    id: str
    responsibility: str
    prompt: str
    categories: tuple[str, ...]
    inputs: tuple[str, ...] = OPTIONAL
    requires: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.id, str) or not re.fullmatch("[a-z][a-z0-9_]{0,39}", self.id):
            raise ValueError("ID de revisor inválido.")
        if not self.categories or any(
            not isinstance(t, str) or not t.strip() for t in (self.responsibility, self.prompt)
        ):
            raise ValueError("Defina responsabilidade, instruções e categorias.")
        _subset(self.categories, KINDS)
        _subset(self.inputs, OPTIONAL)
        _subset(self.requires, self.inputs)

    @property
    def schema(self) -> dict:
        item = _object(
            **CANDIDATE["properties"],
            kind={"type": "string", "enum": list(self.categories)},
            gate_rule=TEXT,
        )
        return _object(check=TEXT, findings={"type": "array", "items": item})

    @property
    def version(self) -> str:
        contract = [self.prompt, self.schema, self.inputs, self.requires]
        return hashlib.sha256(json.dumps(contract, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

    def skip_reason(self, source: ReviewInput) -> str | None:
        if "spec" in self.requires and not source.has_spec:
            return "missing_spec"
        if "gates" in self.requires and not source.gates:
            return "missing_gates"
        return None

    def parse(self, answer: dict, source: ReviewInput, provider: str) -> ReviewResult:
        if (
            not isinstance(answer, dict)
            or answer.keys() != {"check", "findings"}
            or not isinstance(answer["findings"], list)
        ):
            raise ValueError("Resposta de revisão inválida.")
        expected = self.schema["properties"]["findings"]["items"]["properties"].keys()
        items = []
        for row in answer["findings"]:
            if not isinstance(row, dict) or row.keys() != expected:
                raise ValueError("Campos inválidos.")
            if row["kind"] not in self.categories or not isinstance(row["gate_rule"], str):
                raise ValueError("Categoria ou diagnóstico inválido.")
            if row["gate_rule"] and "gates" not in self.inputs:
                raise ValueError("Revisor sem acesso aos diagnósticos.")
            fields = {k: row[k] for k in CANDIDATE["properties"]}
            (item,) = _candidates({"findings": [fields]}, source.added_lines).findings
            items.append(replace(item, reviewer=provider, category=row["kind"]))
        return ReviewResult(
            check=_text(answer["check"]),
            findings=tuple(items),
            rows=tuple(answer["findings"]),
        )
