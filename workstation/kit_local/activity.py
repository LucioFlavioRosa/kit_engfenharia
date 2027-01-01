"""Prova local de leitura para uma sessão Docker do cliente. Sem dados da resposta no histórico."""

from __future__ import annotations

import http.client
import json
import os
import re
import time

from . import autonomy, integration, journey, own_stack, projects, runtime, stack
from .core import Blocked, contained, home, load, write
from .health import health_signals


def read(port, route, profile, *, health=False):
    row = {"route": route, "profile": profile, "status": "failed", "attempts": []}
    for attempt in range(2):
        connection = http.client.HTTPConnection("127.0.0.1", int(port), timeout=5)
        try:
            connection.request("GET", route, headers={"Accept": "application/json"})
            response = connection.getresponse()
            code = response.status
            media = (response.getheader("Content-Type") or "").split(";")[0].lower()
            row.update(code=code, media=media)
            row["attempts"].append(code)
            if code == 200 and (media == "application/json" or media.endswith("+json")):
                raw = response.read(1048577)
                if len(raw) > 1048576:
                    return row
                try:
                    body = json.loads(raw)
                except (ValueError, RecursionError):
                    return row
                if health:
                    signals = health_signals(body)
                    if signals and own_stack.healthy(signals):
                        row["status"] = "passed"
                    return row
                if isinstance(body, (dict, list)) and (
                    not isinstance(body, dict)
                    or (
                        not body.get("error")
                        and own_stack.healthy(
                            {
                                k: v
                                for k, v in body.items()
                                if k.lower()
                                in {"ok", "ready", "healthy", "success", "status"}
                                and not (k.lower() == "status" and isinstance(v, list))
                            }
                        )
                    )
                ):
                    row["status"] = "passed"
                return row
            if code not in (502, 503, 504):
                return row
        except (OSError, http.client.HTTPException):
            row["attempts"].append("connection")
        finally:
            connection.close()
        if not attempt:
            time.sleep(0.5)
            row["unstable"] = True
    return row


def health_routes(entry):
    """Somente os caminhos locais declarados. Não executar o texto do healthcheck."""
    check = json.dumps((entry.get("healthcheck") or {}).get("test", []))
    return sorted(
        set(
            re.findall(
                r"https?://(?:localhost|127\.0\.0\.1|0\.0\.0\.0)(?::\d+)?(/[\w/.-]*?(?:healthz?|readyz?|saude|readiness|liveness|status)(?:/[\w.-]+)*)\b",
                check,
                re.IGNORECASE,
            )
        )
    )


def operation(port, route, profile, paths, *, entry=None):
    rows = {}
    if not paths:
        return {
            "status": "failed",
            "route": route,
            "health_failed": "sem rota declarada",
            "health": rows,
        }
    for path in paths:
        probe = read(port, path, profile, health=True)
        rows[path] = probe
        if probe["status"] != "passed":
            return {
                "status": "failed",
                "route": route,
                "health_failed": path,
                "health": rows,
            }
    return {**read(entry or port, route, profile), "health": rows}


def identities(config, keys):
    with runtime.compose(config) as invoke:
        ids = invoke("ps", "--quiet", *keys).stdout.split()
    if not ids:
        return {}
    details = json.loads(runtime.docker(["inspect", *ids]).stdout)
    current = {}
    for item in details:
        labels = item["Config"]["Labels"]
        key = labels.get("com.docker.compose.service")
        if (
            key not in keys
            or key in current
            or labels.get("io.kit.local") != config.project
            or labels.get("com.docker.compose.project") != config.project
        ):
            raise Blocked("Confirme a propriedade da sessão e dos serviços.")
        current[key] = [item["Id"], item["Image"]]
    return current


def run(args):
    if args.values in (
        ["start", "auto"],
        ["resume", "auto"],
        ["stop", "auto"],
        ["sync", "auto"],
        ["seed", "auto"],
    ):
        from . import session

        return session.run(args)
    if (
        len(args.values) != 2
        or args.values[0] not in ("start", "resume")
        or len(args.read_route) != 1
        or args.allow_ai
        or args.project_stack
        or args.required_column
        or args.input
        or args.trust
        and not args.apply
    ):
        raise Blocked(
            "Indique work start ou work resume, o serviço e uma rota GET JSON local autorizada."
        )
    action, service = args.values
    route = own_stack.reads(args.read_route)[0]
    if re.search(r"/(healthz?|readyz?|saude|status|ping)$", route, re.IGNORECASE):
        raise Blocked("Selecione uma operação útil além da saúde.")
    env = projects.select(args.client)
    roots = projects.verified(env)
    if env["mode"] != "docker":
        raise Blocked("A sessão de leitura exige um perfil Docker local.")
    for root in roots.values():
        projects.check_credentials(root)
        if projects.describe(root)["dirty"]:
            raise Blocked(
                "Preserve as alterações. Confira em uma cópia limpa separada."
            )
    config = stack.plan(env)
    if service not in config.meta or config.native:
        raise Blocked("Confirme o serviço Docker do perfil local.")
    keys = runtime.execution_order(config, [service])
    services = config.compose["services"]
    simulated = False
    for key in keys:
        entry = services[key]
        values = entry.get("environment") or {}
        if isinstance(values, dict):
            simulated |= any(
                "MOCK" in str(k).upper() and str(v).lower() in ("true", "1", "yes")
                for k, v in values.items()
            )
        if any(
            not mount.endswith(":ro")
            and mount.split(":")[0] not in config.compose.get("volumes", {})
            for mount in entry.get("volumes", [])
        ):
            raise Blocked("A preparação não permite gravar no checkout.")
        if "image" in entry and not integration.valid_image(entry["image"]):
            raise Blocked("Confirme a imagem versionada do serviço.")
        if any(entry.get(k) for k in ("privileged", "network_mode")) or config.meta[
            key
        ].get("role") in ("job", "worker"):
            raise Blocked("Atividade fora do escopo da leitura.")
    if simulated != (args.access_profile == "simulated"):
        raise Blocked(
            "Confirme o perfil declarado da aplicação. Uma simulação não comprova o acesso real."
        )
    report = journey.plan(roots, env)
    activity = {"service": service, "route": route, "profile": args.access_profile}
    signature = autonomy.digest([report["plan_id"], config.fingerprint(), activity])
    output = {
        "activity": activity,
        "requires": keys,
        "scope": "persistent",
        "plan_id": signature,
        "verified": False,
        "requests": report["requests"],
        "discovery": report,
    }
    if not args.apply:
        return output
    if args.approved_plan != signature or not args.trust:
        raise Blocked("Reveja a prévia da atividade e autorize somente o plano atual.")
    marker = contained(
        home(), "daily", env["client"], autonomy.digest(activity) + ".json"
    )
    before = load(marker, {})
    if action == "resume" and before.get("plan_id") != signature:
        raise Blocked(
            "Plano ou revisão mudou. Revalide índices, imagens e dependentes antes de iniciar uma nova sessão."
        )
    proof = runtime.execute(
        env,
        "status" if action == "resume" else "up",
        services=[service],
        trust=True,
        timeout=args.timeout,
    )
    ids = identities(config, keys)
    if set(ids) != set(keys) or action == "resume" and ids != before.get("containers"):
        raise Blocked("A sessão mudou. Refaça a preparação e as provas.")
    ports = proof.get("services", {}).get(service, {}).get("ports", {})
    if len(ports) != 1 or not proof.get("ready"):
        raise Blocked("Exija saúde de todos os serviços e uma porta de leitura local.")
    port = next(iter(ports.values()))
    paths = health_routes(services[service])
    if not paths:
        paths = own_stack.health_paths(config.paths[service])
    proof_read = operation(port, route, args.access_profile, paths)
    if (
        ids != identities(config, keys)
        or report["plan_id"] != journey.plan(roots, env)["plan_id"]
    ):
        raise Blocked("Ambiente alterado durante a leitura. Repita a conferência.")
    output.update(
        operation=proof_read,
        session_ready=not proof_read.get("health_failed"),
        ok=proof_read["status"] == "passed",
        resumed=action == "resume",
        services=proof["services"],
    )
    if output["ok"]:
        output["url"] = f"http://127.0.0.1:{port}"
    output["decisions"] = autonomy.decisions(output)
    output["requests"] = autonomy.requests(report, output)
    output["history"] = autonomy.record(
        env["client"],
        report,
        output,
        activity,
        os.environ.get("KIT_CALLER", "standalone"),
    )
    write(marker, {"plan_id": signature, "containers": ids})
    output["message"] = (
        "Leitura comprovada no perfil local. As demais atividades e a homologação continuam separadas."
        if output["ok"]
        else "A aplicação não confirmou prontidão. A atividade continua bloqueada."
        if proof_read.get("health_failed")
        else "Serviços ativos. A leitura não foi comprovada."
    )
    return output
