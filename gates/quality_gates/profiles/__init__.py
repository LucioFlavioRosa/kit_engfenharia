"""Modulos de linguagem. Cada arquivo desta pasta e um modulo.

Um modulo pode partir de outro: o de ciencia de dados reaproveita os gates de Python e
acrescenta os seus.

Para adicionar uma linguagem, crie `<nome>.py` aqui com:

    NAME      nome do modulo, igual ao do arquivo
    DEFAULTS  padroes da linguagem: `source`, `test_command`, `manifests`, ...
    GATES     lista de (nome, funcao) com os gates especificos: lint, arquitetura, sem-uso
    HINTS     a linha "Como corrigir" de cada gate do modulo

Opcional: `dependency_names(arquivos)`, que devolve os nomes das dependencias declaradas.
Cada gate recebe um `Context` e devolve (status, linhas de detalhe). Os status sao
PASSOU, FALHOU, AVISO (nao bloqueia) e DESLIGADO (gate opcional que o projeto nao ligou).
Acrescente os cenarios do modulo em gates/tests antes de publicar.
"""
from __future__ import annotations

import importlib
import pkgutil
from types import ModuleType

from ..common import ConfigurationError

# Nomes alternativos: o modulo de front cobre TypeScript e JavaScript com as mesmas ferramentas.
ALIASES = {"javascript": "typescript"}


def available() -> list[str]:
    return sorted(module.name for module in pkgutil.iter_modules(__path__))


def load(name: str) -> ModuleType:
    name = ALIASES.get(name, name)
    if name not in available():
        raise ConfigurationError(f"modulo de linguagem '{name}' nao existe. Disponiveis: "
                         f"{', '.join(available())}. Sem `profile`, roda so o nucleo.")
    return importlib.import_module(f"{__name__}.{name}")
