"""Checks opt-in que executam comandos declarados pelo projeto."""
from __future__ import annotations

import os
import subprocess
import sys
import shutil
from collections.abc import Callable
from dataclasses import dataclass

from .common import ConfigurationError, Context, Result, SetupError
from .redaction import sanitize

CHECK_NAMES = ("project_lint", "build", "typecheck", "migrations", "api_contract", "secrets", "dependency_audit")


def validate_shell(command: str) -> None:
    """O cmd trata aspas simples fora de aspas duplas como texto literal."""
    if sys.platform == "win32":
        quoted = False
        for char in command:
            if char == '"':
                quoted = not quoted
            elif char == "'" and not quoted:
                raise ConfigurationError("Windows: aspas simples ambíguas. Use aspas duplas ou uma lista de argumentos no check.")


@dataclass(frozen=True)
class CommandCheck:
    name: str
    command: str | list[str]
    mode: str
    timeout: int
    finding_exit_code: int | None

    def run(self, ctx: Context) -> Result:
        try:
            command = self.command
            shell = isinstance(command, str)
            if not shell:
                program = shutil.which(command[0])
                if not program:
                    raise SetupError(f"check '{self.name}': comando indisponivel.")
                if sys.platform == "win32" and program.lower().endswith((".cmd", ".bat")):
                    raise ConfigurationError("Para argumentos literais use um executável, não um arquivo de comandos.")
                command = [program, *command[1:]]
            proc = subprocess.run(command, cwd=ctx.root, shell=shell, capture_output=True, check=False,
                                  env={**os.environ, "QUALITY_GATES_BASE_SHA": ctx.merge_base},
                                  encoding="utf-8", errors="replace", timeout=self.timeout)
        except subprocess.TimeoutExpired as exc:
            raise SetupError(f"check '{self.name}' excedeu {self.timeout}s.") from exc
        if proc.returncode in (126, 127):
            raise SetupError(f"check '{self.name}': comando indisponivel (saida {proc.returncode}).")
        if proc.returncode == 0:
            return "PASSOU", []
        output = sanitize(proc.stdout + "\n" + proc.stderr).strip().splitlines()[-15:]
        if self.finding_exit_code is not None and proc.returncode != self.finding_exit_code:
            raise SetupError(f"check '{self.name}' falhou ao executar (saida {proc.returncode})."
                             + ("\n" + "\n".join(output) if output else ""))
        status = "AVISO" if self.mode == "warn" else "FALHOU"
        return status, [f"comando terminou com saida {proc.returncode}", *output]


def configured_checks(config: dict) -> list[tuple[str, Callable[[Context], Result]]]:
    declared = config.get("checks", {})
    if not isinstance(declared, dict):
        raise ConfigurationError("`checks` deve ser uma tabela TOML.")
    checks = []
    for name, settings in declared.items():
        if name not in CHECK_NAMES or not isinstance(settings, dict):
            raise ConfigurationError(f"check '{name}' invalido. Disponiveis: {', '.join(CHECK_NAMES)}.")
        unknown = settings.keys() - {"command", "mode", "timeout_seconds", "finding_exit_code"}
        if unknown:
            raise ConfigurationError(f"checks.{name}: chaves desconhecidas: {', '.join(sorted(unknown))}.")
        command = settings.get("command")
        mode = settings.get("mode", "warn")
        timeout = settings.get("timeout_seconds", 300)
        if isinstance(command, str) and command.strip() and "\x00" not in command:
            validate_shell(command)
        elif not (isinstance(command, list) and command and
                  all(isinstance(arg, str) and "\x00" not in arg for arg in command) and command[0].strip()):
            raise ConfigurationError(f"checks.{name}.command deve ser um comando nao vazio.")
        if mode not in ("warn", "block"):
            raise ConfigurationError(f"checks.{name}.mode deve ser 'warn' ou 'block'.")
        if type(timeout) is not int or timeout < 1:
            raise ConfigurationError(f"checks.{name}.timeout_seconds deve ser um inteiro positivo.")
        finding_exit_code = settings.get("finding_exit_code")
        if finding_exit_code is not None and (type(finding_exit_code) is not int or not 1 <= finding_exit_code <= 125):
            raise ConfigurationError(f"checks.{name}.finding_exit_code deve ser um inteiro de 1 a 125.")
        check = CommandCheck(name, command, mode, timeout, finding_exit_code)
        checks.append((name, check.run))
    return checks
