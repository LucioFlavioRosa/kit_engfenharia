"""Regressões da homologação da RC8 no Windows. Nenhum repositório de cliente é necessário."""

import json
from types import SimpleNamespace

import pytest
from kit_local import cli, journey, platform_check, projects, sandbox
from kit_local.core import Blocked


def report(*blockers, viable=True):
    return {
        "plan_id": "p1",
        "viable": viable,
        "blockers": list(blockers),
        "order": ["api", "web"],
        "components": {"api": {"dependencies": []}, "web": {"dependencies": []}},
        "projects": {"api": {}, "web": {}},
        "runtime": {
            "api": "api",
            "postgres": "postgres:17-alpine",
            "services": ["postgres"],
            "fixture_contract": {"unresolved": ["E2E_ITEM"], "clean_database": []},
        },
    }


def blocker(project, code, operation):
    return {"project": project, "code": code, "operation": operation, "action": "x"}


def test_new_station_preview_keeps_full_contract(monkeypatch):
    monkeypatch.setattr(projects, "select", lambda _: {"client": "c", "mode": "docker"})
    monkeypatch.setattr(projects, "verified", lambda _: {})
    monkeypatch.setattr(cli.indexing, "selected", lambda *_: [])
    monkeypatch.setattr(platform_check, "missing", lambda *_, **__: ["node"])
    monkeypatch.setattr(
        platform_check, "dependencies", lambda *_, **__: [{"verified": False}]
    )
    monkeypatch.setattr(cli, "discovery_for", lambda _: report())
    args = cli.parse(
        ["prepare", "--client", "c", "--auto-plan", "--build-images", "--provision"]
    )
    result = cli.perform(args)
    assert result["plan_id"] == "p1" and result["viable"] is True
    assert result["warnings"] and result["dependencies"] and result["ok"]
    assert result["verified"] is False


def test_unknown_service_does_not_hide_repository_tests():
    result = journey.preview(
        report(
            blocker("api", "image.unverified", "image"),
            blocker("api", "gates.missing", "tests"),
            blocker("*", "runtime.unresolved", "start"),
            viable=False,
        )
    )
    assert result["levels"]["repositories"] == {"api": "available", "web": "available"}
    assert result["levels"]["integration"] == "blocked"
    assert "api, web" in result["message"] and not result["viable"]


def test_real_repository_problem_stays_blocked():
    result = journey.preview(
        report(blocker("api", "git.dirty", "resolve"), viable=False)
    )
    assert result["levels"]["repositories"] == {"api": "blocked", "web": "available"}


def test_pair_message_names_components():
    items = {
        "srv": {"role": "api"},
        "ui": {"role": "web"},
        "ui-old": {"role": "web"},
        "motor": {"role": "job"},
    }
    with pytest.raises(Blocked, match="front: ui, ui-old; outros: motor"):
        sandbox.blueprint({}, {"components": items})


def test_route_difference_names_contract_path(monkeypatch):
    class Client:
        def __init__(self, *_, **__):
            pass

        def request(self, *_):
            pass

        def getresponse(self):
            ok = {"get": {"responses": {"200": {}}}}
            body = json.dumps({"paths": {"/api/a": ok, "/api/b": ok}}).encode()
            return SimpleNamespace(status=200, read=lambda _: body)

        def close(self):
            pass

    monkeypatch.setattr(sandbox.http.client, "HTTPConnection", Client)
    monkeypatch.setattr(
        sandbox.probes,
        "request",
        lambda _, path: (200, "text/csv" if path == "/api/b" else "application/json"),
    )
    result = sandbox.routes(1)
    assert [d["route"] for d in result["differences"]] == ["/api/b"]
    assert result["status"] == "failed"


def test_kill_after_gate_keeps_partial_evidence(tmp_path, monkeypatch):
    from kit_local import integration

    monkeypatch.setattr(journey, "home", lambda: tmp_path)
    monkeypatch.setattr(journey.resources, "recover", lambda: 0)
    monkeypatch.setattr(journey, "indexes", lambda *_: {})
    monkeypatch.setattr(
        platform_check, "docker", lambda *_, **__: SimpleNamespace(returncode=0)
    )
    monkeypatch.setattr(integration, "resolve", lambda _: "id")
    monkeypatch.setattr(sandbox, "architecture", lambda _: "amd64")
    monkeypatch.setattr(journey.preparation, "provision", lambda *_: None)
    done = []

    def gates(roots, *_, **__):
        if done:
            raise KeyboardInterrupt  # encerramento externo no segundo componente
        done.extend(roots)
        counts = {"executed": 3, "passed": 3, "failed": 0, "skipped": 0}
        return {
            k: {"status": "passed", "seconds": 1.5, "counts": counts} for k in roots
        }

    monkeypatch.setattr(journey.preparation, "gates", gates)
    seen = []
    real = journey.write
    monkeypatch.setattr(
        journey, "write", lambda p, d: (seen.append((p.name, d)), real(p, d))[1]
    )
    args = SimpleNamespace(
        apply=True,
        trust=True,
        build_images=True,
        provision=True,
        no_index=False,
        retry_pending=False,
        ci_evidence=None,
        prebuilt={},
    )
    with pytest.raises(KeyboardInterrupt):
        journey.execute(
            args, {"client": "c"}, {"api": tmp_path, "web": tmp_path}, report()
        )
    partial = [d for name, d in seen if name == "first.json"][-1]
    assert partial["decision"] == "interrupted"
    assert partial["components"]["api"]["counts"]["executed"] == 3
    assert "web" not in partial["components"]


COMPOSE = """services:
  db: {image: 'postgres:16-alpine'}
  apoio: {image: 'mcr.microsoft.com/azure-sql-edge:latest'}
  fila: {image: 'mcr.microsoft.com/azure-messaging/servicebus-emulator:latest'}
  blobs: {image: 'mcr.microsoft.com/azure-storage/azurite:latest'}
"""


def project(tmp_path, requirements, compose=COMPOSE):
    from kit_local import discovery

    (tmp_path / "main.py").write_text("from fastapi import FastAPI", encoding="utf-8")
    (tmp_path / "requirements.txt").write_text(requirements, encoding="utf-8")
    (tmp_path / "docker-compose.yml").write_text(compose, encoding="utf-8")
    return discovery.inspect({"api": tmp_path})


def test_requirements_reveal_services_and_compose_gives_version(tmp_path):
    result = project(tmp_path, "asyncpg==0.30.0\nAzure_ServiceBus==7.14.3  # fila\n")
    row = result["components"]["api"]
    assert row["uses"] == {"postgres": ["asyncpg"], "servicebus": ["azure-servicebus"]}
    assert row["services"]["db"]["image"] == "postgres:16-alpine"
    assert "service.indirect_or_unknown:apoio" in row["resolved"]
    codes = [(b["code"], b["operation"]) for b in result["blockers"]]
    assert codes.count(("service.no_recipe", "start")) == 2
    assert any("servicebus" in x["action"] for x in result["blockers"])


def test_unknown_or_floating_image_still_needs_review(tmp_path):
    compose = (
        "services: {a: {image: 'empresa/interno:1'}, db: {image: 'postgres:latest'}}"
    )
    result = project(tmp_path, "asyncpg==0.30.0\n", compose)
    assert [b["code"] for b in result["blockers"]] == ["image.unverified"] * 2


@pytest.mark.parametrize(
    ("image", "ok"),
    [
        ("postgres:14-alpine", True),
        ("postgres:16.4-bookworm", True),
        ("postgres:18-alpine", True),
        ("postgres:latest", False),
        ("postgres", False),
        ("empresa/postgres:16", False),
        ("postgres:9.6", False),
    ],
)
def test_postgres_versions(image, ok):
    from kit_local import integration

    assert integration.postgres_image(image) is ok


def test_blocked_recipe_still_tests_and_never_approves(tmp_path, monkeypatch):
    from kit_local import qualification

    monkeypatch.setattr(journey, "home", lambda: tmp_path)
    monkeypatch.setattr(journey.resources, "recover", lambda: 0)
    monkeypatch.setattr(journey, "indexes", lambda *_: {})
    calls = []

    def run(args):
        calls.append(args)
        return {
            "projects": {},
            "suite_decision": "passed",
            "stack": {"status": "passed"},
            "ok": True,
        }

    monkeypatch.setattr(qualification, "run", run)
    args = SimpleNamespace(
        client="c",
        apply=True,
        trust=True,
        build_images=True,
        provision=True,
        no_index=False,
        retry_pending=False,
        ci_evidence=None,
    )
    plan = report(blocker("*", "runtime.unresolved", "start"), viable=False)
    plan["runtime"] = {}
    result = journey.execute(args, {"client": "c"}, {}, plan)
    assert calls[0].integrated and calls[0].client == "c"
    assert result["independent"]["stack"]["status"] == "passed"
    assert "Sem aprovação integral" in result["message"]
    assert result["status"] == "blocked" and not result["ok"]
    assert result["verified"] is False and not result["readiness"]["verified"]
