"""Pilha montada pela receita do projeto. Cenários sintéticos, sem Docker."""

import json

import pytest
from kit_local import own_stack, resources
from kit_local.core import Blocked

FULL = """services:
  db: {image: 'postgres:18-alpine'}
  api: {build: {context: .}}
  web: {build: {context: ../ui}}
"""
SUPPORT = "services: {db: {image: 'postgres:16-alpine'}, fila: {image: 'rabbitmq:4'}}"
OVERLAY = """services:
  fila: {ports: ['5672:5672']}
  api: {build: {context: .}}
  web: {build: {context: ../front-antigo}}
"""
LOCAL = "services: {tela: {build: {context: .}}}"


def roots(tmp_path, back, front=None):
    folders = {"srv": tmp_path / "srv", "ui": tmp_path / "ui"}
    for alias, files in (("srv", back), ("ui", front or {})):
        folders[alias].mkdir()
        for name, text in files.items():
            (folders[alias] / name).write_text(text, encoding="utf-8")
    return folders


ROLES = {"srv": {"role": "api"}, "ui": {"role": "web"}}


def test_finds_complete_recipe_outside_main_compose(tmp_path):
    main = "services: {db: {image: 'postgres:18-alpine'}}"
    folders = roots(
        tmp_path, {"docker-compose.yml": main, "docker-compose.pilha.yml": FULL}
    )
    plan = own_stack.choose(folders, ROLES)
    assert plan["files"] == ["docker-compose.pilha.yml"]
    assert plan["web"] == {"project": "ui", "service": "web"}
    assert not plan["inferred"]


def test_combines_overlay_only_with_declared_front(tmp_path):
    folders = roots(
        tmp_path,
        {"docker-compose.yml": SUPPORT, "docker-compose.e2e.yml": OVERLAY},
        {"docker-compose.local.yml": LOCAL},
    )
    with pytest.raises(Blocked, match="front-antigo"):
        own_stack.choose(folders, ROLES)
    (folders["srv"] / "docker-compose.e2e.yml").write_text(
        OVERLAY.replace("front-antigo", "ui")
    )
    plan = own_stack.choose(folders, ROLES)
    assert plan["files"] == ["docker-compose.yml", "docker-compose.e2e.yml"]
    assert plan["links"] == {"ui": "ui"}
    assert not plan["inferred"]


def test_two_fronts_are_listed_not_guessed(tmp_path):
    folders = roots(tmp_path, {"docker-compose.yml": FULL})
    folders["old"] = tmp_path
    with pytest.raises(Blocked, match="front: old, ui"):
        own_stack.choose(folders, {**ROLES, "old": {"role": "web"}})


def test_missing_recipe_is_reported(tmp_path):
    folders = roots(tmp_path, {"docker-compose.yml": SUPPORT})
    with pytest.raises(Blocked, match="Nenhum Compose"):
        own_stack.choose(folders, ROLES)


def config(folder, **extra):
    return {
        "services": {
            "db": {
                "image": "postgres:16-alpine",
                "container_name": "cliente-db",
                "ports": [{"target": 5432, "published": "5432"}],
                "restart": "always",
                "networks": {"default": {"aliases": ["banco"]}},
                "volumes": [
                    {"type": "volume", "source": "dados", "target": "/var/lib"},
                    {"type": "bind", "source": str(folder), "target": "/sql"},
                ],
                **extra,
            }
        }
    }


def test_isolation_never_touches_client_resources(tmp_path):
    name = "kit-test-" + "a" * 32
    spec, images = own_stack.transform(config(tmp_path), name, tmp_path)
    svc = spec["services"]["db"]
    assert not {"ports", "restart"} & svc.keys()
    assert svc["container_name"] == name + "-own-db"
    assert svc["volumes"][0] == {"type": "volume", "target": "/var/lib"}
    assert svc["volumes"][1]["read_only"] is True
    assert svc["networks"]["default"]["aliases"] == ["banco", "db"]
    assert spec["networks"]["default"] == {"external": True, "name": name}
    assert not images and "cliente" not in json.dumps(spec)


@pytest.mark.parametrize(
    "extra",
    [
        {"privileged": True},
        {"network_mode": "host"},
        {"cap_add": ["SYS_ADMIN"]},
        {"volumes": [{"type": "bind", "source": "/", "target": "/host"}]},
        {"build": {"context": "/"}},
    ],
)
def test_unsafe_recipe_is_refused(tmp_path, extra):
    with pytest.raises(Blocked):
        own_stack.transform(config(tmp_path, **extra), "kit-test-x", tmp_path)


def proof(**change):
    return {
        "health": {"/readyz": {"status": 200, "checks": {"ready": True}}},
        "web": {"status": 200, "media": "text/html"},
        "routes": [
            ["/api/a", 200, "application/json"],
            ["/api/b", 403, "application/json"],
        ],
        **change,
    }


def test_empty_health_does_not_prove_readiness():
    empty = proof(health={"/readyz": {"status": 200, "checks": {}}})
    result = own_stack.verdict(empty, True, expected={"/api/b": 403})
    assert result["status"] == "failed" and not result["checks"]["health"]


def test_verdict():
    result = own_stack.verdict(proof(), True, expected={"/api/b": 403})
    assert result["status"] == "passed"
    assert result["routes"] == {
        "tested": 2,
        "ok": 1,
        "refused": 1,
        "failed": [],
        "refused_routes": {"403": ["/api/b"]},
    }


@pytest.mark.parametrize(
    "change",
    [
        {"health": {}},
        {"health": {"/readyz": {"status": 503, "checks": {}}}},
        {"web": {"status": 502, "media": "text/html"}},
        {"routes": []},
        {"routes": [["/api/a", 500, "application/json"]]},
        {"routes": [["/api/a", 200, "text/html"]]},
        {"routes": [["/api/a", 0, ""]]},
    ],
)
def test_verdict_never_hides_failure(change):
    assert own_stack.verdict(proof(**change), True)["status"] == "failed"


def test_low_memory_stops_with_cause(monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setattr(
        own_stack.psutil,
        "virtual_memory",
        lambda: SimpleNamespace(available=2 * resources.GIB),
    )
    with pytest.raises(Blocked, match="Memória livre insuficiente"):
        own_stack.room(3)


@pytest.mark.parametrize(
    ("suffix", "removed"), [("-own-servicebus", 1), ("-cliente", 0)]
)
def test_recovery_only_removes_own_stack(tmp_path, monkeypatch, suffix, removed):
    from types import SimpleNamespace

    key = "a" * 32
    run = tmp_path / "runs" / key
    run.mkdir(parents=True)
    (run / "owner.json").write_text(
        json.dumps({"id": key, "pid": 1, "started": 1.0}), encoding="utf-8"
    )
    calls = []

    def docker(args, **_):
        calls.append(args)
        rows = "b" * 64 + f" kit-test-{key}{suffix}"
        listing = args[0] == "ps" and "kit-test-" in str(args)
        return SimpleNamespace(stdout=rows if listing else "", returncode=0)

    monkeypatch.setattr(resources, "home", lambda: tmp_path)
    monkeypatch.setattr(resources, "active", lambda *_: False)
    monkeypatch.setattr(resources, "docker", docker)
    assert resources.recover() == 1
    assert sum(c[:2] == ["container", "rm"] for c in calls) == removed


def test_compose_resource_types():
    """Compose JSON requires numbers for cpus, including whole CPUs."""
    params = own_stack.service_limits({"cpu_limit": 2})
    assert type(params["cpus"]) in (int, float)
    assert params["cpus"] == 2
    assert params["pids_limit"] > 0 and params["mem_limit"]


@pytest.mark.parametrize("repo", ["postgres", "docker.io/library/postgres"])
def test_pinned_postgres_never_disappears(monkeypatch, repo):
    from types import SimpleNamespace

    cfg = {"services": {"db": {"image": repo + "@sha256:" + "d" * 64}}}
    monkeypatch.setattr(own_stack, "sql", lambda *a, **k: SimpleNamespace(returncode=0))
    monkeypatch.setattr(own_stack, "tables", lambda *a: 0)
    assert own_stack.schema(cfg, "temp", None)["status"] == "missing"
