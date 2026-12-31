"""Mesma evidência para a pilha gerenciada e o Compose pertencente ao projeto."""

from __future__ import annotations

import threading
import time
from contextlib import contextmanager
from uuid import uuid4
from pathlib import Path

from quality_gates import VERSION

from . import diagnostics, indexing, integration, maintenance, probes, validation, plans
from .core import Blocked, contained, home, write
from .existing import candidates, discover, local_folder
from .platform_check import docker


def active_stacks(roots, *, applying=False, local=None):
    # Até uma pilha parada pode conter volumes que precisam ser preservados.
    if local is None and not any(
        f.suffix.lower() in {".yml", ".yaml"}
        for root in roots.values()
        for f in root.iterdir()
    ):
        return []
    try:
        return candidates(roots, local)
    except Blocked:
        if applying:
            raise
        # A ausência de Docker ainda permite a prévia offline.
        return []


def managed_database(planned, services, row):
    key = row["service"]
    spec = planned.compose["services"].get(key)
    if not spec or services.get(key, {}).get("state") != "healthy":
        return services
    owned = docker(
        [
            "ps",
            "-q",
            "--no-trunc",
            "--filter",
            "label=io.kit.local=" + planned.project,
            "--filter",
            "label=com.docker.compose.project=" + planned.project,
            "--filter",
            "label=com.docker.compose.service=" + key,
        ]
    ).stdout.split()
    if len(owned) != 1:
        return services
    return {
        **services,
        key: {**services[key], "id": owned[0], "image": spec.get("image", "")},
    }


def checks(args, roots, mode):
    plan = plans.select(args, roots, mode)
    if "compose_project" in plan and not args.existing:
        raise Blocked("Selecione um Compose externo somente com --existing.")
    if args.apply and (plan or args.existing) and not args.trust:
        raise Blocked(
            "Confira a pilha e os testes autorizados antes de usar --apply --trust."
        )
    if "database" in plan and not args.existing and mode == "native":
        raise Blocked("A verificação do PostgreSQL requer um contêiner local.")
    if args.image:
        if not integration.valid_image(args.image):
            raise Blocked("Use uma imagem local com versão explícita.")
        if not plan.get("gates"):
            raise Blocked("Informe a imagem somente em um plano com gates.")
        for key in roots:
            options = plan.setdefault("projects", {}).setdefault(key, {})
            if "build" not in options:
                options.setdefault("image", args.image)
        plan["image"] = args.image
    return plan


def preview(plan, roots):
    return {
        "ci": {k: plans.inspect_ci(root) for k, root in roots.items()},
        "plan": {k: v for k, v in plan.items() if k != "image"},
        "endpoints": len(plan.get("endpoints", [])),
        "playwright": {k: probes.browser_state(p) for k, p in roots.items()},
        "browser_provision": plan.get("browser", {}).get("provision", False),
        "database": "database" in plan,
        "gates": plan.get("gates", False),
        "projects": plan.get("projects", {}),
    }


def gates(roots, image, policies=None):
    out = {}
    for alias, root in roots.items():
        base = maintenance.policy(root).get("kit", {}).get("base", "origin/main")
        options = (policies or {}).get(alias, {})
        selected = options.get("image", image)
        indexing.progress(f"Validando {alias} · preparando cópia e serviços de teste")
        start = time.monotonic()
        try:
            with heartbeat(alias):
                report = (
                    validation.isolated(root, base, selected, options)
                    if options
                    else validation.isolated(root, base, selected)
                )
        except (Blocked, OSError, ValueError) as exc:
            message = (
                str(exc)
                if isinstance(exc, Blocked)
                else "Relatório indisponível. Confira as dependências e a imagem."
            )
            out[alias] = {
                "status": "unavailable",
                "tests": "not_run",
                "message": message,
                "seconds": round(time.monotonic() - start, 2),
            }
            indexing.progress(f"{alias} · verificação indisponível")
            continue
        items = report.get("gates", [])
        if not isinstance(items, list) or any(
            not isinstance(item, dict)
            or not isinstance(item.get("gate"), str)
            or not isinstance(item.get("status"), str)
            for item in items
        ):
            out[alias] = {"status": "invalid_report", "tests": "not_run"}
            continue
        tests = next((r["status"] for r in items if r["gate"] == "testes"), None)
        counts = report.get("tests")
        complete = confirmed(counts, options)
        passed = (
            complete
            and tests in ("OK", "PASSOU")
            and report.get("exit_code") == 0
            and not report.get("error")
            and all(
                r["status"] in ("PASSOU", "OK", "AVISO", "DESLIGADO") for r in items
            )
            and "--skip" not in (report.get("reproduce") or [])
            and len({r["gate"] for r in items}) == len(items)
        )
        check = {
            "status": "passed" if passed else "failed",
            "checks": {r["gate"]: r["status"] for r in items},
            "tests": "passed"
            if complete and tests in ("PASSOU", "OK")
            else "failed"
            if tests in ("ERRO", "FALHOU")
            else "incomplete",
            "image": report.get("image", selected),
            "image_state": report.get("image_state", "provided"),
            "resources": report.get("resources"),
            "attempts": report.get("attempts", []),
            "recovered": report.get("recovered", 0),
            "counts": counts,
            "seconds": round(time.monotonic() - start, 2),
            "durations": {r["gate"]: r.get("seconds") for r in items},
        }
        check["diagnostics"] = diagnostics.explain(
            counts, check["status"], check["attempts"]
        )
        location = contained(home(), "reports", "validation", uuid4().hex + ".json")
        write(
            location,
            {
                "summary": check,
                "head": report.get("head_sha"),
                "base": report.get("base_sha"),
                "image_id": report.get("image_id"),
                "services": report.get("services", []),
                "gates": [
                    {
                        key: r[key]
                        for key in ("gate", "status", "seconds", "hint")
                        if key in r
                    }
                    for r in items
                ],
            },
        )
        out[alias] = {**check, "report": str(location)}
        indexing.progress(
            f"{alias} · "
            + ("aprovado" if passed else "verificação incompleta ou com falha")
            + f" · {check['seconds']} s"
        )
    return out


def confirmed(counts, options):
    if not isinstance(counts, dict) or counts.get("complete") is not True:
        return False
    fields = ("executed", "passed", "failed", "skipped")
    if any(type(counts.get(k)) is not int or counts[k] < 0 for k in fields):
        return False
    skips = counts.get("skips")
    return (
        counts["executed"] == counts["passed"] >= options.get("min_tests", 1)
        and not counts["failed"]
        and not counts.get("missing_suites")
        and not counts.get("reason")
        and isinstance(skips, list)
        and len(skips) == counts["skipped"]
        and all(
            isinstance(s, dict)
            and s.get("approved") is True
            and s.get("name") in options.get("allowed_skips", [])
            for s in skips
        )
    )


@contextmanager
def heartbeat(alias):
    done = threading.Event()

    def notify():
        elapsed = 0
        while not done.wait(30):
            elapsed += 30
            indexing.progress(f"{alias} · validação em andamento há {elapsed} s")

    thread = threading.Thread(target=notify, daemon=True)
    thread.start()
    try:
        yield
    finally:
        done.set()
        thread.join()


def summarize(result, plan, roots, services, *, existing=False):
    configured = not result.get("issues")
    failed = result.get("ok") is False or result.get("ready") is False
    active = bool(services) and all(
        s["state"] in ("running", "healthy") for s in services.values()
    )
    routes = []
    if active and plan:
        indexing.progress("Conferindo serviços e rotas")
        for index, row in enumerate(plan.get("endpoints", []), 1):
            routes.append({"index": index, **probes.endpoint(row, services)})
    responding = {r["service"] for r in routes if r["available"]}
    checked = active and all(
        s["state"] == "healthy" or k in responding for k, s in services.items()
    )
    positive = bool(responding) if plan.get("endpoints") or existing else checked
    available = bool(positive and active)
    pending = []
    if not checked:
        pending.append("service_health")
    if not available:
        pending.append("application")
    if not configured:
        pending.append("configuration")
    if any(r["status"] not in ("passed", "expected_negative") for r in routes):
        pending.append("endpoints")
        failed = True
    db = {"status": "not_requested", "offer_seed": False}
    if "database" in plan:
        indexing.progress("Conferindo banco local")
        db = (
            probes.database(plan["database"], services)
            if active
            else {"status": "unknown", "offer_seed": False}
        )
        if db["status"] == "unknown":
            pending.append("database")
    browser = {"status": "not_requested"}
    if "browser" in plan:
        indexing.progress("Executando Playwright local")
        browser = (
            probes.browser(plan["browser"], services, roots)
            if active
            else {"status": "not_run"}
        )
        if browser["status"] != "passed":
            pending.append("browser")
            failed = failed or browser["status"] in {
                "failed",
                "flaky",
                "no_tests",
                "invalid_report",
            }
    checks = (
        gates(roots, plan.get("image", "kit-gates:" + VERSION), plan.get("projects"))
        if plan.get("gates") and configured
        else {}
    )
    full = bool(checks) and all(c["status"] == "passed" for c in checks.values())
    if plan.get("gates") and not full:
        pending.append("gates")
        failed = failed or any(c["status"] == "failed" for c in checks.values())
    if existing:
        if not full and "gates" not in pending:
            pending.append("gates")
        tested = bool(checks) and all(c["tests"] == "passed" for c in checks.values())
        failed = failed or any(c["tests"] == "failed" for c in checks.values())
    else:
        required = result.get("required", [])
        tested = bool(required) and all(
            result.get("validations", {}).get(k, {}).get("ok") for k in required
        )
    if not tested:
        pending.append("required_checks")
    if failed and not pending:
        pending.append("validation")
    verified = not pending and not failed
    result["readiness"] = {
        "mode": "existing" if existing else "managed",
        "services_running": active,
        "application_available": available,
        "required_checks": "passed"
        if tested
        else "failed"
        if any(not v["ok"] for v in result.get("validations", {}).values())
        or (existing and any(c["tests"] == "failed" for c in checks.values()))
        else "pending",
        "gates": checks or {"status": "not_run"},
        "endpoints": routes,
        "browser": browser,
        "database": db,
        "pending": pending,
        "verified": verified,
    }
    ci = {
        k: plans.inspect_ci(root) for k, root in roots.items() if isinstance(root, Path)
    }
    result["diagnostics"] = diagnostics.summary(checks, ci, browser)
    result["readiness"]["ci"] = ci
    if not existing and (checks or routes or "browser" in plan):
        record(result)
    result["ready"] = verified
    if not verified:
        if failed:
            result["ok"] = False
        result["state"] = "bloqueado"
        result.setdefault(
            "reason", "validation_failed" if failed else "verification_pending"
        )
        message = (
            "Aplicação acessível." if available else "Disponibilidade não confirmada."
        )
        labels = {
            "validation": "validação do ambiente",
            "application": "aplicação",
            "service_health": "saúde dos serviços",
            "required_checks": "testes obrigatórios",
            "configuration": "configuração",
            "browser": "navegador",
            "database": "banco",
            "endpoints": "rotas",
            "gates": "gates",
        }
        result["message"] = (
            message
            + " Verificações pendentes: "
            + ", ".join(labels[k] for k in pending)
            + "."
        )
    elif existing:
        result.update(
            state="parcial" if result.get("warnings") else "pronto",
            message="Pilha do projeto verificada sem alterar seu ciclo de vida.",
        )
    if db["offer_seed"]:
        result["message"] = (
            result.get("message", "")
            + " Tabela de referência vazia. Ofereça dados sintéticos apenas em banco novo, após autorização."
        )
    return result


def record(result):
    # Gravar somente após reconferir o Compose. Um drift invalida a aprovação.
    target = contained(home(), "reports", "validation", uuid4().hex + ".json")
    write(target, {**result["readiness"], "diagnostics": result["diagnostics"]})
    result["validation_report"] = str(target)


def remember_plan(args, env, roots, plan, result):
    if (
        args.apply
        and args.trust
        and env["mode"] == "docker"
        and not result.get("issues")
        and plan.get("gates")
    ):
        plans.save(
            env["client"], roots, {k: v for k, v in plan.items() if k != "image"}
        )
        result["plan_saved"] = True


def existing(args, env, roots, plan, diagnostic):
    if env["mode"] != "docker" or args.services or args.project:
        raise Blocked(
            "Use --existing com o cadastro Docker completo, sem alterar os projetos."
        )
    for root in roots.values():
        maintenance.compatible(root, env, "prepare")
    selected, services = discover(
        roots, plan.get("compose_project"), local_folder(env, roots)
    )
    public = {
        k: {n: row[n] for n in ("state", "ports", "addresses")}
        for k, row in services.items()
    }
    result = {
        "project": selected,
        "services": public,
        "mode": "existing",
        "ownership": "external",
        "indexes": indexing.selected(args, env),
        "checks": preview(plan, roots),
    }
    if any(s.get("drift") for s in services.values()):
        return changed(result, plan if args.apply else {}, roots, services)
    if not args.apply:
        result["message"] = (
            "Pilha identificada. Confira os serviços e o plano. Nenhum teste executado."
        )
        return result
    result["indexes"] = indexing.prepare(args, env, roots)
    info = diagnostic(env, auth=True) if args.auth else diagnostic(env)
    if info.get("reason") == "credentials" or any(
        detail.get("findings") for detail in info.get("projects", {}).values()
    ):
        raise Blocked(
            "Revise as credenciais indicadas pelo diagnóstico antes de testar."
        )
    result.update(
        issues=info["issues"],
        warnings=info["warnings"],
        projects=info.get("projects", {}),
    )
    remember_plan(args, env, roots, plan, result)
    result = summarize(result, plan, roots, services, existing=True)
    if result["ready"]:
        # Os testes podem demorar. Não confirmar uma pilha que mudou durante o ensaio.
        _, now = discover(roots, selected, local_folder(env, roots))
        if services != now:
            result = changed(result, {}, roots, now)
    record(result)
    return result


def changed(result, plan, roots, services):
    mismatches = {k: s["drift"] for k, s in services.items() if s.get("drift")}
    labels = {
        "ports": "portas",
        "image": "imagem",
        "command": "comando",
        "entrypoint": "entrada",
        "newer_file": "arquivo atualizado",
        "unconfirmed": "origem não confirmada",
    }
    detail = ", ".join(
        f"{k} ({labels.get(v, 'configuração')})" for k, v in mismatches.items()
    )
    result.update(issues=["compose_drift"], reason="compose_drift", drift=mismatches)
    # Somente GETs do plano autorizado. Não executar código, gates ou consultas ao banco.
    summarize(
        result, {"endpoints": plan.get("endpoints", [])}, roots, services, existing=True
    )
    result.pop("ok", None)
    result["message"] = (
        "Aplicação acessível. " if result["readiness"]["application_available"] else ""
    ) + (
        "A pilha difere do Compose atual"
        + (" em " + detail if detail else " ou mudou durante a validação")
        + ". Confira os serviços antes de recriar a pilha. Contêineres e volumes preservados."
    )
    return result


def incomplete(existing):
    return {
        "mode": "existing" if existing else "managed",
        "verified": False,
        "application_available": None,
        "required_checks": "not_run",
        "gates": {"status": "not_run"},
        "browser": {"status": "not_run"},
        "database": {"status": "unknown", "offer_seed": False},
        "endpoints": [],
        "pending": ["preparation"],
    }
