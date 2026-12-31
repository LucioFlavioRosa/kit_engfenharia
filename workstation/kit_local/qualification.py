"""Homologação anterior à adoção. Executa testes conhecidos, sem conceder aprovação de gates."""

from __future__ import annotations

import hashlib
import json
import re
import time
from collections import Counter
from pathlib import Path
from uuid import uuid4

from quality_gates.suite_evidence import evidence

from . import contracts, images, maintenance, plans, probes, projects, validation
from .core import Blocked, contained, name, workspace
from .platform_check import docker


def sources(entries):
    roots = {}
    for spec in entries:
        key, sep, location = spec.partition("=")
        root = Path(location).resolve()
        if (
            not sep
            or not location
            or name(key) in roots
            or root in roots.values()
            or not (root / ".git").exists()
        ):
            raise Blocked("Use apelidos únicos e cópias Git locais distintas.")
        roots[key] = root
    if not roots:
        raise Blocked("Indique pelo menos um repositório local.")
    return dict(sorted(roots.items()))


def recipe(root):
    if contained(root, "package.json").is_file():
        mode = "pnpm" if contained(root, "pnpm-lock.yaml").is_file() else "npm"
        files, _ = images.inputs(root, mode)
        scripts = json.loads(images.read(root, "package.json")).get("scripts", {})
        if scripts.get("test") not in ("vitest run", "vitest"):
            raise Blocked("Revise o comando de teste do front antes de adotar.")
        steps = []
        if scripts.get("lint") == "tsc --noEmit":
            steps.append("npm run lint")
        if scripts.get("build") in ("vite build", "tsc -b && vite build"):
            steps.append("npm run build")
        steps.append(
            "./node_modules/.bin/vitest run --reporter=junit --outputFile=/out/tests.xml --maxWorkers=2 --minWorkers=1"
        )
        install = (
            "npm ci --ignore-scripts --no-fund --no-audit"
            if mode == "npm"
            else "npm install --ignore-scripts -g pnpm@10.34.11 && pnpm install --ignore-scripts --frozen-lockfile --config.node-linker=hoisted"
        )
        return (
            mode,
            files,
            "FROM node:22-slim\nWORKDIR /work\nCOPY . ./\nRUN " + install + "\n",
            " && ".join(steps),
        )
    for filename in (
        "requirements-dev.txt",
        "requirements.txt",
        "requirements-prod.txt",
    ):
        if not contained(root, filename).is_file():
            continue
        if filename == "requirements-dev.txt":
            files, _ = images.inputs(root, "python")
            flags = "--require-hashes --no-deps"
        else:
            text = images.read(root, filename).decode("utf-8-sig")
            rows = [
                s for line in text.splitlines() if (s := line.partition("#")[0].strip())
            ]
            if not rows or any(
                not re.fullmatch(
                    r"[a-zA-Z0-9_.-]+(?:\[[\w,.-]+\])?(?:==|>=)\d[\w.]*", s
                )
                for s in rows
            ):
                raise Blocked("Dependências sem versão ou origem incompatível.")
            files = {filename: "\n".join(rows).encode()}
            flags = ""
        return (
            filename,
            files,
            f"FROM python:3.12-slim\nWORKDIR /work\nCOPY {filename} ./\nRUN python -m pip install --no-cache-dir --only-binary=:all: {flags} -r {filename}\n",
            "python -m pytest -q --junitxml=/out/tests.xml",
        )
    raise Blocked("Não há receita de testes independente para este projeto.")


def skip_kind(reason):
    lower = reason.lower()
    for category, pattern in (
        ("database", r"postgres|banco|database|_pg_teste"),
        ("fixture", r"fixture|arquivo|planilha|xlsx"),
        ("dependency", r"install|instalad|import|ortools|package|módulo"),
        ("platform", r"windows|linux|macos"),
    ):
        if re.search(pattern, lower):
            return category
    return "other"


def inspect(roots):
    info = {}
    recipes = {}
    for alias, root in roots.items():
        projects.check_credentials(root)
        state = projects.describe(root)
        if state["dirty"]:
            raise Blocked("A homologação de referência requer cópias Git limpas.")
        spec = contracts.policy(root)
        routes = contracts.discover(root)
        ci = plans.inspect_ci(root)
        row = {
            "commit": state["commit"],
            "ci": ci,
            "ci_parity": "unproven",
            "browser": probes.browser_state(root),
            "contract_gets": len(routes or {}),
            "policy": bool(spec),
            "configured": contained(root, "quality-gates.toml").is_file(),
        }
        try:
            recipes[alias] = recipe(root)
            row["recipe"] = recipes[alias][0]
        except Blocked as exc:
            row["issue"] = str(exc)
        info[alias] = row
    return info, recipes


def build(recipe):
    _, files, dockerfile, _ = recipe
    with workspace("baseline-") as tmp:
        for filename, data in files.items():
            (tmp / filename).write_bytes(data)
        (tmp / "Dockerfile").write_text(dockerfile, encoding="utf-8")
        result = docker(
            ["build", "-q", str(tmp)],
            timeout=1200,
            reason="Falha ao preparar a imagem de homologação. Confira versões e acesso ao registro.",
        )
        image = result.stdout.strip().splitlines()[-1]
        if not re.fullmatch("sha256:[a-f0-9]{64}", image):
            raise Blocked("Identidade da imagem indisponível.")
        return image


def execute(root, image, command, options):
    with workspace("baseline-") as tmp:
        project = tmp / "project"
        validation.snapshot(root, project)
        out = tmp / "out"
        out.mkdir()
        container = "kit-baseline-" + uuid4().hex
        try:
            process = docker(
                [
                    "run",
                    "--name",
                    container,
                    "--rm",
                    "--network",
                    "none",
                    "--cap-drop",
                    "ALL",
                    "--security-opt",
                    "no-new-privileges",
                    "--cpus",
                    "2",
                    "--memory",
                    "3g",
                    "--pids-limit",
                    "384",
                    "-e",
                    "CI=true",
                    "-v",
                    str(project) + ":/src:ro",
                    "-v",
                    str(out) + ":/out",
                    image,
                    "sh",
                    "-ec",
                    "cp -R /src/. /work/ && " + command,
                ],
                timeout=1800,
                check=False,
            )
        finally:
            docker(["rm", "-f", container], check=False)
        report = evidence(out / "tests.xml", options)
        return {
            "status": "passed"
            if process.returncode == 0 and report["complete"]
            else "failed",
            "image_id": image,
            "exit": process.returncode,
            "skipped_by_reason": dict(
                Counter(skip_kind(s["reason"]) for s in report["skips"])
            ),
            "pending": ["adoption"]
            if not (root / "quality-gates.toml").is_file()
            else [],
            "tests": {
                k: v for k, v in report.items() if k not in ("failures", "skips")
            },
        }


def run(args):
    if (
        (args.client and args.repos)
        or (args.trust and not args.apply)
        or args.allow_ai
        or args.input
        or args.workspace
        or args.project
        or args.root
        or args.host
        or args.image
        or args.no_index
    ):
        raise Blocked(
            "Use o cadastro completo ou uma lista de cópias aprovadas, sem substituir os controles."
        )
    if args.client:
        env = projects.select(args.client)
        roots = dict(sorted(projects.verified(env).items()))
        for root in roots.values():
            maintenance.compatible(root, env, "prepare")
    else:
        roots = sources(args.repos)
    info, recipes = inspect(roots)
    plan = plans.generate(roots)
    signature = hashlib.sha256(
        json.dumps({"projects": info, "plan": plan}, sort_keys=True).encode()
    ).hexdigest()
    result = {
        "scope": "repository_tests",
        "pending": ["environment", "quality_gates", "ci_parity"]
        + (
            ["browser"]
            if any(r["browser"] != "not_detected" for r in info.values())
            else []
        ),
        "projects": info,
        "plan_id": signature,
        "verified": False,
        "message": "Ensaios isolados dos repositórios. A aprovação do ambiente exige kit prepare e as políticas do projeto.",
    }
    if not args.apply:
        return result
    if not args.trust:
        raise Blocked(
            "Confira a prévia, os scripts e dependências antes de autorizar a homologação com --apply --trust."
        )
    if len(recipes) != len(roots):
        return {**result, "state": "bloqueado", "decision": "incomplete"}
    built = {alias: build(recipe) for alias, recipe in recipes.items()}
    for alias, root in roots.items():
        start = time.monotonic()
        row = info[alias]
        row.update(
            execute(root, built[alias], recipes[alias][3], plan["projects"][alias])
        )
        row["seconds"] = round(time.monotonic() - start, 2)
        if (
            projects.describe(root)["dirty"]
            or projects.describe(root)["commit"] != row["commit"]
        ):
            raise Blocked("A cópia mudou durante a homologação.")
    ok = all(s["status"] == "passed" for s in info.values())
    return {
        **result,
        "ok": ok,
        "suite_decision": "passed" if ok else "failed",
        "decision": "incomplete" if ok else "failed",
        "state": "parcial" if ok else "bloqueado",
    }
