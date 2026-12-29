"""Estado remoto explícito. Usa apenas as CLIs já autenticadas e descarta o conteúdo do PR."""

import json
from datetime import UTC, datetime, timedelta
from urllib.parse import unquote

from .core import Blocked, run
from .projects import describe, origin, verified


def fetch(args):
    response = run(
        args,
        timeout=25,
        reason=(
            "Falha na consulta de leitura. Confira a origem, a permissão e o login com "
            + ("gh auth status." if args[0] == "gh" else "az account show.")
        ),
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


def inventory(url, start):
    """Leitura explícita de metadados mínimos. Recusa uma amostra truncada."""
    url = origin(url)
    stop = start + timedelta(days=30)
    if url.startswith(
        ("https://github.com/", "git@github.com:", "ssh://git@github.com/")
    ):
        repo = url.split("github.com", 1)[1].lstrip(":/").removesuffix(".git")
        rows = fetch(
            [
                "gh",
                "pr",
                "list",
                "--repo",
                repo,
                "--state",
                "all",
                "--search",
                f"created:{start}..{stop - timedelta(days=1)}",
                "--limit",
                "501",
                "--json",
                "number,createdAt",
            ]
        )
        number, field = "number", "createdAt"
    else:
        org, project, repo = unquote(url).replace("/_git/", "/").rsplit("/", 3)[-3:]
        rows = fetch(
            [
                "az",
                "repos",
                "pr",
                "list",
                "--org",
                "https://dev.azure.com/" + org,
                "--project",
                project,
                "--repository",
                repo.removesuffix(".git"),
                "--status",
                "all",
                "--top",
                "501",
                "--only-show-errors",
                "--output",
                "json",
                "--query",
                "[].{pullRequestId:pullRequestId,creationDate:creationDate}",
            ]
        )
        number, field = "pullRequestId", "creationDate"
    if not isinstance(rows, list) or len(rows) > 500:
        raise Blocked(
            "Inventário possivelmente truncado. Exporte a lista completa e use --input."
        )
    items = []
    for row in rows:
        at = datetime.fromisoformat(row[field])
        if at.tzinfo is None:
            raise Blocked("O provedor retornou uma data sem fuso.")
        day = at.astimezone(UTC).date()
        if start <= day < stop:
            items.append({"pr": row[number], "day": day.isoformat()})
    return items
