"""Contrato JSON versionado para os resultados dos gates."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import NamedTemporaryFile

from . import VERSION
from .ai_review import AIReview
from .redaction import sanitize

LOCATION = re.compile(r"^(?P<file>.+?):(?P<line>[1-9]\d*)(?::(?P<column>[1-9]\d*|\?))?(?:: | )(?P<text>.+)$")
RULE = re.compile(r"^(?:([A-Z]+\d+) |(lint/[^: ]+): )")
CLONE = re.compile(r"^(?P<file>.+?):(?P<line>[1-9]\d*)-\d+ repete ")


def diagnostic(gate: str, message: str) -> dict:
    finding = {"rule": gate, "message": message}
    location = LOCATION.match(message) or CLONE.match(message)
    if location:
        finding.update(file=location["file"], line=int(location["line"]))
        if location.re is LOCATION:
            column = location["column"]
            if column and column.isdecimal():
                finding["column"] = int(column)
            rule = RULE.match(location["text"])
            if rule and gate == "lint":
                finding["rule"] = rule[1] or rule[2]
    return finding


@dataclass
class Report:
    commit: str | None = None
    base: str | None = None
    profile: str | None = None
    worktree_dirty: bool | None = None
    policy_changes: list[str] = field(default_factory=list)
    checks: dict[str, dict] = field(default_factory=dict)
    error: dict | None = None
    active_gate: str | None = None
    skipped: list[str] = field(default_factory=list)
    ai_review: AIReview | None = None
    tests: dict | None = None

    def record(self, gate: str, status: str, detail: list[str], hint: str | None = None) -> dict:
        detail = sanitize("\n".join(detail)).splitlines()
        result = {"gate": gate, "status": status, "evidence": detail}
        if status in ("FALHOU", "AVISO"):
            result["findings"] = [diagnostic(gate, line) for line in detail]
        if hint:
            result["hint"] = sanitize(hint)
        self.checks[gate] = result
        return result

    def record_error(self, kind: str, message: str) -> str:
        message = sanitize(message)
        self.error = {"kind": kind, "gate": self.active_gate, "message": message}
        if self.active_gate:
            self.record(self.active_gate, "ERRO", [message])
        return message

    def write(self, path: Path, code: int) -> None:
        data = {
            "schema_version": 1, "kit_version": VERSION,
            "head_sha": self.commit, "base_sha": self.base, "profile": self.profile,
            "worktree_dirty": self.worktree_dirty, "exit_code": code,
            "policy_changes": self.policy_changes,
            "reproduce": ["quality-gates", "--base", self.base,
                          *(["--skip", ",".join(self.skipped)] if self.skipped else [])] if self.base else None,
            "gates": list(self.checks.values()), "error": self.error,
        }
        if self.tests is not None:
            data["tests"] = self.tests
        if self.ai_review is not None:
            data["ai_review"] = self.ai_review.to_dict()
        temporary = None
        try:
            with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                    prefix=".quality-gates-", delete=False) as handle:
                temporary = Path(handle.name)
                json.dump(data, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
            temporary.replace(path)
        finally:
            if temporary:
                temporary.unlink(missing_ok=True)
