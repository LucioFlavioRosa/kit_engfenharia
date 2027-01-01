"""Preparação e operação local com Claude Code ou Codex."""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import subprocess
import sys
import time
from contextlib import nullcontext
from datetime import date, timedelta
from importlib import metadata
from pathlib import Path

import psutil
from quality_gates import VERSION, history
from quality_gates.common import SetupError
from quality_gates.redaction import sanitize

from . import (
    diagnostics,
    indexing,
    pilot,
    plans,
    platform_check,
    preparation,
    projects,
    runtime,
    stack,
)
from . import experience as ex
from . import maintenance as manager
from . import validation as gate_run
from .core import Blocked, contained, exclusive, home, load, run
from .credentials import CredentialBlock

try:
    WORKSTATION_VERSION = metadata.version("kit-consultoria")
except metadata.PackageNotFoundError:
    WORKSTATION_VERSION = "local"

CONFIGURE = ("install", "repair", "update", "rollback", "uninstall")
COMMANDS = (
    "doctor",
    "dependencies",
    "init",
    "connect",
    "qualify",
    "work",
    "profile",
    "prepare",
    "env",
    "environments",
    "use",
    "guide",
    "start",
    "finish",
    "remember",
    "resume",
    "metrics",
    "pilot",
    "benchmark",
    "review",
    "gates",
    "audit",
    "compare",
    *CONFIGURE,
    *runtime.ACTIONS,
)
READ = {
    "compare",
    "doctor",
    "environments",
    "guide",
    "status",
    "stats",
    "logs",
    "resume",
    "audit",
}


def parse(argv):
    parser = argparse.ArgumentParser(
        prog="kit",
        description=__doc__,
        allow_abbrev=False,
        epilog="Comece com kit doctor. Use kit init --client loja --root PASTA --repo api=URL. A prévia é o padrão para alterações. Use --apply depois de conferi-la.",
    )
    parser.add_argument("action", choices=COMMANDS)
    parser.add_argument(
        "values",
        nargs="*",
        help="cliente, ferramentas, operação de env, pilot ou metrics",
    )
    parser.add_argument(
        "--human-review",
        action="store_true",
        help="gerar um pedido local de revisão humana sem envio",
    )
    parser.add_argument(
        "--required-column",
        action="append",
        default=[],
        help="tabela.coluna do contrato local",
    )
    parser.add_argument(
        "--develop",
        action="store_true",
        help="sessão de desenvolvimento isolada, sem homologação",
    )
    parser.add_argument(
        "--approve-migration",
        action="store_true",
        help="autorizar migração aditiva revisada nesta prévia",
    )
    parser.add_argument("--approved-plan", help="identidade da prévia autorizada")
    parser.add_argument(
        "--project-stack",
        action="store_true",
        help="ensaio isolado de Compose previamente conferido",
    )
    parser.add_argument(
        "--read-route",
        action="append",
        default=[],
        help="GET JSON autorizado do projeto local",
    )
    parser.add_argument(
        "--access-profile", choices=("anonymous", "simulated"), default="anonymous"
    )
    parser.add_argument("--client", help="identificador local do cliente")
    parser.add_argument(
        "--workspace",
        type=Path,
        help="ficha JSON com o cliente e os repositórios autorizados",
    )
    parser.add_argument("--root", type=Path, help="pasta exclusiva do cliente")
    parser.add_argument(
        "--repo",
        dest="repos",
        action="append",
        default=[],
        help="apelido=URL autorizada, repetível",
    )
    parser.add_argument(
        "--local", action="store_true", help="autoriza origens Git locais de teste"
    )
    parser.add_argument("--project", help="selecione o repositório por apelido")
    parser.add_argument(
        "--mode",
        choices=platform_check.MODES,
        help="docker por padrão, hybrid ou native",
    )
    parser.add_argument("--service", dest="services", action="append", default=[])
    parser.add_argument("--timeout", type=int, default=75)
    change = parser.add_mutually_exclusive_group()
    change.add_argument("--apply", action="store_true", help="aplicar a ação descrita")
    change.add_argument(
        "--dry-run", action="store_true", help="apenas conferir a prévia"
    )
    parser.add_argument(
        "--trust", action="store_true", help="autorizar scripts e imagens após inspeção"
    )
    parser.add_argument(
        "--confirm", help="repetir o cliente para confirmar operações sensíveis"
    )
    parser.add_argument(
        "--allow-ai", action="store_true", help="somente review e com política aprovada"
    )
    parser.add_argument(
        "--validate",
        action="store_true",
        help="verificar as validações obrigatórias ao iniciar o dia",
    )
    parser.add_argument(
        "--remote",
        action="store_true",
        help="consultar o inventário de PRs no provedor cadastrado",
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--index", action="store_true")
    group.add_argument(
        "--no-index",
        action="store_true",
        help="Dispensar índice opcional com autorização do cliente",
    )
    parser.add_argument(
        "--provision",
        action="store_true",
        help="autorizar dependências básicas ausentes durante prepare",
    )
    parser.add_argument(
        "--integrated",
        action="store_true",
        help="Qualificação com serviços descartáveis do CI",
    )
    parser.add_argument("--json", action="store_true")
    parser.add_argument(
        "--level", choices=("guided", "summary", "direct"), default="summary"
    )
    guide = parser.add_mutually_exclusive_group()
    guide.add_argument(
        "--skip", action="store_true", help="pular a orientação deste cliente"
    )
    guide.add_argument("--resume", action="store_true", help="retomar a orientação")
    parser.add_argument(
        "--details",
        action="store_true",
        help="consultar serviços e consumo em environments",
    )
    parser.add_argument(
        "--auth",
        action="store_true",
        help="consultar o estado do login dos agentes locais",
    )
    parser.add_argument(
        "--refresh-ci",
        action="store_true",
        help="consultar o PR no provedor autorizado durante resume",
    )
    parser.add_argument("--session", help="código anônimo do ensaio")
    parser.add_argument("--input", type=Path)
    parser.add_argument(
        "--retry-pending",
        action="store_true",
        help="retomar gates aprovados da última rodada interrompida",
    )
    parser.add_argument(
        "--ci-evidence",
        action="append",
        default=[],
        help="apelido=relatório JSON de uma execução confiável do CI",
    )
    parser.add_argument(
        "--repeat",
        type=int,
        choices=range(1, 6),
        default=1,
        help="rodadas consecutivas de homologação de um projeto",
    )
    parser.add_argument(
        "--auto-plan",
        action="store_true",
        help="propor novamente as verificações a partir do CI",
    )
    parser.add_argument(
        "--build-images",
        action="store_true",
        help="incluir receitas isoladas no plano automático",
    )
    parser.add_argument(
        "--existing",
        action="store_true",
        help="conferir o Compose ativo sem assumir o controle da pilha",
    )
    parser.add_argument(
        "--against", type=Path, help="relatório JSON do CI para compare"
    )
    parser.add_argument(
        "--output", type=Path, help="gravar relatório dos gates em arquivo novo"
    )
    engine = parser.add_mutually_exclusive_group()
    engine.add_argument(
        "--image", help="imagem Docker local de gates com versão explícita"
    )
    engine.add_argument(
        "--host",
        action="store_true",
        help="executar gates no ambiente nativo após autorização",
    )
    parser.add_argument("--pr", type=int)
    parser.add_argument("--ci", choices=ex.OUTCOMES)
    parser.add_argument("--decision", choices=ex.DECISIONS)
    parser.add_argument("--day", type=date.fromisoformat)
    parser.add_argument("--since", type=date.fromisoformat)
    parser.add_argument("--outcome", choices=pilot.STATES)
    parser.add_argument("--omissions", type=int)
    parser.add_argument("--ineligible", action="store_true")
    parser.add_argument("--idle-minutes", type=int)
    parser.add_argument(
        "--version",
        action="version",
        version=f"kit-consultoria {WORKSTATION_VERSION} · quality-gates {VERSION}",
    )
    pos = argv.index("--") if "--" in argv else len(argv)
    args = parser.parse_intermixed_args(argv[:pos])
    args.extra = argv[pos + 1 :]
    return args


def choice(args, env):
    keys = list(env["repos"])
    if args.project and args.project not in keys:
        raise Blocked("Projeto não cadastrado para este cliente.")
    return [args.project] if args.project else keys


def one(args, env):
    keys = choice(args, env)
    if len(keys) != 1:
        raise Blocked("Escolha um único repositório com --project.")
    return projects.verified(env)[keys[0]]


def preview(args):
    return not args.apply and args.action not in READ


def checked(result, *, message="Operação concluída.", state="concluído"):
    if (
        result.get("blocked")
        or result.get("ready") is False
        or result.get("ok") is False
    ):
        result["state"] = "bloqueado"
        message = "Há verificações pendentes. Confira os detalhes antes de continuar."
    result.setdefault("state", state)
    result.setdefault("message", message)
    return result


def discovery_for(env, args=None):
    from . import discovery, journey

    roots = projects.verified(env)
    return (
        journey.plan(roots, env, args)
        if (
            len(roots) > 1
            or not any((p / "quality-gates.toml").is_file() for p in roots.values())
        )
        and env["mode"] == "docker"
        and not any(
            manager.policy(r) or (r / "kit.validation.toml").exists()
            for r in roots.values()
        )
        else discovery.inspect(roots)
    )


def discovery_preview(env, args=None):
    """Manter o contrato da prévia integral mesmo quando faltam ferramentas na estação."""
    from . import journey

    report = (
        discovery_for(env, args) if args and args.project_stack else discovery_for(env)
    )
    return journey.preview(report) if "plan_id" in report else {"discovery": report}


def diagnostic(env, mode=None, auth=False):
    if env and mode and env["mode"] != mode:
        raise Blocked("O modo diverge do cadastro do cliente.")
    required = set()
    if env:
        for folder in projects.verified(env).values():
            settings = manager.policy(folder).get("kit", {})
            required.update(settings.get("tools", []))
    mode = env["mode"] if env else mode or "docker"
    info = platform_check.diagnose(mode, required)
    if auth:
        info["authentication"] = platform_check.authentication()
        for key, value in info["authentication"].items():
            if value != "active":
                target = info["issues"] if key in required else info["warnings"]
                target.append(f"Confira o acesso de {key} antes da revisão real.")
        info["state"] = (
            "bloqueado"
            if info["issues"]
            else "parcial"
            if info["warnings"]
            else "pronto"
        )
    if env:
        info["discovery"] = discovery_for(env)
        info["issues"].extend(
            f"{b['project']} · {b['action']}" for b in info["discovery"]["blockers"]
        )
        info["client"] = env["client"]
        info["projects"] = {}
        for alias, root in projects.verified(env).items():
            try:
                report = (
                    manager.diagnose(
                        root, auth=info["authentication"], docker_mode=mode == "docker"
                    )
                    if auth
                    else manager.diagnose(root, docker_mode=mode == "docker")
                )
                if not report["ready"]:
                    if "reason" in report:
                        info.setdefault("reason", report["reason"])
                        info["issues"].append(f"{alias} · {report['message']}")
                    else:
                        info["issues"].append(
                            f"{alias} precisa de configuração. Confira os requisitos do projeto."
                        )
                if any(c["status"] == "warning" for c in report["checks"]):
                    info["warnings"].append(
                        f"{alias} tem recursos opcionais indisponíveis."
                    )
                info["projects"][alias] = report
            except (SetupError, ValueError, KeyError, OSError):
                info["issues"].append(
                    f"Verifique kit install --client {env['client']} --project {alias}."
                )
        info["state"] = (
            "bloqueado"
            if info["issues"]
            else "parcial"
            if info["warnings"]
            else "pronto"
        )
    return checked(
        info,
        message=(
            info["issues"]
            + info["warnings"]
            + [
                "Ferramentas e login conferidos. Testes não executados."
                if auth
                else "Ferramentas verificadas. Login e testes não executados."
            ]
        )[0],
    )


def required_indexes(env):
    return [
        alias
        for alias, root in projects.verified(env).items()
        if "codegraph" in manager.policy(root).get("kit", {}).get("tools", [])
    ]


def configure(args, env, action):
    results = {}
    keys = choice(args, env)
    indexed = indexing.selected(args, env) if args.action == "prepare" else []
    if action == "uninstall" and args.apply and args.confirm != env["client"]:
        raise Blocked("Confirme a desinstalação local com --confirm CLIENTE.")
    # Validar todos os projetos antes da primeira gravação.
    for apply in [False, True] if args.apply else [False]:
        for key in keys:
            if action in ("rollback", "uninstall"):
                results[key] = manager.undo(
                    env, key, apply=apply, all_changes=action == "uninstall"
                )
            else:
                results[key] = manager.configure(
                    env,
                    key,
                    action=action,
                    index=args.index or key in indexed,
                    apply=apply,
                    **({"auth": True} if args.auth else {}),
                )
    return results


def global_command(args):
    a = args.action
    if (
        a == "metrics"
        and args.client
        and args.values in (["start"], ["draft"], ["cancel"])
    ):
        # O ensaio de primeiro uso inclui o tempo gasto no cadastro.
        return metrics(args, {"client": projects.name(args.client)})
    if a == "compare":
        if not args.input or not args.against:
            raise Blocked("Use --input LOCAL.json --against CI.json.")
        return gate_run.compare(load(args.input), load(args.against))
    if a == "environments":
        db = projects.registry()
        rows = {}
        for key, v in db["clients"].items():
            rows[key] = {
                "mode": v["mode"],
                "projects": list(v["repos"]),
                "blocked": v["blocked"],
            }
            if args.details:
                try:
                    config = stack.plan(v)
                    if config.native:
                        rows[key]["native"] = sorted(config.native)
                    else:
                        rows[key]["status"] = runtime.execute(v, "status")
                        rows[key]["stats"] = runtime.execute(v, "stats")
                except (Blocked, SetupError, OSError, ValueError):
                    rows[key]["unavailable"] = True
        return {"active": db["active"], "clients": rows}
    if a == "dependencies":
        if not args.values:
            raise Blocked(
                "Indique as ferramentas desejadas. Use git, node, docker, codegraph, claude ou codex."
            )
        result = platform_check.dependencies(args.values, apply=args.apply)
        return {
            "tools": result,
            "ok": not args.apply or all(row["verified"] for row in result),
        }
    if a == "use":
        if len(args.values) != 1:
            raise Blocked("Use kit use CLIENTE --apply.")
        key = args.values[0]
        return {
            "client": (projects.activate(key) if args.apply else projects.select(key))[
                "client"
            ]
        }
    if a == "doctor":
        return diagnostic(
            projects.select(args.client) if args.client else None, args.mode, args.auth
        )
    if a == "init" or (a == "prepare" and (args.root or args.repos)):
        if not args.client:
            raise Blocked("Informe o destino com --client.")
        data = projects.register(
            args.client,
            args.root,
            args.repos,
            mode=args.mode,
            local=args.local,
            apply=args.apply,
        )
        if data["blocked"]:
            data["message"] = (
                "Cadastro incompleto. Confira o acesso e retome com kit init --client "
                + args.client
                + " --apply."
            )
            return data
        if a == "init" or not args.apply or (args.workspace and not args.trust):
            if args.apply:
                data["message"] = (
                    "Confira as políticas e os serviços com kit prepare --client "
                    + args.client
                    + "."
                )
                if a == "prepare":
                    data["state"] = "parcial"
            return data
    return None


def metrics(args, env):
    if args.action == "metrics":
        client = env["client"]
        if args.values:
            if (
                args.input
                or len(args.values) != 1
                or args.values[0] not in ("start", "draft", "pr", "cancel")
            ):
                raise Blocked(
                    "Use kit metrics start, draft, pr ou cancel com --session."
                )
            return ex.session_clock(client, args.session, args.values[0], args.apply)
        record = None
        if args.input:
            record = ex.complete_record(client, args.session, load(args.input))
        sessions = ex.metrics(
            client, record=record if args.apply else None, session=args.session
        )
        if record is not None and args.apply:
            ex.clock_path(client).unlink(missing_ok=True)
        from .autonomy import activity_totals

        return {
            "sessions": sessions,
            "activities": activity_totals(client),
            "timings": ex.timings(client),
            "assessment": ex.assessment(sessions),
        }
    repo = one(args, env)
    since = args.since or pilot.today() - timedelta(days=29)
    if since > pilot.today() or since < date.min + timedelta(days=1):
        raise Blocked("Confira o início da janela de 30 dias.")
    if args.values == ["sync"]:
        if bool(args.input) == args.remote:
            raise Blocked(
                "Use --input LISTA.json ou --remote para consultar o provedor."
            )
        if args.remote:
            from .ci import inventory

            rows = inventory(
                env["repos"][args.project or next(iter(env["repos"]))], since
            )
        else:
            rows = load(args.input)
        with manager.inside(repo):
            count = pilot.sync(
                history.location().with_name("kit-pilot.sqlite3"),
                rows,
                apply=args.apply,
            )
            return {
                "planned": count,
                "source": "remote" if args.remote else "file",
                **pilot.report(since),
            }
    if args.input:
        raise Blocked("Use kit pilot sync --input LISTA.json.")
    with manager.inside(repo):
        if args.values == ["add"]:
            if (
                not args.pr
                or args.pr < 1
                or not args.outcome
                or (args.day and args.day > pilot.today())
            ):
                raise Blocked(
                    "Informe --pr N e --outcome alerts, silent, failed ou missed. Use data passada ou atual."
                )
            pilot.record(
                history.location().with_name("kit-pilot.sqlite3"),
                str(args.pr),
                args.day or pilot.today(),
                not args.ineligible,
                args.outcome,
                args.omissions,
                apply=args.apply,
            )
        elif args.values not in (["report"], []):
            raise Blocked("Use kit pilot add, sync ou report.")
        return pilot.report(since)


def review_paths(extra, root):
    values = []
    i = 0
    while i < len(extra):
        key, eq, arg = extra[i].partition("=")
        i += 1
        if key in ("--author", "--risk", "--spec", "--dispute"):
            if not eq:
                if i >= len(extra):
                    raise Blocked("Argumentos incompletos para revisão.")
                arg = extra[i]
                i += 1
            if key == "--spec":
                values.append(arg)
        elif not key.startswith("-"):
            values.append(extra[i - 1])
    for value in values:
        target = Path(value)
        if target.is_absolute():
            if not target.is_relative_to(root):
                raise Blocked("Selecione arquivos de revisão dentro do projeto.")
            target = target.relative_to(root)
        if not contained(root, target.as_posix()).is_file():
            raise Blocked("Selecione o relatório e a especificação locais do projeto.")


def local_command(args, env):
    root = one(args, env)
    extra = args.extra
    action = args.action
    manager.compatible(root, env, action)
    if action == "review":
        if args.human_review:
            from . import autonomy
            from .core import write

            if args.allow_ai or extra or args.pr is not None:
                raise Blocked(
                    "O pedido de revisão humana não inicia IA nem publica comentários."
                )
            state = projects.describe(root)
            result = {
                "review": autonomy.review_route(None, set(), True),
                "commit": state["commit"],
                "dirty": state["dirty"],
                "verified": False,
                "message": "Revisão pendente. Encaminhe ao revisor autorizado pelo canal do cliente.",
            }
            result["requests"] = autonomy.requests({}, result)
            if args.apply:
                write(
                    contained(
                        home(),
                        "reviews",
                        env["client"],
                        choice(args, env)[0],
                        str(time.time_ns()) + ".json",
                    ),
                    result,
                )
            return result
        allowed = {"--author", "--risk", "--spec", "--grave", "--dispute", "--sample"}
        if any(k.startswith("-") and k.split("=")[0] not in allowed for k in extra):
            raise Blocked(
                "A execução e a saída são gerenciadas pelo kit. Use a prévia e --allow-ai somente quando autorizado."
            )
        if args.apply and not (args.trust and args.allow_ai):
            raise Blocked(
                "Revise a política do cliente. Chamadas reais exigem --apply --allow-ai --trust."
            )
        if args.pr is not None and (
            args.pr <= 0
            or "--sample" in extra
            or (args.day and args.day > pilot.today())
        ):
            raise Blocked(
                "Vincule apenas um PR real com número positivo e data até hoje."
            )
        review_paths(extra, root)
        tail = ["review", *extra]
        if args.apply:
            out = contained(
                home(), "reports", env["client"], str(time.time_ns()) + ".json"
            )
            out.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            tail += ["--run", "--output", str(out)]
        else:
            tail += ["--plan"]
    elif action == "benchmark":
        tail = ["calibrate", *extra]
    else:
        if extra:
            raise Blocked("Para gates completos use kit gates sem opções adicionais.")
        native = args.host or (env["mode"] == "native" and not args.image)
        roots = projects.verified(env)
        plan = plans.select(args, roots, env["mode"])
        options = plan.get("projects", {}).get(choice(args, env)[0], {})
        if native and (
            options.get("services") or options.get("build") or options.get("image")
        ):
            raise Blocked(
                "O plano requer serviços ou imagem de testes em Docker. Preserve a validação isolada."
            )
        if args.image and (
            "build" in options or options.get("image", args.image) != args.image
        ):
            raise Blocked(
                "Imagem diferente da aprovada. Revise a prévia do plano de preparação."
            )
        image = args.image or options.get("image") or "kit-gates:" + VERSION
        recovery = None
        if (
            not native
            and not args.image
            and not options.get("image")
            and not options.get("build")
        ):
            from . import discovery

            mode = discovery.inspect({"project": root})["components"]["project"].get(
                "build"
            )
            if mode:
                recovery = {"recipe": mode, "action": "verify_or_build"}
                options = {**options, "build": mode}

        base = manager.policy(root).get("kit", {}).get("base", "origin/main")
        if not args.trust or not args.apply:
            return {
                "message": "Os gates exigem scripts revisados, --apply e --trust.",
                "base": base,
                "runtime": "host" if native else image,
                "options": options,
                "recovery": recovery,
                "rounds": args.repeat,
                "ci": plans.inspect_ci(root),
                "state": "prévia" if not args.apply else "bloqueado",
            }
        output = args.output
        if output and (
            output.is_symlink() or output.exists() or not output.parent.is_dir()
        ):
            raise Blocked(
                "Selecione um arquivo novo em uma pasta existente para o relatório."
            )

        def execute():
            if native:
                return gate_run.host(root, base, options)
            return (
                gate_run.isolated(root, base, image, options)
                if options
                else gate_run.isolated(root, base, image)
            )

        report = (
            execute()
            if args.repeat == 1
            else gate_run.stability(root, args.repeat, execute)
        )
        report["ci"] = plans.inspect_ci(root)
        report["diagnostics"] = diagnostics.explain(
            report.get("tests"),
            "passed" if report["exit_code"] == 0 else "failed",
            report.get("attempts"),
        )
        if report["ci"]["version_status"] in ("different", "floating"):
            report["diagnostics"].append(
                diagnostics.note(report["ci"]["version_status"])
            )
        if output:
            with output.open("x", encoding="utf-8") as f:
                json.dump(report, f, ensure_ascii=False, indent=2)
        ex.remember(env, tests="passed" if not report["exit_code"] else "failed")
        return {
            "ok": report["exit_code"] == 0,
            "code": report["exit_code"],
            "result": report,
            "diagnostics": report["diagnostics"],
        }
    if action == "benchmark" and not args.apply:
        return {
            "message": "Calibração offline do perfil completo. Não chama provedores."
        }
    result = run(
        [sys.executable, "-I", "-m", "quality_gates.cli", *tail],
        cwd=root,
        check=False,
        timeout=3600,
    )
    raw = sanitize(result.stdout)
    link = {}
    if action == "review" and args.apply and out.is_file():
        link["report"] = out.name
        if args.pr is not None:
            try:
                status = pilot.outcome(load(out))
                with manager.inside(root):
                    link["pilot"] = pilot.attach(
                        history.location().with_name("kit-pilot.sqlite3"),
                        args.pr,
                        args.day or pilot.today(),
                        status,
                    )
            except (
                ValueError,
                OSError,
                sqlite3.Error,
                KeyError,
                TypeError,
                SetupError,
            ):
                link.update(
                    pilot="pending",
                    warnings=[
                        "Relatório preservado. Use kit pilot add para registrar o resultado sem repetir chamadas."
                    ],
                )
    if result.returncode:
        return {
            **link,
            "ok": False,
            "code": result.returncode,
            "message": "Comando incompleto. Verifique a política, os testes e o diagnóstico local.",
        }
    if action == "review" and args.apply:
        if not link:
            raise Blocked(
                "A revisão terminou sem relatório. Confira a execução antes de repetir."
            )
        return link
    return {"result": json.loads(raw)}


def required_checks(env, planned):
    roots = projects.verified(env)
    required = set()
    for alias, folder in roots.items():
        settings = manager.policy(folder).get("kit", {})
        if settings.get("library"):
            continue
        checks = set(settings.get("validation", ["test"]))
        if len(roots) > 1:
            absent = [
                key
                for key in sorted(checks)
                if not any(
                    key in planned.meta[service] and planned.paths[service] == folder
                    for service in planned.meta
                )
            ]
            if absent:
                raise Blocked(
                    f"{alias} precisa declarar {', '.join(absent)} em um serviço no kit.toml. O teste de outro projeto não cobre esse requisito."
                )
        required.update(checks)
    if not required or required - runtime.TESTS:
        raise Blocked("Informe pelo menos uma validação entre test, quick e check.")
    return sorted(required)


def operate(args, env):
    action = {"start": "up", "finish": "down", "prepare": "up"}.get(
        args.action, args.action
    )
    if (
        action in ("reset", "migrate", "seed")
        and args.apply
        and args.confirm != env["client"]
    ):
        raise Blocked("Informe --confirm CLIENTE após conferir o destino.")
    if args.idle_minutes is not None:
        if action != "down" or args.idle_minutes < 1:
            raise Blocked("Use --idle-minutes N apenas com down e um tempo positivo.")
        if not idle(env, args.idle_minutes):
            return {
                "message": "Sem inatividade suficiente registrada. Serviços preservados."
            }
    validate = (
        args.action == "prepare"
        or args.validate
        or (
            args.action == "start"
            and any(
                manager.policy(folder).get("kit", {}).get("validate_on_start", False)
                for folder in projects.verified(env).values()
            )
        )
    )

    if validate and (args.services or args.project):
        raise Blocked(
            "A validação exige o ambiente inteiro. Use up para selecionar serviços."
        )
    if args.action == "prepare":
        if args.apply:
            indexing.progress("Conferindo projetos, políticas e plano")
        roots = projects.verified(env)
        args.client = env["client"]
        from . import journey

        if journey.applicable(args, env, roots):
            return journey.execute(args, env, roots, journey.plan(roots, env, args))
        if args.approved_plan or args.project_stack:
            raise Blocked(
                "Confira a política de preparação do projeto. Não substituir o plano existente."
            )
        plan = preparation.checks(args, roots, env["mode"])
        if args.existing:
            return preparation.existing(args, env, roots, plan, diagnostic)
        if env["mode"] == "docker":
            external = preparation.active_stacks(
                roots,
                applying=args.apply,
                local=preparation.local_folder(env, roots),
            )
            if external:
                for root in roots.values():
                    manager.compatible(root, env, "prepare")
                return {
                    "existing_projects": external,
                    "next": "inspect_existing",
                    "state": "bloqueado" if args.apply else "prévia",
                    "message": "Compose do projeto já identificado. Confira a pilha com kit prepare --existing antes de iniciar serviços duplicados.",
                }
    planned = stack.plan(
        env,
        testing=action in runtime.TESTS,
        stopping=action in ("down", "clean", "reset"),
    )
    required = required_checks(env, planned) if validate else []
    if preview(args):
        result = planned.summary()
        if args.action == "prepare":
            result["indexes"] = indexing.selected(args, env)
            result["install"] = configure(args, env, "install")
            result["checks"] = preparation.preview(plan, roots)
        if validate:
            result["required"] = required
        result["action"] = action
        result["persistent_volumes_preserved"] = action != "reset"
        return result
    context = ex.resume(env) if args.action == "start" else None
    if validate and not args.trust:
        planned.authorize(False)
        stack.plan(env, testing=True).authorize(False)
    if args.action == "prepare":
        preparation.provision(args, roots, plan)
        indexing.prepare(args, env, roots, tools_only=True)
        configs = configure(args, env, "install")
        indexing.progress("Preparando serviços")
        if any(not c["verification"]["ready"] for c in configs.values()):
            error = next(
                (
                    c["verification"]
                    for c in configs.values()
                    if c["verification"].get("reason")
                ),
                {},
            )
            return {
                "projects": configs,
                "ready": False,
                "reason": error.get("reason", "configuration"),
                "message": error.get(
                    "message",
                    "Confira as pendências obrigatórias em kit doctor antes de subir os serviços.",
                ),
            }
    result = runtime.execute(
        env,
        action,
        services=args.services,
        trust=args.trust,
        confirm=args.confirm,
        timeout=args.timeout,
    )
    if validate and result["ready"]:
        info = diagnostic(env, auth=True) if args.auth else diagnostic(env)
        result["issues"] = info["issues"]
        result["warnings"] = info["warnings"]
        result["tools"] = info["tools"]
        result["validations"] = {}
        result["ready"] = not info["issues"]
        for validation in sorted(required):
            if not result["ready"]:
                break
            outcome = runtime.execute(
                env, validation, trust=args.trust, timeout=args.timeout
            )
            result["validations"][validation] = outcome
            result["ready"] = outcome["ok"]
        if not result["ready"]:
            result.update(
                ok=False,
                state="bloqueado",
                reason=info.get(
                    "reason",
                    "validation_failed"
                    if result["validations"]
                    else "validation_not_run",
                ),
                message=("Serviços ativos. " + info["issues"][0])
                if info["issues"]
                else "Serviços ativos. Confira as validações obrigatórias que falharam.",
            )
        if result["ready"]:
            result["state"] = "parcial" if info["warnings"] else "pronto"
            result["message"] = (
                "Serviços saudáveis e verificações obrigatórias aprovadas."
            )
            if info["warnings"]:
                result["message"] += " Confira os recursos opcionais."
    if args.action == "prepare":
        result["required"] = required
        result["indexes"] = {key: "verified" for key in indexing.selected(args, env)}
        services = result.get("services", {})
        if "database" in plan:
            services = preparation.managed_database(planned, services, plan["database"])
        preparation.remember_plan(args, env, roots, plan, result)
        preparation.summarize(result, plan, roots, services, execution=(args, env))
    if action in ("up", "test", "check", "quick", "down"):
        tests = (
            ("passed" if result["ok"] else "failed")
            if action in runtime.TESTS
            else None
        )
        if validate:
            tests = (
                "passed"
                if result.get("ready")
                else "failed"
                if result.get("validations")
                else "not_run"
            )
        if not args.services:
            ex.remember(env, tests=tests)
    if args.action == "start":
        result["context"] = context
    if args.action == "prepare":
        result["projects"] = configs
    return result


def idle(env, minutes):
    saved = ex.resume(env)
    if saved["changed"] or not saved["last_observed"]:
        return False
    from datetime import datetime

    return (
        time.time() - datetime.fromisoformat(saved["last_observed"]).timestamp()
        >= minutes * 60
    )


def perform(args):
    if args.human_review and args.action != "review":
        raise Blocked("A solicitação de revisão é exclusiva de review.")
    if (args.develop or args.approve_migration) and (
        args.action != "work" or args.values[-1:] != ["auto"]
    ):
        raise Blocked("A edição isolada exige uma sessão de trabalho automática.")
    if args.action == "work":
        from . import activity

        return activity.run(args)
    if (
        args.project_stack or args.approved_plan or args.read_route
    ) and args.action not in ("prepare", "qualify"):
        raise Blocked("O plano de ensaio só se aplica a prepare e qualify.")
    if (args.read_route or args.required_column) and not args.project_stack:
        raise Blocked("Confirme a pilha do projeto para autorizar a leitura.")

    if (args.retry_pending or args.ci_evidence) and args.action != "prepare":
        raise Blocked("Use --retry-pending e --ci-evidence apenas com prepare.")
    if args.existing and (
        args.action != "prepare" or args.workspace or args.root or args.repos
    ):
        raise Blocked(
            "Use --existing somente com prepare de um cadastro já verificado."
        )
    if args.integrated and args.action != "qualify":
        raise Blocked("Use --integrated apenas com qualify.")
    if args.action == "qualify":
        from . import qualification

        return qualification.run(args)
    if args.action == "connect":
        from .connect import connect

        return connect(args)
    if args.action == "profile":
        from .connect import profile

        return profile(args)
    if args.trust and (not args.apply or args.action in READ):
        raise Blocked("A confiança exige uma operação explícita com --apply.")
    if args.allow_ai and args.action != "review":
        raise Blocked("A autorização para IA só vale para review.")
    if args.refresh_ci and args.action != "resume":
        raise Blocked("Para consultar o provedor use resume --refresh-ci.")
    if (args.skip or args.resume) and (args.action != "guide" or not args.apply):
        raise Blocked("Use guide com --skip ou --resume e --apply.")
    if args.workspace:
        if (
            args.action not in ("init", "prepare")
            or args.client
            or args.repos
            or args.mode
        ):
            raise Blocked(
                "Use --workspace com init ou prepare, sem repetir cliente, modo ou origens."
            )
        config = projects.workspace(args.workspace, args.root, local=args.local)
        args.client = config["client"]
        args.root = Path(config["root"])
        args.mode = config["mode"]
        args.repos = [f"{k}={v}" for k, v in config["repos"].items()]
        if args.trust:
            raise Blocked(
                "Inspecione os clones primeiro. Use kit prepare --client "
                + args.client
                + " após a conferência."
            )
    if args.action == "env":
        if len(args.values) != 1 or args.values[0] not in (
            "init",
            "reset",
            "repair",
            "status",
        ):
            raise Blocked("Use kit env init, status, repair ou reset.")
        args.action = {"init": "prepare"}.get(args.values[0], args.values[0])
        args.values = []
    if (
        args.project
        and args.action
        not in (*CONFIGURE, "review", "benchmark", "gates", "pilot", "resume")
        or args.services
        and args.action
        not in (
            "start",
            "up",
            "logs",
            "status",
            "test",
            "quick",
            "check",
            "seed",
            "smoke",
            "migrate",
        )
        or (args.root or args.repos or args.local)
        and args.action not in ("init", "prepare")
        or args.client
        and args.action in ("use", "environments", "dependencies", "compare")
        or (args.host or args.output)
        and args.action != "gates"
        or args.image
        and args.action not in ("gates", "prepare")
    ):
        raise Blocked(
            "O destino solicitado é incompatível com esta operação. Confira kit --help."
        )
    if args.extra and args.action not in ("review", "benchmark", "gates"):
        raise Blocked("Opções inesperadas. Confira kit --help.")
    if args.validate and args.action != "start":
        raise Blocked("Use --validate apenas com kit start.")
    if args.remote and (args.action != "pilot" or args.values != ["sync"]):
        raise Blocked("Use --remote apenas com kit pilot sync.")
    if args.values and args.action not in ("use", "dependencies", "pilot", "metrics"):
        raise Blocked("Argumentos inesperados. Confira kit --help.")
    if (args.auto_plan and (args.input or args.action != "prepare")) or (
        args.build_images and (not args.auto_plan or args.image)
    ):
        raise Blocked(
            "Use --auto-plan em prepare sem --input. Para incluir receitas use também --build-images, sem --image."
        )
    if args.repeat != 1 and args.action != "gates":
        raise Blocked("A repetição é exclusiva dos gates de homologação.")
    if args.no_index and args.action != "prepare":
        raise Blocked("A dispensa de índice só se aplica à preparação.")
    if args.provision:
        if args.action != "prepare":
            raise Blocked("Use --provision apenas com prepare.")
        if args.root or args.repos:
            if not args.client:
                raise Blocked(
                    "Identifique o cliente, a pasta e as origens antes do provisionamento."
                )
            known = projects.definition(
                args.client, args.root, args.repos, local=args.local, mode=args.mode
            )
        else:
            known = projects.select(args.client)
        mode = known["mode"]
        if args.mode and args.mode != mode:
            raise Blocked("Modo diferente do cadastro. Nenhuma troca automática.")
        index = args.index or (
            not (args.root or args.repos) and bool(indexing.selected(args, known))
        )
        if index and not (args.root or args.repos):
            for root in projects.verified(known).values():
                manager.compatible(root, known, "prepare")
        missing = platform_check.missing(mode, index=index)
        if missing:
            changes = platform_check.dependencies(missing, apply=args.apply)
            if not args.apply or not all(item["verified"] for item in changes):
                return {
                    **(
                        discovery_preview(known, args)
                        if not (args.root or args.repos) and args.auto_plan
                        else {}
                    ),
                    "dependencies": changes,
                    "ok": not args.apply,
                    "message": "Confira o plano de dependências e as licenças."
                    if not args.apply
                    else "Confira o PATH e repita a preparação. Os itens já disponíveis serão reutilizados.",
                }
    result = global_command(args)
    if result is not None:
        return result
    env = projects.select(args.client)
    args.client = env["client"]
    if args.mode and args.mode != env["mode"]:
        raise Blocked("Modo diferente do cadastro. Nenhuma troca automática.")
    if args.action in CONFIGURE:
        data = configure(args, env, args.action)
        if (
            args.action in ("install", "repair", "update")
            and args.apply
            and any(not v["verification"]["ready"] for v in data.values())
        ):
            return {"changes": data, "ready": False}
        return {"changes": data}
    if args.action in ("metrics", "pilot"):
        return metrics(args, env)
    if args.action in ("benchmark", "review", "gates"):
        return local_command(args, env)
    if args.action == "guide":
        return ex.guidance(
            env, "skip" if args.skip else "resume" if args.resume else None
        )
    if args.action == "resume":
        data = ex.resume(env)
        data.update(
            message="Contexto recuperado. Nenhum ambiente ativo comprovado. Use work resume para conferir a sessão.",
            can_work=False,
        )
        if args.refresh_ci:
            from .ci import refresh

            data["ci"] = refresh(env, args.project, args.pr or data.get("pr"))
            data["ci_source"] = "remote"
        else:
            data["ci_source"] = "last_observation"
        return data
    if args.action == "remember":
        if not args.apply:
            return {
                "message": "O resumo guarda apenas branch, commit, estado dos testes e dados controlados do PR."
            }
        return ex.remember(env, pr=args.pr, ci=args.ci, decision=args.decision)
    if args.action == "audit":
        preflight = diagnostic(env)
        usage = ex.metrics(env["client"])
        evaluation = ex.assessment(usage)
        return {
            "state": "bloqueado"
            if evaluation["decision"] == "blocked" or preflight["state"] == "bloqueado"
            else "parcial",
            "message": "A liberação depende de revisão humana dos cenários e da amostra.",
            "assessment": evaluation,
            "preflight": preflight,
            "context": ex.resume(env),
            "usage": usage,
            "stack": stack.plan(env).summary(),
        }
    return operate(args, env)


def present(args, result):
    if args.json:
        # O protocolo de saída é UTF-8, mesmo em um pipe do Windows com ANSI.
        # Streams de texto em memória (sem buffer binário) recebem Unicode.
        text = json.dumps(result, ensure_ascii=False, indent=2)
        stream = getattr(sys.stdout, "buffer", None)
        if stream is None:
            print(text)
        else:
            sys.stdout.flush()
            stream.write((text + "\n").encode("utf-8"))
            stream.flush()
        return
    title = result["state"].upper() + " · " + result.get("client", "kit")
    print(title)
    if args.level != "direct" or result["state"] == "bloqueado":
        print(result["message"])
    for key in (
        "addresses",
        "issues",
        "warnings",
        "pending",
        "unchecked",
        "blocked",
        "steps",
    ):
        if isinstance(result.get(key), list) and result[key]:
            print("  " + ", ".join(result[key]))
    if args.level != "direct":
        for item in result.get("diagnostics", []):
            print(
                "  ",
                item.get("project", ""),
                item["owner"],
                "·",
                item["cause"],
                item["action"],
            )
        for key, summary in result.get("readiness", {}).get("gates", {}).items():
            if isinstance(summary, dict):
                print(f"  {key} · {summary.get('seconds', 0)} s")
                counts = summary.get("counts")
                if counts:
                    print(
                        "    Executados",
                        counts.get("executed"),
                        "· falhas",
                        counts.get("failed"),
                        "· pulados",
                        counts.get("skipped"),
                    )
                if summary.get("report"):
                    print("    Relatório local", summary["report"])
        for key, outcome in result.get("validations", {}).items():
            print(f"  {key} · " + ("aprovado" if outcome.get("ok") else "falhou"))
        if "context" in result and args.action == "start":
            context = result["context"]
            print(
                "  Contexto alterado. Confira kit resume."
                if context["changed"]
                else f"  Última observação · testes {context['tests']} · CI {context['ci']}"
            )
        if args.action == "init" and result.get("root"):
            print("  " + result["root"])
            for key in ("cloned", "reused"):
                if result.get(key):
                    print(
                        "  "
                        + ("Clonados" if key == "cloned" else "Reutilizados")
                        + " · "
                        + ", ".join(result[key])
                    )
    if result["state"] == "bloqueado" and args.level != "guided":
        for key, reason in result.get("reasons", {}).items():
            print(f"  {key} · {reason}")
        for key, info in (
            result.get("changes") or result.get("projects") or {}
        ).items():
            report = info.get("verification", info)
            for check in report.get("checks", []):
                if check.get("status") in ("failed", "error", "blocked", "fail"):
                    print(f"  {key} · {check.get('message', 'Confira kit doctor.')}")
        print("  Use --json para o diagnóstico completo.")
    services = result.get("services", {})
    if isinstance(services, list):
        print(
            "Serviços ativos · " + ", ".join(services)
            if result.get("can_work")
            else "Serviços verificados · " + ", ".join(services)
        )
        services = {}
    for key, info in services.items():
        print(
            key,
            info.get("state", info.get("role", "")),
            " ".join(info.get("addresses", [])),
        )
    if (
        args.level == "guided"
        or result["state"] == "prévia"
        or args.action
        in (
            "environments",
            "compare",
            "logs",
            "stats",
            "metrics",
            "pilot",
            "review",
            "benchmark",
            "guide",
            "audit",
            "resume",
            "gates",
        )
    ):
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif args.level != "direct":
        print("Use --json para ver detalhes.")


def dispatch(argv):
    args = parse(argv)
    os.environ["CODEGRAPH_TELEMETRY"] = "0"
    start = time.monotonic()
    readonly = (args.action == "pilot" and args.values not in (["add"], ["sync"])) or (
        args.action == "metrics" and not args.input and args.values in ([], ["draft"])
    )
    if readonly:
        args.apply = False
    try:
        tools = contained(home(), "tools", "node_modules", ".bin")
        if tools.is_dir() and not tools.is_symlink():
            os.environ["PATH"] = str(tools) + os.pathsep + os.environ.get("PATH", "")
        from . import private_node

        private_node.activate()
        current = Path(sys.executable).parent
        if sys.prefix != sys.base_prefix and str(current) not in os.environ.get(
            "PATH", ""
        ).split(os.pathsep):
            os.environ["PATH"] = str(current) + os.pathsep + os.environ.get("PATH", "")
        with exclusive() if args.apply else nullcontext():
            data = perform(args)
            if (
                args.apply
                and args.client
                and not args.services
                and (
                    (args.action == "test" and data.get("ok"))
                    or data.get("validations", {}).get("test", {}).get("ok")
                )
            ):
                try:
                    ex.milestone(args.client, "first_test_s")
                except (OSError, ValueError):
                    data.setdefault("warnings", []).append(
                        "Confira o cronômetro do ensaio em kit metrics draft."
                    )
        is_preview = preview(args) and not readonly
        result = checked(
            data,
            state="prévia" if is_preview else "concluído",
            message="Confira o destino e use --apply para executar."
            if is_preview
            else "Operação concluída.",
        )
    except (
        Blocked,
        ValueError,
        OSError,
        KeyError,
        SetupError,
        TypeError,
        sqlite3.Error,
        psutil.Error,
        subprocess.SubprocessError,
    ) as err:
        message = (
            str(err)
            if isinstance(err, Blocked)
            else "Confira os arquivos do projeto, as ferramentas e as permissões. Use kit doctor."
        )
        result = {"state": "bloqueado", "message": sanitize(message)}
        if isinstance(err, CredentialBlock):
            result.update(reason="credentials", findings=err.findings)
    if args.action == "prepare" and result.get("state") == "bloqueado":
        result.setdefault("readiness", preparation.incomplete(args.existing))
    if args.client:
        result["client"] = args.client
        if args.apply:
            try:
                ex.track(
                    args.client, args.action, time.monotonic() - start, result["state"]
                )
            except (OSError, ValueError):
                pass
    present(args, result)
    if result["state"] == "bloqueado":
        return 1 if result.get("ok") is False else 2
    return 0


def main():
    raise SystemExit(dispatch(sys.argv[1:]))


if __name__ == "__main__":
    main()
