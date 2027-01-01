"""Decisões e pedidos locais por atividade. Não executa comandos do inventário."""

from __future__ import annotations

import hashlib
import json
import platform
import time
from uuid import uuid4

from . import discovery
from .core import contained, home, load, name, write

BASE = (
    "tests",
    "change_coverage",
    "lint",
    "duplication",
    "complexity",
    "dead_code",
    "dependencies",
    "architecture",
)
OWNERS = {
    "gates": (
        "engenharia da consultoria",
        "Mapear a política e executar os controles equivalentes em cópia isolada.",
    ),
    "runtime": (
        "engenharia da consultoria",
        "Conferir o procedimento local e fornecer o adaptador compatível.",
    ),
    "policy": (
        "engenharia da consultoria",
        "Conferir política, origem e permissão sem desabilitar proteções.",
    ),
    "context": (
        "equipe do projeto",
        "Confirmar a origem e o vínculo correto do componente de build.",
    ),
    "fixture": (
        "equipe de testes",
        "Fornecer contrato e massa sintética autorizada para o cenário.",
    ),
    "profile": (
        "gestor de acessos",
        "Confirmar o perfil de teste e conceder acesso pelo canal seguro.",
    ),
    "service": (
        "infraestrutura",
        "Confirmar serviços, dependências, versões e perfil local autorizado.",
    ),
    "image": (
        "infraestrutura",
        "Disponibilizar imagem verificável compatível com a plataforma.",
    ),
    "migration": (
        "equipe de dados",
        "Confirmar migrações oficiais e estrutura mínima para a leitura.",
    ),
    "browser": (
        "equipe de testes",
        "Reproduzir o cenário com o perfil declarado e conferir as asserções.",
    ),
    "review": (
        "responsável pela revisão",
        "Designar revisor independente autorizado e registrar o parecer.",
    ),
    "routes": (
        "equipe da API",
        "Conferir status, autorização e tipo de resposta do contrato.",
    ),
}


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def topology(edges):
    """Fecho transitivo por nó. Ciclos não interrompem componentes disjuntos."""
    out = {}
    for node in sorted(edges):
        seen = set()
        pending = list(edges[node])
        while pending:
            target = pending.pop()
            if target in seen:
                continue
            seen.add(target)
            pending.extend(edges.get(target, ()))
        out[node] = {
            "direct": sorted(set(edges[node])),
            "requires": sorted(seen - {node}),
            "cycle": node in seen,
            "absent": sorted(seen - set(edges)),
        }
    return out


def inventory(roots, report):
    from .own_stack import compose_files

    catalog = {}
    graph = {}
    for alias, root in sorted(roots.items()):
        component = report["components"][alias]
        graph[alias] = component.get("dependencies", [])
        apps = {}
        try:
            for directory in discovery.candidates(root):
                technologies = []
                if (directory / "package.json").is_file():
                    technologies.append("node")
                if any((directory / f).is_file() for f in discovery.MANIFESTS[1:5]):
                    technologies.append("python")
                apps[directory.relative_to(root).as_posix()] = technologies
        except (OSError, ValueError):
            apps = {"?": []}
        variants = {}
        for filename, services in compose_files(root).items():
            if not all(isinstance(k, str) for k in services):
                continue
            local = {}
            profiles = {}
            for key, svc in services.items():
                deps = svc.get("depends_on") or []
                local[key] = (
                    [d for d in deps if isinstance(d, str)]
                    if isinstance(deps, (list, dict))
                    else ["?"]
                )
                profiles[key] = (
                    sorted(p for p in (svc.get("profiles") or []) if isinstance(p, str))
                    if isinstance(svc.get("profiles"), list)
                    else []
                )
            variants[filename] = {"graph": topology(local), "profiles": profiles}
        policy = (root / "quality-gates.toml").is_file()
        catalog[alias] = {
            "applications": apps,
            "compose": variants,
            "purpose": component.get("lifecycle", "unknown"),
            "sources": component.get("manifests", []),
            "confidence": "declared" if apps or variants else "unknown",
            "indications": sorted(component.get("uses", {})),
            "controls": {
                technology: {
                    "consulting": list(BASE),
                    "client": "additive" if policy else "unmapped",
                    "adapter": "quality-gates"
                    if policy and technology != "unknown"
                    else "qualification_only",
                    "gaps": [] if policy and technology != "unknown" else list(BASE),
                    "review": "independent_required",
                }
                for technology in sorted(
                    {t for techs in apps.values() for t in techs} or {"unknown"}
                )
            },
            "policy_digest": digest(discovery.text(root, "quality-gates.toml")),
        }
    return {"catalog": catalog, "graph": topology(graph)}


def requests(report, result):
    stage = result.get("independent", {}).get("stack") or result.get("stack") or {}
    resolved = stage.get("status") in {"passed", "failed"} and (
        bool(
            stage.get("checks")
            or stage.get("health")
            or stage.get("routes")
            or stage.get("database")
        )
        or stage.get("status") == "passed"
    )
    issues = [
        i
        for i in report.get("blockers", [])
        if not (resolved and i["code"] == "runtime.unresolved")
    ]

    def add(code, op, alias="*", detail=""):
        issues.append(
            {"project": alias, "code": code, "operation": op, "action": detail}
        )

    for item in (
        report.get("runtime", {}).get("fixture_contract", {}).get("unresolved", [])
    ):
        add("fixture.missing", "browser", detail=str(item))
    if not report.get("viable"):
        for alias, adapter in report.get("adapters", {}).items():
            if not adapter.get("independent"):
                add("gates.no_adapter", "tests", alias, adapter.get("reason", ""))
    stack = report.get("project_recipe", {})
    if not resolved and not report.get("viable") and stack.get("reason"):
        add(
            "context.missing" if "repositório" in stack["reason"] else "runtime.recipe",
            "start",
            detail=stack["reason"],
        )
    independent = result.get("independent", {})
    for group in ("checks", "native"):
        for alias, row in (
            result.get("checks", {})
            if group == "checks"
            else independent.get("projects", {})
        ).items():
            if row.get("status") != "passed":
                counts = row.get("counts") or row.get("tests") or {}
                failures = counts.get("failures") or []
                evidence = (
                    counts.get("reason")
                    or row.get("reason")
                    or row.get("status", "pending")
                )
                if isinstance(failures, list) and failures:
                    evidence += " · " + str(failures[0])[:180]
                add("gates." + row.get("status", "pending"), group, alias, evidence)
            for kind, count in row.get("skipped_by_reason", {}).items():
                if count:
                    add(
                        {"database": "migration.skips", "fixture": "fixture.skips"}.get(
                            kind, "gates.skips"
                        ),
                        group,
                        alias,
                        f"{kind} ({count})",
                    )
    for key, row in {
        **result.get("runtime", {}),
        "exclusive_browser": result.get("exclusive_browser", {}),
    }.items():
        if (
            isinstance(row, dict)
            and row.get("status") in ("failed", "unavailable", "missing_contract")
            and not row.get("differences")
        ):
            title = (
                row.get("file")
                or ", ".join(
                    str(x).replace(chr(92), "/").split("/")[-1]
                    for x in row.get("specs", [])[:3]
                )
                or key
            )
            line = f":{row['line']}" if row.get("line") else ""
            add(
                "browser.failed" if "browser" in key else key + ".failed",
                key,
                detail=f"{title}{line} · {row.get('reason') or row['status']}",
            )
        if isinstance(row, dict):
            for diff in row.get("differences", []):
                add(
                    "routes." + str(diff.get("cause", "contract")),
                    key,
                    detail=f"{diff.get('route', '')} · HTTP {diff.get('status', '?')} · {diff.get('cause', 'contract')}",
                )
    if result.get("index_pending"):
        add("gates.index", "impact")
    op = result.get("operation") or {}
    database = stage.get("database") or op.get("database") or {}
    if database.get("missing"):
        for col in database["missing"]:
            add(
                "migration.column",
                "schema",
                detail=f"Verificar migrações e leitura de {col}.",
            )
    elif op.get("health_failed"):
        add(
            "runtime.health",
            "health",
            detail="Saúde sem prontidão em "
            + str(op["health_failed"])
            + " · HTTP "
            + str(
                op.get("health", {})
                .get(op["health_failed"], {})
                .get("code", "sem resposta")
            ),
        )
    elif op.get("status") == "failed" and (op.get("code") or op.get("route")):
        detail = f"{op.get('route', 'consulta')} · HTTP {op.get('code', 'sem resposta')} · {op.get('reason') or op.get('profile', 'perfil local')}"
        add(
            "profile.refused" if op.get("code") in (401, 403) else "routes.failed",
            "read",
            detail=detail,
        )
    elif stage.get("status") in ("failed", "blocked"):
        count = len(issues)
        for route, probe in (stage.get("health") or {}).items():
            checks = probe.get("checks") or {}
            from .own_stack import healthy

            if probe.get("status") != 200 or not checks or not healthy(checks):
                add(
                    "runtime.health",
                    "health",
                    detail=f"{route} · HTTP {probe.get('status', 0)} · serviço sem prontidão",
                )
        for route, code in (stage.get("routes") or {}).get("failed", []):
            add(
                "profile.refused" if code in (401, 403) else "routes.failed",
                "read",
                detail=f"{route} · HTTP {code}",
            )
        if stage.get("checks", {}).get("web") is False:
            add(
                "runtime.web",
                "web",
                detail="A página inicial não respondeu com HTML válido.",
            )
        if len(issues) == count:
            add(
                "runtime.incomplete",
                "start",
                detail=stage.get("reason")
                or "Confira a saúde, as rotas e o contrato da aplicação.",
            )

    if result.get("status") == "blocked" and not issues:
        add("runtime.incomplete", "tests")
    if result.get("review", {}).get("reviewer") == "human":
        add("review.required", "contribution")
    groups = {}
    for item in issues:
        code = item["code"]
        owner, what = OWNERS.get(
            code.split(".")[0],
            (
                "equipe técnica",
                "Confirmar o requisito e o procedimento local autorizado.",
            ),
        )
        key = digest([item["project"], item["operation"], code])[:16]
        row = groups.setdefault(
            key,
            {
                "id": key,
                "project": item["project"],
                "blocked": item["operation"],
                "code": code,
                "owner": owner,
                "request": what,
                "evidence": [],
                "state": "draft",
                "sent": False,
                "acceptance": "Repetir a operação no plano atualizado e conferir a evidência.",
            },
        )
        detail = (
            item.get("action", "")
            if code != "policy.invalid"
            else "Política ou acesso requer revisão local."
        )
        if code == "routes.media_type":
            row.update(
                request="Conferir o tipo de mídia declarado e a resposta da rota.",
                acceptance="Comparar Content-Type com o contrato da rota no mesmo perfil.",
            )
        if code == "browser.failed":
            row.update(
                acceptance="Repetir a especificação e conferir o resultado com o mesmo perfil e dados autorizados."
            )
        if code == "migration.column":
            row.update(
                owner="equipe de dados do projeto",
                request="Conferir a migração e as permissões da coluna indicada.",
                acceptance="Repetir a leitura da coluna e a operação da aplicação.",
            )
        detail = detail or f"{code} · {item['operation']} em {item['project']}"
        if detail and detail not in row["evidence"]:
            row["evidence"].append(detail)
    return sorted(groups.values(), key=lambda r: (r["owner"], r["id"]))


def control_evidence(result):
    """Ausência, exceção e aviso não são provas de aprovação."""
    mapping = {
        "testes": "tests",
        "duplicacao": "duplication",
        "lint": "lint",
        "complexidade": "complexity",
        "arquitetura": "architecture",
        "sem-uso": "dead_code",
        "dependencias": "dependencies",
    }
    outcomes = {
        "PASSOU": "passed",
        "OK": "passed",
        "AVISO": "warning",
        "DESLIGADO": "disabled",
        "FALHOU": "failed",
        "ERRO": "failed",
    }
    native = result.get("independent", {}).get("projects", {})
    checks = result.get("checks", {})
    names = (
        set(result.get("discovery", {}).get("components", {}))
        | set(checks)
        | set(native)
    )
    rows = {}
    for alias in sorted(names):
        row = dict.fromkeys((*BASE, "independent_review"), "unproven")
        for key, value in checks.get(alias, {}).get("checks", {}).items():
            row[mapping.get(key, "client." + key)] = outcomes.get(value, "unproven")
        if alias in native:
            row["native_suite"] = native[alias].get("status", "not_run")
        rows[alias] = row
    return rows


def decisions(result):
    independent = result.get("independent", {})
    confirmed = (
        not result.get("draft")
        and result.get("scope") != "persistent"
        and result.get("verified") is True
        and result.get("status") == "passed"
        and result.get("readiness", {}).get("verified") is True
    )
    daily = result.get("scope") == "persistent"
    operation = result.get("operation", {})
    activity = operation.get("status", "not_run")
    if not daily:
        activity = independent.get(
            "suite_decision",
            result.get("readiness", {}).get("required_checks", "not_run"),
        )
        if activity == "passed" and any(
            x.get("tests", {}).get("skipped")
            for x in independent.get("projects", {}).values()
        ):
            activity = "incomplete"
        proof = independent.get("stack") or result.get("stack") or {}
        if proof.get("status") in ("failed", "blocked", "unavailable", "interrupted"):
            activity = proof["status"]
        elif (
            result.get("authorization", {}).get("reads")
            and proof.get("status") != "passed"
        ):
            activity = "pending"
    mounted = (
        "active"
        if daily and result.get("session_ready")
        else "blocked"
        if daily
        else "discarded"
        if result.get("runtime") or (independent.get("stack") or {}).get("services")
        else "not_proven"
    )
    return {
        "environment": mounted,
        "activity": activity,
        "can_work": mounted == "active" and activity == "passed",
        "contribution": "failed"
        if any(v.get("status") == "failed" for v in result.get("checks", {}).values())
        else "pending",
        "homologation": "passed"
        if confirmed
        else "failed"
        if result.get("readiness", {}).get("decision") == "failed"
        else "pending",
        "ci": result.get("ci_parity", "unproven"),
        "publication": "requires_authorization",
    }


def review_route(author, allowed, human=False):
    reviewer = {"claude": "codex", "codex": "claude"}.get(author)
    return {
        "reviewer": reviewer
        if reviewer and reviewer in allowed
        else "human"
        if human
        else None,
        "status": "pending",
        "approved": False,
    }


def record(client, report, result, activity="tests", caller="standalone"):
    """Uma revisão pode gerar várias provas. Nenhuma substitui a primeira."""
    origins = {k: v[2] for k, v in report["revisions"].items()}
    project = digest(sorted(origins.values()))
    # Chave inclui locatário, origens e atividade. Caminho curto inclusive no Windows.
    folder = contained(home(), "act", digest([name(client), project, activity])[:40])
    head = contained(folder, "current.json")
    if not head.exists() and contained(home(), "activities", client).is_dir():
        legacy = contained(home(), "activities", client, project, digest(activity))
        for filename in ("first.json", "current.json"):
            target = contained(folder, filename)
            old = contained(legacy, filename)
            if not target.exists() and old.is_file():
                write(target, load(old))
    prior = load(head, {})
    graph = report.get("requirements", {}).get("graph", {})
    versions = report["revisions"]
    changed = {k for k in versions if prior.get("revisions", {}).get(k) != versions[k]}
    changed.update(k for k, v in graph.items() if changed.intersection(v["requires"]))
    if prior.get("plan_id") != report["plan_id"] and not changed:
        changed.update(versions)
    pending = requests(report, result)
    before = {r["id"] for r in prior.get("requests", [])}
    open_ids = {r["id"] for r in pending}
    decision = decisions(result)
    row = {
        "project": project,
        "activity": activity,
        "category": result.get("activity_type", "validation"),
        "draft": bool(result.get("draft")),
        "content_id": result.get("content_id"),
        "client_id": digest(name(client)),
        "revisions": versions,
        "requests": pending,
        "plan_id": report["plan_id"],
        "decisions": decision,
        "caller": caller,
        "platform": platform.system(),
        "time": time.time(),
        "changed": sorted(changed),
        "repeat": bool(prior),
        "previous_requests_to_recheck": sorted(before - open_ids),
        "evidence": "fresh_only",
        "id": uuid4().hex,
    }
    write(contained(folder, row["id"] + ".json"), row)
    first = contained(folder, "first.json")
    if not first.exists():
        write(first, row)
    write(head, row)
    return {**row, "first_decisions": load(first)["decisions"]}


def activity_totals(client):
    """Ler só as provas locais deste cadastro. Não estimar autonomia nem assistência."""
    groups = {}
    for item in contained(home(), "act").glob("*/*.json"):
        if item.parent.is_symlink() or item.stem in ("current", "first"):
            continue
        row = load(item)
        if (
            not row
            or row.get("client_id") != digest(name(client))
            or row.get("id") != item.stem
        ):
            continue
        key = row["category"]
        counts = groups.setdefault(
            key,
            {
                "attempts": 0,
                "retests": 0,
                "available": 0,
                "contribution": 0,
                "homologated": 0,
            },
        )
        counts["attempts"] += 1
        counts["retests"] += int(bool(row.get("repeat")))
        decisions = row["decisions"]
        counts["available"] += int(decisions["can_work"] is True)
        counts["contribution"] += int(
            decisions["contribution"] == "passed" and not row.get("draft")
        )
        counts["homologated"] += int(
            decisions["homologation"] == "passed" and not row.get("draft")
        )
    return groups
