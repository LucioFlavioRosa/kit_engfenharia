"""Sessões de leitura e desenvolvimento a partir dos mesmos adaptadores da homologação.

A pasta, o rótulo e a rede pertencem a uma única sessão. Nenhum processo do kit
precisa permanecer rodando. Apenas o encaminhador sem segredos toca a rede local.
"""

from __future__ import annotations

import json
import os
import re
import time
from uuid import uuid4

from . import (
    activity,
    autonomy,
    draft,
    images,
    integration,
    journey,
    local_data,
    own_stack,
    projects,
    refresh,
    resources,
    sandbox,
    validation,
)
from .core import Blocked, contained, home, load, write
from .platform_check import docker

# Destinos fixos. Não interpreta requisições nem repassa credenciais do host.
RELAY = """
import asyncio,sys,json
async def copy(r,w):
    try:
        while data:=await r.read(65536):
            w.write(data)
            await w.drain()
    except OSError: pass
    finally: w.close()
async def link(r,w,host,port):
    try: source,dest=await asyncio.wait_for(asyncio.open_connection(host,port),5)
    except (OSError,TimeoutError):
        w.close()
        return
    await asyncio.gather(copy(r,dest),copy(source,w))
async def main():
    servers=[]
    for key,(host,port) in json.loads(sys.argv[1]).items():
        servers.append(await asyncio.start_server(lambda r,w,h=host,p=port:link(r,w,h,p),'0.0.0.0',int(key)))
    await asyncio.gather(*(s.serve_forever() for s in servers))
asyncio.run(main())
"""


def recipe(roots, report):
    """Uma seleção explícita de perfil nunca é inferida pelo nome do cliente."""
    if any(r.get("lifecycle") == "on_demand" for r in report["components"].values()):
        raise Blocked("Tarefa sob demanda exige um perfil autorizado separado.")
    blockers = [
        r
        for r in report["blockers"]
        if r["code"] not in {"runtime.unresolved", "gates.missing"}
    ]
    if blockers:
        dirty = sorted(r["project"] for r in blockers if r["code"] == "git.dirty")
        if dirty:
            raise Blocked(
                "Há alterações sem commit em "
                + ", ".join(dirty)
                + ". Posso abrir uma cópia de desenvolvimento para testar as edições."
            )
        raise Blocked(
            "A sessão precisa de uma verificação. "
            + " ".join(
                dict.fromkeys(
                    str(r.get("project", "projeto"))
                    + " · "
                    + r.get("action", "Verifique o procedimento local.")
                    for r in blockers
                )
            )
        )
    if report.get("runtime") and not report.get("project_recipe", {}).get("api"):
        plan = report["runtime"]
        return {
            "kind": "generated",
            "api": plan["api"],
            "web": plan["web"],
            "health": [plan["health"]],
            "profiles": plan["profiles"],
            "active_profile": plan["profiles"][0],
            "services": plan["services"],
        }
    selection = own_stack.choose(roots, report["components"])
    alias = selection["api"]["project"]
    paths = own_stack.health_paths(roots[alias])
    for filename in selection["files"]:
        entry = own_stack.compose_files(roots[alias])[filename].get(
            selection["api"]["service"], {}
        )
        paths.extend(activity.health_routes(entry))
    if not paths:
        raise Blocked("Confirme a rota de prontidão da aplicação para a sessão.")
    return {"kind": "compose", "plan": selection, "health": sorted(set(paths))}


def snapshot(roots, folder):
    places = {}
    for alias, path in roots.items():
        target = contained(folder, path.name)
        if target in places.values():
            raise Blocked("As origens usam o mesmo nome de diretório.")
        validation.snapshot(path, target, working_only=True)
        places[alias] = target
    return places


def compose_services(roots, folder, name, bundle, profile):
    plan = bundle["plan"]
    places = snapshot(roots, folder)
    result = {}
    spec, original, probe = own_stack.start_compose(
        roots, plan, places, folder, name, profile, result, []
    )
    targets = {}
    for role, local, default in (("api", "8000", 8000), ("web", "8001", 80)):
        if role not in plan:
            continue
        service = plan[role]["service"]
        port = own_stack.exposed(places[plan[role]["project"]], default)
        published = original["services"][service].get("ports") or []
        if len(published) == 1:
            port = int(published[0]["target"])
        targets[local] = [service, port]
    # Não copiar o ambiente do Compose para o histórico.
    db = {}
    for key, svc in spec["services"].items():
        if integration.postgres_image(svc.get("image")):
            values = svc.get("environment", {})
            db[key] = {
                "image": svc["image"],
                "environment": {
                    k: values[k]
                    for k in ("POSTGRES_USER", "POSTGRES_DB")
                    if k in values
                },
            }
    return {
        "targets": targets,
        "probe": probe["id"],
        "db": db,
        "services": sorted(spec["services"]),
    }


def generated_services(roots, folder, name, report):
    """Compose de dependências, API ASGI e Vite com proxy e perfis declarados."""
    original = report["runtime"]
    plan = {**original, "profiles": original["profiles"][:1]}
    api, web = plan["api"], plan["web"]
    options = integration.policy(
        {"services": plan["services"], "database": plan["database"]}
    )
    built = {}
    for alias in (api, web):
        validation.snapshot(roots[alias], contained(folder, alias), working_only=True)
        resources.measure(1, folder)
        mode = report["components"][alias]["build"]
        tag, state = images.prepare(roots[alias], mode)
        identity = integration.resolve(tag)
        sandbox.architecture(identity)
        built[alias] = (identity, state)
    refs = {
        k: own_stack.verified_image(
            plan["postgres"] if k == "postgres" else integration.CATALOG[k]
        )["id"]
        for k in options["services"]
    }
    probe = own_stack.verified_image(own_stack.PROBE)
    config = integration.start_dependencies(options, 1, name, refs)[0]
    proof = sandbox.migrate(
        name + "-postgres0",
        folder / api,
        report["components"][api]["migrations"],
        plan["database"],
    )
    services = sandbox.applications(plan, built, folder, config, name)
    allocation = own_stack.budget(services, folder)
    for key, svc in services.items():
        svc.update(own_stack.service_limits(allocation))
        svc["container_name"] = name + "-own-" + key
        svc["command"][-1] = svc["command"][-1].replace(
            "mkdir /tmp/app", "mkdir -p /tmp/app"
        )
    if report.get("develop"):
        refresh.vite(services["web0"])
        refresh.template(folder / "kit-compose.json", services, name)
    file = folder / "run.json"
    write(
        file,
        {
            "services": services,
            "networks": {"default": {"external": True, "name": name}},
        },
    )
    try:
        docker(
            ["compose", "-p", name, "-f", str(file), "up", "--no-build", "-d"],
            timeout=240,
        )
    finally:
        file.unlink(missing_ok=True)
    return {
        "targets": {"8000": ["api0", 8000], "8001": ["web0", 5173]},
        "probe": probe["id"],
        "database": plan["database"],
        "migration": proof,
        "services": sorted([*services, *refs]),
        "active_profile": plan["profiles"][0],
    }


def relay(name, launch):
    network = name + "-edge"
    label = "io.kit.local=" + name
    docker(["network", "create", "--label", label, network])
    publish = []
    for port in launch["targets"]:
        publish.extend(["-p", "127.0.0.1::" + port])
    ident = docker(
        [
            "run",
            "-d",
            "--name",
            network,
            "--network",
            network,
            "--read-only",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "--label",
            label,
            "--label",
            "io.kit.forward=" + name,
            *publish,
            launch["probe"],
            "python",
            "-B",
            "-c",
            RELAY,
            json.dumps(launch["targets"]),
        ]
    ).stdout.strip()
    docker(["network", "connect", name, ident])
    return {port: sandbox.port(name, "edge", int(port)) for port in launch["targets"]}


def owned(name):
    if not re.fullmatch(r"kit-day-[0-9a-f]{32}", name):
        raise Blocked("Identificador inesperado para a sessão.")
    values = docker(
        ["ps", "-aq", "--no-trunc", "--filter", "label=io.kit.local=" + name]
    ).stdout.split()
    if not values:
        return {}
    rows = json.loads(docker(["inspect", *values]).stdout)
    result = {}
    for row in rows:
        alias = row["Name"].lstrip("/")
        if row["Config"]["Labels"].get("io.kit.local") != name or not re.fullmatch(
            name + r"-(?:edge|postgres0|azurite0|own-[\w.-]+)", alias
        ):
            raise Blocked("Não foi possível confirmar a propriedade da sessão.")
        result[alias] = [row["Id"], row["Image"], row["State"]["Status"]]
    return result


def validate_live(ticket):
    launch = ticket["launch"]
    name = ticket["name"]
    ids = owned(name)
    if (
        ids != ticket["ids"]
        or len(ids) != len(launch["services"]) + 1
        or any(v[2] != "running" for v in ids.values())
    ):
        raise Blocked(
            "Sessão interrompida ou substituída. Encerre a sessão antes de recomeçar."
        )
    edge = ids[name + "-edge"][0]
    for port, host in ticket["ports"].items():
        if docker(["port", edge, port]).stdout.strip() != f"127.0.0.1:{host}":
            raise Blocked("Porta local da sessão mudou. Não use a URL anterior.")


def discard_retired(ticket):
    """Só imagens substituídas nesta sessão, sem referências e ainda com o rótulo original."""
    if not ticket.get("retired"):
        return
    label = "label=io.kit.local=" + ticket["name"]
    dangling = docker(
        [
            "image",
            "ls",
            "--no-trunc",
            "--quiet",
            "--filter",
            label,
            "--filter",
            "dangling=true",
        ]
    ).stdout.split()
    for ident in sorted(set(ticket["retired"]).intersection(dangling)):
        if re.fullmatch(r"sha256:[0-9a-f]{64}", ident):
            status = docker(
                ["image", "rm", "--no-prune", ident], check=False, timeout=120
            )
            if status.returncode:
                raise Blocked(
                    "A imagem anterior ainda está em uso. Os serviços foram encerrados. Confira antes de repetir a limpeza da sessão."
                )


def end(ticket, marker):
    """Remover por identificador após conferir rótulo, nome e vínculo com o registro."""
    name = ticket["name"]
    rows = owned(name)
    if "ids" in ticket and any(
        alias not in ticket["ids"] or ticket["ids"][alias][:2] != ids[:2]
        for alias, ids in rows.items()
    ):
        raise Blocked(
            "A identidade da sessão mudou. Preserve os recursos e confira a origem."
        )
    if rows:
        docker(
            ["container", "rm", "--force", "-v", *[row[0] for row in rows.values()]],
            timeout=120,
        )
    label = "label=io.kit.local=" + name
    nets = docker(
        [
            "network",
            "ls",
            "--no-trunc",
            "--filter",
            label,
            "--format",
            "{{.ID}} {{.Name}}",
        ]
    ).stdout
    for line in nets.splitlines():
        ident, _, alias = line.partition(" ")
        if alias in (name, name + "-edge") and re.fullmatch("[0-9a-f]{64}", ident):
            docker(["network", "rm", ident])
    tags = docker(
        ["image", "ls", "--filter", label, "--format", "{{.Repository}}:{{.Tag}}"]
    ).stdout.split()
    for tag in tags:
        if re.fullmatch("kit-own:" + name[-32:] + r"-[a-zA-Z0-9][a-zA-Z0-9_.-]*", tag):
            docker(["image", "rm", tag], timeout=120)
    discard_retired(ticket)
    folder = contained(marker.parent, name)
    if folder.exists():
        resources.cleanup(folder)
    marker.unlink(missing_ok=True)


def readiness(ticket, initial):
    name = ticket["name"]
    ports = ticket["ports"]
    launch = ticket["launch"]
    entry = ports.get("8001", ports["8000"])
    goal = ticket["goal"]
    cols = goal["columns"]
    if "database" in launch:
        db = own_stack.check_schema(
            name + "-postgres0", "postgres", launch["database"], cols
        )
    else:
        db = own_stack.schema({"services": launch["db"]}, name, None, cols)
    if (cols and db["status"] != "structure_verified") or db["status"] in (
        "missing",
        "failed",
        "ambiguous",
    ):
        return {
            "status": "failed",
            "database": db,
            "reason": "Estrutura obrigatória sem prova.",
        }
    deadline = time.monotonic() + (90 if initial else 3)
    while True:
        operation = activity.operation(
            ports["8000"], goal["route"], goal["profile"], ticket["health"], entry=entry
        )
        if (
            operation.get("status") == "passed"
            or operation.get("code") in (200, 401, 403, 429)
            or time.monotonic() >= deadline
        ):
            break
        if operation.get("health_failed") and any(
            v.get("code") == 200
            for v in operation["health"].values()
            if v["status"] == "failed"
        ):
            break
        time.sleep(1)
    if "8001" in ports and not operation.get("health_failed"):
        try:
            import http.client

            conn = http.client.HTTPConnection("127.0.0.1", entry, timeout=6)
            try:
                conn.request("GET", "/")
                response = conn.getresponse()
                rendered = (
                    response.status == 200
                    and response.getheader("Content-Type", "").split(";")[0]
                    == "text/html"
                    and b"<html" in response.read(65536).lower()
                )
            finally:
                conn.close()
        except (OSError, http.client.HTTPException):
            rendered = False
        if not rendered:
            operation.update(status="failed", reason="Interface HTML indisponível.")
        operation["web"] = rendered
    return {**operation, "database": db}


def run(args):
    action = args.values[0]
    env = projects.select(args.client)
    client = env["client"]
    marker = contained(home(), "sessions", autonomy.digest(client)[:24] + ".json")
    previous = load(marker, {})
    if args.allow_ai or args.input or args.trust and not args.apply:
        raise Blocked("Confira o escopo local e a prévia do plano.")
    if previous and previous.get("client") != client:
        raise Blocked("A sessão não pertence ao cliente.")
    if action == "stop":
        if not previous:
            return {"message": "Não há sessão automática aberta.", "can_work": False}
        if getattr(args, "approve_migration", False) or getattr(args, "develop", False):
            raise Blocked("Confira o encerramento da sessão sem parâmetros de edição.")
        token = autonomy.digest(
            [
                "stop",
                client,
                previous["name"],
                previous.get("content"),
                previous.get("seeded"),
            ]
        )
        if args.apply:
            if args.approved_plan != token or not args.trust:
                raise Blocked("Confira a sessão e a prévia antes de encerrar.")
            end(previous, marker)
        return {
            "plan_id": token,
            "can_work": False,
            "message": "Sessão encerrada."
            if args.apply
            else "Encerrar apenas os serviços e dados temporários desta sessão.",
        }
    if action in ("resume", "sync", "seed") and (not previous or "ids" not in previous):
        raise Blocked(
            "Nenhuma sessão ativa comprovada. Confira a sessão anterior e inicie novamente."
        )
    if env["mode"] != "docker":
        raise Blocked("Sessão automática exige o perfil Docker.")
    roots = projects.verified(env)
    report = journey.plan(roots, env)
    develop = getattr(args, "develop", False) or previous.get("develop", False)
    if (
        previous
        and bool(previous.get("develop")) != develop
        or action in ("sync", "seed")
        and not develop
    ):
        raise Blocked(
            "Para editar, inicie uma sessão de desenvolvimento separada. Preserve a consulta existente."
        )
    if develop:
        report["blockers"] = [r for r in report["blockers"] if r["code"] != "git.dirty"]
        report["develop"] = True
    spec = recipe(roots, report)
    report["project_recipe"] = spec
    report["blockers"] = [
        r for r in report["blockers"] if r["code"] != "runtime.unresolved"
    ]
    if previous and not args.read_route and not args.required_column:
        goal = previous["goal"]
    else:
        paths = own_stack.reads(args.read_route)
        if (
            len(paths) != 1
            or re.search(
                r"/(?:healthz?|readyz?|saude|status|ping|readiness|liveness)$",
                paths[0],
                re.IGNORECASE,
            )
            or paths[0] in spec["health"]
        ):
            raise Blocked("Confirme uma consulta GET útil, além da saúde da aplicação.")
        goal = {
            "route": paths[0],
            "profile": args.access_profile,
            "columns": own_stack.required_columns(args.required_column),
        }
    if spec["kind"] == "generated" and goal["profile"] != "simulated":
        raise Blocked("A receita local declara perfil simulado. Confirme a simulação.")
    token = autonomy.digest([client, report["plan_id"], spec, goal])
    state = {}
    rows = []
    sample = action == "seed"
    if develop:
        if previous and previous.get("goal") != goal:
            raise Blocked(
                "A consulta ou perfil mudou. Confira o objetivo da sessão ativa."
            )
        state = draft.describe(roots, report, spec, previous)
        if previous.get("pending"):
            draft.retry_changes(state, previous, spec)
        if sample:
            if (
                previous.get("seeded")
                or previous.get("edited")
                or state["updates"]
                or len(state["samples"]) != 1
            ):
                raise Blocked(
                    "Os exemplos exigem uma sessão privada nova, uma única fonte de dados fictícios e nenhuma edição."
                )
            alias, path = state["samples"][0]
            if path in draft.initial_changes(roots[alias]):
                raise Blocked(
                    "A fonte de exemplos mudou. Use os dados fictícios originais revisados."
                )
            rows = local_data.plan(roots, state["samples"], True)
        elif state["migrations"]:
            rows = local_data.plan(roots, state["migrations"], False)
        token = autonomy.digest(
            [
                token,
                action,
                previous.get("name"),
                previous.get("content"),
                previous.get("pending"),
                state["content"],
                rows,
                args.no_index,
            ]
        )
    if getattr(args, "approve_migration", False) and not (
        develop and rows and not sample and args.apply
    ):
        raise Blocked("A autorização só vale para a migração aditiva na prévia atual.")
    result = {
        "scope": "persistent",
        "recipe": spec,
        "activity": goal,
        "plan_id": token,
        "verified": False,
        "requests": autonomy.requests(report, {}),
        "draft": develop,
        "purpose": "development" if develop else "read",
        "action": action,
        "can_work": False,
    }
    if develop:
        result.update(
            content_id=state["content"],
            updates={
                k: {
                    "service": d["service"],
                    "kinds": d["kinds"],
                    "changes": {kind: len(v) for kind, v in d["changes"].items()},
                }
                for k, d in state["updates"].items()
            },
            samples=len(state["samples"]),
            sample_candidates=state["sample_candidates"],
            migration="approval_required" if state["migrations"] else "none",
        )
        if rows:
            result["database_action"] = {
                "kind": "sample" if sample else "additive_migration",
                "statements": len(rows),
            }
    if previous and not develop and previous.get("plan_id") != token:
        raise Blocked(
            "A origem, a revisão ou a operação mudou. Encerre a sessão anterior e revalide."
        )
    if not args.apply:
        if develop:
            result["message"] = (
                "Revise os dados fictícios antes de autorizar a carga local."
                if sample
                else "Confirme a migração aditiva antes de atualizar o banco temporário."
                if rows
                else "Confira as alterações para a sessão de desenvolvimento. A entrega continuará pendente."
            )
        return result
    if not args.trust or args.approved_plan != token:
        raise Blocked("Examine e autorize a prévia atual antes de iniciar.")
    if previous and "ids" not in previous:
        raise Blocked("Sessão interrompida. Use work stop auto antes de reiniciar.")
    if develop and state["migrations"] and not args.approve_migration:
        raise Blocked(
            "Confirme a migração aditiva com a equipe antes de aplicá-la na base privada."
        )
    ticket = dict(previous) or {
        "name": "kit-day-" + uuid4().hex,
        "client": client,
        "develop": develop,
        "goal": goal,
        "health": spec["health"],
        "plan_id": token,
    }
    folder = contained(marker.parent, ticket["name"])
    if develop:
        targets = state["updates"] if previous else roots
        result["indexes"] = (
            draft.index_changes(args, env, roots, targets) if targets else {}
        )
        if draft.describe(roots, report, spec, previous)["content"] != state["content"]:
            raise Blocked("O conteúdo mudou após a prévia. Confira a edição e repita.")
    try:
        if not previous:
            write(marker, ticket)
            folder.mkdir(mode=0o700)
            if spec["kind"] == "compose":
                launch = compose_services(
                    roots, folder, ticket["name"], spec, goal["profile"]
                )
            else:
                launch = generated_services(roots, folder, ticket["name"], report)
            ticket["launch"] = launch
            ticket["ports"] = relay(ticket["name"], launch)
            ticket["ids"] = owned(ticket["name"])
            if develop:
                ticket["template"] = autonomy.digest(load(folder / "kit-compose.json"))
            write(marker, ticket)
        elif develop:
            result["recovered"] = refresh.recover(ticket, owned(ticket["name"]))
        validate_live(ticket)
        if develop:
            if previous and state["updates"]:
                ticket["pending"] = draft.intent(state)
                write(marker, ticket)
                result["refreshed"] = refresh.update(
                    ticket, roots, folder, spec, report, state["updates"], owned, marker
                )
                ticket["edited"] = True
                validate_live(ticket)
            if rows:
                result["database_action"] = local_data.apply(ticket, rows, sample)
                if sample:
                    ticket["seeded"] = True
            ticket.update(
                tree=state["tree"],
                content=state["content"],
                contract=state["contract"],
                plan_id=token,
            )
            ticket.pop("pending", None)
            write(marker, ticket)
        op = readiness(
            ticket,
            not previous or bool(result.get("refreshed") or result.get("recovered")),
        )
        validate_live(ticket)
        if journey.plan(roots, env)["plan_id"] != report["plan_id"] or (
            develop
            and any(draft.files(root) != state["tree"][k] for k, root in roots.items())
        ):
            raise Blocked("O projeto mudou durante a prova da atividade.")
    except Exception:
        if not previous and marker.exists():
            end(ticket, marker)
        raise
    result.update(
        operation=op,
        session_ready=not op.get("health_failed")
        and (bool(previous) or op["status"] == "passed"),
        resumed=bool(previous),
        ok=op["status"] == "passed",
        services=ticket["launch"]["services"],
        resources=autonomy.digest(ticket["ids"]),
    )
    if not result["ok"]:
        result["stack"] = op
    result["decisions"] = autonomy.decisions(result)
    result["can_work"] = result["decisions"]["can_work"]
    result["requests"] = autonomy.requests(report, result)
    if develop:
        report["plan_id"] = token
    category = (
        "edit" if result.get("updates") else "open" if action == "start" else action
    )
    result["activity_type"] = category
    result["history"] = autonomy.record(
        client,
        report,
        result,
        {**goal, "mode": result["purpose"], "activity": category},
        os.environ.get("KIT_CALLER", "standalone"),
    )
    if result["can_work"]:
        result["url"] = "http://127.0.0.1:" + str(
            ticket["ports"].get("8001", ticket["ports"]["8000"])
        )
        result["message"] = (
            (
                "Rascunho ativo. Consulta confirmada em "
                if develop
                else "Sessão ativa. Consulta confirmada em "
            )
            + result["url"]
            + ". Homologação e contribuição exigem provas próprias."
        )
        if (
            develop
            and state["samples"]
            and not ticket.get("edited")
            and not ticket.get("seeded")
        ):
            result["message"] += (
                " Encontrei uma possível carga de exemplo. Confira os dados fictícios antes de autorizar."
            )
        elif develop and state["sample_candidates"]:
            result["message"] += (
                " Há uma possível carga do projeto para revisão técnica. Nenhum script foi executado pelo assistente de carga."
            )
    else:
        relevant = [
            r
            for r in result["requests"]
            if r["blocked"] in {"read", "health", "web", "schema", "start"}
        ]
        result["message"] = "A sessão não comprovou a atividade. " + (
            " ".join(r["evidence"][0] + " · " + r["request"] for r in relevant)
            or "Confira a leitura e a disponibilidade da aplicação com a equipe técnica."
        )
        if not previous:
            end(ticket, marker)
            result["closed"] = True
    return result
