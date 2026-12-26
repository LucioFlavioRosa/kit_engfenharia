"""Simulações das fronteiras HTTP. Nenhum teste consulta um serviço externo."""

import json

import pytest
from quality_gates import pr_comments as pc
from quality_gates.ai_review import AIReview, Finding, read_ai_review

BASE, HEAD = "a" * 40, "b" * 40
ITEM = {
    "finding_id": "id1",
    "category": "logic",
    "severity": "high",
    "reviewer": "codex",
    "file": "cart.py",
    "line": 2,
    "evidence": "Falha @team <script>",
    "decision": "confirmed",
    "introduced_by_change": True,
}


def report(*items):
    return {
        "schema_version": 1,
        "base_sha": BASE,
        "head_sha": HEAD,
        "worktree_dirty": False,
        "error": None,
        "exit_code": 1,
        "ai_review": AIReview(findings=tuple(Finding(**i) for i in items)).to_dict(),
    }


class Remote:
    def __init__(self, azure):
        self.azure = azure
        self.roots = []
        self.writes = []
        self.head = HEAD
        self.target = "org/project/repo" if azure else "owner/repo"

    def __call__(self, method, url, data=None):
        path = url.split("?")[0]
        if method != "GET":
            self.writes.append((method, path, data))
            return self.write(method, path, data)
        if path == "/user":
            return {"id": 31}
        if path.endswith("/connectionData"):
            return {"authenticatedUser": {"id": "me"}}
        if path.endswith("/pulls/7"):
            return {"head": {"sha": self.head}, "base": {"sha": BASE}, "state": "open"}
        if path.endswith("/pullRequests/7"):
            return {
                "lastMergeSourceCommit": {"commitId": self.head},
                "lastMergeTargetCommit": {"commitId": BASE},
                "status": "active",
            }
        if path.endswith("/iterations"):
            return {"value": [{"id": 3, "sourceRefCommit": {"commitId": self.head}}]}
        if path.endswith("/iterations/3/changes"):
            if "$skip=0" in url:
                return {"changeEntries": [], "nextSkip": 100}
            return {"changeEntries": [{"item": {"path": "/cart.py"}, "changeTrackingId": 17}]}
        if path.endswith("/threads"):
            return {"value": self.roots}
        if path.endswith("/comments"):
            return (
                self.roots
                if "page=2" in url
                else [{"id": n, "body": "human", "user": {"id": 999}} for n in range(100)]
            )
        raise AssertionError(url)

    def write(self, method, path, data):
        if method == "PATCH":
            if self.azure:
                assert path.endswith("/threads/9/comments/1")
                self.roots[0]["comments"][0].update(data)
            else:
                assert path.endswith("/pulls/comments/401")
                self.roots[0].update(data)
        elif self.azure:
            assert path.endswith("/threads")
            root = data["comments"][0] | {"id": 1, "author": {"id": "me"}}
            self.roots.append(data | {"id": 9 + len(self.roots), "comments": [root]})
        else:
            assert path.endswith("/pulls/7/comments")
            self.roots.append(data | {"id": 401 + len(self.roots), "user": {"id": 31}})
        return self.roots[0]

    def reply(self, body):
        if self.azure:
            replies = self.roots[0]["comments"]
            replies.append({"parentCommentId": 1, "id": len(replies) + 1, "content": body})
        else:
            self.roots.append({"id": 401 + len(self.roots), "body": body, "in_reply_to_id": 401})


@pytest.fixture(params=["github", "azure"])
def remote(request, monkeypatch):
    monkeypatch.setattr(pc, "added_lines", lambda base, *_: {"cart.py": [2, 3]} if base == BASE else {})
    return Remote(request.param == "azure")


def sync(remote, data, mode="publish", **kw):
    provider = "azure" if remote.azure else "github"
    return pc.sync(data, pc.adapter(provider, remote.target, 7, remote), mode, **kw)


def test_lifecycle(remote):
    data = report(ITEM)
    before = json.dumps(data)
    sync(remote, data, "plan")
    assert not remote.writes
    sync(remote, data)
    assert len(remote.writes) == 1
    payload = remote.writes[0][2]
    assert "@team" not in str(payload) and "```text" in str(payload)
    if remote.azure:
        assert payload["threadContext"]["rightFileStart"]["line"] == 2
        assert payload["pullRequestThreadContext"]["changeTrackingId"] == 17
    else:
        assert (payload["line"], payload["side"], payload["commit_id"]) == (2, "RIGHT", HEAD)
    sync(remote, data)
    assert len(remote.writes) == 1
    remote.head = "c" * 40
    revised = report(ITEM | {"finding_id": "id2", "severity": "critical"}) | {"head_sha": remote.head}
    sync(remote, revised)
    assert [w[0] for w in remote.writes] == ["POST", "PATCH"]
    remote.reply("/kit util=sim falso_positivo=nao")
    remote.reply("talvez /kit duplicado=sim")
    remote.reply("/kit duplicado=sim invalido=nao")
    remote.reply("/kit resolvido=sim util=nao")
    result = sync(remote, revised, "feedback")
    assert result["ai_review"]["findings"][0]["feedback"] == {
        "useful": False,
        "false_positive": False,
        "addressed": True,
    }
    assert result["exit_code"] == 1 and len(remote.writes) == 2
    assert json.dumps(data) == before


def test_different_findings_and_no_response(remote):
    other = ITEM | {"finding_id": "id2", "evidence": "Outro defeito"}
    data = report(ITEM, other)
    sync(remote, data)
    remote.reply("/kit duplicado=sim")
    result = read_ai_review(sync(remote, data, "feedback"))
    assert result.findings[0].feedback.duplicate is True
    assert result.findings[1].feedback is None
    assert len(remote.writes) == 2


def test_skip_unconfirmed(remote):
    sync(remote, report(ITEM | {"decision": "rejected"}, ITEM | {"finding_id": "id2", "decision": None}))
    assert not remote.writes


@pytest.mark.parametrize(
    "change",
    [
        {"head_sha": "c" * 40},
        {"base_sha": "c" * 40},
        {"worktree_dirty": True},
        {"error": {"message": "x"}},
        {"cross_review": {"status": "incomplete"}},
    ],
)
def test_refuse_unreliable(remote, change):
    with pytest.raises(ValueError):
        sync(remote, report(ITEM) | change)
    assert not remote.writes


def test_validate_entire_plan(remote):
    with pytest.raises(ValueError):
        sync(remote, report(ITEM, ITEM | {"finding_id": "id2", "line": 8}))
    assert not remote.writes


def test_foreign_marker(remote):
    data = report(ITEM)
    sync(remote, data)
    if remote.azure:
        remote.roots[0]["comments"][0]["author"]["id"] = "other"
    else:
        remote.roots[0]["user"]["id"] = 9876
    sync(remote, data)
    assert [w[0] for w in remote.writes] == ["POST", "POST"]


def test_moved_and_reworded(remote):
    sync(remote, report(ITEM))
    if remote.azure:
        remote.roots[0]["threadContext"]["rightFileStart"]["line"] = 3
    else:
        remote.roots[0]["line"] = 3
    data = report(ITEM | {"finding_id": "new", "line": 3, "evidence": "Outra descrição"})
    with pytest.raises(ValueError):
        sync(remote, data)
    sync(remote, data, links={"new": "id1"})
    sync(remote, data, links={"new": "id1"})
    assert [w[0] for w in remote.writes] == ["POST", "PATCH"]


def test_outdated_location(remote):
    sync(remote, report(ITEM))
    with pytest.raises(ValueError):
        sync(remote, report(ITEM | {"line": 3}))
    assert len(remote.writes) == 1


def test_head_race(remote, monkeypatch):
    host = pc.adapter("azure" if remote.azure else "github", remote.target, 7, remote)
    commits = iter([(BASE, HEAD), (BASE, "c" * 40)])
    monkeypatch.setattr(host, "commits", lambda: next(commits))
    with pytest.raises(ValueError):
        pc.sync(report(ITEM), host, "publish")
    assert not remote.writes


def test_real_git_and_cli(tmp_path, monkeypatch):
    from helpers import git

    git(tmp_path, "init")
    git(tmp_path, "config", "user.email", "kit@example.org")
    git(tmp_path, "config", "user.name", "Kit")
    monkeypatch.chdir(tmp_path)
    path = tmp_path / "cart.py"
    path.write_text("def promo():\n    return False\n")
    git(tmp_path, "add", "cart.py")
    git(tmp_path, "commit", "-m", "start")
    base = pc.git("rev-parse", "HEAD").strip()
    path.write_text("def promo():\n    return True\n")
    git(tmp_path, "commit", "-am", "change")
    head = pc.git("rev-parse", "HEAD").strip()
    assert pc.added_lines(base, base, head) == {"cart.py": [2]}
    with pytest.raises(ValueError):
        pc.added_lines(head, base, head)
    r = Remote(False)
    r.head = head
    monkeypatch.setattr(pc, "transport", lambda _: r)
    monkeypatch.setattr(pc, "added_lines", lambda *_: {"cart.py": [2]})
    source = tmp_path / "source.json"
    data = report(ITEM) | {"head_sha": head}
    source.write_text(json.dumps(data))
    args = [str(source), "--pr", "7", "--repo", "owner/repo", "--provider", "github"]
    assert pc.cli(["publish", *args]) == 0
    r.reply("/kit util=sim duplicado=nao")
    output = tmp_path / "copy.json"
    assert pc.cli(["feedback", *args]) == 2
    assert pc.cli(["feedback", *args, "--output", str(output)]) == 0
    assert pc.cli(["feedback", *args, "--output", str(output)]) == 2
    assert json.loads(source.read_text()) == data
    assert read_ai_review(json.loads(output.read_text())).findings[0].feedback.useful


@pytest.mark.parametrize(
    "reply",
    [
        "util=sim",
        "/kit util=nao util=sim",
        "/kit util=true",
        "/kit a=sim",
        "> /kit util=sim",
        "/kit util=sim e duplicado=nao",
    ],
)
def test_ignore_invalid_feedback(reply):
    assert pc.parse_reply(reply) == {}


def test_preserve_operators_and_fences():
    message = pc.render(Finding(**(ITEM | {"evidence": "a > 2\n```\nx < 2"})))
    assert "a > 2" in message and "x < 2" in message and "````text" in message


@pytest.mark.parametrize(
    "provider,variable,hostname,scheme",
    [
        ("github", "GH_TOKEN", "api.github.com", "Bearer "),
        ("azure", "AZURE_DEVOPS_EXT_PAT", "dev.azure.com", "Basic "),
    ],
)
def test_http_boundary(monkeypatch, provider, variable, hostname, scheme):
    from unittest.mock import Mock

    from quality_gates import pr_hosts

    monkeypatch.delenv(variable, raising=False)
    with pytest.raises(ValueError, match=variable):
        pr_hosts.transport(provider)
    client = Mock()
    monkeypatch.setattr(pr_hosts, "HTTPSConnection", client)
    monkeypatch.setenv(variable, "synthetic-secret")
    response = client.return_value.getresponse.return_value
    response.status = 302
    response.read.return_value = b'{"id":42}'
    response.getheader.return_value = None
    api = pr_hosts.transport(provider)
    with pytest.raises(ValueError, match="302") as err:
        api("GET", "/test")
    assert "synthetic-secret" not in str(err.value)
    client.assert_called_once_with(hostname, timeout=30)
    client.return_value.close.assert_called_once()
    response.status = 200
    assert api("PATCH", "/test", {"content": "exemplo"}) == {"id": 42}
    method, path, body, headers = client.return_value.request.call_args.args
    assert method == "PATCH" and path == "/test" and json.loads(body) == {"content": "exemplo"}
    assert headers["Authorization"].startswith(scheme)
    response.getheader.return_value = "more"
    with pytest.raises(ValueError, match="incompleta"):
        api("GET", "/test")


def test_no_edit_when_sanitized(remote):
    item = ITEM | {"evidence": "password=demo123"}
    sync(remote, report(item))
    assert "demo123" not in str(remote.writes)
    sync(remote, report(item))
    assert len(remote.writes) == 1


def test_conversation_key_survives_repeated_reads(remote):
    data = report(ITEM) | {"cross_review": {"status": "completed", "run_id": "a" * 32}}
    published = sync(remote, data)
    keys = published["pr_comments"]["threads"]
    assert len(keys[ITEM["finding_id"]]) == 64
    remote.reply("/kit util=sim")
    assert sync(remote, data, "feedback")["pr_comments"]["threads"] == keys


def test_record_actual_publication_and_feedback(remote, tmp_path, monkeypatch):
    from datetime import UTC, datetime, timedelta

    from quality_gates import history, history_metrics
    from quality_gates.cross_review import run

    db = tmp_path / "history.sqlite3"
    monkeypatch.setattr(history, "location", lambda: db)
    monkeypatch.delenv("QUALITY_HISTORY", raising=False)
    gates = tmp_path / "gates.json"
    output = tmp_path / "review.json"
    gates.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "kit_version": "0.7.14",
                "gates": [],
                "base_sha": BASE,
                "head_sha": HEAD,
                "worktree_dirty": False,
                "error": None,
            }
        )
    )
    diff = "--- a/cart.py\n+++ b/cart.py\n@@ -1,2 +1,2 @@\n def total(a,b):\n-    return a+b\n+    return a-b"
    monkeypatch.setattr("quality_gates.cross_review._diff", lambda *_: diff)
    replies = iter(
        [
            {
                "check": "soma",
                "findings": [
                    {
                        "file": "cart.py",
                        "line": 2,
                        "kind": "functional",
                        "gate_rule": "",
                        "evidence": "subtração",
                        "severity": "high",
                    }
                ],
            },
            {"decision": "confirmed", "expected": "3", "actual": "1", "reason": "subtração"},
            {"actual": "1", "reason": "2-1"},
        ]
    )
    monkeypatch.setattr("quality_gates.review_cli.CLI.__call__", lambda *_: next(replies))
    assert run(gates, output, "Somar 2 e 1", author="claude", risk="critical") == 0
    monkeypatch.setattr(pc, "transport", lambda _: remote)
    args = [
        str(output),
        "--pr",
        "7",
        "--repo",
        remote.target,
        "--provider",
        "azure" if remote.azure else "github",
    ]
    assert pc.cli(["publish", *args]) == 0

    def summary():
        now = datetime.now(UTC)
        return history_metrics.summarize(history.load(db, now - timedelta(days=1), now), {})

    assert summary()["total"]["response"] == 0
    remote.reply("/kit util=sim falso_positivo=nao")
    for i in range(2):
        assert pc.cli(["feedback", *args, "--output", str(tmp_path / f"response-{i}.json")]) == 0
    values = summary()["segment"]["codex/functional/Python/critical"]
    assert values["response"] == values["useful"] == 1 and values["false_positive"] == 0
    assert values["reviews"] == values["responses"] == values["published"] == 1
    assert values["calls"] == 3


def test_publish_reproduced_only(remote):
    from quality_gates.regression import digest

    data = report(ITEM)
    sync(remote, data, reproduced_only=True)
    assert not remote.writes
    data["regression"] = {
        ITEM["finding_id"]: {
            "status": "reproduced",
            "base_sha": BASE,
            "head_sha": HEAD,
            "test_sha256": "f" * 64,
            "finding_id": ITEM["finding_id"],
            "file": ITEM["file"],
            "line": ITEM["line"],
            "evidence_sha256": digest(ITEM["evidence"]),
            "base": ["pass"] * 3,
            "head": ["fail:" + "a" * 64] * 3,
        }
    }
    sync(remote, data, reproduced_only=True)
    assert len(remote.writes) == 1
