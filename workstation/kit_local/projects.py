"""Cadastro local, retomada de clones e conferência da origem sem executar a aplicação."""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path, PureWindowsPath
from urllib.parse import unquote

from .core import Blocked, contained, home, load, name, run, write

REMOTE = re.compile(
    r"(?:(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)[\w.-]+/[\w.-]+|"
    r"https://dev\.azure\.com/[\w.-]+/[\w.%-]+/_git/[\w.%-]+|"
    r"(?:git@ssh\.dev\.azure\.com:|ssh://git@ssh\.dev\.azure\.com/)v3/[\w.-]+/[\w.%-]+/[\w.%-]+)"
)


def origin(url, *, local=False):
    if local and Path(url).is_absolute() and not url.startswith(("//", "\\\\")):
        return str(Path(url).resolve())
    if (
        REMOTE.fullmatch(url)
        and "%" not in url.replace("%20", "")
        and not any(s in (".", "..") for s in unquote(url).split("/"))
    ):
        return url
    raise Blocked(
        "Use uma URL GitHub ou Azure DevOps sem credenciais ou parâmetros. Informe --local para um repositório local absoluto."
    )


def git(root, *args, check=True, timeout=45):
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in {"GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"}
    }
    env.update(GIT_TERMINAL_PROMPT="0", GIT_OPTIONAL_LOCKS="0", GIT_LFS_SKIP_SMUDGE="1")
    return run(
        [
            "git",
            "-c",
            "core.hooksPath=" + os.devnull,
            "-c",
            "core.fsmonitor=false",
            "-c",
            "submodule.recurse=false",
            *args,
        ],
        cwd=root,
        check=check,
        env=env,
        timeout=timeout,
        reason="Falha no Git. Confira origem, VPN e permissão. Repita o cadastro para retomar.",
    )


def registry():
    return load(contained(home(), "clients.json"), {"clients": {}, "active": None})


def select(client=None):
    db = registry()
    key = client or db["active"]
    if not client:
        here = Path.cwd().resolve()
        matches = [
            k for k, v in db["clients"].items() if here.is_relative_to(Path(v["root"]))
        ]
        if len(matches) > 1 or (matches and key and key not in matches):
            raise Blocked(
                "A pasta atual diverge do cliente ativo. Confira kit environments e use --client ou kit use."
            )
        if matches:
            key = matches[0]
    if not key and len(db["clients"]) == 1:
        key = next(iter(db["clients"]))
    if not key or name(key) not in db["clients"]:
        raise Blocked(
            "Indique o cliente com --client. Consulte kit environments ou use kit init."
        )
    return db["clients"][key]


def activate(client):
    selected = select(name(client))
    db = registry()
    db["active"] = client
    write(contained(home(), "clients.json"), db)
    return selected


def folder_name(value):
    if (
        not isinstance(value, str)
        or not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,159}", value)
        or value.endswith(".")
        or value.split(".")[0].lower() in {"con", "prn", "aux", "nul"}
        or re.fullmatch(r"(?:com|lpt)[0-9]", value.split(".")[0].lower())
    ):
        raise Blocked("Nome de pasta incompatível. Use um apelido local seguro.")
    return value


def destinations(env):
    root = Path(env["root"])
    if not root.is_absolute() or root.resolve() != root or root == Path(root.anchor):
        raise Blocked("Pasta do cliente inválida ou movida.")
    folders = env.get("folders", {})
    if not isinstance(folders, dict) or folders.keys() - env["repos"].keys():
        raise Blocked("Revise as pastas do cadastro.")
    names = {name(k): folder_name(folders.get(k, k)) for k in env["repos"]}
    if len({v.casefold() for v in names.values()}) != len(names):
        raise Blocked("Repositórios com pastas conflitantes.")
    return {key: contained(root, folder) for key, folder in names.items()}


def same_origin(remote, expected):
    if PureWindowsPath(expected).drive:
        return PureWindowsPath(remote) == PureWindowsPath(expected)
    # Apenas remotos aceitos pelo cadastro admitem o sufixo opcional.
    # Em caminhos locais ".git" faz parte do nome, inclusive em outro SO.
    if REMOTE.fullmatch(expected) and REMOTE.fullmatch(remote):
        return remote.removesuffix(".git") == expected.removesuffix(".git")
    return remote == expected


def verify(path, expected):
    if (
        not (path / ".git").exists()
        or (path / ".git").is_symlink()
        or Path(git(path, "rev-parse", "--show-toplevel").stdout.strip()).resolve()
        != path
    ):
        raise Blocked("Pasta ocupada ou repositório inválido. Escolha uma pasta livre.")
    remote = git(
        path, "config", "--get", "remote.origin.url", check=False
    ).stdout.strip()
    if not same_origin(remote, expected):
        raise Blocked("A origem diverge do cadastro. Nenhum arquivo foi descartado.")


def verified(env):
    if env.get("blocked"):
        raise Blocked(
            "Cadastro incompleto. Libere o acesso e repita kit init --apply para retomar."
        )
    paths = destinations(env)
    for key, path in paths.items():
        verify(path, env["repos"][key])
    return paths


def ensure(path, url, apply):
    if path.exists() and (not path.is_dir() or any(path.iterdir())):
        verify(path, url)
        return "reused"
    if not apply:
        return "planned"
    path.parent.mkdir(parents=True, exist_ok=True)
    # A pasta definitiva recebe um clone completo, nunca uma árvore parcial.
    with tempfile.TemporaryDirectory(dir=path.parent, prefix=".kit-clone-") as tmp:
        staging = Path(tmp) / "repo"
        git(
            path.parent,
            "clone",
            "--no-hardlinks",
            "--no-recurse-submodules",
            "--",
            url,
            str(staging),
            timeout=600,
        )
        verify(staging, url)
        if path.exists():
            path.rmdir()  # somente se continuar vazia
        staging.rename(path)
    return "cloned"


def definition(client, root=None, repos=(), *, local=False, mode=None):
    client = name(client)
    db = registry()
    prior = db["clients"].get(client)
    if not prior and (not root or not repos):
        raise Blocked("Para um cliente novo informe --root PASTA e --repo apelido=URL.")
    path = Path(root or prior["root"]).expanduser().resolve()
    if (
        path == Path(path.anchor)
        or path == Path.home()
        or path.is_relative_to(home())
        or home().is_relative_to(path)
    ):
        raise Blocked("Escolha uma pasta exclusiva para o cliente.")
    if prior and str(path) != prior["root"]:
        raise Blocked(
            "O cliente já possui outra pasta. Confirme o cadastro antes de mudar."
        )
    for key, entry in db["clients"].items():
        other = Path(entry["root"])
        if key != client and (path.is_relative_to(other) or other.is_relative_to(path)):
            raise Blocked(
                "A pasta pertence a outro cliente. Escolha uma pasta independente."
            )
    sources = dict((prior or {}).get("repos", {}))
    for spec in repos:
        alias, sep, url = spec.partition("=")
        name(alias)
        if not sep:
            raise Blocked("Use --repo apelido=URL.")
        url = origin(url, local=local)
        if alias in sources and sources[alias] != url:
            raise Blocked(
                "Origem diferente da registrada. O clone existente foi preservado."
            )
        sources[alias] = url
    if prior and mode and mode != prior["mode"]:
        raise Blocked(
            "O modo é fixado por cliente. Use outro ambiente para testar uma alternativa."
        )
    env = {
        "client": client,
        "root": str(path),
        "repos": sources,
        "mode": mode or (prior or {}).get("mode", "docker"),
        "blocked": list(sources),
    }
    if prior and prior.get("folders"):
        env["folders"] = dict(prior["folders"])
    return env


def workspace(path, root, *, local=False):
    """Uma ficha compartilhável de origens. A pasta é sempre escolhida localmente."""
    data = load(path)
    if (
        not isinstance(data, dict)
        or data.keys() - {"schema", "client", "mode", "repos"}
        or type(data.get("schema")) is not int
        or data["schema"] != 1
        or data.get("mode", "docker") not in ("docker", "hybrid", "native")
        or not isinstance(data.get("repos"), dict)
        or not data["repos"]
    ):
        raise Blocked(
            "Confira a ficha JSON. Use schema 1, client, repos e, se necessário, mode."
        )
    client = name(data.get("client"))
    prior = registry()["clients"].get(client)
    if prior and prior["repos"].keys() - data["repos"].keys():
        raise Blocked(
            "A ficha omite projetos já cadastrados. Confira o cliente e as origens."
        )
    if not root and not prior:
        root = Path.cwd() / client
    sources = []
    for key, value in data["repos"].items():
        if not isinstance(value, str):
            raise Blocked("Use apenas origens Git autorizadas na ficha.")
        sources.append(name(key) + "=" + origin(value, local=local))
    return definition(
        client, root, sources, local=local, mode=data.get("mode", "docker")
    )


def register(
    client, root=None, repos=(), *, apply=False, local=False, mode=None, folders=None
):
    env = definition(client, root, repos, local=local, mode=mode)
    if folders:
        prior = registry()["clients"].get(client, {})
        if prior.get("repos", {}).keys() & folders.keys():
            raise Blocked("A pasta de um clone já cadastrado não pode ser redefinida.")
        env.setdefault("folders", {}).update(folders)
    db = registry()
    sources = env["repos"]
    details = {
        "client": client,
        "mode": env["mode"],
        "root": env["root"],
        "planned": [],
        "reused": [],
        "cloned": [],
        "blocked": [],
        "reasons": {},
    }
    paths = destinations(env)
    if apply:
        # Uma interrupção no primeiro clone também deve admitir retomada.
        db["clients"][client] = env
        write(contained(home(), "clients.json"), db)
    for key, dest in paths.items():
        try:
            action = ensure(dest, sources[key], apply)
            details[action].append(key)
            env["blocked"].remove(key)
        except (Blocked, OSError) as exc:
            details["blocked"].append(key)
            details["reasons"][key] = (
                str(exc)
                if isinstance(exc, Blocked)
                else "Confira as permissões da pasta."
            )
        if apply:
            db["clients"][client] = env
            write(contained(home(), "clients.json"), db)
    return details


def describe(root):
    branch = git(root, "branch", "--show-current").stdout.strip()
    return {
        "branch": branch or "HEAD",
        "commit": git(root, "rev-parse", "HEAD").stdout.strip(),
        "dirty": bool(git(root, "status", "--porcelain").stdout),
        "ci": [
            title
            for folder, title in (
                (".github/workflows", "GitHub Actions"),
                ("azure-pipelines.yml", "Azure Pipelines"),
            )
            if (root / folder).exists()
        ],
        "installed": (root / ".quality-kit.json").is_file(),
        "languages": [
            label
            for filename, label in (
                ("pyproject.toml", "Python"),
                ("requirements.txt", "Python/pip"),
                ("package.json", "Node"),
            )
            if (root / filename).is_file()
        ],
    }


def check_credentials(root):
    """Busca local limitada aos arquivos rastreados. O Git retorna apenas o código de saída."""
    signature = (
        r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----|"
        r"(gh[pousr]_|github_pat_|npm_)[A-Za-z0-9_]{20,}|"
        r"(AKIA|ASIA)[A-Z0-9]{16}|"
        r"https?://[^/ @:]+:[^/ @]+@"
    )
    for mode in (["--cached"], []):
        found = git(
            root, "grep", "-q", "-I", "-E", *mode, "-e", signature, "--", check=False
        )
        if found.returncode == 0:
            raise Blocked(
                "Possível credencial em arquivo rastreado. Confira o índice e o projeto antes de executar. Conteúdo omitido e arquivos preservados."
            )
        if found.returncode != 1:
            raise Blocked(
                "Não foi possível conferir os arquivos rastreados. Confira o Git local."
            )
