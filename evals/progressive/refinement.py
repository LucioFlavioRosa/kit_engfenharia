"""Ensaio 27.7–27.9. Sem --live, não abre CLIs. Só usa o conjunto sintético fixado."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "gates"), str(ROOT)]
from quality_gates import benchmark, cross_review, history_metrics, typed_review
from quality_gates.review_cli import CLI
from quality_gates.reviewers import selection

from evals.progressive import compare, defects

DIRECTIONS = (("codex", "claude"), ("claude", "codex"))
SUITES = ("pilot", "development", "multi", "reserve", "all", "price")


def dataset(suite):
    pilot = compare.pilot_cases()
    multi = compare.v2.read(compare.DB / "multi.json")
    benchmark.validate(pilot + multi)
    pairs = {
        compare.v2._pair(c)
        for c in pilot
        + compare.v2.load_cases()
        + compare.v2.read(compare.v21.DB / "fresh_cases.json")
    }
    for c in multi:
        if (
            not c["id"].startswith("multi-")
            or not c["id"][6:].isdigit()
            or c["sample"] not in ("development", "reserve")
            or len(c["expected"]) not in (0, 2, 3)
            or compare.v2._pair(c) in pairs
        ):
            raise ValueError("Amostra nova inválida ou repetida.")
        pairs.add(compare.v2._pair(c))
    if suite == "price":
        # Uma mudança real de implementação e um controle, com as mesmas entradas.
        price = next(c for c in multi if c["id"] == "multi-06")
        before = "def price(n):\n    return n * 3"
        spec = "price(7) retorna 21 e price(9) retorna 27. Todo preço é o triplo da quantidade."
        samples = [
            dict(
                price,
                id="price-" + str(i),
                before=before,
                spec=spec,
                after=f"def price(n):\n    return {n} * n",
                expected=[dict(price["expected"][0], line=2, end_line=2)]
                if i == 1
                else [],
            )
            for i, n in enumerate((2, 3), 1)
        ]
        benchmark.validate(samples)
        return samples
    return {
        "pilot": pilot,
        "all": pilot + multi,
        "multi": multi,
        "development": [c for c in multi if c["sample"] == "development"],
        "reserve": [c for c in multi if c["sample"] == "reserve"],
    }[suite]


def classify(c):
    diff, _, source = cross_review._inputs(
        benchmark._diff(c), c["spec"], c.get("gates", [])
    )
    choices = selection.plan(
        (), compare.v2.NAMES, critical=True, source=source, diff=diff
    )
    eligible = selection.conditional(choices, source, diff, (), True, None)
    protected = any(
        choice.reason is None
        and choice.module.id
        in ("security", "contracts", "architecture", "data_integrity")
        for choice in choices
    )
    group = (
        "eligible"
        if eligible
        else "protected"
        if protected or any(e["critical"] for e in c["expected"])
        else c.get("group", "other")
    )
    return group, sum(choice.reason is None for choice in choices)


def plan(cases, rounds, retry):
    groups = [classify(c) for c in cases]
    # Generalista e especialistas no auto + segunda leitura generalista independente.
    passes = sum(count + 1 for _, count in groups)
    return {
        "cases": len(cases),
        "defects": sum(len(c["expected"]) for c in cases),
        "controls": sum(not c["expected"] for c in cases),
        "groups": dict(Counter(g for g, _ in groups)),
        "estimate_per_direction_per_round": {
            "reviewer_calls": passes,
            "if_one_judge_and_probe_per_review": 3 * passes,
            "note": "Estimativa com reuso. O número de achados, as comparações semânticas e as falhas variam.",
        },
        "rounds": rounds,
        "protocol": 4,
        "retry_format": retry,
        "versions": compare.v2.versions(cases, protocol=4),
        "modes": list(compare.FULL),
        "selection": compare.PROGRESSIVE_VERSION,
        "scoring": defects.scores.SCORING_VERSION,
        "targets": compare.TARGETS,
    }


class Budget:
    """Reserva a tentativa antes de abrir o processo. Mesmo teto ao retomar."""

    def __init__(self, path, limit):
        self.path = path
        self.limit = limit
        self.number = 0

    def reserve(self):
        # Criação exclusiva impede reaproveitar uma autorização após interrupção.
        while self.number < self.limit:
            self.number += 1
            number = self.number
            try:
                self.path.joinpath(f"attempt-{number}").touch(exist_ok=False)
                return
            except FileExistsError:
                continue
        raise ValueError(
            "Teto de chamadas atingido. Os casos salvos podem ser retomados."
        )


class Capped(CLI):
    def __call__(self, *args):
        self.budget.reserve()
        return super().__call__(*args)


def atomic(path, record):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def price_input(n):
    return typed_review.inputs(
        {
            "scope": "call",
            "function": "price",
            "arguments": [{"kind": "number", "value": str(n)}],
            "stub": [],
        }
    )


def run_direction(cases, folder, reviewer, judge, budget, retry, rates):
    if budget:
        folder.mkdir(parents=True, exist_ok=True)
    clients = {}
    for p in (reviewer, judge):
        if budget:
            cli = Capped(
                provider=p, model=None, timeout=180, protocol=4, retry_format=retry
            )
            cli.budget = budget
            clients[p] = cli
    pairs = []
    groups = defaultdict(list)
    physical = []
    multi = 0
    for i, case in enumerate(cases):
        path = folder / (case["id"] + ".json")
        row = (
            compare.v2.read(path)
            if path.exists()
            else {
                p: {
                    "provider": p,
                    "model": None,
                    "responses": {},
                    "pipeline": 4,
                    "retry_format": retry,
                }
                for p in clients
            }
        )
        if set(row) != {reviewer, judge} or any(
            r.get("pipeline") != 4 or r.get("retry_format") != retry
            for r in row.values()
        ):
            raise ValueError("Captura ausente ou de outro protocolo.")
        try:
            current = compare.comparison(case, row, reviewer, judge, clients or None)
        finally:
            if budget:
                atomic(path, row)
        for p, record in row.items():
            for response in record["responses"].values():
                physical.append(
                    {
                        "provider": p,
                        "tokens": response["tokens"],
                        "model": response["model"] or "unknown",
                    }
                )
                if p == judge and case["id"] == "price-1":
                    answer = response["answer"]
                    try:
                        if (
                            typed_review.observed(answer, price_input(7))["actual"]
                            == "14"
                            and typed_review.observed(answer, price_input(9))["actual"]
                            == "18"
                        ):
                            multi += 1
                    except typed_review.Invalid:
                        pass
        groups[classify(case)[0]].append(i)
        groups[case.get("sample", "pilot")].append(i)
        pairs.append(current)
    total = defects.summarize(cases, pairs, rates)
    if any(
        not total[m]["providers_by_role"].get(r)
        for m in compare.FULL
        for r in ("general", "judge", "probe")
    ):
        raise ValueError(
            "Ensaio sem os três papéis. Preserve as capturas para inspeção."
        )
    return {
        "total": total,
        "distinct_responses": history_metrics.usage(physical, rates),
        "price_multi_value_observations": multi,
        "groups": {
            name: defects.summarize(
                [cases[i] for i in indexes], [pairs[i] for i in indexes], rates
            )
            for name, indexes in groups.items()
        },
    }


def execute(args):
    cases = dataset(args.suite)
    info = plan(cases, args.rounds, args.retry_format)
    if not (args.live or args.replay):
        return {"plan": info, "calls": 0}
    folder = args.work
    marker = folder / "manifest.json"
    if args.live:
        compare.preflight(True)
        folder.mkdir(parents=True, exist_ok=True)
        if not marker.exists():
            if any(folder.iterdir()):
                raise ValueError("Use uma pasta vazia para o ensaio.")
            compare.v2.write(marker, info)
    if compare.v2.read(marker) != info:
        raise ValueError(
            "Conjunto, protocolo, modos ou parâmetros de retomada divergentes."
        )
    rates = compare.v2.read(args.rates) if args.rates else {}
    if not isinstance(rates, dict) or any(
        not isinstance(v, dict) for v in rates.values()
    ):
        raise ValueError("Tabela de preços inválida.")
    budget = Budget(folder, args.max_calls) if args.live else None
    started = time.monotonic()
    prior = len(list(folder.glob("attempt-*")))
    rounds = []
    for n in range(1, args.rounds + 1):
        current = {}
        for reviewer, judge in DIRECTIONS:
            key = reviewer + "_reviews_" + judge
            current[key] = run_direction(
                cases,
                folder / f"round-{n}" / key,
                reviewer,
                judge,
                budget,
                args.retry_format,
                rates,
            )
        rounds.append(current)
    attempts = len(list(folder.glob("attempt-*")))
    evidence = {}
    for mode in ("progressive", "progressive_dedup"):
        checks = [
            entry["total"][mode]["audit"]["meets_targets"]
            for r in rounds
            for entry in r.values()
        ]
        evidence[mode] = (
            "insufficient"
            if args.rounds < 2 or args.suite != "all"
            else ("manual_review" if all(checks) else "keep_disabled")
        )
    return {
        "source": "live" if budget else "replay",
        "plan": info,
        "attempts_total": attempts,
        "new_attempts": attempts - prior,
        "elapsed_this_invocation_ms": round(1000 * (time.monotonic() - started)),
        "runs": rounds,
        "variation": defects.variation(rounds),
        "evidence": evidence,
        "change_default": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", choices=SUITES, default="pilot")
    parser.add_argument("--rounds", type=int, choices=range(1, 11), default=1)
    parser.add_argument("--work", type=Path)
    parser.add_argument("--max-calls", type=int)
    parser.add_argument("--save", type=Path)
    parser.add_argument("--rates", type=Path)
    parser.add_argument("--retry-format", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--live", action="store_true")
    mode.add_argument("--replay", action="store_true")
    args = parser.parse_args()
    if args.live and not (args.max_calls and 0 < args.max_calls <= 100000):
        parser.error("--live exige --max-calls positivo para o ensaio inteiro.")
    if (args.live or args.replay) and (not args.work or not args.save):
        parser.error(
            "Use --work para as capturas privadas e --save para um resumo novo."
        )
    if args.save and (args.save.exists() or not args.save.parent.is_dir()):
        parser.error("Escolha uma saída nova em uma pasta existente.")
    result = execute(args)
    if args.save:
        compare.v2.write(args.save, result)
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        sys.exit(
            str(exc)
            if isinstance(exc, ValueError)
            else "Execução interrompida. Confira login, capturas e diretório."
        )
