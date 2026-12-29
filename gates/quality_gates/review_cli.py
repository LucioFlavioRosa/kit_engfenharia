"""Adaptadores de leitura para consultas sem histórico aos dois CLIs."""

from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory

from . import typed_review as typed
from .executables import executable
from .redaction import sanitize


@dataclass(kw_only=True, slots=True)
class CLI:
    """Cada chamada usa processo e diretório temporário próprios."""

    provider: str
    model: str | None
    timeout: int
    protocol: int = 3
    retry_format: bool = False
    usage: dict = field(default_factory=dict, init=False)
    observed_model: str | None = field(default=None, init=False)

    def _environment(self) -> dict[str, str]:
        """Retira credenciais de publicação e do outro revisor antes de iniciar o CLI."""
        omit = {"GH_TOKEN", "GITHUB_TOKEN", "AZURE_DEVOPS_EXT_PAT"}
        if self.provider == "claude":
            omit.update({"OPENAI_API_KEY", "CODEX_API_KEY"})
        else:
            omit.update({"ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN"})
        return {k: v for k, v in os.environ.items() if k.upper() not in omit}

    def _command(self, directory: Path, schema: dict) -> list[str]:
        model = ["--model", self.model] if self.model else []
        if self.provider == "claude":
            return [
                executable("claude"),
                "-p",
                "--restricted",
                "--permission-mode",
                "dontAsk",
                "--no-session-persistence",
                "--strict-mcp-config",
                "--tools",
                "",
                "--effort",
                "high",
                "--output-format",
                "json",
                "--json-schema",
                json.dumps(schema),
                *model,
            ]
        if self.provider != "codex":
            raise ValueError("CLI desconhecido.")
        contract = directory / "schema.json"
        contract.write_text(json.dumps(schema), encoding="utf-8")
        return [
            executable("codex"),
            "exec",
            "--ephemeral",
            "--ignore-user-config",
            "--no-read-memories",
            "--no-subagents",
            "--disable",
            "shell_tool",
            "--disable",
            "unified_exec",
            "--web-search",
            "disabled",
            "--sandbox",
            "read-only",
            "--skip-git-repo-check",
            "--effort",
            "high",
            "--json",
            "--output-schema",
            str(contract),
            "--output-last-message",
            str(directory / "answer.json"),
            *model,
            "-",
        ]

    def _usage(self, raw: dict) -> None:
        if not isinstance(raw, dict):
            return
        for key in (
            "input_tokens",
            "output_tokens",
            "cached_input_tokens",
            "cache_read_input_tokens",
            "cache_creation_input_tokens",
        ):
            value = raw.get(key)
            if type(value) is int and value >= 0:
                self.usage[key] = value

    def _read(self, directory: Path, stdout: str) -> dict:
        if self.provider == "claude":
            envelope = json.loads(stdout)
            if not isinstance(envelope, dict) or envelope.get("is_error") is not False:
                raise ValueError("Resposta do Claude incompleta.")
            self._usage(envelope.get("usage"))
            models = envelope.get("modelUsage")
            if isinstance(models, dict) and len(models) == 1:
                self.observed_model = sanitize(next(iter(models)))
            if not isinstance(envelope.get("structured_output"), dict):
                raise ValueError("Sem resposta estruturada.")
            return envelope["structured_output"]
        completed = False
        for line in stdout.splitlines():
            if not line.strip():
                continue
            event = json.loads(line)
            if not isinstance(event, dict) or "type" not in event:
                raise ValueError("Evento inválido.")
            if event.get("type") == "turn.completed":
                completed = True
                self._usage(event.get("usage"))
            elif event.get("type") == "turn.failed":
                raise ValueError("Turno incompleto.")
        if not completed:
            raise ValueError("Sem confirmação de conclusão do Codex.")
        return json.loads((directory / "answer.json").read_text(encoding="utf-8"))

    def __call__(self, instruction: str, payload: dict, schema: dict) -> dict:
        self.usage.clear()
        self.observed_model = None
        prompt = instruction + "\nSomente JSON. Não use ferramentas nem execute comandos.\n"
        prompt += json.dumps(payload, ensure_ascii=False)
        with TemporaryDirectory(prefix="kit-review-") as folder:
            directory = Path(folder)
            result = subprocess.run(
                self._command(directory, schema),
                input=sanitize(prompt),
                capture_output=True,
                encoding="utf-8",
                cwd=directory,
                env=self._environment(),
                timeout=self.timeout,
                check=True,
            )
            try:
                answer = self._read(directory, result.stdout)
                if schema.get("required") and (not isinstance(answer, dict) or set(answer) != set(schema["required"])):
                    if schema is typed.VERDICT or schema is typed.BLIND:
                        raise typed.Invalid()
                    raise ValueError("Resposta fora do contrato solicitado.")
                return answer
            except RecursionError as exc:
                raise ValueError("Resposta do provedor excede o limite de aninhamento.") from exc
