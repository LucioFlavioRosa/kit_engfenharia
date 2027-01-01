"""Cenários da matriz congelada, independentes dos nomes de clientes."""

import importlib.util
import json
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
        (200, b'{"status":["available"]}', "application/json", True),
        (200, b'{"status":["available"],"ready":false}', "application/json", False),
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
    command: ["python","-B","server.py"]
    working_dir: /data
    volumes: ["./app:/data:ro"]
    healthcheck:
      test: ["CMD","python","-c","import urllib.request as u;u.urlopen('http://localhost:8000/ready')"]
      interval: 2s
      retries: 8
""")
    (
        source / "app" / "server.py"
    ).write_text("""from http.server import HTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
class Handler(SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path!='/ready': return super().do_GET()
        self.send_response(200)
        self.send_header('Content-Type','application/json')
        self.end_headers()
        self.wfile.write(b'{"ready":false}' if Path('/tmp/unready').exists() else b'{"ready":true}')
HTTPServer(('',8000), Handler).serve_forever()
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
        from kit_local import stack

        cfg = stack.plan(env)
        ident = activity.identities(cfg, ["readapi"])["readapi"][0]
        runtime.docker(
            [
                "exec",
                ident,
                "python",
                "-c",
                "from pathlib import Path; Path('/tmp/unready').touch()",
            ]
        )
        refused = activity.run(args)
        assert not refused["ok"] and not refused["decisions"]["can_work"]
        assert refused["operation"]["health_failed"] == "/ready"
        assert "url" not in refused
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


def test_no_recipe_never_masks_native_results(monkeypatch, env):
    from kit_local import qualification

    roots = projects.verified(env)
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
        ]
    )
    monkeypatch.setattr(journey.resources, "recover", lambda: 0)
    monkeypatch.setattr(journey, "indexes", lambda *a: {})
    monkeypatch.setattr(
        qualification,
        "run",
        lambda a: {
            "projects": {
                "api": {"status": "passed", "tests": {"passed": 12, "skipped": 0}}
            },
            "suite_decision": "passed",
        },
    )
    report = journey.plan(roots, env)
    report["adapters"] = {"api": {"independent": True}}
    row = journey.execute(args, env, roots, report)
    assert row["decisions"]["activity"] == "passed"
    assert (
        not row["verified"]
        and row["readiness"]["native"]["api"]["tests"]["passed"] == 12
    )


def test_declared_interpreter(tmp_path):
    from kit_local import qualification

    (tmp_path / "requirements.txt").write_text("pytest==8.3.4")
    (tmp_path / "Dockerfile").write_text("FROM python:3.13-slim AS base")
    assert qualification.recipe(tmp_path)[2].startswith("FROM python:3.13-slim")
    (tmp_path / ".python-version").write_text("3.12")
    with pytest.raises(Blocked):
        qualification.recipe(tmp_path)


def test_no_silent_control_exemption():
    row = autonomy.control_evidence(
        {
            "checks": {
                "web": {
                    "checks": {
                        "testes": "PASSOU",
                        "lint": "DESLIGADO",
                        "complexidade": "AVISO",
                    }
                }
            }
        }
    )
    assert row["web"]["tests"] == "passed"
    assert row["web"]["lint"] == "disabled"
    assert row["web"]["complexity"] == "warning"
    assert row["web"]["change_coverage"] == "unproven"


def test_image_identity_requires_registry(monkeypatch):
    monkeypatch.setattr(
        own_stack.integration, "resolve", lambda ref: "sha256:" + "d" * 64
    )
    monkeypatch.setattr(own_stack.sandbox, "architecture", lambda ref: "linux/amd64")
    result = SimpleNamespace(returncode=0, stdout='["wrong@sha256:' + "a" * 64 + '"]')
    monkeypatch.setattr(own_stack, "docker", lambda *a, **k: result)
    with pytest.raises(Blocked):
        own_stack.verified_image("postgres:16-alpine")
    result.stdout = '["postgres@sha256:' + "a" * 64 + '"]'
    assert (
        own_stack.verified_image("postgres:16-alpine")["digest"]
        == json.loads(result.stdout)[0]
    )


def test_mandatory_health_not_silently_ignored():
    proof = {
        "health": {
            "/ready": {"status": 404, "checks": {}},
            "/alive": {"status": 200, "checks": {"ready": True}},
        },
        "routes": [["/list", 200, "application/json"]],
    }
    assert own_stack.verdict(proof, False)["status"] == "failed"


def test_handoff_never_automatically_sent(env):
    plan = journey.plan(projects.verified(env), env)
    rows = autonomy.requests(plan, {"operation": {"code": 403, "status": "failed"}})
    assert rows and all(not item["sent"] for item in rows)
    assert "profile.refused" in {row["code"] for row in rows}
