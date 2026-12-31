"""Cadastro por links. Ler metadados é separado de executar código do projeto."""

from __future__ import annotations

import re
import unicodedata
from hashlib import sha256
from pathlib import Path

from . import maintenance, probes, projects, stack
from .core import Blocked, name, write

_GENERIC = {
    "api",
    "app",
    "back",
    "backend",
    "web",
    "frontend",
    "front",
    "service",
    "server",
    "client",
    "repo",
    "git",
    "dev",
    "src",
}


def alias(value):
    text = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    text = re.sub("[^a-z0-9]+", "-", text.lower()).strip("-")
    if not text or text[0].isdigit():
        text = "projeto-" + (text or sha256(value.encode()).hexdigest()[:8])
    if len(text) > 40:
        text = text[:30].rstrip("-") + "-" + sha256(value.encode()).hexdigest()[:8]
    return name(text)


def url_and_folder(link):
    url = projects.origin(link.strip().removesuffix("/"))
    leaf = url.rsplit("/", 1)[-1].removesuffix(".git")
    return url, projects.folder_name(leaf)


def suggest(keys):
    parts = [key.split("-") for key in sorted(keys)]
    shared = set.intersection(*(set(words) for words in parts)) - _GENERIC
    label = "-".join(word for word in parts[0] if word in shared)
    return alias(label or min(keys))


def resolve(urls, client):
    db = projects.registry()["clients"]
    if not urls:
        if not client or client not in db:
            raise Blocked(
                "Informe os links dos repositórios ou o nome do projeto cadastrado."
            )
        return client, [], {}
    parsed = [url_and_folder(link) for link in urls]
    incoming = {url.removesuffix(".git") for url, _ in parsed}
    if len(incoming) != len(parsed):
        raise Blocked("Um repositório foi informado mais de uma vez.")
    if not client:
        matches, related = [], []
        for key, saved in db.items():
            saved_urls = {url.removesuffix(".git") for url in saved["repos"].values()}
            if incoming == saved_urls:
                matches.append(key)
            elif incoming & saved_urls:
                related.append(key)
        if len(matches) == 1:
            return matches[0], [], {}
        if matches or related:
            raise Blocked(
                "Há um cadastro com essas origens. Confirme o projeto antes de incluir ou reutilizar repositórios."
            )
    prior = db.get(client, {})
    sources, folders = {}, {}
    for url, leaf in parsed:
        if any(
            projects.same_origin(old, url) for old in prior.get("repos", {}).values()
        ):
            continue
        key = alias(leaf)
        if key in sources or key in prior.get("repos", {}):
            raise Blocked(
                "Dois repositórios ocupariam a mesma pasta. Confirme nomes distintos com a equipe."
            )
        sources[key] = url
        if leaf != key:
            folders[key] = leaf
    if not client:
        client = suggest(sources)
        if client in db:
            raise Blocked(
                "Este nome já identifica outro projeto. Escolha um nome distinto."
            )
    return name(client), [f"{k}={v}" for k, v in sources.items()], folders


def inspect(root):
    info = projects.describe(root)
    files = {p.name for p in root.iterdir() if not p.is_symlink() and p.is_file()}
    return {
        **info,
        "folder": root.name,
        "policy": "kit.toml" in files or maintenance.profile_path(root).is_file(),
        "profile": "repository"
        if "kit.toml" in files
        else ("local" if maintenance.profile_path(root).is_file() else "absent"),
        "gates": "quality-gates.toml" in files,
        "dockerfile": "Dockerfile" in files,
        "browser": probes.browser_state(root),
        "compose": sorted(
            f
            for f in files
            if re.fullmatch(r"(?:docker-)?compose(?:[._-][A-Za-z0-9_.-]+)?\.ya?ml", f)
        ),
        "guides": sorted(
            files
            & {"README.md", "CONTEXT.md", "AGENTS.md", "CLAUDE.md", "CONTRIBUTING.md"}
        ),
        "manifests": sorted(
            set(info["manifests"])
            | files
            & {
                "package.json",
                "package-lock.json",
                "pnpm-lock.yaml",
                "yarn.lock",
                "pyproject.toml",
                "requirements.txt",
                "requirements-dev.txt",
                "requirements-prod.txt",
                "pytest.ini",
                "kit.validation.toml",
                "openapi.json",
                "openapi.yml",
                "openapi.yaml",
                "uv.lock",
                "poetry.lock",
                "go.mod",
                "pom.xml",
                "build.gradle",
                "Cargo.toml",
                "Dockerfile",
                ".env.example",
            }
        ),
    }


def connect(args):
    if (
        args.trust
        or args.local
        or args.repos
        or args.workspace
        or args.extra
        or args.provision
        or args.project
        or args.services
        or args.allow_ai
    ):
        raise Blocked(
            "O cadastro por links não autoriza executar scripts ou instalar dependências."
        )
    client, specs, folders = resolve(args.values, args.client)
    args.client = client
    saved = projects.registry()["clients"].get(client)
    root = args.root or (None if saved else Path.home() / "Projetos" / client)
    result = projects.register(
        client, root, specs, apply=args.apply, mode=args.mode, folders=folders
    )
    if result["blocked"]:
        result.update(
            next="resume",
            message="Confira acesso e origem das pastas indicadas. Os demais clones foram preservados.",
        )
        return result
    if not args.apply:
        return {
            **result,
            "next": "clone",
            "message": "Plano de cadastro. Os repositórios ainda não foram preparados.",
        }
    repos = {
        k: inspect(root)
        for k, root in projects.verified(projects.select(client)).items()
    }
    configured = all(r["policy"] for r in repos.values())
    return {
        **result,
        "projects": repos,
        "state": "parcial",
        "next": "prepare" if configured else "inspect",
        "message": "Origens conferidas. Falta validar os serviços e testes do projeto.",
    }


def profile(args):
    """Guarda uma proposta local para um clone sem política. Não executa o projeto."""
    if (
        not args.client
        or not args.project
        or not args.input
        or args.values
        or args.trust
        or args.extra
        or args.allow_ai
        or args.workspace
        or args.root
        or args.repos
    ):
        raise Blocked("Selecione o cliente, o projeto e o arquivo local de perfil.")
    env = projects.select(args.client)
    root = projects.verified(env).get(args.project)
    if root is None or (root / "kit.toml").exists() or (root / "kit.toml").is_symlink():
        raise Blocked("Confira o projeto e respeite a política do repositório.")
    source = args.input
    if source.is_symlink() or not source.is_file() or source.stat().st_size > 128000:
        raise Blocked("Informe um perfil TOML local pequeno.")
    raw = source.read_bytes()
    data = maintenance.parse_policy(raw)
    settings = data.get("kit", {})
    if (
        not data
        or settings.keys() & {"ci", "ref", "branch", "hashes"}
        or settings.get("mode", env["mode"]) != env["mode"]
    ):
        raise Blocked("Mantenha a política de CI e o modo do projeto.")
    plan = stack.Stack(env["client"], "preview", False)
    for service, values in data.get("services", {}).items():
        if not isinstance(values, dict) or "environment" in values:
            raise Blocked("Não inclua dados de acesso nem variáveis no perfil local.")
        stack.add_service(plan, root, service, values, env)
    target = maintenance.profile_path(root)
    if target.exists() and target.read_bytes() != raw:
        raise Blocked(
            "O perfil local existente é diferente. Preserve-o e confira a configuração com a equipe."
        )
    if args.apply and not target.exists():
        write(target, raw)
    return {
        "project": args.project,
        "services": sorted(plan.meta),
        "applied": args.apply,
        "message": "Perfil local conferido. A validação dos serviços é separada.",
    }
