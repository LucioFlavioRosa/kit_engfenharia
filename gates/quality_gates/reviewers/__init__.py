"""Registro explícito de módulos confiáveis distribuídos junto com o pacote."""

from __future__ import annotations

from dataclasses import dataclass

from .ai_engineering import AI_ENGINEERING
from .architecture import ARCHITECTURE
from .contract import Reviewer, ReviewInput, ReviewResult
from .contracts import CONTRACTS
from .data_integrity import DATA_INTEGRITY
from .general import GENERAL
from .logic import LOGIC
from .observability import OBSERVABILITY
from .performance import PERFORMANCE
from .security import SECURITY
from .tests import TESTS

__all__ = [
    "AI_ENGINEERING",
    "ARCHITECTURE",
    "CONTRACTS",
    "DATA_INTEGRITY",
    "GENERAL",
    "LOGIC",
    "OBSERVABILITY",
    "PERFORMANCE",
    "REGISTRY",
    "SECURITY",
    "TESTS",
    "Registry",
    "ReviewInput",
    "ReviewResult",
    "Reviewer",
]


@dataclass(frozen=True, slots=True, kw_only=True)
class Registry:
    """O generalista abre a revisão. A ordem dos especialistas é definida pelo kit."""

    specialists: tuple[Reviewer, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.specialists, tuple) or not all(
            isinstance(s, Reviewer) for s in self.specialists
        ):
            raise ValueError("Registro de revisores inválido.")
        ids = {s.id for s in self.specialists}
        if GENERAL.id in ids or len(ids) != len(self.specialists):
            raise ValueError("ID de revisor repetido.")

    def select(self, names: tuple[str, ...]) -> tuple[Reviewer, ...]:
        known = {s.id for s in self.specialists}
        if not isinstance(names, tuple) or any(not isinstance(n, str) or n not in known for n in names):
            raise ValueError("Especialista desconhecido. Consulte python -m quality_gates.reviewers.")
        if len(names) != len(set(names)):
            raise ValueError("Especialista repetido.")
        return (GENERAL, *(s for s in self.specialists if s.id in names))

    def catalog(self) -> list[dict]:
        return [
            {
                "id": module.id,
                "responsibility": module.responsibility,
                "activation": "default" if module is GENERAL else "opt_in",
                "inputs": ["previous", "NEW", "added_lines", *module.inputs],
                "requires": module.requires,
                "categories": module.categories,
                "version": module.version,
            }
            for module in (GENERAL, *self.specialists)
        ]


REGISTRY = Registry(
    specialists=(
        LOGIC,
        DATA_INTEGRITY,
        SECURITY,
        CONTRACTS,
        TESTS,
        ARCHITECTURE,
        PERFORMANCE,
        OBSERVABILITY,
        AI_ENGINEERING,
    )
)
