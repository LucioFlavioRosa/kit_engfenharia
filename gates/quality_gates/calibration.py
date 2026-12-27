"""Relatório local e comparação offline de capturas reservadas. Sem chamadas a modelos."""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from . import benchmark, history
from .benchmark_metrics import score
from .common import SetupError
from .history_metrics import FIELDS, summarize


def fmt(value, pattern):
    return format(value, pattern) if value is not None else "—"


def table_row(name, v):
    ratios = [fmt(v[k], ".1%") + f" ({v[k + '_n']})" for k in FIELDS]
    cells = [
        name,
        str(v["reviews"]),
        str(v["completed"]),
        str(v["confirmed"]),
        f"{v['responses']}/{v['published']} · {fmt(v['response'], '.1%')}",
        *ratios,
        fmt(v["median_ms"], ".0f"),
        fmt(v["usd"], ".6f"),
    ]
    return "| " + " | ".join(cells) + " |"


def markdown(summary, days):
    total = summary["total"]
    lines = [
        f"# Revisões dos últimos {days} dias",
        summary.get("period", ""),
        f"{total['completed']} concluídas, {total['incomplete']} incompletas, {total['skipped']} dispensadas.",
        f"{total['calls']} chamadas, {total['unpriced']} sem estimativa de custo.",
        "",
        (
            "Respostas por conversa publicada. Cada percentual entre votos usa o n indicado. "
            "A mediana usa revisões concluídas. Custos por categoria e linguagem abrangem a revisão inteira e podem se sobrepor."
        ),
        "",
        "| Grupo | Revisões | Concluídas | Confirmados | Respostas | Útil | Falso positivo | Duplicado | Resolvido | Mediana ms | USD estimado |",
        "|" + "---|" * 11,
        table_row("Total", total),
    ]
    for field, label in (
        ("reviewer", "Revisor"),
        ("model", "Modelo"),
        ("author", "Autor"),
        ("risk", "Risco"),
        ("selection", "Seleção"),
        ("category", "Categoria"),
        ("language", "Linguagem"),
        ("version", "Versão"),
    ):
        for name, v in sorted(summary.get(field, {}).items()):
            lines.append(table_row(f"{label} · {name}", v))
    if summary.get("review_modules"):
        lines.extend([
            "", "## Módulos de revisão", "",
            "Achados de revisões concluídas. O consumo inclui apenas a geração de candidatos.",
            "", "| Módulo | Concluído | Incompleto | Dispensado | Não iniciado | Chamadas | Candidatos | Confirmados | Cópias |",
            "|" + "---|" * 9,
        ])
        for name, stats in sorted(summary["review_modules"].items()):
            fields = ("completed", "incomplete", "skipped", "not_run", "calls", "candidates", "confirmed", "duplicates")
            lines.append("| " + name + " | " + " | ".join(str(stats[k]) for k in fields) + " |")
    if summary["roles"]:
        lines.extend(
            [
                "",
                "## Chamadas por papel, provedor e modelo",
                "",
                "| Papel e modelo | Chamadas | Mediana ms | USD estimado |",
                "|---|---|---|---|",
            ]
        )
        for role, usage in sorted(summary["roles"].items()):
            lines.append(
                f"| {role} | {usage['calls']} | {usage['median_ms']:.0f} | {fmt(usage['usd'], '.6f')} |"
            )
    lines.extend(["", "## Calibração", ""])
    lines.extend("- " + s for s in summary["suggestions"] or ["Sem alerta pelos critérios atuais."])
    lines.append("\nValide propostas em casos reservados. Nenhuma política foi alterada.\n")
    return "\n".join(lines)


def critical(cases, runs):
    by_id = {row["id"]: row for row in runs}
    detected = set()
    for case in cases:
        confirmed = [f for f in by_id[case["id"]]["findings"] if f["decision"] == "confirmed"]
        for label in case["expected"]:
            if label["critical"] and score({**case, "expected": [label]}, confirmed)[0]:
                detected.add((case["id"], label["line"]))
    return detected


def compare(path, baseline, candidate):
    cases = json.loads(path.read_text(encoding="utf-8"))
    benchmark.validate(cases)
    selected = [c for c in cases if c["split"] == "holdout"]
    if not selected:
        raise ValueError("Sem casos reservados.")
    records = [benchmark.replay(p, selected) for p in (baseline, candidate)]
    before, after = [benchmark.summarize(selected, r["runs"]) for r in records]
    delta = benchmark.compare(after, before)
    old, new = [critical(selected, r["runs"]) for r in records]
    result = {
        "cases": len(selected),
        "baseline": before["overall"]["confirmed"],
        "candidate": after["overall"]["confirmed"],
        "delta": delta["confirmed"],
        "lost_critical": sorted(old - new),
        "versions": [
            {k: r.get(k) for k in ("reviewer", "judge", "prompts", "filter_version", "kit_version")}
            for r in records
        ],
    }
    result["regression"] = bool(old - new or result["delta"]["fp"] > 0 or result["delta"]["fn"] > 0)
    return result


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    ingest = sub.add_parser("import")
    ingest.add_argument("reports", type=Path, nargs="+")
    report = sub.add_parser("report")
    report.add_argument("--days", type=int, default=30)
    report.add_argument("--rates", type=Path)
    report.add_argument("--json", action="store_true")
    check = sub.add_parser("compare")
    for name in ("cases", "baseline", "candidate"):
        check.add_argument(name, type=Path)
    for cmd in (check, report):
        cmd.add_argument("--output", type=Path)
    return parser


def _report(args):
    if not 1 <= args.days <= 3650:
        raise ValueError("Janela inválida.")
    end = datetime.now(UTC)
    start = end - timedelta(days=args.days)
    rates = json.loads(args.rates.read_text(encoding="utf-8")) if args.rates else {}
    report = summarize(history.load(history.location(), start, end), rates)
    report["period"] = f"{start.isoformat()} até {end.isoformat()}"
    return json.dumps(report, ensure_ascii=False, indent=2) if args.json else markdown(report, args.days)


def cli(argv=None):
    args = _parser().parse_args(argv)
    try:
        if args.mode == "import":
            for path in args.reports:
                saved = history.save(history.location(), json.loads(path.read_text(encoding="utf-8")))
                print("Registrado." if saved else "Simulação ignorada.")
            return 0
        code = 0
        if args.mode == "compare":
            result = compare(args.cases, args.baseline, args.candidate)
            code = int(result["regression"])
            text = json.dumps(result, indent=2, ensure_ascii=False)
        else:
            text = _report(args)
        if args.output:
            with args.output.open("x", encoding="utf-8") as stream:
                print(text, file=stream)
        else:
            print(text)
        return code
    except (
        OSError,
        sqlite3.Error,
        ValueError,
        TypeError,
        AttributeError,
        KeyError,
        SetupError,
        OverflowError,
    ) as exc:
        print(f"Confira histórico, entradas e destino ({type(exc).__name__}).", file=sys.stderr)
        return 2


def main():
    raise SystemExit(cli())


if __name__ == "__main__":
    main()
