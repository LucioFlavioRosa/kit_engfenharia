"""Benchmark independente dos gates e das revisões do dia a dia."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from collections import Counter
from difflib import unified_diff
from pathlib import Path

from . import VERSION, cross_review, logic_review
from .benchmark_metrics import summarize
from .review_cli import CLI

SPLITS = ("development", "regression", "holdout")


def _diff(case: dict) -> str:
    """Permite arquivos auxiliares sem usar rótulos na construção do contexto."""
    if not case.get("files"):
        return _file_diff(case)
    return "\n".join(
        f"diff --git a/{item['file']} b/{item['file']}\n{_file_diff(item)}"
        for item in (case, *case["files"])
    )


def _file_diff(case: dict) -> str:
    return "\n".join(
        unified_diff(
            case["before"].splitlines(),
            case["after"].splitlines(),
            "a/" + case["file"],
            "b/" + case["file"],
            n=8,
            lineterm="",
        )
    )


def _check_label(label: dict, lines: list[int]) -> None:
    terms = label["terms"]
    if type(label["line"]) is not int or label["line"] not in lines or type(label["critical"]) is not bool:
        raise ValueError("Gabarito fora das linhas adicionadas ou criticidade inválida.")
    if (
        not isinstance(terms, list)
        or not terms
        or any(not isinstance(t, str) or not t.strip() for t in terms)
    ):
        raise ValueError("O gabarito exige termos de evidência.")


def validate(cases: list[dict]) -> None:
    """Recusa casos inválidos e sobreposição entre conjuntos antes de chamar os modelos."""
    if not isinstance(cases, list) or not cases:
        raise ValueError("Base vazia.")
    ids = set()
    seen = {}
    for case in cases:
        if any(
            not isinstance(case[k], str) or not case[k].strip()
            for k in ("id", "category", "spec", "file", "after", "before")
        ):
            raise ValueError("Campo de cenário ausente.")
        key = (case["before"].strip(), case["after"].strip())
        if (
            case["id"] in ids
            or case["split"] not in SPLITS
            or seen.setdefault(key, case["split"]) != case["split"]
        ):
            raise ValueError("ID repetido, conjunto inválido ou alteração compartilhada entre conjuntos.")
        ids.add(case["id"])
        files = [case["file"], *(f["file"] for f in case.get("files", []))]
        lines = logic_review._added_lines(_diff(case))
        if (
            len(set(files)) != len(files)
            or set(files) != set(lines)
            or not isinstance(case["expected"], list)
        ):
            raise ValueError("Falta alteração de texto ou gabarito.")
        labeled = set()
        spans = {}
        for index, item in enumerate(case["expected"]):
            path = item.get("file", case["file"])
            active = lines.get(path, [])
            _check_label(item, active)
            key = item.get("id", str(index))
            if not isinstance(key, str) or not key.strip() or key in labeled:
                raise ValueError("Identificador de defeito ausente ou repetido.")
            labeled.add(key)
            start = item["line"]
            end = item.get("end_line", start)
            if type(end) is not int or not start <= end <= max(active):
                raise ValueError("Intervalo inválido.")
            for line in range(start, end + 1):
                if line not in active:
                    raise ValueError("Intervalo fora da alteração.")
                if (other := spans.get((path, line))) and any(
                    not label.get("id") or not label.get("rule")
                    for label in (other, item)
                ):
                    raise ValueError("Use id e regra por defeito na mesma linha.")
                spans[path, line] = item


def evaluate(case: dict, reviewer: str, judge: str, reviewer_model: str, judge_model: str) -> dict:
    """Encaminha apenas o diff e a especificação ao fluxo de revisão."""
    audit = {"reviewer": reviewer, "calls": [], "counts": Counter(), "decisions": []}
    row = {"id": case["id"], "calls": audit["calls"]}
    try:
        cross_review.review_diff(
            _diff(case),
            case["spec"],
            audit,
            CLI(provider=reviewer, model=reviewer_model, timeout=180),
            CLI(provider=judge, model=judge_model, timeout=180),
            gates=case.get("gates", []),
        )
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError) as exc:
        return {**row, "status": "incomplete", "error": type(exc).__name__}
    decisions = {d["finding_id"]: d for d in audit["decisions"]}
    findings = [{**f, **decisions[f["finding_id"]]} for f in audit["original"]["findings"]]
    return {**row, "status": "completed", "findings": findings}


def digest(value: object) -> str:
    """Identifica o conteúdo, ignorando diferenças de indentação do JSON."""
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def versions(*, legacy=False, protocol=3) -> dict:
    """Identifica instruções e contratos de resposta de cada etapa."""
    if not legacy and protocol == 4:
        from . import typed_review

        return {
            "reviewer": digest([cross_review.PROMPT + typed_review.REVIEW, cross_review.SCHEMA]),
            "judge": digest([typed_review.JUDGE, typed_review.VERDICT]),
            "probe": digest([typed_review.PROBE, typed_review.BLIND]),
        }
    if not legacy and protocol == 3:
        return {
            "reviewer": digest([cross_review.PROMPT, cross_review.SCHEMA]),
            "judge": digest([logic_review.CASE_JUDGE, logic_review.CASE_VERDICT]),
            "probe": digest([logic_review.CASE_PROBE, logic_review.CASE_BLIND]),
        }
    return {
        "reviewer": digest([cross_review.PROMPT, cross_review.SCHEMA]),
        "judge": digest([logic_review.JUDGE_V1 if legacy else logic_review.JUDGE, logic_review.VERDICT]),
        "probe": digest(logic_review.PROBE_V1 if legacy else logic_review.PROBE),
    }


def collect(
    cases: list[dict],
    reviewer: str,
    judge: str,
    reviewer_model: str,
    judge_model: str,
    *,
    resume: Path | None = None,
) -> dict:
    """Executa casos selecionados, sem substituir falhas por respostas simuladas."""
    for provider, model in ((reviewer, reviewer_model), (judge, judge_model)):
        if provider not in cross_review.OTHER or not model:
            raise ValueError("Informe provedor e modelo para ambos os papéis.")
        cross_review.Policy(**{provider + "_model": model})
    record = {
        "schema_version": 1,
        "kit_version": VERSION,
        "filter_version": cross_review.POLICY_VERSION,
        "source": "live",
        "dataset": digest(cases),
        "split": cases[0]["split"],
        "prompts": versions(),
        "reviewer": {"provider": reviewer, "model": reviewer_model},
        "judge": {"provider": judge, "model": judge_model},
    }
    previous = {}
    if resume:
        saved = replay(resume, cases)
        if any(saved.get(key) != value for key, value in record.items()):
            raise ValueError("A retomada exige os mesmos modelos, kit, filtros, prompts e casos.")
        summarize(cases, saved["runs"])
        previous = {row["id"]: row for row in saved["runs"]}
    rows = []
    for case in cases:
        prior = previous.get(case["id"])
        if prior and prior["status"] == "completed":
            rows.append(prior)
            continue
        row = evaluate(case, reviewer, judge, reviewer_model, judge_model)
        if prior:
            row["attempts"] = [*prior.pop("attempts", []), prior]
        rows.append(row)
        print(case["id"], row["status"], flush=True)
    return {**record, "runs": rows}


def compare(current: dict, previous: dict) -> dict:
    """Calcula diferenças absolutas apenas se as duas amostras forem completas."""
    if current["failed"] or previous["failed"] or current["by_case"].keys() != previous["by_case"].keys():
        raise ValueError("Comparação exige duas execuções completas dos mesmos cenários.")
    delta = {}
    for stage, scores in current["overall"].items():
        before = previous["overall"][stage]
        delta[stage] = {
            k: None if value is None or before[k] is None else value - before[k]
            for k, value in scores.items()
        }
    return delta


def _read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def replay(path: Path, cases: list[dict]) -> dict:
    """Recalcula a partir dos achados capturados, ignorando métricas antigas."""
    data = _read(path)
    if data["schema_version"] != 1 or data["source"] != "live":
        raise ValueError("Somente capturas v1 de execução real podem ser reproduzidas.")
    if data["dataset"] != digest(cases) or data["split"] != cases[0]["split"]:
        raise ValueError("O conjunto ou o gabarito é diferente do usado na captura.")
    for role in ("reviewer", "judge"):
        if not data[role]["model"] or not data["prompts"][role]:
            raise ValueError("Falta identificação de modelo ou prompt.")
    return {key: value for key, value in data.items() if key not in ("summary", "delta", "mode", "baseline")}


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["run"])
    parser.add_argument("--cases", type=Path, default=Path("benchmarks/cases.json"))
    parser.add_argument("--split", choices=SPLITS, default="holdout")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--live", action="store_true", help="consulta os CLIs e consome a cota dos modelos")
    mode.add_argument("--replay", type=Path, default=Path("benchmarks/reference.json"))
    for role in ("reviewer", "judge"):
        parser.add_argument("--" + role, choices=sorted(cross_review.OTHER))
        parser.add_argument("--" + role + "-model")
    parser.add_argument("--resume", type=Path, help="com --live, repete só os casos incompletos")
    parser.add_argument("--baseline", type=Path, help="captura anterior para comparação")
    parser.add_argument("--output", type=Path, help="novo arquivo JSON, sem sobrescrever")
    return parser


def _obtain(args: argparse.Namespace, selected: list[dict]) -> dict:
    roles = (args.reviewer, args.judge, args.reviewer_model, args.judge_model)
    if args.live:
        if not args.output:
            raise ValueError("Use --output para preservar os resultados.")
        return collect(selected, *roles, resume=args.resume)
    else:
        if any(roles) or args.resume:
            raise ValueError("Escolha de modelo exige --live.")
        return replay(args.replay, selected)


def _report(args: argparse.Namespace) -> dict:
    cases = _read(args.cases)
    validate(cases)
    selected = [case for case in cases if case["split"] == args.split]
    if not selected:
        raise ValueError("Conjunto sem cenários.")
    if args.output and args.output.exists():
        raise FileExistsError(args.output)
    previous = replay(args.baseline, selected) if args.baseline else None
    if previous:
        baseline = summarize(selected, previous["runs"])
        if baseline["failed"]:
            raise ValueError("Referência de comparação incompleta.")
    record = _obtain(args, selected)
    record["mode"] = "live" if args.live else "replay"
    summary = summarize(selected, record["runs"])
    record["summary"] = summary
    if previous and not summary["failed"]:
        record["delta"] = compare(summary, baseline)
        record["baseline"] = digest(previous)
    return record


def _display(report: dict) -> None:
    summary = report["summary"]
    print(
        f"{report['mode']} | {report['split']} | {summary['evaluated']}/{len(report['runs'])} casos completos"
    )
    for role in ("reviewer", "judge"):
        print(role, report[role]["provider"], report[role]["model"], "prompt", report["prompts"][role][:12])
    print("categoria      etapa           TP  FP  FN  críticos perdidos   precisão   recall      F1")
    for category, values in {"TOTAL": summary["overall"], **summary["by_category"]}.items():
        for stage, m in values.items():
            nums = " ".join(f"{m[k]:3d}" for k in ("tp", "fp", "fn", "critical_missed"))
            pct = " ".join(
                f"{m[k]:8.1%}" if m[k] is not None else "       —" for k in ("precision", "recall", "f1")
            )
            print(f"{category:14} {stage:14} {nums}              {pct}")
    print("Decisões:", json.dumps(summary["decisions"], ensure_ascii=False))
    print("Rotas:", json.dumps(summary["routes"], ensure_ascii=False))
    print("Mediana (ms):", summary["median_case_ms"])
    for role, usage in summary["usage"].items():
        print(
            role,
            usage["calls"],
            "chamadas,",
            usage["duration_ms"],
            "ms,",
            usage["tokens"] or "sem tokens informados",
        )
    if summary["failed"]:
        print("Incompletos:", ", ".join(summary["failed"]))
    if "delta" in report:
        print("Diferenças em confirmados:", json.dumps(report["delta"]["confirmed"]))


def cli(argv: list[str] | None = None) -> int:
    """Offline por padrão. Nunca chama revisores a partir dos gates."""
    args = _parser().parse_args(argv)
    try:
        report = _report(args)
        _display(report)
        if args.output:
            with args.output.open("x", encoding="utf-8") as dest:
                json.dump(report, dest, ensure_ascii=False, indent=2, allow_nan=False)
                dest.write("\n")
    except (ValueError, KeyError, TypeError, OSError, AttributeError) as exc:
        print("Benchmark interrompido:", exc)
        return 2
    return 2 if report["summary"]["failed"] else 0


def main() -> None:
    """Ponto de entrada do comando quality-benchmark."""
    raise SystemExit(cli())


if __name__ == "__main__":
    main()
