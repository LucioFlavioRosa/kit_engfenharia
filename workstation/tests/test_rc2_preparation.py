import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from kit_local import cli, connect, projects
from kit_local.core import Blocked


def test_discovery(env):
    p = Path(env["root"]) / "api"
    (p / "docker-compose.local.yml").write_text("services: {}")
    (p / "playwright.config.ts").touch()
    (p / "package.json").write_text('{"devDependencies":{"@playwright/test":"1.0"}}')
    info = connect.inspect(p)
    assert info["browser"] == "missing_runner"
    assert info["compose"] == ["docker-compose.local.yml"]


def test_policy_still_checked_before_inspecting_external_stack(
    env, monkeypatch, capsys
):
    p = Path(env["root"]) / "api"
    (p / "tests/test_bad.py").write_text("ghp_" + "example" * 4)
    projects.git(p, "add", "tests/test_bad.py")
    assert cli.dispatch(["prepare", "--existing", "--json"]) == 2
    data = json.loads(capsys.readouterr().out)
    assert data["reason"] == "credentials" and not data["readiness"]["verified"]


def test_existing_needs_trust_no_mutation(env, monkeypatch, capsys):
    from kit_local import preparation as p

    monkeypatch.setattr(p, "discover", lambda *a: pytest.fail("não consultar"))
    assert cli.dispatch(["prepare", "--existing", "--apply", "--json"]) == 2
    assert "trust" in capsys.readouterr().out


def test_422_is_not_a_success(monkeypatch):
    from kit_local import probes as p

    seen = []

    def request(port, path):
        seen.append((port, path))
        return 422, "application/json"

    monkeypatch.setattr(p, "request", request)
    services = {"api": {"ports": {"80": "8001"}, "state": "healthy"}}
    route = {"service": "api", "port": 80, "path": "/a", "required_query": ["page"]}
    assert p.endpoint(route, services)["status"] == "missing_parameters" and not seen
    route["query"] = {"page": "1"}
    assert p.endpoint(route, services)["status"] == "unexpected_status"
    assert seen == [(8001, "/a?page=1")]
    route["expect"] = 422
    r = p.endpoint(route, services)
    assert r["status"] == "expected_negative" and not r["available"]


@pytest.mark.parametrize(
    "patch",
    [
        {"path": "//other.invalid/a"},
        {"path": "https://other.invalid"},
        {"path": "/x?key=42"},
        {"path": "/a\r\nx"},
        {"port": 0},
        {"query": {"token": "private"}},
        {"expect": 500},
        {"path": "/a/../b"},
        {"path": "/api/{id}"},
        {"service": "../other"},
    ],
)
def test_route_rejects_external_or_unresolved_inputs(patch):
    from kit_local import probes

    with pytest.raises(Blocked):
        probes.validate(
            {"endpoints": [{"service": "api", "port": 80, "path": "/ok", **patch}]},
            {"api": Path.cwd()},
        )


def test_database_empty_is_an_offer_only(monkeypatch):
    from kit_local import probes as p

    calls = []

    def db(args, **kw):
        calls.append(args)
        return SimpleNamespace(returncode=0, stdout="t\n")

    monkeypatch.setattr(p, "docker", db)
    spec = {"service": "db", "database": "demo", "table": "public.items"}
    svc = {"db": {"id": "a" * 64, "image": "postgres:17-alpine", "state": "healthy"}}
    assert p.database(spec, svc)["offer_seed"]
    assert len(calls) == 1 and "SELECT NOT EXISTS" in calls[0][-1]
    assert "READ ONLY" in calls[0][-1]
    monkeypatch.setattr(
        p, "docker", lambda *a, **k: SimpleNamespace(returncode=0, stdout="f")
    )
    assert not p.database(spec, svc)["offer_seed"]
    svc["db"]["image"] = "not-postgres"
    assert p.database(spec, svc)["status"] == "unknown"


def test_browser_zero_is_not_success(tmp_path, monkeypatch):
    from kit_local import probes

    monkeypatch.setattr(probes, "probe", lambda *args: "v22.24.0")
    pkg = tmp_path / "node_modules/@playwright/test/cli.js"
    pkg.parent.mkdir(parents=True)
    pkg.touch()
    (tmp_path / "playwright.config.js").touch()
    target = {"project": "front", "service": "web", "port": 80}
    services = {"web": {"ports": {"80": "8101"}, "state": "running"}}
    assert probes.browser_state(tmp_path) == "available"
    for n, skipped, expected in [
        (0, 2, "no_tests"),
        (1, 2, "skipped"),
        (1, 0, "passed"),
    ]:

        def run(cmd, count=n, skipped=skipped, **opts):
            assert opts["env"]["PLAYWRIGHT_BASE_URL"] == "http://127.0.0.1:8101"
            assert not any("npx" in w for w in cmd)
            return SimpleNamespace(
                returncode=0,
                stdout=json.dumps(
                    {
                        "stats": {
                            "expected": count,
                            "unexpected": 0,
                            "skipped": skipped,
                            "flaky": 0,
                        }
                    }
                ),
            )

        monkeypatch.setattr(probes, "run", run)
        assert (
            probes.browser(target, services, {"front": tmp_path})["status"] == expected
        )
