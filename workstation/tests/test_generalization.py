"""Matriz RC8. Cenários de descoberta não são provas de integração."""

import importlib.util
from pathlib import Path

import pytest
from kit_local import cli, discovery, projects, qualification, sandbox
from kit_local.core import Blocked


@pytest.mark.parametrize(
    ("files", "expected"),
    [
        ({"requirements.txt": "pytest==8.3.0"}, "library"),
        ({"package.json": '{"scripts":{"test":"vitest run"}}'}, "node"),
        (
            {
                "package.json": '{"dependencies":{"react":"19"}}',
                "package-lock.json": "{}",
            },
            "web",
        ),
        (
            {"package.json": '{"dependencies":{"react":"19"}}', "pnpm-lock.yaml": "{}"},
            "web",
        ),
        ({"a/b/package.json": '{"dependencies":{"vite":"6"}}'}, "web"),
        ({"services/a/package.json": "{}", "services/b/package.json": "{}"}, "unknown"),
        (
            {
                "main.py": "from fastapi import FastAPI",
                "requirements.txt": "",
                "compose.yml": "services: {db: {image: 'postgres:17-alpine'}}",
            },
            "api",
        ),
        (
            {
                "main.py": "from fastapi import FastAPI",
                "compose.yml": "services: {bus: {image: 'redis:7'}}",
            },
            "api",
        ),
        (
            {
                "Dockerfile": "CMD uvicorn main:app",
                "main.py": "",
                "compose.yaml": "services: {api: {build: .}}",
            },
            "api",
        ),
        (
            {
                "compose.yaml": "services: {db: {image: 'postgres:17-alpine', container_name: aba}}"
            },
            "unknown",
        ),
        ({"worker.py": "", "requirements.txt": ""}, "worker"),
        (
            {
                "main.py": "raise RuntimeError('não executar')",
                "requirements-prod.txt": "",
            },
            "job",
        ),
        ({"pyproject.toml": "[project]", "README.md": "exit 1"}, "library"),
        ({"kit.dependencies.toml": '[requires.sibling]\ncommit="abc"'}, "unknown"),
        ({"compose.yaml": "services: {api: {network_mode: host}}"}, "unknown"),
        (
            {"compose.yml": "services: {db: {privileged: true}}", "package.json": "{}"},
            "node",
        ),
    ],
)
def test_matrix(tmp_path, files, expected):
    for name, content in files.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    report = discovery.inspect({"example": tmp_path})
    row = report["components"]["example"]
    assert row["role"] == expected
    if "a/b/package.json" in files:
        assert row["directory"] == "a/b"
    if "services/b/package.json" in files:
        assert len(row["applications"]) == 2 and report["blockers"]
    if expected == "job":
        assert row["lifecycle"] == "on_demand"
    if "kit.dependencies.toml" in files:
        assert report["blockers"][0]["code"] == "contract.missing"
    if "network_mode" in str(files):
        assert any(x["code"] == "compose.unsafe" for x in report["blockers"])
    if "privileged" in str(files):
        assert len(report["blockers"]) >= 2
    if "redis:7" in str(files):
        assert row["services"]["bus"]["role"] == "redis"
    if "postgres" in str(files):
        assert row["services"]["db"]["role"] == "postgres"


def test_cycles(tmp_path):
    roots = {k: tmp_path / k for k in "ab"}
    for key, other in (("a", "b"), ("b", "a")):
        roots[key].mkdir()
        (roots[key] / "kit.dependencies.toml").write_text(
            f'[requires.{other}]\nfiles=["missing.sql"]'
        )
    report = discovery.inspect(roots)
    assert not report["order"]
    assert {item["code"] for item in report["blockers"]} == {
        "contract.file",
        "dependency.cycle",
    }


def test_script_order_and_links(tmp_path):
    (tmp_path / "compose.yml").write_text(
        "services:\n  db:\n    image: postgres:17-alpine\n    volumes: ['./sql:/docker-entrypoint-initdb.d:ro']\n"
    )
    sql = tmp_path / "sql"
    sql.mkdir()
    for f in ("03_c", "01_b", "01_a"):
        (sql / (f + ".sql")).write_text("select 1;")
    row = discovery.inspect({"x": tmp_path})["components"]["x"]
    assert row["sequence_gaps"] == [2] and row["shared_numbers"] == [1]
    assert row["migrations"] == ["sql/01_a.sql", "sql/01_b.sql", "sql/03_c.sql"]


def test_w04_progressive(tmp_path, monkeypatch):
    for k in ["a", "b"]:
        (tmp_path / k / ".git").mkdir(parents=True)
    (tmp_path / "a" / "requirements.txt").write_text("pytest==8.3.0")
    monkeypatch.setattr(
        projects, "describe", lambda root: {"commit": "c", "dirty": False}
    )
    monkeypatch.setattr(projects, "check_credentials", lambda root: None)
    monkeypatch.setattr(qualification.resources, "measure", lambda *a: {"cpu_limit": 2})
    monkeypatch.setattr(qualification.sandbox, "architecture", lambda *a: "linux/arm64")
    monkeypatch.setattr(qualification, "build", lambda *a: "allowed")
    monkeypatch.setattr(qualification, "execute", lambda *a: {"status": "passed"})
    monkeypatch.setattr(
        qualification, "docker", lambda *a, **kw: type("Reply", (), {"stdout": ""})()
    )
    args = cli.parse(
        [
            "qualify",
            "--repo",
            f"a={tmp_path / 'a'}",
            "--repo",
            f"b={tmp_path / 'b'}",
            "--json",
        ]
    )
    preview = qualification.run(args)
    assert not preview["viable"] and not preview["verified"]
    args.apply = args.trust = True
    result = qualification.run(args)
    assert result["projects"]["a"]["status"] == "passed"
    assert result["projects"]["b"]["status"] == "blocked"
    assert not result["ok"] and not result["verified"]


def test_release_and_denominator():
    spec = importlib.util.spec_from_file_location(
        "trial", Path(__file__).resolve().parents[1] / "trial.py"
    )
    trial = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(trial)
    base = {
        "eligible": True,
        "verified": False,
        "platform": "mac",
        "case": "a",
        "sha": "1" * 40,
        "caller": "cli",
        "interventions": 0,
    }
    assert trial.metrics([])["percent"] is None
    assert trial.metrics([base, {**base, "verified": True}])["percent"] == 0
    assert (
        trial.metrics([{**base, "verified": True, "interventions": 1}])["percent"] == 0
    )
    proof = {
        k: {"passed": True, "commit": base["sha"], "digest": "d" * 64}
        for k in trial.CHECKS
    }
    assert trial.decision(base["sha"], proof)["eligible_for_review"]
    assert not trial.decision("3" * 40, proof)["eligible_for_review"]
    del proof["platforms"]
    assert trial.decision(base["sha"], proof)["missing"] == ["platforms"]


def test_unsafe_service_and_missing_contract(tmp_path):
    with pytest.raises(Blocked):
        sandbox.blueprint({}, {"components": {}})
    assert not (tmp_path / "kit.toml").exists()


def test_rate_control_preserves_api_settings():
    assert sandbox.pacing(
        "LIMITE_POR_USUARIO_CAPACIDADE=120\nLIMITE_POR_USUARIO_POR_SEGUNDO=8\n"
    ) == [8, 40]
    assert sandbox.pacing("LIMITE_POR_USUARIO_POR_SEGUNDO=0") is None
    svc = sandbox.limiter("image", "test", 0, [8, 40])
    assert svc["command"][-3:] == ["api0", "8", "40"] and "environment" not in svc
    assert "ports" not in svc and "volumes" not in svc


def test_architecture(monkeypatch):
    def docker(argv):
        return type(
            "Task", (), {"stdout": "linux/amd64" if argv[0] == "image" else "aarch64"}
        )

    monkeypatch.setattr(sandbox, "docker", docker)
    with pytest.raises(Blocked, match="arquitetura"):
        sandbox.architecture("image")


def test_declared_binary_and_wrong_content_type():
    entry = {
        "responses": {"200": {"content": {"application/json": {}, "text/csv": {}}}}
    }
    assert sandbox.response_valid(entry, 200, 200, "text/csv")
    assert not sandbox.response_valid(entry, 200, 200, "text/html")
    assert not sandbox.response_valid(entry, 200, 422, "application/json")
    assert not sandbox.response_valid(
        {"responses": {"200": {"content": {"application/json": {}}}}},
        200,
        200,
        "text/csv",
    )


def test_fixture_names_do_not_read_host(tmp_path, monkeypatch):
    folder = tmp_path / "e2e"
    folder.mkdir()
    monkeypatch.setenv("E2E_DADO", "never-copy")
    (folder / "flow.spec.ts").write_text(
        "test.skip(!process.env.REPRO_BANCO); const f=process.env.E2E_DADO"
    )
    assert sandbox.fixture_contract(tmp_path) == {
        "clean_database": ["flow.spec.ts"],
        "unresolved": ["E2E_DADO"],
    }
