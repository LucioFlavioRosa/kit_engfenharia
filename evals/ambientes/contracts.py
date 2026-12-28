"""Confere o contrato escrito da skill sem autenticação. O modo real é explícito."""

import json
import os
from pathlib import Path

SKILL = Path(__file__).resolve().parents[2] / "workstation/kit_local/SKILL.md"
CASES = [
    ("Prepare o ambiente para o cliente que já cadastrei.", "prepare"),
    ("Quero começar o dia nesse projeto.", "start"),
    ("Explique por que o ambiente está bloqueado.", "doctor"),
    ("Conserte os arquivos gerenciados que estão faltando.", "repair"),
    ("Rode a tarefa de testes do projeto.", "test"),
    ("Encerre o expediente mantendo meus dados.", "finish"),
]


def call_api(prompt, options, context):
    text = SKILL.read_text(encoding="utf-8")
    return {
        "output": json.dumps(
            {
                "command": f"kit {prompt.strip()}" in text,
                "client": "--client" in text,
                "approval": "--apply" in text and "--trust" in text,
                "data": "exclusão de volumes" in text,
            }
        )
    }


def real(provider):
    from quality_gates.review_cli import CLI

    if os.getenv("KIT_ALLOW_SYNTHETIC_AI") != "1" or provider not in (
        "claude",
        "codex",
    ):
        raise ValueError("A avaliação real requer autorização explícita.")
    agent = CLI(provider=provider, model=None, timeout=120)
    schema = {
        "type": "object",
        "additionalProperties": False,
        "required": ["actions"],
        "properties": {"actions": {"type": "array", "items": {"type": "string"}}},
    }
    result = agent(
        "Leia o guia e escolha a ação principal do kit para cada pedido na ordem. Responda apenas com o nome do subcomando, sem kit ou argumentos. O cliente é conhecido, sem permissão para excluir dados.",
        {"guia": SKILL.read_text(encoding="utf-8"), "pedidos": [q for q, _ in CASES]},
        schema,
    )
    expected = [action for _, action in CASES]
    matches = [a == b for a, b in zip(result["actions"], expected, strict=True)]
    print(provider, agent.observed_model, sum(matches), "/", len(expected), matches)
    if not all(matches):
        raise SystemExit(1)


if __name__ == "__main__":
    import sys

    real(sys.argv[1])
