"""Reprodução independente das divergências de prontidão e instalação da RC9."""

from types import SimpleNamespace

import pytest
from kit_local import activity, autonomy, core, discovery, integration, own_stack, stack


@pytest.mark.parametrize("state", ["failed", "blocked"])
def test_stack_never_hidden_by_suite(state):
    status = autonomy.decisions(
        {"independent": {"suite_decision": "passed", "stack": {"status": state}}}
    )
    assert status["activity"] == state and not status["can_work"]


def test_diagnostics():
    action = {
        "runtime": {
            "routes": {
                "status": "failed",
                "differences": [
                    {
                        "route": "/items",
                        "cause": "media_type",
                        "status": 200,
                        "expected": 200,
                    }
                ],
            }
        },
        "exclusive_browser": {
            "status": "failed",
            "specs": ["item.spec.ts"],
            "line": 158,
            "reason": "type_error",
        },
        "independent": {
            "stack": {
                "status": "failed",
                "database": {"status": "failed", "missing": ["orders.id"]},
            }
        },
    }
    rows = autonomy.requests({"viable": True}, action)
    assert len(rows) == 3 and all(r["evidence"] and not r["sent"] for r in rows)
    assert "item.spec.ts:158" in str(rows) and "orders.id" in str(rows)
    assert any("dados" in r["owner"] for r in rows)


@pytest.mark.parametrize("base", ["postgres", "docker.io/library/postgres"])
def test_digest_discovery(base, tmp_path):
    ref = base + "@sha256:" + "1" * 64
    assert integration.postgres_image(ref)
    (tmp_path / "compose.yml").write_text("services:\n  db:\n    image: " + ref + "\n")
    data = discovery.inspect({"order": tmp_path})
    assert data["components"]["order"]["services"]["db"]["image"] == ref
    assert not any(x["code"] == "image.unverified" for x in data["blockers"])


def test_short_history(tmp_path, monkeypatch):
    monkeypatch.setenv("KIT_HOME", str(tmp_path))
    client = "a" * 40
    p = {
        "plan_id": "p",
        "viable": True,
        "revisions": {"app": ["abc", "branch", "origin"]},
    }
    a = autonomy.record(client, p, {"operation": {"status": "failed"}})
    b = autonomy.record(
        client,
        p,
        {
            "scope": "persistent",
            "session_ready": True,
            "operation": {"status": "passed"},
        },
    )
    assert a["decisions"] == b["first_decisions"]
    assert (
        max(len(str(f.relative_to(tmp_path))) for f in tmp_path.rglob("*.json")) < 108
    )


def test_private_names(tmp_path):
    config = stack.Stack("lab", "kit-lab", False)
    stack.add_service(
        config,
        tmp_path,
        "db",
        {"container_name": "fixed", "image": "postgres:16-alpine"},
        {"mode": "docker"},
    )
    assert "container_name" not in config.compose["services"]["db"]


@pytest.mark.parametrize("response", [False, True])
def test_health_and_read_are_distinct(monkeypatch, response):
    paths = []

    def probe(port, path, profile, **kw):
        paths.append(path)
        healthy = path == "/items" or response
        return {"status": "passed" if healthy else "failed", "code": 200}

    monkeypatch.setattr(activity, "read", probe)
    result = activity.operation(8080, "/items", "anonymous", ["/ready"])
    assert (result["status"] == "passed") == response
    assert "/ready" in paths


def test_power_shell_51(monkeypatch):
    import runpy
    from pathlib import Path

    m = runpy.run_path(str(Path(__file__).parents[1] / "homologate.py"))
    monkeypatch.setattr(
        m["shutil"],
        "which",
        lambda arg: "powershell.exe" if arg == "powershell.exe" else None,
    )
    assert m["windows_shell"]() == "powershell.exe"


def test_mismatched_digest_rejected(monkeypatch):
    requested = "postgres@sha256:" + "1" * 64
    other = "postgres@sha256:" + "2" * 64
    monkeypatch.setattr(
        own_stack,
        "docker",
        lambda *a, **kw: SimpleNamespace(returncode=0, stdout='["' + other + '"]'),
    )
    monkeypatch.setattr(integration, "resolve", lambda _: "image")
    with pytest.raises(core.Blocked, match="origem"):
        own_stack.verified_image(requested)


@pytest.mark.parametrize(
    "ref",
    ["tenant/postgres", "mirror.example/postgres", "postgres:latest", "postgresql"],
)
def test_reject_database_lookalikes(ref):
    assert not integration.postgres_image(ref + "@sha256:" + "9" * 64)


def test_fixed_volume_is_private(env):
    from pathlib import Path

    api = Path(env["root"]) / "api"
    original = "services: {store: {container_name: data1, image: 'postgres:17-alpine', volumes: ['localdb:/var/lib/postgresql/data']}}\nvolumes: {localdb: {name: data1}}"
    (api / "compose.yml").write_text(original)
    config = stack.plan(env)
    assert "data1" not in str(config.compose)
    assert (api / "compose.yml").read_text() == original
    assert not own_stack.private_volume({"name": "data1", "external": True})


def test_distinct_project_history_is_not_shared(tmp_path, monkeypatch):
    monkeypatch.setenv("KIT_HOME", str(tmp_path))
    p = {"plan_id": "p", "revisions": {"x": ["a", "b", "one"]}}
    first = autonomy.record("one", p, {}, "read")
    p["revisions"]["x"][2] = "two"
    assert not autonomy.record("one", p, {}, "read")["repeat"]
    assert not first["repeat"]


def test_compose_partial_plan():
    from kit_local import session

    info = {
        "components": {},
        "runtime": {
            "api": "service",
            "web": "app",
            "profiles": ["reader"],
            "services": ["postgres"],
            "health": "/ready",
        },
        "blockers": [{"code": "gates.missing"}],
    }
    assert session.recipe({}, info)["kind"] == "generated"
    info["blockers"].append({"code": "policy.invalid"})
    with pytest.raises(core.Blocked):
        session.recipe({}, info)


def test_declared_health_routes():
    entry = {
        "healthcheck": {"test": ["CMD", "curl", "-f", "http://localhost:8888/health"]}
    }
    assert activity.health_routes(entry) == ["/health"]
    assert not activity.health_routes(
        {"healthcheck": {"test": ["curl", "https://external.invalid/ready"]}}
    )


def test_refuse_foreign_session(monkeypatch):
    from kit_local import session

    name = "kit-day-" + "3" * 32
    rows = iter(["X", '[{"Name":"another","Config":{"Labels":{}}}]'])
    monkeypatch.setattr(
        session, "docker", lambda *args, **kw: SimpleNamespace(stdout=next(rows))
    )
    with pytest.raises(core.Blocked, match="propriedade"):
        session.owned(name)


def test_no_health_does_not_count_as_readiness():
    assert activity.operation(0, "/orders", "anonymous", [])["status"] == "failed"


def test_external_storage_is_not_adopted(tmp_path):
    (tmp_path / "compose.yaml").write_text(
        "services: {db: {image: 'postgres:17'}}\nvolumes: {store: {external: true}}"
    )
    assert "compose.unsafe" in {
        r["code"] for r in discovery.inspect({"api": tmp_path})["blockers"]
    }


def test_declined_read_is_not_multiple_drafts():
    op = {
        "status": "failed",
        "database": {"status": "failed", "missing": ["orders.id"]},
    }
    result = autonomy.requests({"viable": True}, {"operation": op, "stack": op})
    assert [r["code"] for r in result] == ["migration.column"]


def test_work_auto_revalidates_before_unlocking(env, monkeypatch):
    from kit_local import cli, session

    state = {"ready": True, "count": 0}
    report = {
        "plan_id": "A",
        "viable": True,
        "requests": [],
        "blockers": [],
        "revisions": {"api": ["1", "main", "src"]},
    }
    monkeypatch.setattr(session.journey, "plan", lambda *_: report)
    monkeypatch.setattr(
        session, "recipe", lambda *_: {"kind": "compose", "health": ["/ready"]}
    )

    def launch(*args):
        state["count"] += 1
        return {"services": ["server"]}

    monkeypatch.setattr(session, "compose_services", launch)
    monkeypatch.setattr(session, "relay", lambda *_: {"8000": 8080})
    monkeypatch.setattr(
        session,
        "owned",
        lambda n: {
            n + "-edge": ["id", "image", "running"],
            n + "-own-server": ["id2", "image", "running"],
        },
    )
    monkeypatch.setattr(
        session, "docker", lambda args: SimpleNamespace(stdout="127.0.0.1:8080")
    )
    monkeypatch.setattr(
        session,
        "readiness",
        lambda *_: (
            {"status": "passed"}
            if state["ready"]
            else {"status": "failed", "health_failed": "/ready"}
        ),
    )
    args = cli.parse(
        ["work", "start", "auto", "--client", "loja", "--read-route", "/orders"]
    )
    args.approved_plan = session.run(args)["plan_id"]
    args.trust = args.apply = True
    report["plan_id"] = "B"
    with pytest.raises(core.Blocked):
        session.run(args)
    assert state["count"] == 0
    report["plan_id"] = "A"
    a = session.run(args)
    assert a["can_work"] and not a["verified"]
    args.values[0] = "resume"
    args.read_route = []
    state["ready"] = False
    refusal = session.run(args)
    assert not refusal["can_work"] and "url" not in refusal
    assert [r["code"] for r in refusal["requests"]] == ["runtime.health"]
    state["ready"] = True
    restored = session.run(args)
    assert restored["can_work"] and restored["url"] == a["url"] and state["count"] == 1
    report["plan_id"] = "C"
    with pytest.raises(core.Blocked):
        session.run(args)


def test_replaced_id_is_never_removed(monkeypatch, tmp_path):
    from kit_local import session

    monkeypatch.setattr(
        session, "owned", lambda n: {"server": ["new", "img", "running"]}
    )
    monkeypatch.setattr(session, "docker", lambda *a: pytest.fail("foreign container"))
    with pytest.raises(core.Blocked, match="identidade"):
        session.end(
            {"name": "trial", "ids": {"server": ["old", "img", "running"]}},
            tmp_path / "ticket",
        )


def test_browser_evidence_strips_private_path():
    from kit_local import probes

    error = {
        "message": "TypeError: data",
        "location": {"line": 158, "file": r"C:\Users\alguem\testes\order.spec.ts"},
    }
    detail = probes.failure_detail({"errors": [error]})
    assert detail == {"line": 158, "file": "order.spec.ts", "reason": "type_error"}
    result = {"exclusive_browser": {"status": "failed", **detail}}
    (draft,) = autonomy.requests({"viable": True}, result)
    assert "order.spec.ts:158" in draft["evidence"][0]
    assert "alguem" not in str(draft)


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ({"situacao": "ok", "ambiente": "local"}, True),
        ({"situação": "saudável"}, True),
        ({"estado": "pronto", "debug": False}, True),
        ({"situacao": "ok", "ready": False}, False),
        ({"status": "UP", "pronto": "não"}, False),
        ({"status": "UP", "checks": {"db": {"status": "DOWN"}}}, False),
        ({"status": "UP", "erros": ["falha"]}, False),
        ({"status": "UP", "erro": "falha"}, False),
        ({"debug": True}, False),
        ({"errors": []}, False),
        ({}, False),
    ],
)
def test_localized_health_contract(body, expected):
    from kit_local.health import health_signals

    signals = health_signals(body)
    assert (bool(signals) and own_stack.healthy(signals)) is expected
