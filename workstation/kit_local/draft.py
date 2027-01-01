"""Conteúdo efetivo de desenvolvimento, sem escrever na árvore Git da pessoa."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from pathlib import Path

from . import autonomy, credentials, indexing, projects, resources, validation
from .core import Blocked, contained

EXCLUDE = (".bak", ".dump", ".backup", ".sql.gz", ".sqlite", ".sqlite3", ".db")
SEEDS = {
    "seed.sql",
    "demo.sql",
    "dados_exemplo.sql",
    "sample_data.sql",
    "seed-demo.sql",
}
DEPS = {
    "package.json",
    "package-lock.json",
    "pnpm-lock.yaml",
    "pnpm-workspace.yaml",
    "yarn.lock",
    "pyproject.toml",
    "poetry.lock",
    "uv.lock",
    "requirements.txt",
    "requirements-dev.txt",
    "go.mod",
    "go.sum",
    "cargo.lock",
    "cargo.toml",
}


def classify(key):
    path = Path(key.lower())
    name = path.name
    if (
        name.startswith(
            ("dockerfile", "containerfile", ".env", "compose.", "docker-compose.")
        )
        or name
        in {
            ".dockerignore",
            ".gitignore",
            ".gitattributes",
            ".gitmodules",
            "kit.toml",
            "kit.validation.toml",
            "kit.dependencies.toml",
            "quality-gates.toml",
        }
        or any(
            p in {".github", ".gitlab", "terraform", "infra", "k8s"} for p in path.parts
        )
        or path.suffix in {".tf", ".tfvars"}
    ):
        return "infrastructure"
    if name in SEEDS and not any(
        p in {"migrations", "migracoes", "alembic"} for p in path.parts
    ):
        return "sample"
    if path.suffix == ".sql" or any(
        p in {"migrations", "alembic", "migracoes"} for p in path.parts
    ):
        return "migration"
    if name in DEPS or name.startswith("requirements"):
        return "dependencies"
    if path.suffix in {".yaml", ".yml", ".toml", ".ini", ".conf"} or ".config." in name:
        return "configuration"
    return "code"


def files(root):
    """Inclui os novos ainda fora do índice. Nunca importar arquivos ignorados."""
    new = set(
        projects.git(
            root, "ls-files", "--others", "--exclude-standard", "-z"
        ).stdout.split("\0")
    )
    entries = projects.git(
        root, "ls-files", "--cached", "--others", "--exclude-standard", "-z"
    ).stdout.split("\0")
    result = {}
    for key in sorted(set(entries) - {""}):
        if key.lower().endswith(EXCLUDE):
            continue
        p = contained(root, key)
        if not p.exists():
            continue
        if not p.is_file() or ".git" in p.parts or ".codegraph" in Path(key).parts:
            raise Blocked(
                "Separe índices, submódulos e atalhos da cópia de desenvolvimento."
            )
        name = p.name.lower()
        if (
            name in {".env", ".npmrc", ".netrc", ".pypirc"}
            or (
                name.startswith(".env.") and name not in {".env.example", ".env.sample"}
            )
            or p.suffix.lower() in {".key", ".pem", ".p12", ".pfx"}
        ):
            raise Blocked(
                "Possível credencial na cópia. Preserve o arquivo em local privado fora do código."
            )
        digest = hashlib.sha256()
        with p.open("rb") as src:
            tail = b""
            for chunk in iter(lambda: src.read(1024 * 1024), b""):
                digest.update(chunk)
                if key in new:
                    text = (tail + chunk).decode("utf-8", "ignore")
                    if any(rx.search(text) for rx in credentials.CHECKS.values()):
                        raise Blocked(
                            "Possível credencial em arquivo novo. Confira localmente antes de sincronizar."
                        )
                    tail = chunk[-1024:]
        result[key] = digest.hexdigest() + ("-x" if p.stat().st_mode & 0o111 else "")
    return result


def diff(old, new):
    moved = []
    created = set(new) - set(old)
    deleted = set(old) - set(new)
    lookup = {}
    for key in sorted(deleted, reverse=True):
        lookup.setdefault(old[key], []).append(key)
    for key in sorted(created):
        if lookup.get(new[key]):
            prior = lookup[new[key]].pop()
            moved.append([prior, key])
            deleted.remove(prior)
            created.remove(key)
    return {
        "created": sorted(created),
        "modified": sorted(k for k in old.keys() & new.keys() if old[k] != new[k]),
        "deleted": sorted(deleted),
        "renamed": moved,
    }


def changed(delta):
    return {
        *delta["created"],
        *delta["modified"],
        *delta["deleted"],
        *(item for pair in delta["renamed"] for item in pair),
    }


def bindings(spec):
    if spec["kind"] == "generated":
        return {spec["api"]: "api0", spec["web"]: "web0"}
    return {
        spec["plan"][role]["project"]: spec["plan"][role]["service"]
        for role in ("api", "web")
        if role in spec["plan"]
    }


def initial_changes(root):
    return set(
        projects.git(
            root, "diff", "--name-only", "--no-renames", "-z", "HEAD", "--"
        ).stdout.split("\0")
        + projects.git(
            root, "ls-files", "--others", "--exclude-standard", "-z"
        ).stdout.split("\0")
    ) - {""}


def describe(roots, report, spec, previous):
    tree = {key: files(root) for key, root in roots.items()}
    if len(json.dumps(tree, indent=8).encode()) > 1450000:
        raise Blocked(
            "Projeto grande demais para o registro local de edição. Selecione os componentes necessários."
        )
    sources = {alias: row[2] for alias, row in report["revisions"].items()}
    contract = autonomy.digest([sources, spec])
    if previous and previous.get("contract") != contract:
        raise Blocked(
            "Origem, serviço ou perfil mudou. Preserve os dados e confirme uma nova sessão isolada."
        )
    base = previous.get("tree", {})
    scope = bindings(spec)
    updates = {}
    seeds = []
    migrations = []
    candidates = 0
    api = spec["api"] if spec["kind"] == "generated" else spec["plan"]["api"]["project"]
    for key, root in roots.items():
        now = tree[key]
        for path in now:
            if key == api and classify(path) == "sample":
                seeds.append([key, path])
            elif re.fullmatch(
                r"(?:seed|demo|sample_data|dados_exemplo|popular_demo)(?:[-_]\w+)?\.(?:py|sql|ts|js|sh)",
                Path(path).name,
                re.IGNORECASE,
            ):
                candidates += 1
        delta = diff(base.get(key, now), now)
        paths = changed(delta) if previous else initial_changes(root)
        kinds = {classify(p) for p in paths}
        if "infrastructure" in kinds:
            raise Blocked(
                f"A infraestrutura ou política de {key} mudou. Confira uma nova receita em ambiente separado. A base atual foi preservada."
            )
        if "migration" in kinds:
            for path in sorted(paths):
                if classify(path) != "migration":
                    continue
                if (
                    key != api
                    or path not in delta["created"]
                    or not path.endswith(".sql")
                    or not any(
                        p in {"migrations", "migracoes"} for p in Path(path).parts
                    )
                ):
                    raise Blocked(
                        "Mudança estrutural sem migração incremental segura. Peça à equipe de dados uma migração aditiva revisada."
                    )
                migrations.append([key, path])
        if previous and paths:
            if key not in scope:
                raise Blocked(
                    f"Confirme os serviços afetados por {key} antes de atualizar a sessão."
                )
            updates[key] = {
                "service": scope[key],
                "changes": delta,
                "kinds": sorted(kinds),
            }
    return {
        "tree": tree,
        "contract": contract,
        "content": autonomy.digest([tree, report["revisions"]]),
        "updates": updates,
        "samples": sorted(seeds),
        "sample_candidates": candidates,
        "migrations": migrations,
    }


def index_changes(args, env, roots, targets):
    """Verifica os índices numa árvore privada com o mesmo conteúdo do rascunho."""
    chosen = set(indexing.selected(args, env)) & set(targets)
    if not chosen:
        return {}
    indexing.prepare(args, env, roots, tools_only=True)
    proof = {}
    for key in sorted(chosen):
        with resources.lease() as (_, tmp):
            root = tmp / "project"
            validation.snapshot(roots[key], root, exclude_data=True)
            indexing.synchronize(root)
            if indexing.index_check(root, True)["status"] != "ok":
                raise Blocked(
                    f"Índice de {key} não confirmado. Confira o CodeGraph antes de continuar."
                )
            proof[key] = "verified_snapshot"
    return proof


def sync_files(root, dest, update):
    """Copiar só arquivos aprovados. O diretório raiz pode estar montado em leitura."""
    with resources.lease() as (_, tmp):
        stage = tmp / "project"
        validation.snapshot(root, stage, working_only=True)
        paths = changed(update["changes"])
        for key in sorted(paths, reverse=True):
            target = contained(dest, key)
            if not contained(stage, key).exists() and target.is_file():
                target.unlink()
        for key in sorted(paths):
            source = contained(stage, key)
            if source.is_file():
                target = contained(dest, key)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)


def intent(state):
    """Conservar os nomes em sincronização, sem a segunda cópia da árvore inteira."""
    request = {
        k: sorted(changed(update["changes"])) for k, update in state["updates"].items()
    }
    if len(json.dumps(request, indent=8).encode()) > 300000:
        raise Blocked(
            "Divida a alteração em partes menores para preservar a retomada da sessão."
        )
    return request


def retry_changes(state, previous, spec):
    """Reconciliar também os caminhos de uma tentativa interrompida ou corrigida."""
    for alias, paths in previous["pending"].items():
        if any(classify(path) == "migration" for path in paths):
            raise Blocked(
                "Migração interrompida. Confirme o estado da base com a equipe de dados antes de repetir."
            )
        update = state["updates"].setdefault(
            alias,
            {"service": bindings(spec)[alias], "changes": diff({}, {}), "kinds": []},
        )
        delta = update["changes"]
        for path in set(paths) - changed(delta):
            if classify(path) == "infrastructure":
                raise Blocked("Não é seguro retomar mudanças de infraestrutura.")
            delta["modified" if path in state["tree"][alias] else "deleted"].append(
                path
            )
        update["kinds"] = sorted({classify(k) for k in changed(delta)})
