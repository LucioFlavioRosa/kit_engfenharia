"""Contrato opcional de achados de IA, independente do resultado dos gates."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Literal

from .redaction import sanitize


def _check_flags(*flags: bool | None) -> None:
    if any(flag is not None and type(flag) is not bool for flag in flags):
        raise ValueError("Resposta inválida, use um booleano ou omita o campo.")


def _check_text(*values: str) -> None:
    if any(not isinstance(value, str) or not value.strip() for value in values):
        raise ValueError("Preencha os campos de texto do achado.")


@dataclass(frozen=True, slots=True, kw_only=True)
class Feedback:
    """Cada resposta ausente continua desconhecida."""

    useful: bool | None = None
    false_positive: bool | None = None
    duplicate: bool | None = None
    addressed: bool | None = None

    def __post_init__(self) -> None:
        _check_flags(self.useful, self.false_positive, self.duplicate, self.addressed)


@dataclass(frozen=True, slots=True, kw_only=True)
class Finding:
    """Achado identificado pelo produtor e preservado ao longo da revisão."""

    finding_id: str
    reviewer: str
    category: str
    severity: Literal["low", "medium", "high", "critical"]
    evidence: str
    confidence: float | None = None
    file: str | None = None
    line: int | None = None
    column: int | None = None
    suggestion: str | None = None
    introduced_by_change: bool | None = None
    decision: Literal["confirmed", "rejected", "inconclusive"] | None = None
    feedback: Feedback | None = None

    def __post_init__(self) -> None:
        _check_text(self.finding_id, self.reviewer, self.category, self.evidence)
        _check_text(*(value for value in (self.file, self.suggestion) if value is not None))
        if self.severity not in ("low", "medium", "high", "critical"):
            raise ValueError("Severidade inválida.")
        if self.decision not in (None, "confirmed", "rejected", "inconclusive"):
            raise ValueError("Decisão inválida.")
        if self.confidence is not None and (
            type(self.confidence) not in (int, float) or not 0 <= self.confidence <= 1
        ):
            raise ValueError("Confiança fora do intervalo de 0 a 1.")
        self._check_location()
        _check_flags(self.introduced_by_change)
        if self.feedback is not None and not isinstance(self.feedback, Feedback):
            raise ValueError("Feedback inválido.")

    def _check_location(self) -> None:
        for position, parent in ((self.line, self.file), (self.column, self.line)):
            if position is not None and (parent is None or type(position) is not int or position < 1):
                raise ValueError("Localização inválida ou incompleta.")

    def to_dict(self) -> dict:
        """Sanitiza na publicação e preserva o identificador usado para correlação."""
        if sanitize(self.finding_id) != self.finding_id:
            raise ValueError("Use um identificador opaco sem dados sensíveis.")
        data = asdict(self, dict_factory=lambda pairs: {k: v for k, v in pairs if v is not None})
        for key in ("reviewer", "category", "evidence", "file", "suggestion"):
            if key in data:
                data[key] = sanitize(data[key])
                if not data[key].strip():
                    raise ValueError("Campo vazio após sanitização.")
        return {"source": "ai", **data}


@dataclass(frozen=True, slots=True, kw_only=True)
class AIReview:
    """Uma revisão concluída pode ter zero achados."""

    findings: tuple[Finding, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.findings, tuple) or not all(isinstance(f, Finding) for f in self.findings):
            raise ValueError("Esperada uma tupla de achados.")
        if len({f.finding_id for f in self.findings}) != len(self.findings):
            raise ValueError("Identificador repetido na revisão.")

    def to_dict(self) -> dict:
        """Serializa a extensão com sua própria versão."""
        return {"schema_version": 1, "findings": [item.to_dict() for item in self.findings]}


def _read_finding(item: dict) -> Finding:
    if not isinstance(item, dict) or item.get("source") != "ai":
        raise ValueError("Origem de achado inválida.")
    fields = item.copy()
    del fields["source"]
    try:
        if "feedback" in fields:
            fields["feedback"] = Feedback(**fields["feedback"])
        return Finding(**fields)
    except TypeError:
        raise ValueError("Campos do achado inválidos.") from None


def _is_v1(data: object) -> bool:
    return isinstance(data, dict) and type(data.get("schema_version")) is int and data["schema_version"] == 1


def read_ai_review(report: dict) -> AIReview | None:
    """Lê o bloco opcional de um relatório v1 já decodificado com json.loads."""
    if not _is_v1(report):
        raise ValueError("Versão de relatório incompatível.")
    if "ai_review" not in report:
        return None
    block = report["ai_review"]
    if not _is_v1(block):
        raise ValueError("Versão de revisão incompatível.")
    if "findings" not in block or not isinstance(block["findings"], list):
        raise ValueError("Lista de achados ausente ou inválida.")
    return AIReview(findings=tuple(_read_finding(item) for item in block["findings"]))
