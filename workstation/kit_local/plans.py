"""Propostas declarativas por cliente. Nunca interpretar comandos do CI como instruções."""

from __future__ import annotations

import hashlib
import json
import re
import tomllib

import yaml
from quality_gates import VERSION

from . import probes
from .core import Blocked, contained, home, load, name, write


def workflows(root):
    folder = contained(root, ".github", "workflows")
    items = (
        [f for f in folder.iterdir() if f.suffix in (".yml", ".yaml")]
        if folder.is_dir()
        else []
    )
    if len(items) > 80:
        raise Blocked("Revise o número de workflows antes de montar o plano.")
    for item in sorted(items) + [
        root / "azure-pipelines.yml",
        root / "azure-pipelines.yaml",
    ]:
        path = contained(root, item.relative_to(root).as_posix())
        if path.is_file():
            if path.stat().st_size > 512_000:
                raise Blocked("Workflow grande demais para descoberta automática.")
            yield path


def inspect_ci(root):
    refs = set()
    services = set()
    drivers = set()
    databases = set()
    warnings = []
    for path in workflows(root):
        try:
            text = path.read_text(encoding="utf-8-sig")
            doc = yaml.safe_load(text)
        except (ValueError, yaml.YAMLError, RecursionError):
            warnings.append("invalid_workflow")
            continue
        todo = [doc]
        seen = set()
        while todo:
            item = todo.pop()
            if not isinstance(item, (list, dict)) or id(item) in seen:
                continue
            seen.add(id(item))
            if isinstance(item, list):
                todo.extend(item)
                continue
            todo.extend(item.values())
            for key, value in item.items():
                if key == "EXIGIR_BANCO_NOS_TESTES" and value in (1, True, "1", "true"):
                    services.add("postgres")
                if not isinstance(value, str):
                    continue
                if key == "uses":
                    match = re.fullmatch(
                        r"LucioFlavioRosa/kit_engfenharia/(?:gates|\.github/workflows/quality-gates\.yml)@(v[\d.]+(?:rc\d+)?|[a-fA-F0-9]{40}|kit-consultoria-v[\d.]+rc\d+|main)",
                        value,
                        re.IGNORECASE,
                    )
                    if match:
                        refs.add(match[1])
                if key in ("run", "script", "bash", "install-command"):
                    refs.update(
                        re.findall(
                            r"\bquality-gates==(\d+\.\d+\.\d+(?:rc\d+)?)\b", value
                        )
                    )
                    if "mcr.microsoft.com/azure-storage/azurite:" in value:
                        services.add("azurite")
                if key == "image" and re.match(
                    r"(?:docker\.io/library/)?postgres:", value
                ):
                    services.add("postgres")
                if key == "BLOB_URL_TESTE" or (
                    key == "image" and "azure-storage/azurite:" in value
                ):
                    services.add("azurite")
                if key in ("BANCO_URL_TESTE", "DATABASE_URL"):
                    match = re.fullmatch(
                        r"(postgresql(?:\+(?:psycopg2|psycopg|asyncpg))?)://[^/]+/([a-z_][a-z0-9_]{0,62})",
                        value,
                    )
                    if match:
                        services.add("postgres")
                        drivers.add(match[1])
                        databases.add(match[2])
                if key == "name" and value == "EXIGIR_BANCO_NOS_TESTES":
                    services.add("postgres")
    if len(drivers) > 1 or len(databases) > 1:
        warnings.append("ambiguous_database")
    options = {}
    if services:
        options["services"] = [k for k in ("postgres", "azurite") if k in services]
    if len(drivers) == 1:
        options["driver"] = next(iter(drivers))
    if len(databases) == 1:
        options["database"] = next(iter(databases))
    fixed = {
        ref.removeprefix("v")
        for ref in refs
        if re.fullmatch(r"v?\d+\.\d+\.\d+(?:rc\d+)?", ref)
    }
    if fixed - {VERSION}:
        state = "different"
    elif any(re.fullmatch(r"v\d+(?:\.\d+)?|main", r) for r in refs):
        state = "floating"
    elif fixed == {VERSION} and len(refs) == 1:
        state = "same"
    else:
        state = "unknown"
    return {
        "references": sorted(refs),
        "local_version": VERSION,
        "version_status": state,
        "suggested": options,
        "warnings": warnings,
    }


def generate(roots, *, build=False):
    projects = {}
    for alias, root in roots.items():
        ci = inspect_ci(root)
        if ci["warnings"]:
            raise Blocked(
                "CI ambíguo ou ilegível. Confira os serviços e forneça um plano revisado."
            )
        options = ci["suggested"]
        config = contained(root, "quality-gates.toml")
        if config.is_file():
            policy = tomllib.loads(config.read_text(encoding="utf-8-sig")).get(
                "test_evidence", {}
            )
            if not isinstance(policy, dict):
                raise Blocked("Revise a política de testes do projeto.")
            for field in ("min_tests", "required_suites", "allowed_skips"):
                if field in policy:
                    options[field] = policy[field]
        if build:
            folder = probes.browser_root(root)
            if contained(root, "requirements-dev.txt").is_file():
                options["build"] = "python"
            elif contained(folder, "pnpm-lock.yaml").is_file():
                options["build"] = "pnpm"
            elif contained(folder, "package-lock.json").is_file():
                options["build"] = "npm"
            else:
                options["build"] = "base"
        projects[alias] = options
    from .contracts import enrich

    return enrich(roots, {"gates": True, "projects": projects})[0]


def plan_id(roots, plan):
    payload = {
        "schema": 1,
        "gates": VERSION,
        "plan": plan,
        "inputs": fingerprint(roots, portable=True),
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def fingerprint(roots, *, portable=False):
    digest = hashlib.sha256(VERSION.encode())
    for alias, root in sorted(roots.items()):
        digest.update(f"{alias}\0{root.resolve() if not portable else 0}\0".encode())
        files = list(workflows(root)) + [
            contained(root, x)
            for x in (
                "kit.toml",
                "kit.dependencies.toml",
                "quality-gates.toml",
                "requirements-dev.txt",
                "pyproject.toml",
                "kit.validation.toml",
                "openapi.json",
                "openapi.yaml",
                "openapi.yml",
                "requirements.txt",
                "requirements-prod.txt",
                "pytest.ini",
                "Dockerfile",
                "pnpm-workspace.yaml",
            )
        ]
        folder = probes.browser_root(root)
        files.extend(
            contained(folder, x)
            for x in (
                "pnpm-lock.yaml",
                "package-lock.json",
                "package.json",
                "yarn.lock",
                "bun.lock",
                "pnpm-workspace.yaml",
                "Dockerfile",
                "tsconfig.json",
                *probes.CONFIGS,
            )
        )
        for location in (root, folder):
            for filename in sorted(location.iterdir()):
                if re.fullmatch(
                    r"(?:(?:vite|vitest|playwright)(?:[.][\w-]+)*[.]config[.][cm]?[jt]s|(?:docker-)?compose(?:[.][\w-]+)*[.]ya?ml|Dockerfile[.][\w.-]+)",
                    filename.name,
                ):
                    files.append(contained(location, filename.name))
        for path in files:
            if path.is_file():
                if path.stat().st_size > 32_000_000:
                    raise Blocked("Arquivo de configuração grande demais para o plano.")
                digest.update(
                    path.relative_to(root).as_posix().encode()
                    + b"\0"
                    + hashlib.sha256(
                        path.read_bytes().replace(b"\r\n", b"\n")
                        if portable
                        else path.read_bytes()
                    ).digest()
                )
    return digest.hexdigest()


def location(client):
    return contained(home(), "validation-plans", name(client) + ".json")


def save(client, roots, plan):
    plan = probes.validate(plan, roots)
    write(
        location(client), {"schema": 1, "fingerprint": fingerprint(roots), "plan": plan}
    )


def restore(client, roots):
    path = location(client)
    if not path.exists():
        return None
    row = load(path)
    if (
        not isinstance(row, dict)
        or row.get("schema") != 1
        or row.get("fingerprint") != fingerprint(roots)
    ):
        raise Blocked(
            "O projeto ou a política mudou. Revise o plano salvo e faça nova prévia com --input ou --auto-plan."
        )
    return probes.validate(row.get("plan"), roots)


def pending(roots, plan):
    from .contracts import enrich

    _, gaps = enrich(roots, {})
    return gaps


def select(args, roots, mode):
    from .contracts import enforce

    result = _select(args, roots, mode)
    if mode == "docker" and (
        result
        or any(
            contained(root, "kit.validation.toml").is_file() for root in roots.values()
        )
    ):
        enforce(roots, result)
    return result


def _select(args, roots, mode):
    if args.input:
        return probes.validate(load(args.input), roots)
    if mode != "docker":
        return {}
    if not getattr(args, "auto_plan", False):
        saved = restore(args.client, roots)
        if saved is not None:
            return saved
        if any(
            contained(root, "kit.validation.toml").is_file() for root in roots.values()
        ):
            return generate(roots, build=True)
        if not all(
            contained(root, "quality-gates.toml").is_file() and any(workflows(root))
            for root in roots.values()
        ):
            return {}
    return generate(roots, build=getattr(args, "build_images", False))
