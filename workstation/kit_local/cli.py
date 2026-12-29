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
from pathlib import Path

import psutil
from quality_gates import VERSION, history
from quality_gates.common import SetupError
from quality_gates.redaction import sanitize

from . import experience as ex
from . import maintenance as manager
from . import pilot, platform_check, projects, runtime, stack
from . import validation as gate_run
from .core import Blocked, contained, exclusive, home, load, run

CONFIGURE = ("install", "repair", "update", "rollback", "uninstall")
COMMANDS = (
    "doctor",
    "dependencies",
    "init",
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
    parser.add_argument("--client", help="identificador local do cliente")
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
    parser.add_argument("--index", action="store_true")
    parser.add_argument(
        "--provision",
        action="store_true",
        help="autorizar dependências básicas ausentes durante prepare",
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
        version=f"kit-consultoria · quality-gates {VERSION}",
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
        state = "bloqueado"
        message = "Há verificações pendentes. Confira os detalhes antes de continuar."
    result.setdefault("state", state)
    result.setdefault("message", message)
    return result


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
        info["client"] = env["client"]
        info["projects"] = {}
        for alias, root in projects.verified(env).items():
            try:
                report = (
                    manager.diagnose(root, auth=info["authentication"])
                    if auth
                    else manager.diagnose(root)
                )
                if not report["ready"]:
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


def configure(args, env, action):
    results = {}
    keys = choice(args, env)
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
                    index=args.index,
                    apply=apply,
                    **({"auth": True} if args.auth else {}),
                )
    return results


def global_command(args):
    a = args.action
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
        if a == "init" or not args.apply or data["blocked"]:
            return data
    return None


def metrics(args, env):
    if args.action == "metrics":
        client = env["client"]
        record = None
        if args.input:
            record = load(args.input)
            ex.validate(record)
        sessions = ex.metrics(
            client, record=record if args.apply else None, session=args.session
        )
        return {
            "sessions": sessions,
            "timings": ex.timings(client),
            "assessment": ex.assessment(sessions),
        }
    repo = one(args, env)
    with manager.inside(repo):
        if args.values == ["add"]:
            if (
                not args.pr
                or args.pr < 1
                or not args.outcome
                or (args.day and args.day > date.today())
            ):
                raise Blocked(
                    "Informe --pr N e --outcome alerts, silent, failed ou missed. Use data passada ou atual."
                )
            if args.apply:
                pilot.record(
                    history.location().with_name("kit-pilot.sqlite3"),
                    str(args.pr),
                    args.day or date.today(),
                    not args.ineligible,
                    args.outcome,
                    args.omissions,
                )
        elif args.values not in (["report"], []):
            raise Blocked("Use kit pilot add ou kit pilot report.")
        return pilot.report(args.since or date.today() - timedelta(days=29))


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
        allowed = {"--author", "--risk", "--spec", "--grave", "--dispute", "--sample"}
        if any(k.startswith("-") and k.split("=")[0] not in allowed for k in extra):
            raise Blocked(
                "A execução e a saída são gerenciadas pelo kit. Use a prévia e --allow-ai somente quando autorizado."
            )
        if args.apply and not (args.trust and args.allow_ai):
            raise Blocked(
                "Revise a política do cliente. Chamadas reais exigem --apply --allow-ai --trust."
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
        image = args.image or "kit-gates:" + VERSION
        base = manager.policy(root).get("kit", {}).get("base", "origin/main")
        if not args.trust or not args.apply:
            return {
                "message": "Os gates exigem scripts revisados, --apply e --trust.",
                "base": base,
                "runtime": "host" if native else image,
                "state": "prévia" if not args.apply else "bloqueado",
            }
        output = args.output
        if output and (
            output.is_symlink() or output.exists() or not output.parent.is_dir()
        ):
            raise Blocked(
                "Selecione um arquivo novo em uma pasta existente para o relatório."
            )
        report = (
            gate_run.host(root, base)
            if native
            else gate_run.isolated(root, base, image)
        )
        if output:
            with output.open("x", encoding="utf-8") as f:
                json.dump(report, f, ensure_ascii=False, indent=2)
        ex.remember(env, tests="passed" if not report["exit_code"] else "failed")
        return {
            "ok": report["exit_code"] == 0,
            "code": report["exit_code"],
            "result": report,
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
    if result.returncode:
        return {
            "ok": False,
            "code": result.returncode,
            "message": "Comando incompleto. Verifique a política, os testes e o diagnóstico local.",
        }
    if action == "review" and args.apply:
        return {"report": out.name}
    return {"result": json.loads(raw)}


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
    planned = stack.plan(
        env,
        testing=action in runtime.TESTS,
        stopping=action in ("down", "clean", "reset"),
    )
    if preview(args):
        result = planned.summary()
        if args.action == "prepare":
            result["install"] = configure(args, env, "install")
        result["action"] = action
        result["persistent_volumes_preserved"] = action != "reset"
        return result
    context = ex.resume(env) if args.action == "start" else None
    if args.action == "prepare":
        if args.services or args.project:
            raise Blocked(
                "A preparação valida o ambiente inteiro. Use up para selecionar serviços."
            )
        if not args.trust:
            planned.authorize(False)
        configs = configure(args, env, "install")
        if any(not c["verification"]["ready"] for c in configs.values()):
            return {
                "projects": configs,
                "ready": False,
                "message": "Confira as pendências obrigatórias em kit doctor antes de subir os serviços.",
            }
    result = runtime.execute(
        env,
        action,
        services=args.services,
        trust=args.trust,
        confirm=args.confirm,
        timeout=args.timeout,
    )
    if args.action == "prepare" and result["ready"]:
        result["projects"] = configs
        info = diagnostic(env, auth=True) if args.auth else diagnostic(env)
        result["issues"] = info["issues"]
        result["warnings"] = info["warnings"]
        result["tools"] = info["tools"]
        required = set()
        for folder in projects.verified(env).values():
            required.update(
                manager.policy(folder).get("kit", {}).get("validation", ["test"])
            )
        if not required or required - runtime.TESTS:
            raise Blocked("Informe pelo menos uma validação entre test, quick e check.")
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
        if result["ready"]:
            result["state"] = "parcial" if info["warnings"] else "pronto"
            result["message"] = (
                "Serviços saudáveis e verificações obrigatórias aprovadas."
            )
            if info["warnings"]:
                result["message"] += " Confira os recursos opcionais."
    if action in ("up", "test", "check", "quick", "down"):
        tests = (
            ("passed" if result["ok"] else "failed")
            if action in runtime.TESTS
            else None
        )
        if args.action == "prepare":
            tests = "passed" if result.get("ready") else "failed"
        if action in runtime.TESTS or not args.services:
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
    if args.trust and (not args.apply or args.action in READ):
        raise Blocked("A confiança exige uma operação explícita com --apply.")
    if args.allow_ai and args.action != "review":
        raise Blocked("A autorização para IA só vale para review.")
    if args.refresh_ci and args.action != "resume":
        raise Blocked("Para consultar o provedor use resume --refresh-ci.")
    if (args.skip or args.resume) and (args.action != "guide" or not args.apply):
        raise Blocked("Use guide com --skip ou --resume e --apply.")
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
        or (args.image or args.host or args.output)
        and args.action != "gates"
    ):
        raise Blocked(
            "O destino solicitado é incompatível com esta operação. Confira kit --help."
        )
    if args.extra and args.action not in ("review", "benchmark", "gates"):
        raise Blocked("Opções inesperadas. Confira kit --help.")
    if args.values and args.action not in ("use", "dependencies", "pilot"):
        raise Blocked("Argumentos inesperados. Confira kit --help.")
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
        missing = platform_check.missing(mode, index=args.index)
        if missing:
            changes = platform_check.dependencies(missing, apply=args.apply)
            if not args.apply or not all(item["verified"] for item in changes):
                return {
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
    for key, info in result.get("services", {}).items():
        print(
            key,
            info.get("state", info.get("role", "")),
            " ".join(info.get("addresses", [])),
        )
    if (
        args.level == "guided"
        or result["state"] in ("prévia", "bloqueado")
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
    start = time.monotonic()
    if (
        args.action == "pilot"
        and args.values != ["add"]
        or args.action == "metrics"
        and not args.input
    ):
        args.apply = False
    try:
        tools = contained(home(), "tools", "node_modules", ".bin")
        if tools.is_dir() and not tools.is_symlink():
            os.environ["PATH"] = str(tools) + os.pathsep + os.environ.get("PATH", "")
        current = Path(sys.executable).parent
        if sys.prefix != sys.base_prefix and str(current) not in os.environ.get(
            "PATH", ""
        ).split(os.pathsep):
            os.environ["PATH"] = str(current) + os.pathsep + os.environ.get("PATH", "")
        with exclusive() if args.apply else nullcontext():
            data = perform(args)
        is_preview = preview(args) and not (
            args.action == "metrics"
            and not args.input
            or args.action == "pilot"
            and args.values != ["add"]
        )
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
