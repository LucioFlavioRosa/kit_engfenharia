"""Classificação local sem echo de comandos, logs ou credenciais."""

from __future__ import annotations

ISSUES = {
    "unsupported_runner": (
        "configuração",
        "Comando sem integração de contagem.",
        "Configure JUnit antes de rodar a suíte.",
    ),
    "missing_report": (
        "configuração",
        "O executor não entregou o relatório desta rodada.",
        "Confira o adaptador e o destino do JUnit.",
    ),
    "parallel_collection": (
        "testes do projeto",
        "Os processos coletaram conjuntos diferentes de testes.",
        "Use identificadores determinísticos e confira a rodada em série.",
    ),
    "worker_interrupted": (
        "ambiente",
        "Um processo foi interrompido.",
        "Confira a memória e a disponibilidade do executor.",
    ),
    "collection_mismatch": (
        "testes do projeto",
        "A coleta difere da execução.",
        "Confira filtros e testes desmarcados.",
    ),
    "test_failures": (
        "testes do projeto",
        "Há testes com falha.",
        "Reproduza os casos listados e verifique se dependem da ordem ou dos recursos.",
    ),
    "unapproved_skips": (
        "testes do projeto",
        "Há pulos sem autorização.",
        "Confira dependências de teste e os motivos dos pulos.",
    ),
    "below_minimum": (
        "testes do projeto",
        "Foram executados menos testes que o mínimo.",
        "Confira seleção de testes, módulos e serviços.",
    ),
    "missing_suites": (
        "testes do projeto",
        "Uma suíte obrigatória não foi comprovada.",
        "Confira nomes e coleta dos módulos obrigatórios.",
    ),
    "unavailable": (
        "ambiente",
        "Execução indisponível.",
        "Confira o diagnóstico do Docker, da imagem e dos recursos.",
    ),
    "incomplete": (
        "configuração",
        "Evidência incompleta ou inválida.",
        "Confira a configuração e o relatório da execução.",
    ),
    "gate_failed": (
        "projeto",
        "Uma verificação obrigatória falhou.",
        "Confira as verificações reprovadas e suas orientações.",
    ),
    "browser": (
        "ambiente",
        "Validação de navegador incompleta.",
        "Confira o endereço local, o executor e os serviços de apoio.",
    ),
    "ci_scope": (
        "CI do projeto",
        "Os relatórios local e remoto divergem.",
        "Confira versão, revisão, base, testes e regras do mesmo escopo.",
    ),
    "missing_browser": (
        "ambiente",
        "O navegador solicitado não está instalado ou não foi localizado.",
        "Confira o canal configurado e as pastas de instalação.",
    ),
    "different": (
        "CI do projeto",
        "O CI referencia outra versão dos gates.",
        "Compare as versões com o responsável antes de atualizar o projeto.",
    ),
    "floating": (
        "CI do projeto",
        "O CI usa referência móvel.",
        "Confirme a versão efetiva no relatório do CI.",
    ),
}


def note(reason):
    owner, cause, action = ISSUES.get(reason, ISSUES["incomplete"])
    return {"reason": reason, "owner": owner, "cause": cause, "action": action}


def explain(counts, status, attempts=()):
    rows = []
    if attempts:
        rows.append({**note("parallel_collection"), "recovered": status == "passed"})
    if status != "passed":
        reason = (counts or {}).get("reason") if isinstance(counts, dict) else None
        rows.append(
            note(
                reason
                or (
                    "unavailable"
                    if status == "unavailable"
                    else "gate_failed"
                    if counts
                    else "incomplete"
                )
            )
        )
    return rows


def summary(checks, ci, browser):
    items = []
    for alias, info in checks.items():
        rows = info.get("diagnostics", explain(info.get("counts"), info.get("status")))
        version = ci.get(alias, {}).get("version_status")
        if ci.get(alias, {}).get("parity") == "different":
            rows = [*rows, note("ci_scope")]
        elif (
            version in ("different", "floating")
            and ci.get(alias, {}).get("parity") != "matched"
        ):
            rows = [*rows, note(version)]
        items.extend({"project": alias, **row} for row in rows)
    if browser["status"] not in ("passed", "not_requested") or browser.get("omitted"):
        items.append(
            note(
                "missing_browser"
                if browser.get("reason") == "missing_browser"
                else "browser"
            )
        )
    return items
