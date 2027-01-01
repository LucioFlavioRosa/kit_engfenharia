"""Homologação de clones limpos com plano externo e primeira decisão imutável."""

from __future__ import annotations

import hashlib
import json
import os
import time
from uuid import uuid4

from . import (
    autonomy,
    discovery,
    indexing,
    maintenance,
    own_stack,
    plans,
    preparation,
    projects,
    resources,
    sandbox,
    validation,
)
from .core import Blocked, contained, home, load, write


def applicable(args, env, roots):
    return (
        env["mode"] == "docker"
        and args.auto_plan
        and not args.existing
        and not args.image
        and not any(
            maintenance.policy(r) or contained(r, "kit.validation.toml").exists()
            for r in roots.values()
        )
        and (
            len(roots) > 1
            or not any((p / "quality-gates.toml").is_file() for p in roots.values())
        )
    )


def plan(roots, env, args=None):
    report = discovery.inspect(roots)
    report["revisions"] = {}
    report["schema"] = 2
    report["requirements"] = autonomy.inventory(roots, report)
    report["project_recipe"] = own_stack.dossier(roots, report)["stack"]
    report["activity"] = "tests"
    report["adapters"] = {}
    from . import qualification

    for alias, root in sorted(roots.items()):
        try:
            recipe = qualification.recipe(root)
            report["adapters"][alias] = {
                "manifest": recipe[0],
                "test_image": recipe[2].splitlines()[0].split()[1],
                "test_scope": "native",
                "independent": True,
            }
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
            report["adapters"][alias] = {
                "independent": False,
                "reason": str(exc)
                if isinstance(exc, Blocked)
                else "Revisar manifesto.",
            }
    if getattr(args, "project_stack", False):
        report["authorization"] = {
            "columns": own_stack.required_columns(args.required_column),
            "reads": own_stack.reads(args.read_route),
            "profile": args.access_profile,
        }

    options = {}
    for alias, root in sorted(roots.items()):
        state = projects.describe(root)
        if report["components"][alias].get("ci") == "different":
            report["components"][alias]["parity"] = "different"
        report["revisions"][alias] = [
            state["commit"],
            state["branch"],
            hashlib.sha256(env["repos"][alias].encode()).hexdigest(),
        ]
        if state["dirty"]:
            report["blockers"].append(
                {
                    "project": alias,
                    "code": "git.dirty",
                    "operation": "resolve",
                    "action": f"Há alterações sem commit em {alias}. Use uma sessão de desenvolvimento para editá-las e uma cópia limpa para homologar.",
                }
            )
        if not (root / "quality-gates.toml").is_file():
            report["blockers"].append(
                {
                    "project": alias,
                    "code": "gates.missing",
                    "operation": "tests",
                    "action": "Executar qualify para diagnóstico sem aprovar adoção.",
                }
            )
        try:
            projects.check_credentials(root)
            maintenance.compatible(root, env, "prepare")
            options[alias] = plans.generate({alias: root}, build=True)["projects"][
                alias
            ]
        except (Blocked, ValueError) as exc:
            report["blockers"].append(
                {
                    "project": alias,
                    "code": "policy.invalid",
                    "operation": "tests",
                    "action": str(exc)
                    if isinstance(exc, Blocked)
                    else "Revisar política.",
                }
            )
    try:
        report["runtime"] = sandbox.blueprint(roots, report)
    except Blocked as e:
        report["blockers"].append(
            {
                "project": "*",
                "code": "runtime.unresolved",
                "operation": "start",
                "action": str(e),
            }
        )
    try:
        report["fingerprint"] = plans.fingerprint(roots, portable=True)
    except (ValueError, OSError):
        report["blockers"].append(
            {
                "project": "*",
                "code": "plan.invalid",
                "operation": "resolve",
                "action": "Corrigir manifestos antes da execução.",
            }
        )
    report["projects"] = options
    report["viable"] = not report["blockers"]
    report["cache"] = {
        "images": "content_addressed",
        "browser": "temporary",
        "approval": "never",
    }
    report["requests"] = autonomy.requests(report, {})
    report["plan_id"] = hashlib.sha256(
        json.dumps(report, sort_keys=True).encode()
    ).hexdigest()
    return report


def indexes(args, env, roots):
    # A ferramenta de indexação pode criar arquivos auxiliares. Isolar também esses efeitos.
    indexing.prepare(args, env, roots, tools_only=True)
    if set(indexing.selected(args, env)) != set(roots):
        raise Blocked("Homologação integral exige todos os índices.")
    out = {}
    for alias, root in sorted(roots.items()):
        with resources.lease() as (_, tmp):
            target = tmp / "project"
            validation.snapshot(root, target, exclude_data=True)
            indexing.synchronize(target)
            result = indexing.index_check(target, True)
            if result["status"] != "ok":
                raise Blocked(alias + " · Índice não verificado.")
            out[alias] = "verified_snapshot"
    return out


def readiness(result):
    """Conservar os resultados parciais da jornada, mesmo quando outra prova falha."""
    plan = result["discovery"]
    contract = plan.get("runtime", {}).get("fixture_contract", {})
    checks = result.get("checks", {})
    run = result.get("runtime", {})
    required = set(plan.get("components", {}))
    all_gates = (
        bool(required)
        and set(checks) == required
        and all(row["status"] == "passed" for row in checks.values())
    )
    pending = []
    if not all_gates:
        pending.append("gates")
    outcomes = {k: run.get(k, {"status": "not_run"}) for k in ("routes", "browser")}
    if contract.get("clean_database"):
        outcomes["exclusive_browser"] = result.get(
            "exclusive_browser", {"status": "not_run"}
        )
    pending.extend(k for k, row in outcomes.items() if row["status"] != "passed")
    if contract.get("unresolved"):
        pending.append("fixtures")
    failed = any(
        row["status"] == "failed" for row in (*checks.values(), *outcomes.values())
    )
    verified = (
        result.get("verified") is True
        and not pending
        and result.get("status") == "passed"
    )
    if not pending and not verified:
        pending.append("preparation")
    return {
        **preparation.incomplete(False),
        "mode": "disposable",
        "scope": "disposable",
        "required_checks": "passed"
        if all_gates
        else "pending"
        if checks
        else "not_run",
        "gates": checks or {"status": "not_run"},
        **outcomes,
        "database": {
            **run.get("database", {}),
            "status": "migrated"
            if run.get("database", {}).get("tables")
            else "unknown",
            "offer_seed": False,
        },
        "pending": pending,
        "verified": verified,
        "decision": "approved" if verified else "failed" if failed else "incomplete",
        "ci_equivalence": result.get("ci_parity", "unproven"),
    }


def levels(report):
    """Separar o que cada repositório comprova sozinho do que depende da pilha integrada."""
    blockers = report.get("blockers", [])
    # Mesma regra de qualify sem --integrated. A falta de política impede adoção, não o teste.
    stopped = {
        b["project"]
        for b in blockers
        if b["operation"] in ("resolve", "build", "tests")
        and b["code"] != "gates.missing"
    }
    names = sorted(report.get("components", {}))
    if not report["viable"]:
        stopped.update(
            k for k, row in report.get("adapters", {}).items() if not row["independent"]
        )
    if "*" in stopped or not report.get("order", names):
        stopped.update(names)
    return {
        "repositories": {k: "blocked" if k in stopped else "available" for k in names},
        "integration": "available" if report["viable"] else "blocked",
        "integration_blockers": sorted({b["code"] for b in blockers}),
    }


def preview(report):
    stages = levels(report)
    independent = [k for k, v in stages["repositories"].items() if v == "available"]
    missing = report.get("runtime", {}).get("fixture_contract", {}).get("unresolved")
    return {
        "requests": report.get("requests", []),
        "activity": "tests",
        "daily": {
            "available_recipe": bool(
                report.get("runtime") or report.get("project_recipe", {}).get("api")
            ),
            "preview": "work start auto",
            "requires": "Leitura e perfil local autorizados. Confirme o plano antes de executar.",
        },
        "decisions": autonomy.decisions({}),
        "warnings": [
            "Dados de teste sem contrato. As verificações independentes podem rodar, mas a aprovação integral ficará pendente."
        ]
        if missing
        else [],
        "scope": "disposable",
        "discovery": report,
        "plan_id": report["plan_id"],
        "viable": report["viable"],
        "levels": stages,
        "verified": False,
        "message": "Confira os impedimentos antes da execução."
        + (
            " Ao aplicar, o kit tenta as suítes permitidas sem conceder aprovação. A pilha exige autorização própria. Projetos: "
            + ", ".join(independent)
            + "."
            if independent
            else ""
        )
        if not report["viable"]
        else "Ensaio com índices, imagens locais, banco descartável, testes e navegador. Nenhum serviço persistente.",
    }


def independent(args, report):
    """Sem receita aprovada, ainda testar e montar o projeto. Nunca vira aprovação."""
    from argparse import Namespace

    from . import qualification

    blank = ("repos", "input", "workspace", "project", "root", "host", "image")
    done = qualification.run(
        Namespace(
            **{
                **vars(args),
                **dict.fromkeys(blank),
                "integrated": True,
                "approved_plan": None,
                "excluded": [
                    k
                    for k, v in levels(report)["repositories"].items()
                    if v == "blocked"
                ],
            }
        )
    )
    return {
        k: done.get(k)
        for k in ("mode", "suite_decision", "projects", "dossier", "stack")
        if k in done
    }


def execute(args, env, roots, report):
    result = preview(report)
    if not args.apply:
        return result
    dirty = sorted(b["project"] for b in report["blockers"] if b["code"] == "git.dirty")
    if dirty:
        raise Blocked(
            "Há alterações sem commit em "
            + ", ".join(dirty)
            + ". Preserve as edições na sessão de desenvolvimento e use uma cópia limpa para homologar."
        )
    if any(
        x["code"] in ("policy.invalid", "plan.invalid", "contract.revision")
        for x in report["blockers"]
    ):
        raise Blocked(
            "Preserve o checkout. Confira origem, revisão, permissões e política antes de executar."
        )
    if getattr(args, "approved_plan", None) and args.approved_plan != report["plan_id"]:
        raise Blocked("A prévia mudou. Revise o plano antes de executar.")
    if getattr(args, "project_stack", False) and not getattr(
        args, "approved_plan", None
    ):
        raise Blocked(
            "Confirme a identidade da prévia para ensaiar a receita do projeto."
        )
    if (
        not args.trust
        or not args.build_images
        or not args.provision
        or args.no_index
        or args.retry_pending
        or args.ci_evidence
    ):
        raise Blocked(
            "A jornada isolada exige prévia, provisionamento, imagens, índices, --apply e --trust sem substituições."
        )
    start = time.monotonic()
    location = contained(home(), "journeys", env["client"], report["plan_id"])
    location.mkdir(mode=0o700, parents=True, exist_ok=True)
    previous = load(contained(location, "plan.json"), {})
    result["revalidated"] = previous == report
    write(contained(location, "plan.json"), report)
    result.update(ok=False, ci_parity="unproven", status="blocked")
    log = contained(location, uuid4().hex + ".json")
    proof = contained(location, "first.json")
    first = not proof.exists()

    def record():
        data = {
            "id": log.stem,
            "seconds": round(time.monotonic() - start, 2),
            "plan_id": report["plan_id"],
            "decision": result["status"],
            "first": first,
            "blockers": sorted({x["code"] for x in report["blockers"]}),
            # Registro parcial para diagnóstico. Nunca é reutilizado como aprovação.
            "components": {
                k: {
                    "status": row["status"],
                    "seconds": row.get("seconds"),
                    "counts": {
                        c: (row.get("counts") or {}).get(c)
                        for c in ("executed", "passed", "failed", "skipped")
                    },
                }
                for k, row in (
                    result.get("checks")
                    or result.get("independent", {}).get("projects")
                    or {}
                ).items()
            },
        }
        write(log, data)
        if first:
            write(proof, data)

    result["status"] = "interrupted"
    record()
    try:
        if not report["viable"]:
            if "available" in result["levels"]["repositories"].values():
                result["recovered"] = resources.recover()
                try:
                    result["indexes"] = indexes(args, env, roots)
                except (ValueError, OSError) as e:
                    result["index_pending"] = (
                        str(e) if isinstance(e, Blocked) else "Verifique o índice."
                    )
                result["independent"] = independent(args, report)
                raise Blocked(
                    "Sem aprovação integral. Veja os ensaios por componente e os pedidos técnicos."
                )
            raise Blocked(
                "Prévia incompleta. Consulte os impedimentos de cada projeto."
            )
        result["recovered"] = resources.recover()
        result["indexes"] = indexes(args, env, roots)
        from . import integration
        from .platform_check import docker

        for ref in {
            report["runtime"]["postgres"],
            *(
                integration.CATALOG[s]
                for s in report["runtime"]["services"]
                if s != "postgres"
            ),
        }:
            if docker(["image", "inspect", ref], check=False).returncode:
                docker(["pull", ref], timeout=600)
            integration.resolve(ref)
            sandbox.architecture(ref)
        import copy

        options = copy.deepcopy(report["projects"])
        built = {}
        checks = {}
        result["checks"] = checks
        for k in report["order"]:
            row = report["components"][k]
            for service in (
                report["runtime"]["services"] if k == report["runtime"]["api"] else []
            ):
                if service not in options[k].get("services", []):
                    options[k].setdefault("services", []).append(service)
            if any(
                checks.get(d, {}).get("status") != "passed" for d in row["dependencies"]
            ):
                checks[k] = {"status": "dependency_blocked"}
                continue
            try:
                preparation.provision(
                    args, {k: roots[k]}, {"projects": {k: options[k]}}
                )
                for tag, _ in args.prebuilt.values():
                    sandbox.architecture(tag)
                built.update(args.prebuilt)
                checks.update(
                    preparation.gates(
                        {k: roots[k]}, None, {k: options[k]}, prebuilt=args.prebuilt
                    )
                )
            except (Blocked, ValueError, OSError) as exc:
                checks[k] = {
                    "status": "unavailable",
                    "reason": str(exc)
                    if isinstance(exc, Blocked)
                    else "Verifique ferramentas e dependências.",
                }
            record()
        if set(built) != set(roots) or not all(
            c["status"] == "passed" for c in checks.values()
        ):
            raise Blocked(
                "Suítes incompletas. Veja os resultados independentes por componente."
            )
        result["images"] = {
            k: {
                "tag": tag,
                "state": state,
                "identity": integration.resolve(tag),
                "arch": sandbox.architecture(tag),
            }
            for k, (tag, state) in built.items()
        }
        indexing.progress(
            "Validando migrações, API, front e navegador em ambiente descartável"
        )
        resources.measure(1, home())
        contract = report["runtime"]["fixture_contract"]
        if contract["clean_database"]:
            indexing.progress("Suíte com banco exclusivo em outra pilha temporária")
            result["exclusive_browser"] = {
                **sandbox.exercise(roots, report, report["runtime"], built, clean=True)[
                    "browser"
                ],
                "specs": contract["clean_database"],
            }
        run = sandbox.exercise(roots, report, report["runtime"], built)
        result["runtime"] = run
        if (
            run["routes"]["status"] != "passed"
            or result.get("exclusive_browser", {}).get("status", "passed") != "passed"
            or contract["unresolved"]
            or run["browser"]["status"] != "passed"
            or not report["runtime"]["proxy"]
        ):
            raise Blocked(
                "Integração do front, rotas ou testes do navegador sem comprovação integral."
            )
        if plan(roots, env, args) != report:
            raise Blocked("O plano mudou durante a execução. Repita a prévia.")
        result.update(
            ok=True,
            verified=True,
            status="passed",
            message="Ensaio descartável aprovado. Serviços encerrados. Paridade com CI pendente.",
        )
    except (ValueError, OSError) as exc:
        result.update(
            status="blocked",
            message=str(exc)
            if isinstance(exc, Blocked)
            else "Ensaio incompleto. Verifique as ferramentas e o espaço local.",
        )
    finally:
        result["readiness"] = readiness(result)
        if "independent" in result:
            result["readiness"]["native"] = result["independent"].get("projects", {})
            result["readiness"]["project_stack"] = result["independent"].get("stack")
        result["decisions"] = autonomy.decisions(result)
        result["controls"] = autonomy.control_evidence(result)
        result["requests"] = autonomy.requests(report, result)
        record()
        if report.get("revisions"):
            result["history"] = autonomy.record(
                env["client"],
                report,
                result,
                caller=os.environ.get("KIT_CALLER", "standalone"),
            )
    return result
