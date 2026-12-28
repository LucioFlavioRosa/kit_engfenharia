"""Comparação pareada por versão do protocolo. Por padrão usa só arquivos locais."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "gates"), str(ROOT)]

from quality_gates import benchmark, executables
from quality_gates.review_cli import CLI
from quality_gates.reviewers.selection import PROGRESSIVE_VERSION

from evals.specialists import metrics, paired
from evals.v2 import compare as v2
from evals.v21 import compare as v21

DB = v2.DB / "progressive"
BASE = ("general", "auto", "progressive")
FULL = (*BASE, "twice", "progressive_dedup")
# Metas mínimas de economia. Nenhuma política é modificada por este programa.
TARGETS = {"calls": 0.30, "median_case_ms": 0.25, "duplicates": 0.70}


def audit(auto, candidate, critical):
    before, after = auto["confirmed"], candidate["confirmed"]
    a, b = set(before["hits"]), set(after["hits"])

    def values(row):
        return {
            "calls": row["usage"]["calls"],
            "median_case_ms": row["median_case_ms"],
            "duplicates": row["confirmed"]["duplicates"],
        }

    start, end = values(auto), values(candidate)
    savings = {k: (n - end[k]) / n if n else None for k, n in start.items()}
    precision = (
        before["precision"] is not None
        and after["precision"] is not None
        and after["precision"] >= before["precision"]
    )
    ok = all(
        savings[k] is not None and savings[k] >= minimum
        for k, minimum in TARGETS.items()
    )
    return {
        "gained": sorted(b - a),
        "lost": sorted(a - b),
        "lost_critical": sorted((a - b) & critical),
        "missed_critical": sorted(critical - b),
        "precision_preserved": precision,
        "savings": savings,
        "meets_targets": bool(ok and precision and not a - b and not critical - b),
    }


def comparison(case, records, reviewer, judge, live=None, *, modes=FULL):
    """Os papéis têm caches separados por provedor. Só a segunda passagem avança a ocorrência."""
    if set(records) != {reviewer, judge}:
        raise ValueError("Provedores divergentes.")
    for name, record in records.items():
        if record["provider"] != name or record.get("model") is not None:
            raise ValueError("Identidade de provedor ou modelo divergente.")
    results = {}
    for mode in modes:
        clients = {
            k: paired.PairedClient(row, live[k] if live else None)
            for k, row in records.items()
        }

        def run_once(clients=clients, mode=mode):
            return paired._run(
                case,
                clients[reviewer],
                (),
                judge=clients[judge],
                auto=() if mode in ("general", "twice") else v2.NAMES,
                progressive=mode in ("progressive", "progressive_dedup"),
                apply=mode == "progressive_dedup",
            )

        row = run_once()
        if mode == "twice":
            # Duas sessões sem o parecer da outra. Pontuar a união sem apagar duplicatas.
            second = run_once()
            row["calls"].extend(second["calls"])
            row["findings"].extend(second["findings"])
        for call in row["calls"]:
            expected = reviewer if call["role"] == "reviewer" else judge
            if call["provider"] != expected or call["status"] != "completed":
                raise ValueError("Papel divergente ou chamada incompleta.")
        results[mode] = row
    return results


def contributions(cases, rows, general):
    """Ganho sobre o geral e contribuição única têm denominadores diferentes."""
    result = {}
    all_hits = set()
    for name in ("general", *v2.NAMES):
        stats = v21.contribution(cases, rows, general, name)
        result[name] = stats
        all_hits.update(stats["confirmed_hits"])
    for name, stats in result.items():
        others = {
            hit
            for module, item in result.items()
            if module != name
            for hit in item["confirmed_hits"]
        }
        stats["unique"] = sorted(all_hits - others)
        invoked = {
            case["id"]
            for case, row in zip(cases, rows, strict=True)
            if any(c.get("reviewer_id") == name for c in row["calls"])
        }
        stats["calls"] = len(invoked)
        stats["missed_when_called"] = sorted(
            {c["id"] for c in cases if c["expected"] and c["id"] in invoked}
            - set(stats["confirmed_hits"])
        )
        stats["shared"] = sorted(set(stats["confirmed_hits"]) & others)
    return {name: result[name] for name in v2.NAMES}


def summarize(cases, pairs, protocol, modes):
    if any(len(c["expected"]) > 1 for c in cases):
        raise ValueError(
            "Use a pontuação por defeito em evals/progressive/refinement.py."
        )
    positives = {c["id"] for c in cases if c["expected"]}
    critical = {
        c["id"] for c in cases if c["expected"] and c["expected"][0]["critical"]
    }
    result = {"cases": len(cases), "positives": len(positives), "protocol": protocol}
    for mode in modes:
        rows = [pair[mode] for pair in pairs]
        if [r["id"] for r in rows] != [c["id"] for c in cases] or any(
            r["status"] != "completed" for r in rows
        ):
            raise ValueError("Amostra incompleta ou fora de ordem.")
        report = v2._statistics(cases, rows, {})
        providers = {}
        for row in rows:
            for call in row["calls"]:
                counts = providers.setdefault(
                    call.get("reviewer_id") or call["role"], {}
                )
                provider = call["provider"]
                counts[provider] = counts.get(provider, 0) + 1
        report["providers_by_role"] = providers
        report["inconclusive"] = sum(
            f["decision"] == "inconclusive" for r in rows for f in r["findings"]
        )
        if mode not in ("general", "twice"):
            report["specialists"] = contributions(cases, rows, result["general"])
            for name, stats in report["specialists"].items():
                stats.update(report["by_role"][name])
        if mode != "general":
            report["vs_general"] = v2._delta(result["general"], report)["confirmed"]
        if mode.startswith("progressive"):
            report["audit"] = audit(result["auto"], report, critical)
        result[mode] = report
    return result


def replay(cases, records):
    metrics.validate(cases, records)
    provider = records[cases[0]["id"]]["provider"]
    pairs = [
        comparison(
            case, {provider: records[case["id"]]}, provider, provider, modes=BASE
        )
        for case in cases
    ]
    return summarize(cases, pairs, metrics.pipeline(records), BASE)


def historical():
    """Reproduz 100 + 12. As 27 entradas da reserva aparecem apenas uma vez."""
    known, fresh, old = v21.inputs()
    data = v2.read(v21.DB / "paired.json")
    if data["versions"] != v21.versions(known + fresh, old):
        raise ValueError("Referência v2.1 incompatível.")
    if set(data["responses"]) != {c["id"] for c in known + fresh}:
        raise ValueError("Amostra pareada incompleta.")
    result = {}
    for group in ("regression", "development"):
        cases = [c for c in v2.load_cases() if c["split"] == group]
        capture = v2.read(v2.DB / "v2" / (group + ".json"))
        if capture["versions"] != v2.versions(cases, legacy=True):
            raise ValueError("Referência histórica incompatível.")
        result[group] = replay(cases, capture["records"])
    for group, cases in (("holdout", known), ("fresh", fresh)):
        records = {
            c["id"]: v21.record_for(c["id"], old, data["responses"][c["id"]])
            for c in cases
        }
        result[group] = replay(cases, records)
    return result


def pilot_cases():
    cases = v2.read(DB / "cases.json")
    known = v2.load_cases() + v2.read(v21.DB / "fresh_cases.json")
    benchmark.validate(known + cases)
    pairs = {v2._pair(c) for c in known}
    for case in cases:
        if (
            v2._pair(case) in pairs
            or case["category"] not in v2.NAMES
            or len(case["expected"]) > 1
            or case["split"] != "holdout"
            or not case["id"].startswith("pilot-")
            or not case["id"][6:].isdigit()
        ):
            raise ValueError("Caso novo inválido ou repetido.")
        pairs.add(v2._pair(case))
    return cases


def manifest(cases, reviewer, judge):
    return {
        "reviewer": reviewer,
        "judge": judge,
        "progressive": PROGRESSIVE_VERSION,
        "versions": v2.versions(cases),
        "modes": list(FULL),
    }


def pilot(cases, capture, reviewer, judge):
    if capture["manifest"] != manifest(cases, reviewer, judge):
        raise ValueError("Captura de outro ensaio.")
    records = capture["records"]
    if set(records) != {c["id"] for c in cases}:
        raise ValueError("Amostra incompleta.")
    if any(r.get("pipeline") != 3 for row in records.values() for r in row.values()):
        raise ValueError("Protocolo incompatível.")
    pairs = [comparison(c, records[c["id"]], reviewer, judge) for c in cases]
    return {**summarize(cases, pairs, 3, FULL), "reviewer": reviewer, "judge": judge}


def collect(cases, folder, reviewer, judge):
    """Grava apenas dados do laboratório. Cada caso pode ser retomado por papel e ocorrência."""
    folder.mkdir(parents=True, exist_ok=True)
    info = manifest(cases, reviewer, judge)
    marker = folder / "manifest.json"
    if not marker.exists():
        if any(folder.iterdir()):
            raise ValueError("Diretório de trabalho sem manifesto.")
        v2.write(marker, info)
    if v2.read(marker) != info:
        raise ValueError("Retomada incompatível.")
    clients = {p: CLI(provider=p, model=None, timeout=180) for p in (reviewer, judge)}
    records = {}
    for case in cases:
        path = folder / (case["id"] + ".json")
        row = (
            v2.read(path)
            if path.exists()
            else {
                p: {"provider": p, "model": None, "responses": {}, "pipeline": 3}
                for p in clients
            }
        )
        if any(r.get("pipeline") != 3 for r in row.values()):
            raise ValueError("Captura de outro protocolo.")
        try:
            comparison(case, row, reviewer, judge, clients)
        finally:
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(row, ensure_ascii=False), encoding="utf-8")
            tmp.replace(path)
        records[case["id"]] = row
        if sys.stderr.isatty():
            print(case["id"], reviewer, judge, "ok", file=sys.stderr, flush=True)
    return {"manifest": info, "records": records}


def preflight(cross):
    """Não inicia uma medição paga quando o outro CLI não pode assumir o papel."""
    for provider in ("claude", "codex") if cross else ("codex",):
        path = executables.locate(provider)
        if not path or executables.missing_flags(path, provider) != []:
            raise ValueError(f"{provider} ausente ou incompatível. Confira o doctor.")
        args = (
            ["login", "status"] if provider == "codex" else ["auth", "status", "--json"]
        )
        with tempfile.TemporaryDirectory() as folder:
            state = subprocess.run(
                [path, *args],
                capture_output=True,
                stdin=subprocess.DEVNULL,
                cwd=folder,
                timeout=15,
                check=False,
            )
        if state.returncode or (
            provider == "claude"
            and json.loads(state.stdout).get("loggedIn") is not True
        ):
            raise ValueError(f"{provider} sem login. Autentique e repita o ensaio.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", choices=("cross", "codex"))
    parser.add_argument("--work", type=Path)
    parser.add_argument("--save", type=Path)
    parser.add_argument("--history", action="store_true")
    args = parser.parse_args()
    if args.live and (
        not args.work or not args.save or args.save.exists() or args.history
    ):
        parser.error("Use --live com --work e --save novo, sem --history.")
    if not args.live and (args.work or args.save):
        parser.error("--work e --save exigem --live.")
    cases = pilot_cases()
    result = {}
    if args.live:
        preflight(args.live == "cross")
        directions = (
            (("codex", "claude"), ("claude", "codex"))
            if args.live == "cross"
            else (("codex", "codex"),)
        )
        for reviewer, judge in directions:
            key = reviewer + "_reviews_" + judge
            cap = collect(cases, args.work / key, reviewer, judge)
            result[key] = pilot(cases, cap, reviewer, judge)
            if args.live == "cross":
                calls = result[key]["auto"]["by_role"]
                if any(not calls[r]["calls"] for r in ("general", "judge", "probe")):
                    raise ValueError("Sem prova das chamadas dos três papéis.")
        v2.write(args.save, result)
    else:
        result = historical()
        if not args.history:
            result["pilot"] = pilot(cases, v2.read(DB / "codex.json"), "codex", "codex")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.SubprocessError) as exc:
        sys.exit(
            f"Ensaio interrompido ({type(exc).__name__}). Confira os CLIs e retome com a mesma pasta."
        )
    except ValueError as exc:
        sys.exit(f"Ensaio inválido. {exc}")
