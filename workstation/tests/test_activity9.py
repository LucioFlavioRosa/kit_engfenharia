"""Cenários da matriz congelada, independentes dos nomes de clientes."""

import importlib.util
import os
import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from kit_local import activity, autonomy, cli, journey, own_stack, projects, runtime
from kit_local.core import Blocked


@pytest.mark.parametrize(
    "code,data,media,passed",
    [
        (200, b"[]", "application/json", True),
        (200, b'{"ready":false}', "application/json", False),
        (200, b'{"error":"pending"}', "application/json", False),
        (200, b'{"status":"degraded"}', "application/json", False),
        (200, b"not json", "application/json", False),
        (200, b"<html>", "text/html", False),
        (403, b"{}", "application/json", False),
        (429, b"{}", "application/json", False),
        (404, b"{}", "application/json", False),
    ],
)
def test_operation(monkeypatch, code, data, media, passed):
    client = Mock()
    client.getresponse.return_value = SimpleNamespace(
        status=code, read=lambda n: data, getheader=lambda _: media
    )
    monkeypatch.setattr(activity.http.client, "HTTPConnection", lambda *a, **k: client)
    row = activity.read(1111, "/products", "anonymous")
    assert (row["status"] == "passed") == passed
    assert client.request.call_count == 1


def test_safe_retry_retains_failure(monkeypatch):
    client = Mock()
    client.getresponse.side_effect = [
        ConnectionError(),
        SimpleNamespace(
            status=200, read=lambda n: b"[]", getheader=lambda _: "application/json"
        ),
    ]
    monkeypatch.setattr(activity.http.client, "HTTPConnection", lambda *a, **k: client)
    row = activity.read(1111, "/products", "anonymous")
    assert row["attempts"] == ["connection", 200] and row["unstable"]


def test_graph_and_disconnected_cycles():
    graph = autonomy.topology(
        {
            "web": ["api"],
            "api": ["db"],
            "db": [],
            "queue": ["consumer"],
            "consumer": ["queue"],
            "other": ["absent"],
        }
    )
    assert graph["web"]["requires"] == ["api", "db"]
    assert graph["queue"]["cycle"] and not graph["db"]["cycle"]
    assert graph["other"]["absent"] == ["absent"]


def test_external_history_isolation_and_first_decision(tmp_path, monkeypatch):
    monkeypatch.setenv("KIT_HOME", str(tmp_path))
    report = {
        "plan_id": "a",
        "revisions": {"a": ["1", "main", "x"], "b": ["2", "main", "y"]},
        "requirements": {"graph": autonomy.topology({"a": ["b"], "b": []})},
    }
    failure = {
        "scope": "persistent",
        "session_ready": True,
        "operation": {"code": 403, "status": "failed"},
    }
    first = autonomy.record("one", report, failure, "read")
    assert (
        first["requests"][0]["owner"] == "gestor de acessos"
        and not first["requests"][0]["sent"]
    )
    report["revisions"]["b"][0] = "3"
    report["plan_id"] = "b"
    passed = {**failure, "operation": {"code": 200, "status": "passed"}}
    later = autonomy.record("one", report, passed, "read")
    assert later["previous_requests_to_recheck"] == [first["requests"][0]["id"]]
    assert later["decisions"]["can_work"] and later["changed"] == ["a", "b"]
    assert not later["first_decisions"]["can_work"]
    assert not autonomy.record("two", report, passed, "read")["repeat"]
    report["revisions"]["a"][2] = "unrelated"
    assert not autonomy.record("one", report, passed, "read")["repeat"]


def test_multi_app_inventory(tmp_path):
    for sub in ["a", "b", "c", "d"]:
        folder = tmp_path / "apps" / sub
        folder.mkdir(parents=True)
        (folder / ("package.json" if sub in "ab" else "pyproject.toml")).write_text(
            "{}" if sub in "ab" else "[project]"
        )
    (tmp_path / "compose.yml").write_text(
        "services: {w: {depends_on: [s]}, s: {depends_on: [db]}, db: {}, batch: {profiles: [adhoc]}}"
    )
    row = autonomy.inventory({"x": tmp_path}, {"components": {"x": {}}})["catalog"]["x"]
    assert len(row["applications"]) == 4 and set(row["controls"]) == {"python", "node"}
    assert row["compose"]["compose.yml"]["graph"]["w"]["requires"] == ["db", "s"]
    assert row["compose"]["compose.yml"]["profiles"]["batch"] == ["adhoc"]


@pytest.mark.parametrize(
    "spec",
    [
        "include: [/tmp/bad]",
        "services: {s: {env_file: /etc/environment}}",
        "services: {s: {build: {ssh: [default]}}}",
        "services: {x: {volumes: ['/tmp:/outer']}}",
        "services: {x: {network_mode: host}}",
        "services: {x: {environment: {PATH: null}}}",
    ],
)
def test_unsafe_before_compose(tmp_path, spec):
    file = tmp_path / "compose.yaml"
    file.write_text(spec)
    with pytest.raises(Blocked):
        own_stack.guard(file)


def test_missing_column(monkeypatch):
    monkeypatch.setattr(own_stack, "tables", lambda *a: 10)
    monkeypatch.setattr(
        own_stack,
        "sql",
        lambda *a, **k: SimpleNamespace(returncode=int("missing" in str(a))),
    )
    cfg = {"services": {"data": {"image": "postgres:16-alpine"}}}
    assert own_stack.schema(cfg, "name", None)["status"] == "observed"
    assert (
        own_stack.schema(cfg, "name", None, [["orders", "id"]])["status"]
        == "structure_verified"
    )
    assert (
        own_stack.schema(cfg, "name", None, [["orders", "missing"]])["status"]
        == "failed"
    )
    with pytest.raises(Blocked):
        own_stack.required_columns(["orders.valid;more"])


@pytest.mark.parametrize(
    "path", ["/jobs/run", "//host", "/../foo", "/users?q=1", "/auth/login", "/delete"]
)
def test_unsafe_operation(path):
    with pytest.raises(Blocked):
        own_stack.reads([path])


def test_scoped_decisions():
    result = {
        "scope": "disposable",
        "independent": {
            "suite_decision": "passed",
            "projects": {"x": {"tests": {"skipped": 2}}},
        },
    }
    status = autonomy.decisions(result)
    assert not status["can_work"] and status["activity"] == "incomplete"
    assert status["contribution"] == "pending" and status["homologation"] == "pending"
    assert autonomy.review_route("codex", {"claude"})["reviewer"] == "claude"
    assert autonomy.review_route("claude", {"codex"})["reviewer"] == "codex"
    assert autonomy.review_route("claude", {"claude"}, True) == {
        "reviewer": "human",
        "status": "pending",
        "approved": False,
    }


def test_denominator():
    spec = importlib.util.spec_from_file_location(
        "trial", Path(__file__).parents[1] / "trial.py"
    )
    trial = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(trial)
    first = {
        "project": "one",
        "activity": "test",
        "case": "alternative",
        "platform": "Mac",
        "sha": "a",
        "caller": "codex",
        "interventions": 0,
        "eligible": True,
        "verified": False,
        "preserved": True,
        "cohort": "links",
    }
    rows = [
        first,
        {**first, "verified": True},
        {**first, "project": "two", "verified": True},
    ]
    assert trial.metrics(rows) == {"autonomous": 1, "eligible": 2, "percent": 50}
    assert trial.cohort_metrics(rows)["links"]["presented"] == 2


def test_protected_plan(env):
    args = cli.parse(
        [
            "prepare",
            "--client",
            "loja",
            "--auto-plan",
            "--build-images",
            "--provision",
            "--apply",
            "--trust",
            "--approved-plan",
            "wrong",
        ]
    )
    roots = projects.verified(env)
    report = journey.plan(roots, env, args)
    with pytest.raises(Blocked, match="prévia mudou"):
        journey.execute(args, env, roots, report)


@pytest.mark.skipif(
    os.environ.get("KIT_DOCKER_TESTS") != "1",
    reason="Ensaio explícito de sessão persistente",
)
def test_daily_docker(source):
    (source / "compose.yaml").write_text("""services:
  readapi:
    image: python:3.12-slim
    ports: ['8000']
    command: ["python","-m","http.server","8000"]
    working_dir: /data
    volumes: ["./app:/data:ro"]
    healthcheck:
      test: ["CMD","python","-c","import urllib.request as u;u.urlopen('http://localhost:8000/')"]
      interval: 2s
      retries: 8
""")
    (source / "app" / "list.json").write_text("[]")
    for cmd in [
        ["add", "."],
        [
            "-c",
            "user.name=sample",
            "-c",
            "user.email=sample@example.invalid",
            "commit",
            "-qm",
            "test",
        ],
    ]:
        subprocess.run(["git", *cmd], cwd=source, check=True)
    projects.register(
        "daily",
        source.parent / "station",
        ["lib=" + str(source)],
        local=True,
        apply=True,
    )
    env = projects.select("daily")
    try:
        for verb in ("start", "resume"):
            args = cli.parse(
                [
                    "work",
                    verb,
                    "readapi",
                    "--client",
                    "daily",
                    "--read-route",
                    "/list.json",
                ]
            )
            args.approved_plan = activity.run(args)["plan_id"]
            args.apply = args.trust = True
            output = activity.run(args)
            assert output["decisions"]["can_work"] and not output["verified"]
            assert output["resumed"] == (verb == "resume")
            assert not projects.describe(projects.verified(env)["lib"])["dirty"]
    finally:
        runtime.execute(env, "down")


def test_human_handoff(env):
    request = cli.parse(["review", "--human-review", "--client", "loja", "--apply"])
    draft = cli.local_command(request, env)
    assert (
        draft["review"]["approved"] is False and draft["requests"][0]["sent"] is False
    )
    assert draft["review"]["reviewer"] == "human"


def test_no_git_or_dump_in_test_folder(source, tmp_path):
    from kit_local import validation

    (source / "example.dump").write_bytes(b"synthetic")
    copy = tmp_path / "isolated"
    validation.snapshot(source, copy, working_only=True)
    assert (copy / "app" / "x.py").is_file()
    assert not (copy / "example.dump").exists() and not (copy / ".git").exists()
    assert (source / "example.dump").exists()


def test_both_channels_preview_and_policy(source, monkeypatch):
    (source / "requirements.txt").write_text("pytest==8.3.4")
    (source / "quality-gates.toml").write_text("[test_evidence]\nmin_tests = 20\n")
    subprocess.run(["git", "add", "."], cwd=source, check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=sample",
            "-c",
            "user.email=sample@example.invalid",
            "commit",
            "-qm",
            "policy",
        ],
        cwd=source,
        check=True,
    )
    env = {"client": "x", "repos": {"x": "repo"}, "mode": "docker"}
    snapshots = []
    for agent in ("claude", "codex"):
        monkeypatch.setenv("KIT_CALLER", agent)
        snapshots.append(journey.plan({"x": source}, env))
    assert snapshots[0] == snapshots[1]
    assert snapshots[0]["projects"]["x"]["min_tests"] == 20
