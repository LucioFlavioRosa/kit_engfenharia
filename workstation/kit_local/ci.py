"""Estado remoto explícito. Usa apenas as CLIs já autenticadas e descarta o conteúdo do PR."""

import json
from urllib.parse import unquote

from .core import Blocked, run
from .projects import describe, origin, verified


def fetch(args):
    response = run(
        args,
        timeout=25,
        reason="Não foi possível conferir o PR. Confira acesso e origem no provedor.",
    )
    return json.loads(response.stdout)


def conclusion(checks):
    values = {s.lower() for s in checks if isinstance(s, str)}
    if values & {
        "failed",
        "failure",
        "cancelled",
        "timed_out",
        "error",
        "rejected",
        "broken",
        "action_required",
    }:
        return "failed"
    if values & {
        "pending",
        "queued",
        "in_progress",
        "running",
        "notset",
        "waiting",
        "requested",
    }:
        return "pending"
    if len(checks) and all(
        isinstance(s, str) and s.lower() in {"approved", "success"} for s in checks
    ):
        return "passed"
    return "unknown"


def github(url, pr, sha):
    repo = url.split("github.com", 1)[1].lstrip(":/").removesuffix(".git")
    data = fetch(
        [
            "gh",
            "pr",
            "view",
            str(pr),
            "--repo",
            repo,
            "--json",
            "headRefOid,statusCheckRollup",
        ]
    )
    if data["headRefOid"] != sha:
        return "unknown"
    return conclusion(
        [
            check.get("conclusion") or check.get("state") or check.get("status")
            for check in data.get("statusCheckRollup") or []
        ]
    )


def azure(url, pr, sha):
    org, project, repo = unquote(url).replace("/_git/", "/").rsplit("/", 3)[-3:]
    flags = [
        "--org",
        "https://dev.azure.com/" + org,
        "--id",
        str(pr),
        "--output",
        "json",
        "--only-show-errors",
    ]
    data = fetch(["az", "repos", "pr", "show", *flags])
    if (
        data["repository"]["name"] != repo.removesuffix(".git")
        or data["repository"]["project"]["name"] != project
        or (data.get("lastMergeSourceCommit") or {}).get("commitId") != sha
    ):
        return "unknown"
    checks = fetch(["az", "repos", "pr", "policy", "list", *flags])
    return conclusion(
        [
            row.get("status")
            for row in checks
            if row.get("configuration", {}).get("type", {}).get("displayName")
            == "Build"
        ]
    )


def refresh(env, project, pr):
    paths = verified(env)
    if not project and len(paths) == 1:
        project = next(iter(paths))
    if not pr or pr < 1 or project not in paths:
        raise Blocked("Informe o projeto e o número do PR para consultar o CI.")
    url = origin(env["repos"][project])
    repo = describe(paths[project])
    if repo["dirty"]:
        return "unknown"
    provider = (
        github
        if url.startswith(
            ("https://github.com/", "git@github.com:", "ssh://git@github.com/")
        )
        else azure
    )
    return provider(url, pr, repo["commit"])
