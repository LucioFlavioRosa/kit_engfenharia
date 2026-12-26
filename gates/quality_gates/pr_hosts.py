"""Transporte HTTPS e operações de comentários em PRs. Sem redirecionamentos ou retries."""

from __future__ import annotations

import base64
import json
import os
import re
from dataclasses import dataclass
from http.client import HTTPSConnection
from urllib.parse import quote


@dataclass(frozen=True, slots=True, kw_only=True)
class Thread:
    url: str
    file: str
    line: int | None
    body: str
    replies: tuple[str, ...]


def transport(provider: str):
    azure = provider == "azure"
    name = "AZURE_DEVOPS_EXT_PAT" if azure else "GH_TOKEN"
    token = os.getenv(name)
    if not token:
        raise ValueError(f"Configure {name}.")
    auth = "Basic " + base64.b64encode((":" + token).encode()).decode() if azure else "Bearer " + token
    headers = {"Authorization": auth, "User-Agent": "quality-comments", "Content-Type": "application/json"}

    def request(method, url, data=None):
        connection = HTTPSConnection("dev.azure.com" if azure else "api.github.com", timeout=30)
        try:
            connection.request(method, url, None if data is None else json.dumps(data).encode(), headers)
            response = connection.getresponse()
            if not 200 <= response.status < 300:
                raise ValueError(f"{provider} {method} HTTP {response.status}. Confira o acesso e o PR.")
            if response.getheader("x-ms-continuationtoken"):
                raise ValueError("Resposta paginada incompleta.")
            return json.loads(response.read())
        finally:
            connection.close()

    return request


def _number(value):
    if type(value) is not int or value < 1:
        raise ValueError("Identificador inválido.")
    return value


def adapter(provider, target, pr, request):
    parts = target.split("/")
    if provider not in ("github", "azure") or len(parts) != (3 if provider == "azure" else 2):
        raise ValueError("Destino inválido.")
    if any(not re.fullmatch(r"[\w.-][\w. -]*", part) or part in (".", "..") for part in parts):
        raise ValueError("Destino inválido.")
    encoded = [quote(part, safe="") for part in parts]
    if provider == "github":
        return GitHub(request, _number(pr), *encoded)
    return Azure(request, _number(pr), *encoded)


class GitHub:
    def __init__(self, request, pr, owner, repo):
        self.request = request
        self.root = f"/repos/{owner}/{repo}/pulls"
        self.pr = f"{self.root}/{pr}"

    def commits(self):
        info = self.request("GET", self.pr)
        if info["state"] != "open":
            raise ValueError("PR fechado.")
        return info["base"]["sha"], info["head"]["sha"]

    def comments(self):
        rows = []
        for page in range(1, 101):
            batch = self.request("GET", f"{self.pr}/comments?per_page=100&page={page}")
            rows.extend(batch)
            if len(batch) < 100:
                return rows
        raise ValueError("Excesso de páginas de comentários.")

    def threads(self):
        actor = _number(self.request("GET", "/user")["id"])
        rows = self.comments()
        replies = {}
        for row in sorted(rows, key=lambda r: r["id"]):
            if row.get("in_reply_to_id"):
                replies.setdefault(row["in_reply_to_id"], []).append(row["body"])
        for row in rows:
            if row.get("in_reply_to_id") or (row.get("user") or {}).get("id") != actor:
                continue
            key = _number(row["id"])
            yield Thread(
                url=f"{self.root}/comments/{key}",
                file=row["path"],
                line=row.get("line") if row.get("side") == "RIGHT" else None,
                body=row["body"],
                replies=tuple(replies.get(key, ())),
            )

    def created_url(self, response):
        return f"{self.root}/comments/{_number(response['id'])}"

    def create(self, item, body, head):
        return f"{self.pr}/comments", {
            "body": body,
            "path": item.file,
            "line": item.line,
            "side": "RIGHT",
            "commit_id": head,
        }

    def update(self, thread, body):
        return thread.url, {"body": body}


class Azure:
    def __init__(self, request, pr, org, project, repo):
        self.request = request
        self.org = f"/{org}"
        self.pr = f"/{org}/{project}/_apis/git/repositories/{repo}/pullRequests/{pr}"
        self.changes = None

    def commits(self):
        info = self.request("GET", self.pr + "?api-version=7.1")
        if info["status"] != "active":
            raise ValueError("PR inativo.")
        return info["lastMergeTargetCommit"]["commitId"], info["lastMergeSourceCommit"]["commitId"]

    def tracking(self, head):
        iterations = self.request("GET", self.pr + "/iterations?api-version=7.1")["value"]
        current = max(iterations, key=lambda row: row["id"])
        if current["sourceRefCommit"]["commitId"] != head:
            raise ValueError("Iteração desatualizada.")
        iteration = _number(current["id"])
        files = {}
        skip = 0
        while True:
            url = f"{self.pr}/iterations/{iteration}/changes?api-version=7.1&$top=100&$skip={skip}"
            page = self.request("GET", url)
            files.update(
                {entry["item"]["path"]: entry["changeTrackingId"] for entry in page["changeEntries"]}
            )
            if not page.get("nextSkip"):
                return iteration, files
            if page["nextSkip"] <= skip:
                raise ValueError("Paginação inconsistente.")
            skip = _number(page["nextSkip"])

    def threads(self):
        actor = self.request("GET", self.org + "/_apis/connectionData")["authenticatedUser"]["id"]
        if not actor:
            raise ValueError("Sem identidade autenticada.")
        rows = self.request("GET", self.pr + "/threads?api-version=7.1")["value"]
        for row in rows:
            if not row.get("isDeleted"):
                yield from self._thread(row, actor)

    def _thread(self, row, actor):
        comments = sorted((c for c in row["comments"] if not c.get("isDeleted")), key=lambda c: c["id"])
        context = row.get("threadContext") or {}
        url = f"{self.pr}/threads/{_number(row['id'])}/comments"
        for root in comments:
            if root.get("parentCommentId") or root["author"]["id"] != actor:
                continue
            key = _number(root["id"])
            replies = tuple(c["content"] for c in comments if c.get("parentCommentId") == key)
            yield Thread(
                url=f"{url}/{key}?api-version=7.1",
                file=(context.get("filePath") or "").lstrip("/"),
                line=(context.get("rightFileStart") or {}).get("line"),
                body=root.get("content") or "",
                replies=replies,
            )

    def created_url(self, response):
        key = _number(response["id"])
        root = _number(response["comments"][0]["id"])
        return f"{self.pr}/threads/{key}/comments/{root}?api-version=7.1"

    def create(self, item, body, head):
        if self.changes is None:
            self.changes = self.tracking(head)
        iteration, files = self.changes
        path = "/" + item.file
        point = {"line": item.line, "offset": 1}
        return self.pr + "/threads?api-version=7.1", {
            "status": "active",
            "comments": [{"parentCommentId": 0, "content": body, "commentType": "text"}],
            "threadContext": {"filePath": path, "rightFileStart": point, "rightFileEnd": point},
            "pullRequestThreadContext": {
                "changeTrackingId": _number(files[path]),
                "iterationContext": {
                    "firstComparingIteration": iteration,
                    "secondComparingIteration": iteration,
                },
            },
        }

    def update(self, thread, body):
        return thread.url, {"content": body}
