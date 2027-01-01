"""Homologação anterior à adoção. Executa testes conhecidos, sem conceder aprovação de gates."""

from __future__ import annotations

import hashlib
import json
import re
import time
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from uuid import uuid4

from quality_gates.suite_evidence import evidence

from . import (
    contracts,
    discovery,
    images,
    integration,
    maintenance,
    own_stack,
    plans,
    probes,
    projects,
    resources,
    sandbox,
    validation,
)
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


def runtime_image(root, technology):
    """Fixar a família declarada. O ensaio deriva uma imagem de testes sem executar o Dockerfile."""
    if technology == "python":
        pattern = r"3\.(?:11|12|13|14)"
        source = ".python-version"
        fallback = "3.12"
    else:
        pattern = r"(?:18|20|22|24)"
        source = ".nvmrc"
        fallback = "22"
    versions = set()
    pin = discovery.text(root, source).strip()
    if pin:
        match = re.fullmatch("v?(" + pattern + r")(?:\.\d+){0,2}", pin)
        if not match:
            raise Blocked("Confirme a versão local exigida em " + source + ".")
        versions.add(match[1])
    for tag in re.findall(
        r"(?im)^\s*FROM\s+" + technology + r":(\S+)", discovery.text(root, "Dockerfile")
    ):
        match = re.fullmatch(
            "(" + pattern + r")(?:\.\d+){0,2}(?:-[a-zA-Z0-9.-]+)?", tag
        )
        if not match:
            raise Blocked("Confirme o runtime versionado do Dockerfile.")
        versions.add(match[1])
    if len(versions) > 1:
        raise Blocked("Versões locais divergentes. Confirme o perfil de testes.")
    version = next(iter(versions), fallback)
    if technology == "python":
        import tomllib

        from packaging.specifiers import InvalidSpecifier, SpecifierSet

        project = tomllib.loads(discovery.text(root, "pyproject.toml")).get(
            "project", {}
        )
        required = project.get("requires-python", "")
        try:
            if not isinstance(required, str) or (
                required and not SpecifierSet(required).contains(version + ".0")
            ):
                raise Blocked(
                    "Versão do Python incompatível com o manifesto. Confirme a imagem de testes."
                )
        except InvalidSpecifier as exc:
            raise Blocked("Confira o requisito de Python no manifesto.") from exc
    return technology + ":" + version + "-slim"


def recipe(root):
    root = probes.browser_root(root)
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
        # Vitest 4 removeu minWorkers. Conferir o lockfile, nunca interpolar a versão no shell.
        if mode == "npm":
            version = (
                json.loads(files["package-lock.json"])["packages"]
                .get("node_modules/vitest", {})
                .get("version", "")
            )
            legacy = bool(re.match(r"^[123]\.", str(version)))
        else:
            majors = set(
                re.findall(rb"(?m)^  ['\"]?vitest@(\d+)\.", files["pnpm-lock.yaml"])
            )
            legacy = bool(majors) and majors <= {b"1", b"2", b"3"}
        steps.append(
            "./node_modules/.bin/vitest run --reporter=junit --outputFile=/out/tests.xml --maxWorkers=2"
            + (" --minWorkers=1" if legacy else "")
        )
        install = (
            "npm ci --ignore-scripts --no-fund --no-audit"
            if mode == "npm"
            else "npm install --ignore-scripts -g pnpm@10.34.11 && pnpm install --ignore-scripts --frozen-lockfile --config.node-linker=hoisted"
        )
        return (
            mode,
            files,
            f"FROM {runtime_image(root, 'node')}\nWORKDIR /work\nCOPY . ./\nRUN "
            + install
            + "\n",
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
            f"FROM {runtime_image(root, 'python')}\nWORKDIR /work\nCOPY {filename} ./\nRUN python -m pip install --no-cache-dir --only-binary=:all: {flags} -r {filename}\n",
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
        try:
            spec = contracts.policy(root)
            routes = contracts.discover(root)
            ci = plans.inspect_ci(root)
        except Blocked as e:
            info[alias] = {
                "commit": state["commit"],
                "browser": "unverified",
                "issue": str(e),
            }
            continue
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
            row.update(discovery.metadata(root))
            recipes[alias] = recipe(root)
            row["recipe"] = recipes[alias][0]
            row["runtime_image"] = recipes[alias][2].splitlines()[0].split()[1]
        except (ValueError, OSError) as exc:
            row["issue"] = (
                str(exc) if isinstance(exc, Blocked) else "Manifesto inválido."
            )
        info[alias] = row
    return info, recipes


def build(recipe, label):
    _, files, dockerfile, _ = recipe
    with workspace("baseline-") as tmp:
        for filename, data in files.items():
            (tmp / filename).write_bytes(data)
        (tmp / "Dockerfile").write_text(dockerfile, encoding="utf-8")
        result = docker(
            [
                "build",
                "-q",
                "--label",
                label,
                "--tag",
                "kit-baseline:" + label.split("=")[1],
                str(tmp),
            ],
            timeout=1200,
            reason="Falha ao preparar a imagem de homologação. Confira versões e acesso ao registro.",
        )
        image = result.stdout.strip().splitlines()[-1]
        if not re.fullmatch("sha256:[a-f0-9]{64}", image):
            raise Blocked("Identidade da imagem indisponível.")
        return image


def execute(root, image, command, options, network="none", credentials=None):
    with workspace("baseline-") as tmp:
        project = tmp / "project"
        validation.snapshot(root, project, working_only=True)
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
                    network,
                    *[
                        arg
                        for k, v in (credentials or {}).items()
                        for arg in ("-e", f"{k}={v}")
                    ],
                    "--cap-drop",
                    "ALL",
                    "--security-opt",
                    "no-new-privileges",
                    "--cpus",
                    str(options.get("_cpu_limit", 2)),
                    "--memory",
                    "3g",
                    "--pids-limit",
                    "384",
                    "-e",
                    "CI=true",
                    "-v",
                    str(probes.browser_root(project)) + ":/src:ro",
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
        xml = contained(out, "tests.xml")
        if not xml.is_file() or xml.stat().st_size > 64 * 1024 * 1024:
            raise Blocked("Relatório de testes ausente ou fora do limite.")
        report = evidence(xml, options)
        if report["skipped"]:
            collection = sum(
                s.get("message") == "collection skipped"
                for s in ET.parse(out / "tests.xml").iter("skipped")
            )
            report.update(
                collection_skips=collection, case_skips=report["skipped"] - collection
            )
            if collection:
                report.update(complete=False, reason="collection_skipped")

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
    analysis = discovery.inspect(roots)
    plan = {"projects": {}}
    for alias, root in roots.items():
        try:
            plan["projects"][alias] = plans.generate({alias: root})["projects"][alias]
        except (ValueError, OSError) as exc:
            recipes.pop(alias, None)
            info[alias]["issue"] = (
                str(exc) if isinstance(exc, Blocked) else "Política inválida."
            )
    for alias in getattr(args, "excluded", ()):
        recipes.pop(alias, None)
    for problem in analysis["blockers"]:
        alias = problem["project"]
        if alias in info and (problem["operation"] in ("resolve", "build", "tests")):
            recipes.pop(alias, None)
            info[alias]["issue"] = problem["action"]
    plan["integrated"] = args.integrated
    plan["project_stack"] = getattr(args, "project_stack", False)
    plan["columns"] = own_stack.required_columns(getattr(args, "required_column", []))
    plan["reads"] = own_stack.reads(getattr(args, "read_route", []))
    plan["access_profile"] = getattr(args, "access_profile", "anonymous")
    if not analysis["order"]:
        recipes.clear()
    for alias in analysis["order"]:
        if any(
            dep not in recipes for dep in analysis["components"][alias]["dependencies"]
        ):
            recipes.pop(alias, None)
            info[alias]["issue"] = "Pré-requisito sem receita habilitada."

    signature = hashlib.sha256(
        json.dumps(
            {"projects": info, "plan": plan, "inventory": analysis["id"]},
            sort_keys=True,
        ).encode()
    ).hexdigest()
    result = {
        "scope": "repository_tests",
        "discovery": analysis,
        "viable": len(recipes) == len(roots),
        "mode": "integrated" if args.integrated else "offline",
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
    if args.integrated:
        result["dossier"] = own_stack.dossier(roots, analysis)
    if not args.apply:
        return result
    if getattr(args, "approved_plan", None) and args.approved_plan != signature:
        raise Blocked("A prévia expirou. Confira as revisões novamente.")
    if plan["project_stack"] and not (
        getattr(args, "approved_plan", None) or hasattr(args, "excluded")
    ):
        raise Blocked("Confirme o plano antes do ensaio da receita do projeto.")
    if not args.trust:
        raise Blocked(
            "Confira a prévia, os scripts e dependências antes de autorizar a homologação com --apply --trust."
        )
    for alias in analysis["order"] or sorted(roots):
        row = info[alias]
        root = roots[alias]
        if alias not in recipes or any(
            info[d].get("status") != "passed"
            for d in analysis["components"][alias]["dependencies"]
        ):
            row.update(status="blocked")
            continue
        start = time.monotonic()
        label = "io.kit.baseline=" + uuid4().hex
        try:
            row["resources"] = resources.measure(2, root)
            image = build(recipes[alias], label)
            row["architecture"] = sandbox.architecture(image)
            opts = plan["projects"][alias]
            services = analysis["components"][alias]["services"]
            versions = [
                item["image"]
                for item in services.values()
                if item["role"] == "postgres"
            ]
            pg = None
            if args.integrated:
                requested = opts.setdefault("services", [])
                if any(s not in integration.CATALOG for s in requested):
                    raise Blocked("Dependência de teste sem receita verificada.")
                for item in services.values():
                    if (
                        item["role"] in integration.CATALOG
                        and item["role"] not in requested
                    ):
                        requested.append(item["role"])
                # O manifesto revela o serviço mesmo sem Compose neste repositório.
                requested.extend(
                    s
                    for s in analysis["components"][alias].get("uses", {})
                    if s in integration.CATALOG and s not in requested
                )
                if len(versions) > 1:
                    raise Blocked("Escolher o banco de teste no contrato.")
                pg = versions[0] if versions else None
                if pg and not integration.postgres_image(pg):
                    raise Blocked("PostgreSQL sem versão aprovada.")
                for dep in requested:
                    ref = pg if dep == "postgres" and pg else integration.CATALOG[dep]
                    if docker(["image", "inspect", ref], check=False).returncode:
                        docker(["pull", ref], timeout=600)
                    row.setdefault("dependencies", {})[dep] = own_stack.verified_image(
                        ref
                    )
                row["services"] = requested
                if "postgres" in requested and "asyncpg" in analysis["components"][
                    alias
                ].get("uses", {}).get("postgres", []):
                    opts.setdefault("driver", "postgresql+asyncpg")
            with integration.isolated_services(
                opts if args.integrated else {}, 1, postgres=pg
            ) as (network, configs):
                row.update(
                    execute(
                        root,
                        image,
                        recipes[alias][3],
                        {**opts, "_cpu_limit": row["resources"]["cpu_limit"]},
                        network,
                        configs[0] if configs else {},
                    )
                )
        except (Blocked, OSError, ValueError) as e:
            row.update(
                status="unavailable",
                issue=str(e)
                if isinstance(e, Blocked)
                else "Confira recursos de teste.",
            )
        finally:
            owned = docker(
                ["image", "ls", "--no-trunc", "-q", "--filter", "label=" + label],
                check=False,
            )
            tag = "kit-baseline:" + label.split("=")[1]
            for identity in set(owned.stdout.split()):
                if (
                    re.fullmatch("sha256:[0-9a-f]{64}", identity)
                    and integration.resolve(tag) == identity
                ):
                    row["cleanup"] = (
                        "removed"
                        if not docker(["image", "rm", tag], check=False).returncode
                        else "retained"
                    )
        row["seconds"] = round(time.monotonic() - start, 2)
        if (
            projects.describe(root)["dirty"]
            or projects.describe(root)["commit"] != row["commit"]
        ):
            raise Blocked("A cópia mudou durante a homologação.")
    ok = suites = all(
        s["status"] == "passed" and s.get("cleanup") != "retained"
        for s in info.values()
    )
    # Prova complementar. Não altera a decisão das suítes nem concede aprovação.
    if plan["project_stack"]:
        try:
            if (
                not args.integrated
                or analysis["blockers"]
                or set(recipes) != set(roots)
                or getattr(args, "excluded", [])
            ):
                raise Blocked(
                    "Pilha com pré-requisito não verificado. Confira a ficha."
                )
            if any(
                projects.describe(root)["dirty"]
                or projects.describe(root)["commit"] != info[alias]["commit"]
                for alias, root in roots.items()
            ):
                raise Blocked("O checkout mudou. Refaça a prévia.")
            result["stack"] = own_stack.execute(
                roots,
                analysis,
                routes=plan["reads"],
                profile=plan["access_profile"],
                columns=plan["columns"],
            )
        except (Blocked, OSError) as e:
            result["stack"] = {
                "status": "blocked",
                "reason": str(e)
                if isinstance(e, Blocked)
                else "Conferir recursos locais.",
            }
        ok = ok and result["stack"]["status"] == "passed"
    return {
        **result,
        "ok": ok,
        "suite_decision": "passed" if suites else "failed",
        "decision": "incomplete" if ok else "failed",
        "state": "parcial" if ok else "bloqueado",
    }
