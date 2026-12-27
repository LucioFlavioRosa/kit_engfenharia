"""Gera o resumo local do PR. Só --publish pode alterar um comentário remoto."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from http.client import HTTPException
from pathlib import Path

from . import fixes
from .ai_review import read_ai_review
from .common import SetupError
from .history import _call
from .history_metrics import usage
from .pr_comments import added_lines
from .pr_hosts import GitHub, adapter, transport
from .redaction import sanitize

MARKER = "<!-- quality-gates:summary:v1 -->"
STATES = {"completed": "concluída", "skipped": "dispensada", "incomplete": "incompleta"}
RESULTS = {
    "resolved": "resolvido por teste",
    "pending": "pendente",
    "inconclusive": "inconclusivo",
}


def _safe(value):
    text = " ".join(sanitize(str(value)).split())
    return re.sub(r"[<>\x60@\[\]()*|!#\\~]", " ", text)[:230]


def _coverage(gates):
    for gate in gates:
        if gate["gate"] != "testes":
            continue
        for line in gate.get("evidence", []):
            match = re.match(
                r"^(?:Coverage\s*:?\s*|Total: \d+ linhas; sem cobertura: \d+; cobertura: )(\d+(?:\.\d+)?)%",
                line,
            )
            if match and float(match[1]) <= 100:
                return match[1] + "%"
    return "não informada"


def _modules(audit):
    decisions = {d["finding_id"]: d for d in audit.get("decisions", [])}
    lines = []
    owners = {}
    for entry in audit.get("reviewers", []):
        name = _safe(entry["id"])
        keys = entry["finding_ids"]
        for key in keys:
            if key in owners:
                raise ValueError("Origem repetida.")
            owners[key] = name
        confirmed = sum(
            decisions.get(k, {}).get("decision") == "confirmed" for k in keys
        )
        copies = sum(decisions.get(k, {}).get("route") == "duplicate" for k in keys)
        reason = (
            entry.get("reason")
            or ", ".join(entry.get("signals", []))
            or entry.get("selection", "")
        )
        lines.append(
            f"| {name} | {_safe(entry['status'])} {_safe(reason)} | {len(keys)} | {copies} | {confirmed} |"
        )
    if lines:
        lines = [
            "",
            "| Perfil | Estado e motivo | Originais | Cópias | Confirmados |",
            "|---|---|---:|---:|---:|",
            *lines,
        ]
    return owners, lines


def _confirmed(audit, review, decisions):
    final = [f for f in review.findings if f.decision == "confirmed"] if review else []
    if audit.get("status") in ("incomplete", "skipped") and review is not None:
        raise ValueError("Não publicar um parecer parcial.")
    if audit.get("status") == "completed" and (
        review is None
        or {f.finding_id for f in final}
        != {d["finding_id"] for d in decisions if d["decision"] == "confirmed"}
    ):
        raise ValueError("Confirmações incompatíveis.")
    return final


def _findings(audit, review):
    owners, lines = _modules(audit)
    decisions = audit.get("decisions", [])
    counts = Counter(d["decision"] for d in decisions)
    duplicates = sum(d.get("route") == "duplicate" for d in decisions)
    original = audit.get("original", {}).get("findings", [])
    final = _confirmed(audit, review, decisions)
    lines.extend(
        [
            "",
            "### Achados",
            f"Originais {len(original) if audit else '—'} · Cópias {duplicates} · Confirmados {len(final)} · Inconclusivos {counts['inconclusive']}",
        ]
    )
    for item in final[:20]:
        location = f"{item.file or 'sem arquivo'}:{item.line or '—'}"
        lines.append(
            f"- {owners.get(item.finding_id, '—')} · {_safe(item.severity)} · {_safe(location)} · {_safe(item.evidence)}"
        )
    if len(final) > 20:
        lines.append(f"Mais {len(final) - 20} achados no JSON da revisão.")
    lines.extend(_pending(audit, decisions))
    return lines


def _pending(audit, decisions):
    lines = []
    if audit.get("status") == "incomplete":
        lines.append("Revisão incompleta. O parecer parcial não autoriza aprovação.")
    for d in decisions:
        if d["decision"] == "inconclusive":
            lines.append(
                f"- Conferir {_safe(d['finding_id'])} · {_safe(d.get('reason', 'evidência insuficiente'))}"
            )
    if audit.get("unmatched_disputes"):
        lines.append(
            f"Divergências sem correspondência {len(audit['unmatched_disputes'])}."
        )
    if audit.get("judge_enabled") is False:
        lines.append("Judge desativado. Conferir os candidatos no JSON.")
    return lines


def _proof(data):
    lines = ["", "### Verificação de correções"]
    rows = fixes.checked(data)
    if not rows:
        lines.append("Nenhuma correção verificada neste relatório.")
    else:
        lines.append(
            f"Revisão anterior {_safe(data['fix_verification']['source_sha'][:12])}"
        )
    for key, row in rows.items():
        flag = " · declarado como resolvido" if row.get("declared") is True else ""
        lines.append(
            f"- {_safe(key)} · {_safe(row.get('file') or '—')} · {RESULTS[row['status']]}{flag}"
        )
    return lines


def _consumption(audit, rates):
    calls = [
        _call(
            {
                **c,
                "status": c.get("status", "completed"),
                "duration_ms": c.get("duration_ms", 0),
            }
        )
        for c in audit.get("calls", [])
    ]
    values = usage(calls, rates)
    missing = sum(
        not {"input_tokens", "output_tokens"} <= c["tokens"].keys() for c in calls
    )
    tokens = values["tokens"]
    cost = f"USD {values['usd']:.6f}" if values["usd"] is not None else "indisponível"
    return [
        "",
        "### Consumo da revisão",
        f"Tempo {_safe(audit.get('duration_ms', '—'))} ms · Chamadas {len(calls)} · Custo estimado {cost}",
        f"Tokens informados de entrada {tokens.get('input_tokens', '—')} e saída {tokens.get('output_tokens', '—')} · Chamadas com medição incompleta {missing}",
    ]


def render(data, rates):
    review = read_ai_review(data)
    audit = data.get("cross_review", {})
    state = (
        STATES[audit["status"]]
        if audit
        else ("parecer importado" if review else "sem revisão")
    )
    gates = data["gates"]
    lines = [
        MARKER,
        "## Kit de engenharia",
        f"Commit {_safe(data['head_sha'][:12])} · Saída dos gates {_safe(data['exit_code'])} · Cobertura das linhas alteradas {_coverage(gates)}",
        " · ".join(f"{_safe(g['gate'])} {_safe(g['status'])}" for g in gates)
        or "Sem gates registrados.",
        "",
        f"Estado · {state} · Risco {_safe(audit.get('risk', '—'))} · Autor {_safe(audit.get('author', '—'))} · Revisor {_safe(audit.get('reviewer', '—'))}",
    ]
    for key, field, title in (
        ("selection", "mode", "Seleção"),
        ("codegraph", "status", "CodeGraph"),
        ("semantic_dedup", "status", "Deduplicação semântica"),
    ):
        if key in audit:
            lines.append(f"{title} · {_safe(audit[key][field])}")
    if audit.get("reason"):
        lines.append("Motivo · " + _safe(audit["reason"]))
    if data.get("error") is not None:
        lines.append("Falha nos gates. Conferir o relatório de execução.")
    lines.extend(_findings(audit, review))
    if data.get("exit_code") != 0:
        lines.append(
            "Há pendências nos gates. Confira os diagnósticos antes da integração."
        )
    lines.extend(_proof(data))
    lines.extend(_consumption(audit, rates))
    if "duration_ms" in data.get("fix_verification", {}):
        lines.append(
            f"Verificação de correções · {_safe(data['fix_verification']['duration_ms'])} ms"
        )
    lines.extend(["", "Parecer consultivo. A decisão de integração cabe à equipe."])
    return sanitize("\n".join(lines))


def _github(host):
    actor = host.request("GET", "/user")["id"]
    if type(actor) is not int or actor < 1:
        raise ValueError("Identidade ausente.")
    root = host.root.removesuffix("/pulls") + "/issues"
    endpoint = host.pr.replace(host.root, root, 1) + "/comments"
    matches = []
    for page in range(1, 101):
        batch = host.request("GET", f"{endpoint}?per_page=100&page={page}")
        for comment in batch:
            if (comment.get("user") or {}).get("id") == actor and (
                comment.get("body") or ""
            ).startswith(MARKER):
                key = comment["id"]
                if type(key) is not int or key <= 0:
                    raise ValueError("Comentário inválido.")
                matches.append((f"{root}/comments/{key}", comment["body"]))
        if len(batch) < 100:
            return endpoint, matches
    raise ValueError("Paginação incompleta.")


def _action(host, body):
    github = isinstance(host, GitHub)
    if github:
        endpoint, matches = _github(host)
    else:
        endpoint = host.pr + "/threads?api-version=7.1"
        matches = [
            (t.url, t.body)
            for t in host.threads()
            if not t.file and t.body.startswith(MARKER)
        ]
    if len(matches) > 1:
        raise ValueError("Mais de um resumo do autor no PR.")
    if matches:
        endpoint, old = matches[0]
        if body == old:
            return None
        return "PATCH", endpoint, {"body" if github else "content": body}
    payload = (
        {"body": body}
        if github
        else {
            "status": "active",
            "comments": [
                {"parentCommentId": 0, "content": body, "commentType": "text"}
            ],
        }
    )
    return "POST", endpoint, payload


def publish(data, host, rates):
    if data.get("worktree_dirty") is not False or data.get("error") is not None:
        raise ValueError("Relatório inadequado para publicação.")
    target, head = host.commits()
    if data["head_sha"] != head:
        raise ValueError("Relatório de outro commit.")
    added = added_lines(data["base_sha"], target, head)
    review = read_ai_review(data)
    if review and any(
        f.decision == "confirmed" and f.line not in added.get(f.file, [])
        for f in review.findings
    ):
        raise ValueError("Achado fora da alteração.")
    body = render(data, rates)
    if not body.startswith(MARKER) or len(body) > 60000:
        raise ValueError("Resumo não publicável.")
    action = _action(host, body)
    if host.commits() != (target, head):
        raise ValueError("PR mudou durante a leitura.")
    if not action:
        return "unchanged"
    host.request(*action)
    return "created" if action[0] == "POST" else "updated"


def cli(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--rates", type=Path)
    parser.add_argument("--publish", action="store_true")
    parser.add_argument("--provider", choices=("github", "azure"))
    parser.add_argument("--repo")
    parser.add_argument("--pr", type=int)
    args = parser.parse_args(argv)
    try:
        data = json.loads(args.report.read_text(encoding="utf-8"))
        rates = json.loads(args.rates.read_text(encoding="utf-8")) if args.rates else {}
        if args.publish:
            if not all((args.repo, args.provider, args.pr)) or args.output:
                raise ValueError("Use --provider, --repo e --pr para publicar.")
            host = adapter(args.provider, args.repo, args.pr, transport(args.provider))
            print(publish(data, host, rates))
        elif any(v is not None for v in (args.repo, args.provider, args.pr)):
            raise ValueError("Informe --publish somente após conferir a prévia.")
        else:
            body = render(data, rates)
            if args.output:
                with args.output.open("x", encoding="utf-8") as f:
                    f.write(body)
            else:
                print(body)
        return 0
    except (
        OSError,
        HTTPException,
        SetupError,
        ValueError,
        KeyError,
        AttributeError,
        TypeError,
        RecursionError,
    ) as exc:
        print(
            f"Confira relatório, destino, permissões e tarifas ({type(exc).__name__}).",
            file=sys.stderr,
        )
        return 2
