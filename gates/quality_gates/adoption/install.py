"""Instalação incremental com escolhas explícitas de arquitetura, CI e revisão."""

from __future__ import annotations

import json
import re
import tomllib

from .. import anti_duplicacao as anti
from .. import reviewers
from ..cli import assemble_gates, load_config
from ..common import CONFIG_FILE
from ..cross_review import Policy
from ..profiles.typescript import ARCHITECTURE_CONFIGS
from . import agents, data
from .files import Plan, read, state, target


def existing(root):
    raw = read(root, CONFIG_FILE)
    if raw is None:
        return {}
    document = tomllib.loads(raw.decode("utf-8"))
    config, profile = load_config(root)
    assemble_gates(config, profile)
    if not profile:
        raise ValueError(
            "Preserve o núcleo sem módulo ou escolha o perfil no TOML antes de iniciar."
        )
    if "cross_review" in document:
        Policy.load(root / CONFIG_FILE)
    return config


def folder(root, value):
    if (
        not isinstance(value, str)
        or not re.fullmatch(r"[\w./-]+", value)
        or value.startswith("-")
    ):
        raise ValueError("Informe um diretório relativo do projeto.")
    p = target(root, value) if value != "." else root
    if not p.is_dir():
        raise ValueError(f"Diretório ausente: {value}.")
    return value


def detect(root, args, config):
    if config:
        language = anti.PROFILE_LANGUAGE.get(config["profile"], "typescript")
        language = "datascience" if config["profile"] == "datascience" else language
        if (args.language and args.language != language) or (
            args.source and args.source != config["source"]
        ):
            raise ValueError(
                "O módulo e a pasta existentes são definidos pelo quality-gates.toml."
            )
        return language, folder(root, config["source"]), []
    if args.source:
        folder(root, args.source)
    language = args.language
    if not language:
        counts = anti.scan(root)
        active = [
            k
            for k, v in counts.items()
            if any(name not in anti.NOT_PRODUCTION for name in v)
        ]
        if len(active) > 1:
            raise ValueError("Projeto misto. Escolha --language e --source.")
    found = anti.detect(root, args.source, anti.PROFILE_LANGUAGE.get(language))
    return language or found.language, folder(root, found.source), found.notes


def review_settings():
    ids = [item.id for item in reviewers.REGISTRY.specialists]
    return (
        "\n[cross_review]\njudge = true\nauto_specialists = " + json.dumps(ids) + "\n"
    )


def settings(plan, args, language, source, config):
    if config:
        raw = read(plan.root, CONFIG_FILE).decode("utf-8")
    else:
        raw = f'profile = "{language}"\nsource = {json.dumps(source)}\n'
        if language != "typescript":
            tests = next(
                (p for p in ("tests", "test") if (plan.root / p).is_dir()), "tests"
            )
            raw += f'tests = "{tests}"\n'
    if args.with_review:
        if plan.tier == "essencial":
            raise ValueError("A revisão exige adoção recomendada ou completa.")
        if "cross_review" not in tomllib.loads(raw):
            raw = raw.rstrip("\n") + "\n" + review_settings()
    if "cross_review" not in tomllib.loads(raw) and plan.tier != "essencial":
        plan.notes.append(
            "Revisão com IA inativa. Após autorização, use init --with-review."
        )
    plan.propose(CONFIG_FILE, raw, explicit=args.with_review)


def has_architecture(root, language):
    if language == "typescript":
        return any(target(root, n).is_file() for n in ARCHITECTURE_CONFIGS)
    if target(root, ".importlinter").is_file():
        return True
    raw = read(root, "pyproject.toml") or b""
    return "importlinter" in tomllib.loads(raw.decode("utf-8")).get("tool", {})


def contract(plan, language, path, text):
    if has_architecture(plan.root, language):
        if read(plan.root, path) != text.encode("utf-8"):
            raise ValueError(
                "O projeto já define arquitetura. Edite as regras existentes."
            )
        return
    plan.propose(path, text)


def architecture(plan, language, rule):
    if not rule and has_architecture(plan.root, language):
        return
    if not rule:
        plan.notes.append(
            "Arquitetura pendente. Defina o contrato existente ou use init --forbid origem:destino."
        )
        return
    if not re.fullmatch(r"[\w]+(?:[./][\w]+)*:[\w]+(?:[./][\w]+)*", rule):
        raise ValueError("Use --forbid origem:destino.")
    source, dest = rule.split(":")
    if source == dest:
        raise ValueError("Origem e destino precisam ser distintos.")
    if language == "typescript":

        def pattern(path):
            return {"path": "^" + re.escape(path) + "(?:/|$)"}

        config = {
            "forbidden": [
                {
                    "name": "limite-do-projeto",
                    "severity": "error",
                    "from": pattern(source),
                    "to": pattern(dest),
                }
            ]
        }
        contract(
            plan,
            language,
            ".dependency-cruiser.json",
            json.dumps(config, indent=2) + "\n",
        )
    else:
        root = source.split(".")[0]
        if "/" in rule or root != dest.split(".")[0] or root in (source, dest):
            raise ValueError(
                "Use dois módulos do mesmo pacote. Exemplo: app.domain:app.ui."
            )
        contract(
            plan,
            language,
            ".importlinter",
            f"[importlinter]\nroot_package = {root}\n\n"
            f"[importlinter:contract:limite]\nname = Limite do projeto\ntype = forbidden\n"
            f"source_modules =\n    {source}\nforbidden_modules =\n    {dest}\n",
        )


def render_template(templates, github, ref):
    key = "github-workflow.yml" if github else "azure-pipelines.yml"
    template = templates[key].split("    # Descomente")[0]
    prefix = "quality-gates.yml@" if github else "ref: refs/tags/"
    template, count = re.subn(
        re.escape(prefix) + r"v[0-9]+$", prefix + ref, template, flags=re.MULTILINE
    )
    if count != 1:
        raise ValueError("O modelo de CI deve declarar uma única referência do kit.")
    return template


def workflow(plan, args, language, templates):
    if not args.ci and not args.ref:
        return
    if (
        not args.ci
        or not args.ref
        or not re.fullmatch(r"v\d+(?:\.\d+\.\d+)?|[0-9a-f]{40}", args.ref)
    ):
        raise ValueError("Escolha --ci github|azure e --ref com tag ou SHA completo.")
    github = args.ci == "github"
    if not github and not args.ref.startswith("v"):
        raise ValueError("Escolha uma tag do kit para o template do Azure.")
    path = ".github/workflows/quality-gates.yml" if github else "azure-pipelines.yml"
    template = render_template(templates, github, args.ref)
    if language == "typescript":
        cmd = "npm ci"
    elif (plan.root / "requirements.txt").is_file():
        cmd = "pip install -r requirements.txt"
    elif (plan.root / "pyproject.toml").is_file():
        cmd = "pip install ."
    else:
        raise ValueError("Defina a instalação das dependências antes de gerar o CI.")
    line = (
        "with:\n      install-command"
        if github
        else "parameters:\n      installCommand"
    )
    plan.propose(path, template + "    " + line + ": " + cmd + "\n")
    plan.notes.append(
        "Confira branch principal, dependências e serviços antes de ativar o workflow."
    )


def prepare(root, args):
    old = state(root)
    if args.command == "update" and not old:
        raise ValueError("Projeto sem manifesto. Execute quality-gates init primeiro.")
    config = existing(root)
    if args.command == "update" and not config:
        raise ValueError("Restaure o quality-gates.toml antes de atualizar.")
    tier = args.tier or old.get("tier", "recomendado")
    agent = args.agent or old.get("agent", "both")
    plan = Plan(root, old, tier, agent)
    language, source, notes = detect(root, args, config)
    plan.notes.extend(notes)
    bundle = data.assets()
    settings(plan, args, language, source, config)
    architecture(plan, language, args.forbid)
    workflow(plan, args, language, bundle["templates"])
    agents.configure(plan, source, language, bundle)
    if old and (tier != old["tier"] or agent != old["agent"]):
        plan.notes.append(
            "Mudança de perfil preserva skills e políticas já instaladas."
        )
    if not args.index and not target(root, ".codegraph").is_dir():
        plan.notes.append(
            "Para seleção por impacto, disponibilize CodeGraph 1.6.7 e use init --index."
        )
    if args.index:
        from .index import prepare as prepare_index

        prepare_index(plan, args.dry_run)
    plan.finish()
    return plan, plan.summary(language, source, args.dry_run)
