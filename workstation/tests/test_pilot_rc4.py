"""Contratos do piloto de preparação via assistente."""

import json
import os
from pathlib import Path

import pytest
from kit_local import cli, maintenance, preparation, probes, validation
from kit_local.core import Blocked


def test_nested_runner_uses_declared_directory(tmp_path, monkeypatch):
    (tmp_path / "quality-gates.toml").write_text('project_dir="frontend"')
    front = tmp_path / "frontend"
    front.mkdir()
    (front / "playwright.config.ts").touch()
    assert probes.browser_state(tmp_path) == "missing_runner"
    runner = front / "node_modules/@playwright/test/cli.js"
    runner.parent.mkdir(parents=True)
    runner.touch()
    assert probes.browser_state(tmp_path) == "available"
    (tmp_path / "quality-gates.toml").write_text('project_dir="../outside"')
    assert probes.browser_state(tmp_path) == "needs_review"


def test_docker_defers_only_runtime_errors():
    report = {
        "checks": [{"id": "node", "status": "error"}],
        "ready": False,
        "readiness": {"gates": False, "environment": False},
    }
    maintenance.container_runtime(report)
    assert report["ready"] and report["checks"][0]["status"] == "warning"
    report["checks"].append({"id": "architecture", "status": "error"})
    maintenance.container_runtime(report)
    assert not report["ready"]


def test_automatic_index_for_links_and_existing(env):
    from kit_local import indexing

    for flags in [[], ["--existing"]]:
        args = cli.parse(["prepare", *flags])
        assert indexing.selected(args, env) == ["api"]
        assert not (Path(env["root"]) / "api/.codegraph").exists()
    assert not indexing.selected(cli.parse(["prepare", "--no-index"]), env)
    (Path(env["root"]) / "api/kit.toml").write_text('[kit]\ntools=["codegraph"]\n')
    with pytest.raises(Blocked):
        indexing.selected(cli.parse(["prepare", "--no-index"]), env)


def test_no_evidence_never_passes(monkeypatch, tmp_path):
    monkeypatch.setattr(
        validation,
        "isolated",
        lambda *a: {"exit_code": 0, "gates": [{"gate": "testes", "status": "PASSOU"}]},
    )
    monkeypatch.setenv("KIT_HOME", str(tmp_path / "private"))
    assert preparation.gates({"api": tmp_path}, "kit:demo")["api"]["status"] != "passed"


def test_suite_cannot_pass_on_collection_skip(tmp_path):
    from kit_local.gate_driver import evidence

    path = tmp_path / "report.xml"
    path.write_text(
        '<testsuite tests="2"><testcase name="ok"/><testcase name="db"><skipped message="token=notpublic"/></testcase></testsuite>'
    )
    data = evidence(path, {})
    assert data["executed"] == 1 and data["skipped"] == 1 and not data["complete"]
    assert "notpublic" not in json.dumps(data)
    assert evidence(path, {"allowed_skips": ["db"]})["complete"]
    assert not evidence(path, {"allowed_skips": ["db"], "min_tests": 11})["complete"]
    for body in (
        "<testsuite/>",
        '<testsuite tests="11"><testcase name="x"/></testsuite>',
        '<testsuite><testcase name="x"><failure/></testcase></testsuite>',
    ):
        path.write_text(body)
        assert not evidence(path, {})["complete"]


@pytest.mark.parametrize(
    "bad",
    [
        {"other": {}},
        {"api": {"image": "open"}},
        {"api": {"min_tests": 0}},
        {"api": {"workers": 99}},
        {"api": {"services": ["ssh"]}},
        {"api": {"allowed_skips": ["*"]}},
        {"api": {"services": ["postgres"], "database": "a/b"}},
        {"api": {"env": {"KEY": "private"}}},
    ],
)
def test_reject_unapproved_inputs(tmp_path, bad):
    with pytest.raises(Blocked):
        probes.validate({"gates": True, "projects": bad}, {"api": tmp_path})


def test_budget():
    from kit_local.integration import budget

    assert budget(1, 8000000000, 4) == 1
    assert budget(16, 1000000000, 4) == 1
    assert budget(12, 16000000000, 4) == 4
    assert budget(12, 16000000000, 2) == 2


def synthetic(env):
    from kit_local import projects

    root = projects.verified(env)["api"]
    (root / "kit.toml").write_text('[kit]\nforbid="app.domain:app.ui"\n')
    (root / "app/__init__.py").touch()
    (root / "app/domain.py").write_text("def total(n):\n    return n * 2\n")
    (root / "app/ui.py").write_text(
        "from .domain import total\n\ndef label(n):\n    return str(total(n))\n"
    )
    (root / "tests/test_x.py").write_text(
        "from app.ui import label\n\ndef test_total():\n    assert label(7) == '14'\n"
    )
    (root / "tests/test_services.py").write_text("""import os
import socket
import pytest

if not os.environ.get("EXIGIR_BANCO_NOS_TESTES"):
    pytest.skip("Sem banco de testes",allow_module_level=True)

@pytest.mark.parametrize("n",range(10))
def test_database(n):
    number = os.getenv("PYTEST_XDIST_WORKER","gw0")[2:]
    assert os.environ["PGHOST"] == "postgres"+number
    assert "azurite"+number+":10000" in os.environ["BLOB_URL_TESTE"]
    for service, port in [("postgres",5432),("azurite",10000)]:
        with socket.create_connection((service+number,port),5):
            pass
""")
    maintenance.configure(env, "api", apply=True)
    projects.git(root, "add", ".")
    projects.git(
        root,
        "-c",
        "user.email=qa@example.invalid",
        "-c",
        "user.name=Kit",
        "commit",
        "-qm",
        "fixture",
    )
    return root


def test_obligatory_module_skip_is_not_a_pass(env, monkeypatch):
    monkeypatch.delenv("EXIGIR_BANCO_NOS_TESTES", raising=False)
    monkeypatch.setenv("npm_config_offline", "true")
    report = validation.host(synthetic(env), "HEAD")
    assert report["exit_code"] != 0
    assert report["tests"]["executed"] == 1 and report["tests"]["skipped"] == 1
    assert report["tests"]["reason"] == "unapproved_skips"
    assert (
        next(g["status"] for g in report["gates"] if g["gate"] == "testes") == "FALHOU"
    )


@pytest.mark.skipif(
    os.getenv("KIT_RC4_SERVICES") != "1",
    reason="Requer as imagens locais aprovadas do piloto",
)
def test_disposable_integration(env):
    image = os.environ["KIT_TEST_IMAGE"]
    root = synthetic(env)
    settings = {
        "services": ["postgres", "azurite"],
        "min_tests": 11,
        "required_suites": ["tests.test_services"],
        "workers": 2,
    }
    for parallel in (False, True):
        data = validation.isolated(
            root, "HEAD", image, {**settings, "parallel": parallel}
        )
        print("Execução com serviços", parallel, data["tests"])
        assert data["exit_code"] == 0, data
        assert data["tests"]["executed"] == 11
        assert data["tests"]["workers"] == (data["capacity"] if parallel else 1)
    fallback = validation.isolated(root, "HEAD", image)
    assert (
        fallback["exit_code"] != 0 and fallback["tests"]["reason"] == "unapproved_skips"
    )


def test_machine_summary_for_tasks():
    from kit_local.runtime import service_tests

    assert not service_tests(["pytest"], "1 passed, 2 skipped in 0.50s")["complete"]
    assert not service_tests(["pytest"], "")["complete"]
    assert (
        service_tests(["vitest"], "Test Files  1 passed\n Tests  2 passed\n")["passed"]
        == 2
    )
    assert service_tests(["python", "-V"], "") is None


def test_reports_require_matching_proof(tmp_path, monkeypatch):
    monkeypatch.setenv("KIT_HOME", str(tmp_path / "state"))
    calls = []
    counts = {
        "executed": 9,
        "passed": 9,
        "failed": 0,
        "skipped": 0,
        "skips": [],
        "complete": True,
    }

    def stub(root, base, image, options):
        calls.append(image)
        return {
            "tests": counts,
            "exit_code": 0,
            "gates": [
                {
                    "gate": "testes",
                    "seconds": 2,
                    "status": "PASSOU",
                    "evidence": ["random private input"],
                }
            ],
        }

    monkeypatch.setattr(validation, "isolated", stub)
    # As imagens também são verificadas na prévia de toda a rodada.
    resolved = []
    monkeypatch.setattr(
        preparation.integration, "resolve", lambda tag: resolved.append(tag)
    )
    options = {
        "api": {"image": "kit-back:v1", "min_tests": 10},
        "web": {"image": "kit-web:v1"},
    }
    req = probes.validate(
        {"gates": True, "projects": options}, {"api": tmp_path, "web": tmp_path}
    )
    out = preparation.gates(
        {"api": tmp_path, "web": tmp_path}, "common:v1", req["projects"]
    )
    assert resolved == calls == ["kit-back:v1", "kit-web:v1"]
    assert out["api"]["status"] == "failed" and out["web"]["status"] == "passed"
    for v in out.values():
        report = Path(v["report"])
        assert "random private input" not in report.read_text(encoding="utf-8")
        assert json.loads(report.read_bytes())["summary"]["durations"]["testes"] == 2


def test_cleanup_even_when_dependency_fails(monkeypatch):
    from types import SimpleNamespace

    from kit_local import integration

    calls = []

    def run(cmd, **kwargs):
        calls.append(cmd)
        if cmd[0] == "ps":
            return SimpleNamespace(stdout="a" * 64)
        if cmd[:2] == ["network", "ls"]:
            return SimpleNamespace(stdout="b" * 64)
        return SimpleNamespace(stdout="c" * 64)

    monkeypatch.setattr(integration, "docker", run)
    monkeypatch.setattr(integration, "resolve", lambda image: "sha256:" + "c" * 64)

    def fail(*args):
        raise Blocked("unhealthy")

    monkeypatch.setattr(integration, "wait_service", fail)
    with (
        pytest.raises(Blocked, match="unhealthy"),
        integration.isolated_services({"services": ["postgres"]}, 1),
    ):
        pytest.fail("a execução não deve começar")
    assert "--internal" in calls[0] and "-p" not in calls[1]
    assert ["container", "rm", "--force", "-v", "a" * 64] in calls
    assert calls[-1] == ["network", "rm", "b" * 64]


def test_index_reuses_only_up_to_date(env, monkeypatch):
    from kit_local import indexing, projects

    monkeypatch.setattr(indexing.platform_check, "usable", lambda key: True)
    sy = []
    monkeypatch.setattr(indexing, "synchronize", lambda root: sy.append(root))
    args = cli.parse(["prepare", "--existing", "--apply", "--trust"])
    roots = projects.verified(env)
    (roots["api"] / ".codegraph").mkdir()
    answers = iter(["ok", "error", "ok"])
    monkeypatch.setattr(indexing, "index_check", lambda *a: {"status": next(answers)})
    assert indexing.prepare(args, env, roots) == {"api": "current"}
    assert not sy
    assert indexing.prepare(args, env, roots) == {"api": "updated"}
    assert sy == [roots["api"]]
    (roots["api"] / "kit.toml").write_text("[kit]\nindex=false\n")
    assert not indexing.selected(args, env)


def test_python_shadowed_node_docker(monkeypatch):
    from kit_local import platform_check as pc

    monkeypatch.setattr(
        pc,
        "software",
        lambda key: {
            "git": "2.45.1",
            "node": "25.9.0",
            "npm": "10.9.0",
            "npx": "10.9.0",
            "docker": "29.0.0",
            "codegraph": "1.6.7",
        }.get(key),
    )
    assert pc.missing("docker", index=True) == []
    assert pc.missing("native") == ["node"]


def test_vitest_from_nested_npm_script(tmp_path, monkeypatch):
    from kit_local.gate_driver import vitest

    monkeypatch.chdir(tmp_path)
    (tmp_path / "front").mkdir()
    (tmp_path / "front/package.json").write_text(
        '{"scripts":{"test:coverage":"vitest run --coverage"}}'
    )
    assert vitest("npm --prefix front run test:coverage", {"project_dir": "front"})


def test_index_failure_never_silent(env, monkeypatch):
    from kit_local import indexing, projects

    args = cli.parse(["prepare", "--existing", "--apply", "--trust"])
    monkeypatch.setattr(indexing.platform_check, "usable", lambda key: False)
    monkeypatch.setattr(indexing.platform_check, "software", lambda key: None)
    monkeypatch.setattr(indexing.platform_check, "ensure_node", lambda: None)
    with pytest.raises(Blocked, match="npm"):
        indexing.prepare(args, env, projects.verified(env))


def test_unapproved_skip_before_collection_with_no_gate_error():
    row = {
        "complete": True,
        "passed": 1,
        "failed": 0,
        "executed": 1,
        "skipped": 1,
        "skips": [{"name": "db", "approved": True}],
    }
    assert not preparation.confirmed(row, {})
    assert preparation.confirmed(row, {"allowed_skips": ["db"]})
