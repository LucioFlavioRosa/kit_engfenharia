"""Ponto de entrada compartilhado pelos clientes do kit."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from .. import VERSION
from ..common import SetupError, git
from ..redaction import sanitize
from . import doctor, install
from .files import AGENTS, TIERS

ACTIONS = ("init", "doctor", "quick", "update", "review", "calibrate")


def parser_for(command):
    parser = argparse.ArgumentParser(
        prog="quality-gates " + command,
        description="Adoção local e manutenção do kit. A instalação não chama modelos.",
    )
    parser.add_argument(
        "--json", action="store_true", help="emitir resultado estruturado"
    )
    parser.set_defaults(
        command=command,
        agent=None,
        tier=None,
        source=None,
        language=None,
        forbid=None,
        ci=None,
        ref=None,
        with_review=False,
        wheel=None,
        index=False,
    )
    if command == "doctor":
        parser.add_argument(
            "--auth",
            action="store_true",
            help="conferir login dos CLIs sem chamada de revisão",
        )
        parser.add_argument(
            "--base",
            default="origin/main",
            help="referência Git local para diagnóstico",
        )
        return parser
    parser.add_argument(
        "--dry-run", action="store_true", help="prévia sem gravar arquivos"
    )
    if command == "update":
        parser.add_argument(
            "--wheel",
            type=Path,
            help="wheel local e confiável para instalar no ambiente virtual",
        )
        return parser
    parser.add_argument(
        "--tier", choices=TIERS, help="padrão para novo projeto: recomendado"
    )
    parser.add_argument(
        "--index", action="store_true", help="preparar o índice com CodeGraph local"
    )
    parser.add_argument("--language", choices=("python", "typescript", "datascience"))
    parser.add_argument("--source", help="diretório de produção relativo à raiz Git")
    parser.add_argument("--agent", choices=AGENTS, help="both instala os dois clientes")
    parser.add_argument(
        "--with-review",
        action="store_true",
        help="habilitar revisão estruturada quando autorizada",
    )
    parser.add_argument(
        "--forbid", metavar="ORIGEM:DESTINO", help="declarar uma dependência proibida"
    )
    parser.add_argument(
        "--ci", choices=("github", "azure"), help="criar workflow se ainda não existir"
    )
    parser.add_argument("--ref", help="tag do kit ou SHA completo no GitHub")
    return parser


def display(data, as_json):
    if as_json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return
    print(f"Kit {VERSION} · {data.get('language', '—')} · {data.get('tier', '—')}")
    if "checks" in data:
        for c in data["checks"]:
            print(f"[{c['status']}] {c['id']} · {c['message']}")
        state = data.get("readiness", {})
        if data.get("capabilities", {}).get("review"):
            print(
                "Revisão disponível."
                if state.get("review")
                else "Revisão pendente. Confira os CLIs e execute doctor --auth."
            )
        print("Diagnóstico concluído. Testes não executados.")
        return
    print("Prévia sem alterações" if data["dry_run"] else "Instalação conferida")
    for field, label in (
        ("created", "Criar"),
        ("updated", "Atualizar"),
        ("preserved", "Preservar"),
    ):
        if data[field]:
            print(f"{label} ({len(data[field])})")
            if data["dry_run"] or field == "preserved":
                for path in data[field]:
                    print("  " + path)
    for message in data["notes"]:
        print("• " + message)
    print("Próximo passo · quality-gates doctor")


def configure(root, args):
    if args.command == "doctor":
        report = doctor.diagnose(root, args.base, auth=args.auth)
        display(report, args.json)
        return 0 if report["ready"] else 2
    if args.wheel:
        from .upgrade import upgrade

        return upgrade(root, args)
    plan, report = install.prepare(root, args)
    if not args.dry_run:
        if args.index:
            from .index import synchronize

            synchronize(root)
        plan.apply()
    display(report, args.json)
    return 0


def dispatch(command, argv):
    try:
        if command == "calibrate":
            from .review import calibrate

            return calibrate(argv)
        if command == "review":
            from .review import review

            return review(argv)
        if command == "quick":
            from .impact import quick

            return quick(argv)
        args = parser_for(command).parse_args(argv)
        root = Path(git("rev-parse", "--show-toplevel").strip()).resolve()
        os.chdir(root)
        return configure(root, args)
    except (
        SetupError,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        OSError,
        subprocess.SubprocessError,
    ) as exc:
        message = (
            sanitize(str(exc))
            if isinstance(exc, (SetupError, ValueError))
            else type(exc).__name__
        )
        if "--json" in argv:
            display(
                {"ready": False, "checks": [doctor.check("config", False, message)]},
                True,
            )
        else:
            print(f"Confira o projeto · {message}", file=sys.stderr)
        return 2
