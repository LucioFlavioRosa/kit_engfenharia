"""Inventário estático. Não interpola o ambiente nem executa conteúdo dos projetos."""

from __future__ import annotations

import hashlib
import json
import platform
import re
import tomllib
from graphlib import CycleError, TopologicalSorter

import yaml

from .core import Blocked, contained, load

MANIFESTS = (
    "package.json",
    "pyproject.toml",
    "requirements.txt",
    "requirements-dev.txt",
    "requirements-prod.txt",
    "pnpm-lock.yaml",
    "pnpm-workspace.yaml",
    "package-lock.json",
    "Dockerfile",
    "uv.lock",
    "poetry.lock",
    "yarn.lock",
    "pytest.ini",
)
SKIP = {
    "node_modules",
    "dist",
    "build",
    "vendor",
    "venv",
    "coverage",
    "__pycache__",
    "target",
}
# O manifesto Python indica o que o código usa. O Compose indica a versão.
LIBRARIES = {
    "postgres": {
        "psycopg",
        "psycopg2",
        "psycopg2-binary",
        "psycopg-binary",
        "asyncpg",
        "pg8000",
    },
    "azurite": {"azure-storage-blob"},
    "servicebus": {"azure-servicebus"},
    "redis": {"redis"},
    "rabbitmq": {"pika", "aio-pika"},
    "kafka": {"confluent-kafka", "kafka-python", "aiokafka"},
    "sqlserver": {"pyodbc", "pymssql", "aioodbc"},
    "mysql": {"pymysql", "mysqlclient", "mysql-connector-python", "aiomysql"},
    "mongodb": {"pymongo", "motor"},
}
IMAGES = (
    ("postgres", "postgres:"),
    ("redis", "redis:"),
    ("azurite", "mcr.microsoft.com/azure-storage/azurite:"),
    ("servicebus", "mcr.microsoft.com/azure-messaging/servicebus-emulator:"),
    ("sqlserver", "mcr.microsoft.com/azure-sql-edge:"),
    ("sqlserver", "mcr.microsoft.com/mssql/server:"),
    ("rabbitmq", "rabbitmq:"),
    ("mysql", "mysql:"),
    ("mongodb", "mongo:"),
)
COMPOSE = ("compose.yaml", "compose.yml", "docker-compose.yml", "docker-compose.yaml")


def text(root, relative):
    path = contained(root, relative)
    if not path.is_file():
        return ""
    if path.stat().st_size > 2_000_000:
        raise Blocked("Arquivo de configuração muito grande.")
    return path.read_text(encoding="utf-8-sig")


def uses(root):
    """Serviços externos que o código Python declara, com a biblioteca que os revela."""
    entries = []
    for name in ("requirements.txt", "requirements-prod.txt", "requirements-dev.txt"):
        entries.extend(text(root, name).splitlines())
    project = tomllib.loads(text(root, "pyproject.toml")).get("project", {})
    entries.extend(d for d in project.get("dependencies", []) if isinstance(d, str))
    declared = {
        re.sub(r"[-_.]+", "-", m[0]).lower()
        for e in entries
        if (m := re.match(r"[A-Za-z0-9][\w.-]*", e.strip()))
    }
    return {
        k: sorted(libs & declared) for k, libs in LIBRARIES.items() if libs & declared
    }


def candidates(root):
    found = []
    todo = [(root, 0)]
    while todo:
        folder, n = todo.pop()
        if any(
            (folder / f).is_file() and not (folder / f).is_symlink()
            for f in MANIFESTS[:5]
        ):
            found.append(folder)
            if folder != root:
                continue
        if n < 3:
            todo.extend(
                (p, n + 1)
                for p in folder.iterdir()
                if not p.name.startswith(".")
                and p.name not in SKIP
                and not p.is_symlink()
                and p.is_dir()
            )
        if len(todo) > 2048:
            raise Blocked("Muitos diretórios. Declare project_dir.")
    return sorted(found)


def application(root):
    folder = tomllib.loads(text(root, "quality-gates.toml")).get("project_dir")
    if folder is not None:
        if not isinstance(folder, str):
            raise Blocked("Confira project_dir.")
        target = contained(root, folder or ".")
        if not target.is_dir():
            raise Blocked("project_dir ausente.")
        return target
    if any(contained(root, f).is_file() for f in MANIFESTS[:5]):
        return root
    choices = candidates(root)
    if len(choices) > 1:
        raise Blocked("Mais de uma aplicação. Declare project_dir.")
    return choices[0] if choices else root


def metadata(root):
    try:
        app = application(root)
        folders = [root] if root == app else [root, app]
        return {
            "directory": app.relative_to(root).as_posix(),
            "manifests": sorted(
                (p / f).relative_to(root).as_posix()
                for p in folders
                for f in MANIFESTS
                if contained(p, f).is_file()
            ),
        }
    except (ValueError, OSError):
        return {"directory": None, "manifests": []}


def inspect(roots):
    from . import images, integration, plans

    rows = {}
    issues = []
    graph = {k: set() for k in roots}
    paths = {r.resolve(): k for k, r in roots.items()}
    for k, root in sorted(roots.items()):

        def issue(code, operation, action, k=k):
            issues.append(
                {"project": k, "code": code, "operation": operation, "action": action}
            )

        row = rows[k] = {
            **metadata(root),
            "services": {},
            "uses": {},
            "resolved": [],
            "role": "unknown",
            "requirements": [],
            "migrations": [],
            "sources": [],
            "dependencies": [],
        }
        try:
            row["applications"] = [
                p.relative_to(root).as_posix() for p in candidates(root)
            ]
            app = application(root)
            row["uses"] = uses(app)
            pkg = load(contained(app, "package.json"), {})
            if not isinstance(pkg, dict):
                raise TypeError
            deps = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}
            docs = [
                "README.md",
                "docs/installation.md",
                "INSTALL.md",
                ".env.example",
                "Dockerfile",
            ]
            sources = {f: text(app, f) for f in docs}
            row["sources"] = [f for f in sources if sources[f]] + [
                f.relative_to(root).as_posix()
                for f in plans.workflows(root)
                if hasattr(f, "relative_to")
            ]
            row["required_names"] = sorted(
                set(re.findall(r"(?m)^([A-Z][A-Z0-9_]+)=", sources[".env.example"]))
            )
            docker = sources["Dockerfile"]
            labels = " ".join(
                [docker, text(app, "main.py"), text(app, "pyproject.toml")]
            )
            if contained(app, "package.json").is_file():
                role = "web" if {"vite", "react", "next"} & deps.keys() else "node"
            elif re.search(r"\b(?:uvicorn|FastAPI|Flask)\b", labels):
                role = "api"
            elif (
                re.search(r"\b(?:celery|rq)\b.*worker|worker\.py", labels)
                or (app / "worker.py").is_file()
            ):
                role = "worker"
            elif (app / "main.py").is_file():
                role = "job"
            else:
                role = "library" if row["manifests"] else "unknown"
            row["role"] = role
            row["lifecycle"] = (
                "on_demand"
                if role == "job"
                else "continuous"
                if role in {"web", "worker", "api"}
                else "tests_only"
            )
            row["workspace"] = next(
                (
                    p.relative_to(root).as_posix()
                    for p in (app, root)
                    if contained(p, "pnpm-workspace.yaml").is_file()
                ),
                None,
            )
            locks = [
                n
                for n in ("package-lock.json", "pnpm-lock.yaml", "yarn.lock")
                if contained(app, n).is_file()
            ]
            mode = (
                "pnpm"
                if locks == ["pnpm-lock.yaml"]
                else "npm"
                if locks == ["package-lock.json"]
                else "python"
                if contained(app, "requirements-dev.txt").is_file()
                else None
            )
            row.update(build=mode, locks=locks, context=row["directory"])
            if contained(app, "package.json").is_file() and (
                len(locks) != 1 or mode not in ("npm", "pnpm")
            ):
                issue("lock.ambiguous", "build", "Revisar gerenciador e lockfile.")
            if mode:
                try:
                    images.inputs(app, mode)
                    if mode == "pnpm":
                        row["resolved"].append("pnpm.locked.ignore_scripts")
                except (ValueError, TypeError, yaml.YAMLError) as e:
                    issue(
                        "dependency.invalid",
                        "build",
                        str(e) if isinstance(e, Blocked) else "Revisar manifests.",
                    )
            if (
                pkg
                and isinstance(pkg.get("packageManager"), str)
                and pkg["packageManager"].split("@")[0] != mode
            ):
                issue("lock.conflict", "build", "Versão ou gerenciador divergente.")
            row["entrypoint"] = (
                "main:app"
                if "main:app" in docker and (app / "main.py").is_file()
                else "vite"
                if "vite" in deps
                else None
            )
            for dep in deps.values():
                if isinstance(dep, str) and dep.startswith(("file:", "link:")):
                    local = (app / dep.split(":", 1)[1]).resolve()
                    if local in paths and paths[local] != k:
                        graph[k].add(paths[local])
                    elif not local.is_relative_to(root) or not local.exists():
                        issue(
                            "dependency.missing",
                            "resolve",
                            "Revisar caminho do pacote local.",
                        )
            if app != root:
                row["resolved"].append("root.nested")
            info = plans.inspect_ci(root)
            row["ci"] = info["version_status"]
            if info["version_status"] == "different":
                issue(
                    "ci.version",
                    "parity",
                    "Comparar as versões dos gates fixadas no CI e na estação.",
                )
            if info["warnings"]:
                issue("ci.ambiguous", "tests", "Conferir definição de CI.")
            row["requirements"] = info["suggested"].get("services", [])
        except (ValueError, OSError, TypeError, AttributeError, yaml.YAMLError) as e:
            issue(
                "root.invalid",
                "resolve",
                str(e) if isinstance(e, Blocked) else "Conferir raiz e manifests.",
            )
        try:
            files = [f for f in COMPOSE if contained(root, f).is_file()]
            if len(files) > 1:
                issue(
                    "compose.ambiguous",
                    "compose",
                    "Selecionar uma única definição local.",
                )
            if files:
                row["compose"] = files[0]
                raw = text(root, files[0])
                if any(
                    isinstance(
                        t,
                        (
                            yaml.tokens.AnchorToken,
                            yaml.tokens.AliasToken,
                            yaml.tokens.TagToken,
                        ),
                    )
                    for t in yaml.scan(raw)
                ):
                    raise Blocked("Revise as referências do Compose.")
                spec = yaml.safe_load(raw)
                services = spec["services"]
                for settings in (spec.get("volumes") or {}).values():
                    if settings and (
                        not isinstance(settings, dict)
                        or set(settings) != {"name"}
                        or not isinstance(settings["name"], str)
                        or not re.fullmatch(
                            r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}", settings["name"]
                        )
                    ):
                        issue(
                            "compose.unsafe",
                            "compose",
                            "Confirmar um volume privado sem origem externa.",
                        )
                for name, svc in sorted(services.items()):
                    if not re.fullmatch(r"[\w.-]+", name) or not isinstance(svc, dict):
                        raise ValueError
                    image = svc.get("image", "")
                    kind = next(
                        (t for t, prefix in IMAGES if image.startswith(prefix)),
                        "application" if "build" in svc else "external",
                    )
                    if integration.postgres_image(image):
                        kind = "postgres"
                    row["services"][name] = {
                        "role": kind,
                        "ports": "loopback_dynamic",
                        "image": image
                        if kind not in ("application", "external")
                        and (
                            integration.postgres_image(image)
                            or re.fullmatch(r"[\w./:-]+", image)
                        )
                        else None,
                    }
                    if row["uses"] and kind in LIBRARIES and kind not in row["uses"]:
                        row["resolved"].append("service.indirect_or_unknown:" + name)
                    if kind == "azurite" and image.endswith(":latest"):
                        # O ensaio usa a versão fixada no catálogo, nunca a móvel do projeto.
                        row["resolved"].append("azurite.catalog_version")
                    elif kind in LIBRARIES and kind not in integration.CATALOG:
                        issue(
                            "service.no_recipe",
                            "start",
                            "Sem receita local para "
                            + kind
                            + " ("
                            + name
                            + "). Ficam pendentes só a pilha integrada e os testes que o usam.",
                        )
                    elif (
                        kind == "external"
                        or image.endswith(":latest")
                        or not image
                        and not "build" in svc
                    ):
                        issue(
                            "image.unverified",
                            "image",
                            "Verificar origem, versão e arquitetura do serviço "
                            + name
                            + ".",
                        )
                    if "container_name" in svc:
                        row["resolved"].append("compose.private_names")
                    if set(svc) & {
                        "privileged",
                        "network_mode",
                        "devices",
                        "pid",
                        "cap_add",
                        "volumes_from",
                        "external_links",
                        "extends",
                    } or any(dep not in services for dep in svc.get("depends_on", [])):
                        issue(
                            "compose.unsafe",
                            "compose",
                            "Revisar permissões e vínculos internos.",
                        )
                    build = svc.get("build", {})
                    context = (
                        build.get("context", ".") if isinstance(build, dict) else build
                    )
                    target = (root / context).resolve()
                    if target in paths and paths[target] != k:
                        graph[k].add(paths[target])
                    elif not target.is_relative_to(root) or not target.is_dir():
                        issue(
                            "context.missing",
                            "build",
                            "Resolver referência de build entre repositórios.",
                        )
                    for vol in svc.get("volumes", []):
                        if (
                            not isinstance(vol, str)
                            or vol.startswith(("/", "../", "~"))
                            or "docker.sock" in vol
                        ):
                            issue(
                                "volume.external",
                                "compose",
                                "Confirmar volume privado.",
                            )
                        elif (
                            kind == "postgres" and ":/docker-entrypoint-initdb.d" in vol
                        ):
                            folder = contained(root, vol.split(":")[0])
                            scripts = sorted(
                                p
                                for p in folder.iterdir()
                                if p.suffix == ".sql" and not p.is_symlink()
                            )
                            seq = [
                                int(re.match(r"\d+", p.name)[0])
                                for p in scripts
                                if re.match(r"\d+", p.name)
                            ]
                            if (
                                not scripts
                                or len(seq) != len(scripts)
                                or seq != sorted(seq)
                                or max(seq, default=0) > 10000
                            ):
                                issue(
                                    "migration.invalid",
                                    "migrate",
                                    "Conferir ordem dos arquivos SQL.",
                                )
                            else:
                                # initdb usa a lista lexical montada, não exige numeração contínua.
                                row["shared_numbers"] = sorted(
                                    {v for v in seq if seq.count(v) > 1}
                                )
                                row["sequence_gaps"] = sorted(
                                    set(range(1, max(seq) + 1)) - set(seq)
                                )
                            row["migrations"] = [
                                p.relative_to(root).as_posix() for p in scripts
                            ]
                    missing = set(
                        re.findall(r"\$\{([A-Z0-9_]+)(?:\?|:\?|\})", str(svc))
                    )
                    for var in sorted(missing):
                        issue(
                            "env.required", "compose", "Definir variável local " + var
                        )
            row["variants"] = []
            row["guides"] = []
            for file in [
                "README.md",
                "SUBIR_LOCAL.md",
                "INSTALL.md",
                "docs/installation.md",
            ]:
                data = text(root, file)
                if data:
                    row["guides"].append(
                        {
                            "source": file,
                            "tools": sorted(
                                set(
                                    re.findall(
                                        r"\b(?:postgres|pnpm|npm|docker|pytest|playwright|redis|azurite)\b",
                                        data.lower(),
                                    )
                                )
                            ),
                        }
                    )

            for variant in sorted(root.glob("*compose.*.y*ml")):
                if variant.name in COMPOSE:
                    continue
                data = text(root, variant.name)
                missing = sorted(
                    {
                        t
                        for t in re.findall(
                            r"(?m)^\s*context:\s*(\.\./[\w.-]+)\s*$", data
                        )
                        if (root / t).resolve() not in paths
                    }
                )
                row["variants"].append({"file": variant.name, "unresolved": missing})
            contract = tomllib.loads(text(root, "kit.dependencies.toml"))
            for alias, req in contract.get("requires", {}).items():
                if alias not in roots:
                    issue(
                        "contract.missing",
                        "resolve",
                        "Fornecer o vínculo de revisão ausente.",
                    )
                    continue
                graph[k].add(alias)
                from .projects import git

                if (
                    req.get("commit")
                    and git(roots[alias], "rev-parse", "HEAD").stdout.strip()
                    != req["commit"]
                ):
                    issue(
                        "contract.revision",
                        "resolve",
                        "Revisar commits compatíveis sem trocar a branch.",
                    )
                for f in req.get("files", []):
                    if not contained(roots[alias], f).is_file():
                        issue(
                            "contract.file",
                            "resolve",
                            "Revisar migração ou artefato obrigatório.",
                        )
        except (
            ValueError,
            OSError,
            KeyError,
            TypeError,
            AttributeError,
            RecursionError,
            yaml.YAMLError,
        ):
            issue(
                "compose.invalid", "compose", "Conferir Compose, vínculos e migrações."
            )
    for k, row in rows.items():
        row["dependencies"] = sorted(graph[k])
    try:
        order = list(
            TopologicalSorter(
                {k: sorted(graph[k]) for k in sorted(graph)}
            ).static_order()
        )
    except CycleError:
        order = []
        issues.append(
            {
                "project": "*",
                "code": "dependency.cycle",
                "operation": "resolve",
                "action": "Revisar ciclo de dependências.",
            }
        )
    report = {
        "components": rows,
        "order": order,
        "blockers": issues,
        "platform": platform.machine(),
        "pending": [
            "images",
            "connectivity",
            "migrations",
            "tests",
            "browser",
            "ci_parity",
        ],
    }
    report["id"] = hashlib.sha256(
        json.dumps(report, sort_keys=True).encode()
    ).hexdigest()
    return report
