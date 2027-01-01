"""Interpretação de prontidão compartilhada pela CLI e pela sonda Docker."""

import unicodedata


def _word(value):
    return "".join(
        ch
        for ch in unicodedata.normalize("NFD", str(value).casefold().strip())
        if not unicodedata.combining(ch)
    )


def health_signals(body):
    """Nunca retornar valores de negócio. Estado positivo explícito, com veto por falha."""
    fields = {
        "status",
        "ready",
        "health",
        "state",
        "ok",
        "healthy",
        "success",
        "readiness",
        "situacao",
        "estado",
        "saude",
        "pronto",
        "pronta",
        "saudavel",
        "sucesso",
        "disponivel",
    }
    positives = {
        "up",
        "ready",
        "healthy",
        "ok",
        "true",
        "success",
        "pass",
        "passed",
        "pronto",
        "pronta",
        "saudavel",
        "sucesso",
        "disponivel",
        "operacional",
    }
    out = {}
    if not isinstance(body, dict):
        return {"invalid": False}
    for raw, value in body.items():
        key = _word(raw)
        if key in fields:
            # Nomes equivalentes ou com caixa diferente não apagam uma recusa.
            out[key] = out.get(key, True) and _word(value) in positives
        elif (
            key
            in {"error", "erro", "errors", "missing", "pendentes", "pending", "erros"}
            and value
        ):
            out["failure"] = False
        elif key in {
            "checks",
            "components",
            "services",
            "verificacoes",
            "componentes",
            "servicos",
        }:
            if not isinstance(value, (dict, list)):
                out["invalid"] = False
                continue
            entries = value.values() if isinstance(value, dict) else value
            for entry in entries:
                if isinstance(entry, dict):
                    # Somente estados explícitos. Não guardar nomes dos componentes.
                    entries_ok = [
                        _word(v) in positives
                        for k, v in entry.items()
                        if _word(k) in fields
                    ]
                    if not entries_ok or not all(entries_ok):
                        out["component_failure"] = False
                elif _word(entry) not in positives:
                    out["component_failure"] = False
    return out
