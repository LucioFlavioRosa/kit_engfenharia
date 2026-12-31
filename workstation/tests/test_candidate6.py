"""Regressões do consumidor real reproduzidas com projetos pequenos."""

import json

import pytest

from kit_local import integration, probes, validation
from kit_local.core import Blocked


def test_limits_and_resources(monkeypatch, tmp_path):
    from kit_local import resources

    assert resources.assess(4, 4, 8, 8, 7)["cpu_limit"] == 3
    assert resources.assess(4, 10, 16, 2, 10)["cpu_limit"] == 1
    with pytest.raises(Blocked):
        resources.assess(4, 10, 12, 8, 0.2)


@pytest.mark.parametrize(
    "reason,executed,attempts",
    [
        ("parallel_collection", 0, 2),
        ("worker_interrupted", 0, 1),
        ("test_failures", 1, 1),
        ("parallel_collection", 1, 1),
    ],
)
def test_retry_only_before_execution(tmp_path, monkeypatch, reason, executed, attempts):
    history = []

    def fake(root, base, image, options):
        history.append(options.get("parallel"))
        return {
            "exit_code": 1,
            "tests": {
                "reason": reason,
                "executed": executed,
                "skipped": 0,
                "failed": executed,
                "workers": 2,
                "worker_errors": 1,
            },
            "gates": [{"gate": "testes", "status": "FALHOU"}],
        }

    monkeypatch.setattr(validation, "attempt", fake)
    report = validation.isolated(tmp_path, "HEAD", "kit:demo", {"parallel": True})
    assert len(history) == attempts and report["exit_code"] == 1
    if attempts == 2:
        assert history == [True, False] and len(report["attempts"]) == 2


def test_plan_discovery_and_isolation(tmp_path, monkeypatch):
    from kit_local import plans

    monkeypatch.setenv("KIT_HOME", str(tmp_path / "kit"))
    folder = tmp_path / "repo"
    ci = folder / ".github/workflows"
    ci.mkdir(parents=True)
    f = ci / "ci.yml"
    f.write_text("""jobs:
  gates:
    services:
      db:
        image: postgres:17-alpine
    env:
      BANCO_URL_TESTE: postgresql+psycopg2://user:topsecret@db:5432/example
      BLOB_URL_TESTE: UseDevelopmentStorage=true
    steps:
      - uses: LucioFlavioRosa/kit_engfenharia/gates@v2
      - run: echo 'never run'
""")
    (folder / "quality-gates.toml").write_text("[test_evidence]\nmin_tests=22\n")
    roots = {"api": folder}
    generated = plans.generate(roots)
    data = generated["projects"]["api"]
    assert (
        data["services"] == ["postgres", "azurite"]
        and data["driver"] == "postgresql+psycopg2"
    )
    assert data["min_tests"] == 22 and "topsecret" not in json.dumps(generated)
    assert plans.inspect_ci(folder)["version_status"] == "floating"
    assert plans.restore("client", roots) is None
    plans.save("client", roots, generated)
    assert plans.restore("client", roots) == generated
    assert plans.restore("other", roots) is None
    f.write_text("jobs: {}")
    with pytest.raises(Blocked):
        plans.restore("client", roots)


def test_playwright_address(monkeypatch, tmp_path):
    row = {
        "project": "ui",
        "service": "web",
        "port": 80,
        "url_env": "E2E_URL",
        "dependencies": [{"service": "api", "port": 8080, "url_env": "API_BASE_URL"}],
    }
    roots = {"ui": tmp_path}
    probes.validate({"browser": row}, roots)
    services = {"web": {"state": "running", "ports": {"80": "8001"}}}
    assert probes.browser(row, services, roots)["status"] == "missing_service"
    services["api"] = {"state": "healthy", "ports": {"8080": "8201"}}
    urls = probes.browser_urls(row, services)
    assert urls["E2E_URL"] == "http://127.0.0.1:8001"
    assert urls["API_BASE_URL"] == "http://127.0.0.1:8201"
    for key in [
        "PATH",
        "HTTP_PROXY",
        "DATABASE_URL",
        "TOKEN_URL",
        "NODE_OPTIONS",
        "BASE_URL",
    ]:
        with pytest.raises(Blocked):
            probes.validate({"browser": {**row, "url_env": key}}, roots)


def test_no_arbitrary_build(tmp_path):
    from kit_local import images

    (tmp_path / "requirements-dev.txt").write_text("file:///home/private")
    with pytest.raises(Blocked):
        images.inputs(tmp_path, "python")
    with pytest.raises(Blocked):
        integration.policy({"build": "custom"})
    with pytest.raises(Blocked):
        integration.policy({"build": "base", "image": "kit:test"})


def test_ci_drift_and_missing(tmp_path):
    from kit_local import plans
    from quality_gates import VERSION

    assert plans.inspect_ci(tmp_path)["version_status"] == "unknown"
    file = tmp_path / "azure-pipelines.yml"
    file.write_text("steps:\n  - script: pip install quality-gates==2.1.0\n")
    assert plans.inspect_ci(tmp_path)["version_status"] == "different"
    file.write_text("steps:\n  - script: pip install quality-gates==" + VERSION + "\n")
    assert plans.inspect_ci(tmp_path)["version_status"] == "same"


def test_invalid_auto_plan(tmp_path):
    from kit_local import plans

    file = tmp_path / "azure-pipelines.yml"
    file.write_text("steps: [")
    with pytest.raises(Blocked):
        plans.generate({"api": tmp_path})


def test_restore_only_with_approved_client(env, monkeypatch):
    from kit_local import cli, projects, plans, preparation

    roots = projects.verified(env)
    root = roots["api"]
    (root / "azure-pipelines.yml").write_text(
        "services:\n  postgres:\n    image: postgres:17-alpine\n"
    )
    (root / "quality-gates.toml").write_text("[test_evidence]\nmin_tests = 19\n")
    args = cli.parse(["prepare", "--auto-plan", "--build-images", "--client", "loja"])
    plan = preparation.checks(args, roots, "docker")
    assert plan["projects"]["api"] == {
        "services": ["postgres"],
        "build": "base",
        "min_tests": 19,
    }
    assert plans.restore("loja", roots) is None
    args.apply = args.trust = True
    preparation.remember_plan(args, env, roots, plan, {})
    assert plans.restore("loja", roots) == plan
    monkeypatch.setattr(cli.manager, "compatible", lambda *a: None)
    request = cli.parse(["gates", "--client", "loja"])
    assert cli.local_command(request, env)["options"] == plan["projects"]["api"]
    request.host = True
    with pytest.raises(Blocked):
        cli.local_command(request, env)


def test_abandoned_runs_only(tmp_path, monkeypatch):
    from kit_local import resources
    from kit_local.core import write
    from types import SimpleNamespace

    monkeypatch.setenv("KIT_HOME", str(tmp_path))
    ids = ["a" * 32, "b" * 32, "c" * 32]
    for i, id_ in enumerate(ids):
        path = tmp_path / "runs" / id_
        write(path / "owner.json", {"pid": i + 1, "id": id_, "started": 1.0})
    (tmp_path / "runs" / ids[-1] / "unrelated").touch()
    monkeypatch.setattr(resources, "active", lambda pid, t: pid == 1)
    target = "d" * 64
    calls = []

    def docker(args, **kwargs):
        calls.append(args)
        if args[0] == "ps" and "kit-check-" in str(args):
            return SimpleNamespace(
                stdout=f"{target} kit-check-{ids[1]}\n" + "e" * 64 + " other\n"
            )
        return SimpleNamespace(stdout="")

    monkeypatch.setattr(resources, "docker", docker)
    assert resources.recover() == 1
    assert (tmp_path / "runs" / ids[0]).exists() and (
        tmp_path / "runs" / ids[-1] / "unrelated"
    ).exists()
    assert [c for c in calls if "rm" in c] == [
        ["container", "rm", "--force", "-v", target]
    ]
    assert resources.recover() == 0


@pytest.mark.parametrize("bad,count", [(None, 3), (1, 1), (2, 2)])
def test_steady_runs(tmp_path, monkeypatch, bad, count):
    monkeypatch.setattr(
        validation, "describe", lambda _: {"commit": "a", "dirty": False}
    )
    runs = []

    def execute():
        runs.append(1)
        fails = len(runs) == bad
        return {
            "exit_code": int(fails),
            "head_sha": "a",
            "tests": {"executed": 2, "skipped": 0, "complete": not fails},
        }

    report = validation.stability(tmp_path, 3, execute)
    assert len(runs) == count and report["stability"]["stable"] == (bad is None)


def test_image_inputs(tmp_path):
    from kit_local import images
    from pathlib import Path

    assert (
        images.RECIPE.read_bytes()
        == (Path(__file__).parents[1] / "containers/Dockerfile").read_bytes()
    )
    (tmp_path / "package.json").write_text(
        '{"scripts":{"install":"never"},"devDependencies":{"abc":"1.0.0"}}'
    )
    (tmp_path / "pnpm-lock.yaml").write_text(
        "lockfileVersion: '9.0'\nsettings:\n  excludeLinksFromLockfile: false\npackages:\n  abc@1.0.0:\n    resolution: {integrity: sha512-AAAA}\n"
    )
    files, recipe = images.inputs(tmp_path, "pnpm")
    assert "pnpm" in recipe and b"never" not in files["package.json"]
    (tmp_path / "pnpm-lock.yaml").write_text(
        "lockfileVersion: '9.0'\npackages:\n  abc:\n    resolution: {tarball: 'https://other.invalid/test'}\n"
    )
    with pytest.raises(Blocked):
        images.inputs(tmp_path, "pnpm")


def test_diagnostic_keeps_both_results():
    from kit_local import diagnostics

    rows = diagnostics.explain({"reason": "test_failures"}, "failed", [{}, {}])
    assert [r["reason"] for r in rows] == ["parallel_collection", "test_failures"]
    assert all(r["action"] and r["owner"] for r in rows)


def test_browser_skip_exact():
    report = {
        "suites": [
            {
                "specs": [
                    {"file": "x.ts", "title": "demo", "tests": [{"status": "skipped"}]}
                ]
            }
        ]
    }
    assert probes.approved_skips(report, ["x.ts:demo"], 1)
    assert not probes.approved_skips(report, ["x.ts:demo"], 2)
    assert not probes.approved_skips(report, ["x.ts:other"], 1)
