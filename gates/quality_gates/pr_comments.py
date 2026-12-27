"""Planeja comentários, publica confirmados ou coleta respostas sem alterar o relatório original."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from dataclasses import replace
from datetime import UTC, datetime
from http.client import HTTPException
from pathlib import Path

from . import history
from .ai_review import AIReview, Feedback, read_ai_review
from .common import SetupError, git
from .logic_review import _added_lines, _diff
from .pr_hosts import Thread, adapter, transport
from .regression import reproduced_ids

MARK = re.compile(r"<!-- quality-comments:v1 ([a-f0-9]{64}) ([a-f0-9]{64}) -->")
FLAGS = {
    "util": "useful",
    "falso_positivo": "false_positive",
    "duplicado": "duplicate",
    "resolvido": "addressed",
}


def digest(*values):
    return hashlib.sha256(json.dumps(values, ensure_ascii=True).encode()).hexdigest()


def signature(item):
    return digest(item.category, item.evidence.strip())


def render(item):
    data = item.to_dict()
    text = f"{data['severity']} · {data['category']}\n\n{data['evidence']}"
    if item.suggestion:
        text += "\n\nSugestão — " + data["suggestion"]
    text = text.replace("@", "＠").replace("<!--", "＜!--")
    fence = "`" * max(3, 1 + max(map(len, re.findall(r"`+", text)), default=0))
    return (
        f"**Kit de engenharia · Revisão confirmada**\n\n{fence}text\n{text}\n{fence}\n\n"
        "Responda nesta conversa com `/kit` e um ou mais campos com `sim` ou `nao`. "
        "Por exemplo, `/kit util=sim falso_positivo=nao duplicado=nao resolvido=sim`\n\n"
        f"<!-- quality-comments:v1 {digest(item.finding_id)} {signature(item)} -->"
    )


def parse_reply(body):
    parts = body.strip().split()
    if not parts or parts[0] != "/kit":
        return {}
    flags = {}
    for pair in parts[1:]:
        name, _, value = pair.partition("=")
        if name not in FLAGS or value not in ("sim", "nao") or FLAGS[name] in flags:
            return {}
        flags[FLAGS[name]] = value == "sim"
    return flags


def feedback(item, thread):
    values = item.to_dict().get("feedback", {})
    for reply in thread.replies:
        values.update(parse_reply(reply))
    return replace(item, feedback=Feedback(**values)) if values else item


def added_lines(base, target, head):
    if not all(re.fullmatch("[0-9a-f]{40}", sha) for sha in (base, target, head)):
        raise ValueError("SHAs inválidos.")
    if git("merge-base", target, head).strip() != base:
        raise ValueError("Base divergente. Gere outra revisão.")
    return _added_lines(_diff(base, head))


def validated(data, host):
    review = read_ai_review(data)
    if review is None or data.get("worktree_dirty") is not False or data.get("error") is not None:
        raise ValueError("Use uma revisão concluída sobre commits limpos.")
    if "cross_review" in data and data["cross_review"]["status"] != "completed":
        raise ValueError("Revisão incompleta.")
    target, head = host.commits()
    if data["head_sha"] != head:
        raise ValueError("O PR mudou. Gere outra revisão.")
    added = added_lines(data["base_sha"], target, head)
    for item in review.findings:
        if eligible(item) and item.line not in added.get(item.file, []):
            raise ValueError("Achado fora das linhas adicionadas.")
    return review, (target, head)


def eligible(item):
    return item.decision == "confirmed" and item.introduced_by_change is not False


def index(host):
    result = {}
    for thread in host.threads():
        match = MARK.fullmatch(thread.body.strip().split("\n")[-1])
        if not match:
            continue
        key, content = match.groups()
        if key in result:
            raise ValueError("Comentários repetidos para um identificador.")
        result[key] = (thread, content)
    return result


def match_content(item, existing) -> Thread | None:
    key = signature(item)
    same_line = [
        (t, content) for t, content in existing.values() if (t.file, t.line) == (item.file, item.line)
    ]
    matches = [t for t, content in same_line if content == key]
    if len(matches) > 1:
        raise ValueError("Vínculo ambíguo. Use --link.")
    if matches:
        return matches[0]
    if same_line:
        raise ValueError("Há outra conversa nessa linha. Use --link NOVO=ANTIGO ou NOVO=+.")
    if any(content == key and t.file == item.file and t.line is None for t, content in existing.values()):
        raise ValueError("Conversa desatualizada. Verifique a linha antes de usar NOVO=+.")
    return None


def locate(item, existing, links) -> Thread | None:
    key = digest(item.finding_id)
    if key in existing:
        thread = existing[key][0]
    elif links.get(item.finding_id) == "+":
        return None
    elif item.finding_id in links:
        old = digest(links[item.finding_id])
        if old not in existing:
            raise ValueError("Vínculo desconhecido.")
        thread = existing[old][0]
    else:
        thread = match_content(item, existing)
    if thread and (thread.file, thread.line) != (item.file, item.line):
        raise ValueError("A plataforma não acompanha mais a localização do achado.")
    return thread


def action(host, item, thread, head):
    body = render(item)
    if thread is None:
        return "POST", *host.create(item, body, head)
    if thread.body.strip() == body:
        return None
    return "PATCH", *host.update(thread, body)


def prepare(mode, host, item, thread, head):
    if mode == "feedback":
        return (feedback(item, thread), "read", None) if thread else (item, "missing", None)
    change = action(host, item, thread, head)
    return item, change[0] if change else "unchanged", change


def sync(data, host, mode, links=None, *, reproduced_only=False):
    if mode not in ("feedback", "plan", "publish"):
        raise ValueError("Modo inválido.")
    review, commits = validated(data, host)
    if reproduced_only and mode == "feedback":
        raise ValueError("Colete o feedback sem filtrar por reprodução.")
    allowed = reproduced_ids(data) if reproduced_only else None
    existing = index(host)
    items, actions, pending, keys = _prepare_batch(
        review, existing, links or {}, mode, host, commits[1], allowed
    )
    result = AIReview(findings=tuple(items)).to_dict()
    tracked = mode != "plan" and data.get("cross_review", {}).get("run_id")
    if mode == "publish":
        _publish(host, commits, pending, keys, tracked)
    meta = {"mode": mode, "actions": actions}
    if tracked:
        meta.update(threads=keys, observed_at=datetime.now(UTC).isoformat())
    return {**data, "ai_review": result, "pr_comments": meta}


def _publish(host, commits, pending, keys, tracked):
    for key, change in pending:
        if host.commits() != commits:
            raise ValueError("O PR mudou durante a publicação.")
        response = host.request(*change)
        if tracked and change[0] == "POST":
            keys[key] = digest(host.created_url(response))


def _prepare_batch(review, existing, links, mode, host, head, allowed):
    pending = []
    items = []
    keys = {}
    actions = {}
    eligible_ids = {item.finding_id for item in review.findings if eligible(item)}
    if not links.keys() <= eligible_ids:
        raise ValueError("Achado ausente no relatório.")
    for item in review.findings:
        if not eligible(item) or (allowed is not None and item.finding_id not in allowed):
            items.append(item)
            continue
        thread = locate(item, existing, links)
        if thread and digest(thread.url) in keys.values():
            raise ValueError("Dois achados apontam para a mesma conversa.")
        if thread:
            keys[item.finding_id] = digest(thread.url)
        item, status, change = prepare(mode, host, item, thread, head)
        items.append(item)
        actions[item.finding_id] = status
        if change:
            pending.append((item.finding_id, change))
    return items, actions, pending, keys


def cli(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["summary"]:
        from . import pr_summary

        return pr_summary.cli(argv[1:])
    parser = argparse.ArgumentParser(description=__doc__, epilog="Use quality-comments summary --help para consolidar o PR.")
    parser.add_argument("mode", choices=("plan", "publish", "feedback"))
    parser.add_argument("report", type=Path)
    parser.add_argument("--provider", choices=("github", "azure"), required=True)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--pr", type=int, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument(
        "--reproduced-only", action="store_true", help="publicar apenas regressões reproduzidas"
    )
    parser.add_argument("--link", action="append", default=[], metavar="NOVO=ANTIGO")
    args = parser.parse_args(argv)
    try:
        if args.mode == "feedback" and not args.output:
            raise ValueError("Informe --output para salvar uma cópia.")
        if args.output and args.output.exists():
            raise ValueError("Escolha uma saída nova.")
        data = json.loads(args.report.read_text(encoding="utf-8"))
        host = adapter(args.provider, args.repo, args.pr, transport(args.provider))
        links = dict(pair.split("=", 1) for pair in args.link)
        result = sync(data, host, args.mode, links, reproduced_only=args.reproduced_only)
        if args.output:
            with args.output.open("x", encoding="utf-8") as out:
                json.dump(result, out, ensure_ascii=False, indent=2)
        if args.mode != "plan":
            history.automatic(result)
        print(json.dumps(result["pr_comments"], ensure_ascii=False))
        return 0
    except (OSError, TypeError, KeyError, AttributeError, HTTPException, SetupError, json.JSONDecodeError):
        print("Confira o relatório, histórico Git, acesso e resposta da plataforma.", file=sys.stderr)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
    return 2


def main():
    raise SystemExit(cli())


if __name__ == "__main__":
    main()
