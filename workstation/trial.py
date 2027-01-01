"""Ensaio opt-in com links. Usa a CLI instalada, não prepara perfis nem executa reparos externos."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
import time
from pathlib import Path
from uuid import uuid4

CHECKS = (
    "tests",
    "negative_controls",
    "diagnostics",
    "preservation",
    "autonomy",
    "regressions",
    "portal",
    "second_project",
    "platforms",
    "holdout",
)
MATRIX = {
    "portal": "full",
    "alternative": "full",
    "capex": "diagnostic",
    "holdout": "independent",
}


def decision(sha, proof):
    """Validação documental. Não cria tags nem substitui a aprovação do responsável."""
    import re

    missing = []
    for key in CHECKS:
        item = proof.get(key)
        if not (
            isinstance(item, dict)
            and item.get("commit") == sha
            and item.get("passed") is True
            and re.fullmatch("[a-f0-9]{64}", str(item.get("digest", "")))
        ):
            missing.append(key)
    if not re.fullmatch("[0-9a-f]{40}", sha):
        missing.append("commit")
    return {"commit": sha, "missing": missing, "eligible_for_review": not missing}


def metrics(rows):
    samples = {}
    for row in rows:
        key = (
            row["platform"],
            row["caller"],
            row["sha"],
            row.get("project", row["case"]),
            row.get("activity", "tests"),
            row.get("cohort", "links"),
        )
        if row["eligible"]:
            samples.setdefault(key, row)
    ok = sum(
        r["verified"]
        and r.get("preserved", False)
        and not r["interventions"]
        and r.get("cohort", "links") == "links"
        for r in samples.values()
    )
    return {
        "autonomous": ok,
        "eligible": len(samples),
        "percent": round(100 * ok / len(samples), 2) if samples else None,
    }


def activity_metrics(rows):
    """A primeira atividade não pode virar sucesso por causa de uma repetição."""
    first = {}
    for r in rows:
        if r.get("eligible"):
            first.setdefault(
                tuple(
                    r.get(k)
                    for k in (
                        "platform",
                        "caller",
                        "sha",
                        "project",
                        "activity",
                        "cohort",
                    )
                ),
                r,
            )
    stats = {}
    for row in first.values():
        kind = row.get("activity", "tests")
        counter = stats.setdefault(
            kind, {"attempted": 0, "successful": 0, "homologated": 0, "assisted": 0}
        )
        preserved = row.get("preserved") is True
        assisted = bool(row.get("interventions")) or row.get("cohort") != "links"
        decision = row.get("decisions", {})
        success = (
            row.get("can_work", decision.get("can_work")) is True
            if kind in {"open", "edit", "resume", "sync", "start"}
            else decision.get("contribution") == "passed"
            if kind == "contribution"
            else row.get("verified") is True
        )
        counter["attempted"] += 1
        counter["assisted"] += int(assisted)
        counter["successful"] += int(preserved and success and not assisted)
        counter["homologated"] += int(preserved and row.get("verified") is True)
    return stats


def cohort_metrics(rows):
    first = {}
    for row in rows:
        first.setdefault(
            (
                row["project"],
                row["activity"],
                row["platform"],
                row["caller"],
                row["sha"],
            ),
            row,
        )
    out = {}
    for sample in first.values():
        label = sample["cohort"]
        stats = out.setdefault(
            label, {"presented": 0, "eligible": 0, "approved": 0, "requests": 0}
        )
        stats["presented"] += 1
        stats["eligible"] += int(sample["eligible"])
        stats["approved"] += int(sample["verified"] and sample.get("preserved", False))
        stats["requests"] += sample.get("requests", 0)
    return out


def run(args):
    root = args.output.resolve()
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    source = Path(__file__).resolve().parents[1]
    sha = subprocess.check_output(
        ["git", "-C", str(source), "rev-parse", "HEAD"], text=True
    ).strip()
    if subprocess.check_output(["git", "-C", str(source), "status", "--porcelain"]):
        raise SystemExit("A revisão do kit exige checkout limpo.")
    # Confirmar os arquivos empacotados do executável fora do PYTHONPATH.
    check = """from importlib.metadata import distribution
from pathlib import Path
import sys,hashlib,json
source=Path(sys.argv[1])
digest=hashlib.sha256()
from runpy import run_path
bundle=run_path(str(source/"gates"/"quality_gates"/"adoption"/"data.py"))["bundle"]
extra={"quality_gates/adoption/"+str(k).replace(chr(92),"/"):v for k,v in bundle()}
for pkg,part,directory in [('kit-consultoria','workstation','kit_local'),('quality-gates','gates','quality_gates')]:
    d=distribution(pkg)
    for entry in sorted(d.files,key=str):
        if entry.parts[0]!=directory or '__pycache__' in entry.parts: continue
        file=source/part/str(entry)
        expected=extra.get(entry.as_posix(),file.read_bytes() if file.is_file() else None)
        if expected is None or Path(d.locate_file(entry)).read_bytes()!=expected:
            sys.exit('Conteúdo instalado divergente da revisão.')
        digest.update(entry.as_posix().encode()+hashlib.sha256(expected).digest())
print(digest.hexdigest())"""
    content = subprocess.check_output(
        [sys.executable, "-I", "-c", check, str(source)], text=True
    ).strip()
    env = {**os.environ, "CODEGRAPH_TELEMETRY": "0"}
    client = "trial-" + uuid4().hex[:10]
    start = time.monotonic()
    row = {
        "sha": sha,
        "installation": content,
        "case": args.case,
        "project": hashlib.sha256(
            json.dumps(
                sorted(s.strip().rstrip("/").removesuffix(".git") for s in args.links)
            ).encode()
        ).hexdigest(),
        "activity": "tests",
        "cohort": "assisted"
        if args.interventions
        else "profile"
        if args.read_route
        else args.cohort,
        "criteria": list(CHECKS),
        "cache": "fresh_checkout_existing_docker_cache",
        "mode": "authorized_recipe" if args.read_route else "disposable",
        "platform": platform.system(),
        "caller": env.get("KIT_CALLER", "standalone"),
        "eligible": MATRIX[args.case] in ("full", "independent"),
        "verified": False,
        "interventions": args.interventions,
    }

    def call(label, *cmd):
        p = subprocess.run(
            [sys.executable, "-I", "-m", "kit_local.cli", *cmd, "--json"],
            stdout=subprocess.PIPE,
            env=env,
            check=False,
        )
        data = json.loads(p.stdout)
        (root / (label + ".json")).write_bytes(p.stdout)
        return p.returncode, data

    def save():
        row.update(seconds=round(time.monotonic() - start, 2))
        (root / "summary.json").write_text(
            json.dumps(
                {
                    **row,
                    "metrics": metrics([row]),
                    "cohorts": cohort_metrics([row]),
                    "activities": activity_metrics([row]),
                },
                indent=2,
            ),
            encoding="utf-8",
        )

    def inventory():
        result = {}
        for kind, argv in {
            "images": ["image", "ls"],
            "networks": ["network", "ls"],
            "containers": ["ps", "-a"],
            "volumes": ["volume", "ls"],
            "dangling": ["image", "ls", "--filter", "dangling=true"],
        }.items():
            ids = subprocess.check_output(["docker", *argv, "-q"], text=True).split()
            result[kind] = sorted(
                hashlib.sha256(i.encode()).hexdigest() for i in set(ids)
            )
        return result

    save()
    before = inventory()
    try:
        code, data = call(
            "connect",
            "connect",
            *args.links,
            "--client",
            client,
            "--root",
            str(root / "clones"),
            "--apply",
        )
        if code:
            return False
        row["revisions"] = {k: v["commit"] for k, v in data["projects"].items()}
        row["client"] = client
        call("doctor", "doctor", "--client", client)
        prepare = [
            "prepare",
            "--client",
            client,
            "--auto-plan",
            "--build-images",
            "--provision",
        ]
        if args.read_route:
            prepare.extend(["--project-stack", "--access-profile", args.access_profile])
            for path in args.read_route:
                prepare.extend(["--read-route", path])
            for column in args.required_column:
                prepare.extend(["--required-column", column])
        code, preview = call("preview", *prepare)
        row["preview_viable"] = preview.get("viable")
        row["requests"] = len(preview.get("requests", []))
        row["plan_id"] = preview.get("plan_id")
        row["causes"] = sorted(
            {p["code"] for p in preview.get("discovery", {}).get("blockers", [])}
        )
        save()
        row["channels"] = {}
        for channel in ("standalone", "claude", "codex"):
            env["KIT_CALLER"] = channel
            rc, check_plan = call("preview-" + channel, *prepare)
            row["channels"][channel] = (
                not rc
                and bool(row["plan_id"])
                and check_plan.get("plan_id") == row["plan_id"]
            )
        env["KIT_CALLER"] = row["caller"]
        if (
            code
            or not all(row["channels"].values())
            or not row["plan_id"]
            or not (
                preview.get("viable") is True
                or "available"
                in preview.get("levels", {}).get("repositories", {}).values()
            )
            or not args.execute
        ):
            return False
        authorized = [*prepare, "--apply", "--trust", "--approved-plan", row["plan_id"]]
        code, actual = call("outcome", *authorized)
        row["decisions"] = actual.get("decisions", {})
        row["requests"] = len(actual.get("requests", []))
        row["first_exit"] = code
        row["first_decision"] = actual.get("status", "blocked")
        row["verified"] = (
            code == 0
            and actual.get("verified") is True
            and bool(row["plan_id"])
            and row["plan_id"] == actual.get("plan_id")
        )
        row["pending"] = actual.get("readiness", {}).get("pending", [])
        save()
        if args.repeat:
            code, second_plan = call("preview-repeat", *prepare)
            row["same_plan"] = not code and second_plan.get("plan_id") == row["plan_id"]
            if not row["same_plan"]:
                return False
        if args.repeat and (row["verified"] or args.repeat_blocked):
            code, again = call("repeat", *authorized)
            row["repeat_decisions"] = again.get("decisions", {})
            row["repeated"] = (
                not code
                and again.get("verified") is True
                and again.get("plan_id") == row["plan_id"]
            )
        return row["verified"] and row.get("repeated", True)
    finally:
        after = inventory()
        row["inventory"] = {
            k: {
                "added": len(set(after[k]) - set(v)),
                "removed": len(set(v) - set(after[k])),
            }
            for k, v in before.items()
        }
        row["preserved"] = all(
            not v["removed"] and (k == "images" or not v["added"])
            for k, v in row["inventory"].items()
        )
        save()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=MATRIX, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--execute", action="store_true", help="Autoriza receitas e scripts revisados"
    )
    parser.add_argument("--repeat", action="store_true")
    parser.add_argument("--repeat-blocked", action="store_true")
    parser.add_argument(
        "--cohort",
        choices=("links", "profile", "assisted", "unsupported"),
        default="links",
    )
    parser.add_argument("--read-route", action="append", default=[])
    parser.add_argument("--required-column", action="append", default=[])
    parser.add_argument(
        "--access-profile", choices=("anonymous", "simulated"), default="anonymous"
    )
    parser.add_argument("--interventions", type=int, default=0)
    parser.add_argument("links", nargs="+")
    args = parser.parse_args()
    ok = run(args)
    summary = json.loads((args.output / "summary.json").read_bytes())
    print(json.dumps(summary, indent=2))
    sys.exit(0 if ok and summary["preserved"] else 2)
