import json
import os
import subprocess
from pathlib import Path

import pytest
from kit_local import runtime
from kit_local.core import Blocked
from kit_local.projects import register, select


@pytest.mark.parametrize("broken", ["unhealthy", "exited", "missing"])
def test_required_service_fails_closed(broken):
    state = runtime.readiness(
        ["db", "api"], {"db": {"state": "healthy"}, "api": {"state": broken}}
    )
    assert not state["ready"] and state["pending"] == ["api"]


def test_port_redaction():
    data = runtime.inspect_service(
        {
            "State": {"Running": True, "Health": {"Status": "healthy"}},
            "NetworkSettings": {
                "Ports": {"3000/tcp": [{"HostIp": "127.0.0.1", "HostPort": "54011"}]}
            },
            "Config": {"Env": ["SECRET=private"]},
        }
    )
    assert "private" not in json.dumps(data)
    assert data["ports"] == {"3000": "54011"}


def test_cycle_is_error():
    with pytest.raises(Blocked):
        runtime.order({"a": {"depends_on": ["b"]}, "b": {"depends_on": ["a"]}}, ["a"])
    assert runtime.order(
        {"api": {"depends_on": ["db"]}, "db": {}, "web": {}}, ["api"]
    ) == ["db", "api"]


def test_forbid_actions_without_permission(env):
    repo = Path(env["root"]) / "api"
    (repo / "kit.toml").write_text(
        '[services.api]\nimage="python:3.12-slim"\ncommand=["python","-V"]\n'
    )
    with pytest.raises(Blocked):
        runtime.execute(env, "up", trust=False)
    with pytest.raises(Blocked):
        runtime.execute(env, "reset", confirm="outro")


@pytest.mark.skipif(os.getenv("KIT_DOCKER_TESTS") != "1", reason="Exige Docker local")
def test_real_two_clients_and_regression(source):
    sample = Path(__file__).resolve().parents[2] / "examples/consultoria"
    for path in sample.iterdir():
        if path.is_file():
            (source / path.name).write_bytes(path.read_bytes())
    subprocess.run(["git", "add", "."], cwd=source, check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=test",
            "-c",
            "user.email=qa@example.invalid",
            "commit",
            "-qm",
            "stack",
        ],
        cwd=source,
        check=True,
    )
    clients = []
    try:
        for key in ("primeiro", "segundo"):
            register(
                key,
                source.parent / key,
                ["loja=" + str(source)],
                local=True,
                apply=True,
            )
            env = select(key)
            clients.append(env)
            initial = runtime.execute(env, "up", trust=True, services=["backend"])
            assert set(initial["services"]) == {"db", "backend"}
            full = runtime.execute(env, "up", trust=True)
            assert full["ready"] and len(full["services"]) == 4
            assert runtime.execute(env, "seed", services=["db"], confirm=key)["ok"]
            assert runtime.execute(env, "seed", services=["db"], confirm=key)["ok"]
        a, b = clients

        def port(env):
            return runtime.execute(env, "status")["services"]["frontend"]["ports"][
                "8080"
            ]

        from urllib.request import urlopen

        assert port(a) != port(b)
        with urlopen("http://127.0.0.1:" + port(a), timeout=5) as response:
            assert response.read() == b"ok"
        assert runtime.execute(a, "test", trust=True)["ok"]
        (Path(a["root"]) / "loja/value.txt").write_text("13")
        failure = runtime.execute(a, "test", trust=True)
        assert not failure["ok"]
        assert {row["service"]: row["ok"] for row in failure["tasks"]} == {
            "backend": False,
            "frontend": True,
        }
        runtime.execute(a, "down")
        assert runtime.execute(b, "status")["ready"]
        runtime.execute(a, "up")
        assert runtime.execute(a, "smoke", services=["db"])["ok"]
    finally:
        for env in clients:
            runtime.execute(env, "reset", confirm=env["client"], trust=True)


def test_native_process_and_health(source):
    (source / "kit.toml").write_text(
        '[services.worker]\ncommand=["python","-c","import time; time.sleep(120)"]\nhealth=["python","-V"]\ntest=["python","-V"]\n'
    )
    subprocess.run(["git", "add", "kit.toml"], cwd=source, check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "user.email=t@example.invalid",
            "-c",
            "user.name=test",
            "commit",
            "-qm",
            "native",
        ],
        cwd=source,
        check=True,
    )
    register(
        "local",
        source.parent / "cliente",
        ["api=" + str(source)],
        local=True,
        apply=True,
        mode="native",
    )
    env = select("local")
    try:
        assert runtime.execute(env, "up", trust=True, timeout=10)["ready"]
        assert runtime.execute(env, "test", trust=True)["ok"]
        assert runtime.execute(env, "status")["ready"]
    finally:
        runtime.execute(env, "down")
    assert not runtime.execute(env, "status")["ready"]


def test_hybrid_dependency_must_start_before_process(env):
    from kit_local import stack

    env["mode"] = "hybrid"
    root = Path(env["root"]) / "api"
    (root / "kit.toml").write_text(
        '[services.api]\ncommand=["python","-V"]\nnative=true\ndepends_on=["db"]\n[services.db]\nimage="postgres:17-alpine"'
    )
    config = stack.plan(env)
    assert runtime.execution_order(config, ["api"]) == ["db", "api"]
    with pytest.raises(Blocked):
        runtime.execution_order(config, ["missing"])


def test_test_service_requires_healthy_dependencies(monkeypatch):
    from kit_local import stack

    cfg = stack.Stack("loja", "kit-loja", True)
    cfg.meta = {"app": {"test": ["python", "-V"]}, "db": {}}
    cfg.compose["services"] = {"app": {"depends_on": ["db"]}, "db": {}}
    monkeypatch.setattr(
        runtime, "wait", lambda *a: {"ready": False, "unchecked": ["db"]}
    )
    monkeypatch.setattr(
        runtime, "task", lambda *a: pytest.fail("dependência sem saúde")
    )
    with pytest.raises(Blocked):
        runtime.tasks(cfg, lambda *a, **kw: None, ["app"], "test", 5)


def test_prepare_cannot_claim_success_without_tests(env, monkeypatch):
    from types import SimpleNamespace

    from kit_local import cli, stack

    args = cli.parse(["prepare", "--apply", "--trust", "--no-index"])
    monkeypatch.setattr(
        cli, "configure", lambda *a: {"api": {"verification": {"ready": True}}}
    )
    monkeypatch.setattr(stack, "plan", lambda *a, **k: SimpleNamespace())
    monkeypatch.setattr(
        cli, "diagnostic", lambda *a: {"issues": [], "warnings": [], "tools": {}}
    )

    def stub(e, action, **kw):
        return (
            {"ready": True} if action == "up" else {"ok": False, "tasks": [{"code": 1}]}
        )

    monkeypatch.setattr(runtime, "execute", stub)
    result = cli.checked(cli.operate(args, env))
    assert result["state"] == "bloqueado" and not result["ready"]
    assert result["validations"]["test"]["tasks"][0]["code"] == 1


@pytest.mark.skipif(os.getenv("KIT_DOCKER_TESTS") != "1", reason="Exige Docker local")
def test_real_hybrid_generated_image_and_host_to_container(source):
    register(
        "hibrido",
        source.parent / "hibrido",
        ["api=" + str(source)],
        mode="hybrid",
        local=True,
        apply=True,
    )
    env = select("hibrido")
    project = Path(env["root"]) / "api"
    (project / "kit.toml").write_text("""
[services.api]
runtime="python"
command=["python","-m","http.server","8090","--bind","0.0.0.0"]
port=8090
health=["python","-c","from urllib.request import urlopen; assert urlopen('http://127.0.0.1:8090/app/x.py').read()==b'value=42'"]
test=["python","-c","assert open('app/x.py').read()=='value=42'"]
[services.worker]
native=true
command=["python","-c","import time; time.sleep(180)"]
depends_on=["api"]
health=["python","-c","import os; from urllib.request import urlopen; assert urlopen('http://'+os.environ['KIT_API_8090']+'/app/x.py').read()==b'value=42'"]
""")
    try:
        services = runtime.execute(
            env, "up", services=["worker"], timeout=18, trust=True
        )
        assert services["ready"] and set(services["services"]) == {"api", "worker"}
        assert runtime.execute(env, "status")["ready"]
        assert runtime.execute(env, "test", trust=True)["ok"]
    finally:
        runtime.execute(env, "reset", confirm="hibrido")
    name = runtime.stack.plan(env).project
    assert not runtime.docker(
        ["image", "ls", "--filter", "reference=" + name + "*", "-q"]
    ).stdout.strip()


def test_addresses_only_for_declared_dependencies():
    states = {
        "api": {"ports": {"8090": "33100"}},
        "private": {"ports": {"5000": "34222"}},
    }
    assert runtime.local_addresses(states, ["api"]) == {
        "KIT_API_8090": "127.0.0.1:33100"
    }


def test_generated_image_removal_rejects_shared_names(monkeypatch):
    from types import SimpleNamespace

    calls = []

    def fake(argv, **kw):
        calls.append(argv)
        if argv[:2] == ["image", "ls"]:
            return SimpleNamespace(
                stdout="kit-shop_api:latest\nkit-shop-copy-api:latest\nother:latest\n"
            )
        return SimpleNamespace(stdout="")

    monkeypatch.setattr(runtime, "docker", fake)
    runtime.release_builds(
        {"services": {"api": {"build": {"context": "."}}}}, "kit-shop"
    )
    assert calls[-1] == ["image", "rm", "kit-shop_api:latest"]
