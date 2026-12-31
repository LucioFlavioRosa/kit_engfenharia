"""Ensaio opt-in. Compose e PostgreSQL descartáveis, projeto fictício e gates reais."""

from __future__ import annotations

import json
import os
import shutil
from kit_local.core import workspace
import time
from pathlib import Path
from uuid import uuid4

from kit_local import existing, maintenance, preparation, projects
from kit_local.platform_check import docker

SERVER = """from http.server import HTTPServer, BaseHTTPRequestHandler
class Server(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(422 if self.path == '/query' else 200)
        self.send_header('Content-Type', 'text/html' if self.path=='/' else 'application/json')
        self.end_headers()
        self.wfile.write(b'<h1>Kit local</h1>' if self.path=='/' else b'{}')
HTTPServer(('0.0.0.0',8000), Server).serve_forever()
"""
COMPOSE = """services:
  db:
    image: postgres:17-alpine
    environment:
      POSTGRES_HOST_AUTH_METHOD: trust
    healthcheck:
      test: ["CMD", "pg_isready","-h","127.0.0.1","-U","postgres"]
      interval: 1s
      retries: 40
  web:
    image: python:3.12-slim
    command: ["python","-B","/tmp/server.py"]
    volumes: ["./server.py:/tmp/server.py:ro"]
    ports: ["127.0.0.1::8000"]
"""
SPEC = """const {test,expect}=require('@playwright/test');
test('local',async({page})=>{
  await page.goto('/');
  await expect(page.locator('h1')).toHaveText('Kit local');
});
"""


INTEGRATION = """import os
import pytest

if not os.getenv("EXIGIR_BANCO_NOS_TESTES"):
    pytest.skip("Dependências de integração indisponíveis", allow_module_level=True)


def test_storage():
    import psycopg
    from azure.storage.blob import BlobServiceClient

    with psycopg.connect(os.environ["DATABASE_URL"],connect_timeout=10) as db:
        db.execute("create table sample (n integer)")
        db.execute("insert into sample values (42)")
        assert db.execute("select n from sample").fetchone() == (42,)
    with BlobServiceClient.from_connection_string(os.environ["BLOB_URL_TESTE"],retry_total=0) as client:
        bucket=client.create_container("synthetic")
        blob=bucket.upload_blob("proof",b"kit")
        assert blob.download_blob().readall()==b"kit"
"""


def journey(base):
    from contextlib import redirect_stdout
    from io import StringIO

    from kit_local import cli

    source = base / "source"
    source.mkdir()
    os.environ["KIT_HOME"] = str(base / "state")
    os.environ["GIT_CONFIG_GLOBAL"] = os.devnull
    os.environ["GIT_CONFIG_NOSYSTEM"] = "1"
    projects.git(source, "init", "-qb", "main")
    (source / "tests").mkdir()
    (source / "app").mkdir()
    (source / "app/__init__.py").touch()
    (source / "app/domain.py").write_text("def total(n):\n    return n * 2\n")
    (source / "app/ui.py").write_text(
        "from .domain import total\n\ndef label(n):\n    return str(total(n))\n"
    )
    (source / "tests/test_x.py").write_text(
        "from app.ui import label\n\ndef test_total():\n    assert label(7) == '14'\n"
    )
    (source / "kit.toml").write_text(
        '[kit]\nlanguage="python"\nsource="app"\nforbid="app.domain:app.ui"\n'
    )
    integrated = os.getenv("KIT_INTEGRATED_COMPOSE") == "1"
    if integrated:
        (source / "Dockerfile").write_text(
            "FROM python:3.12-slim\nCOPY server.py /tmp/server.py\n"
        )
        (source / ".dockerignore").write_text("*\n!server.py\n!Dockerfile\n")
    else:
        (source / "compose.yaml").write_text(COMPOSE)
    (source / "server.py").write_text(SERVER)
    (source / ".gitignore").write_text("/node_modules/\n/test-results/\n")

    def commit(folder, title):
        projects.git(folder, "add", ".")
        projects.git(
            folder,
            "-c",
            "user.email=qa@example.invalid",
            "-c",
            "user.name=Kit",
            "commit",
            "-qm",
            title,
        )

    commit(source, "Initial")
    projects.register(
        "demo", base / "Área local", ["app=" + str(source)], apply=True, local=True
    )
    env = projects.select("demo")
    root = projects.verified(env)["app"]
    local = root.parent / "ambiente-local" if integrated else None
    file = root / "compose.yaml"
    if local:
        local.mkdir()
        file = local / "pilha.yaml"
        file.write_text(
            COMPOSE.replace("image: python:3.12-slim", "build: ../app").replace(
                '    volumes: ["./server.py:/tmp/server.py:ro"]', ""
            )
        )
    services_image = os.getenv("KIT_RC4_CLIENT_IMAGE")
    if services_image:
        (root / "tests/test_storage.py").write_text(INTEGRATION, encoding="utf-8")
    maintenance.configure(env, "app", apply=True)
    commit(root, "Configured")
    projects.git(
        root,
        "update-ref",
        "refs/remotes/origin/main",
        projects.describe(root)["commit"],
    )
    (root / "app/domain.py").write_text("def total(n):\n    return 2 * n\n")
    commit(root, "Change")
    cfg = {
        "endpoints": [
            {"service": "web", "port": 8000, "path": "/"},
            {
                "service": "web",
                "port": 8000,
                "path": "/query",
                "expect": 422,
                "json": True,
            },
            {
                "service": "web",
                "port": 8000,
                "path": "/query",
                "required_query": ["page"],
                "query": {"page": 1},
                "json": True,
            },
        ],
        "database": {"service": "db", "database": "postgres", "table": "public.items"},
        "gates": True,
    }
    modules = os.getenv("KIT_PLAYWRIGHT_MODULES")
    if modules:
        for name in ("@playwright/test", "playwright", "playwright-core"):
            shutil.copytree(Path(modules) / name, root / "node_modules" / name)
        (root / "playwright.config.js").write_text(
            "module.exports={use:{baseURL:process.env.PLAYWRIGHT_BASE_URL, channel:'chrome'}};"
        )
        (root / "demo.spec.js").write_text(SPEC)
        cfg["browser"] = {"service": "web", "port": 8000, "project": "app"}
    spec = base / "checks.json"
    spec.write_text(json.dumps(cfg))
    name = "lab-" + uuid4().hex[:14]

    def compose(*args):
        return docker(
            [
                "compose",
                "-p",
                name,
                "--project-directory",
                str(file.parent),
                "-f",
                str(file),
                *args,
            ],
            timeout=120,
        )

    def kit(*args, expected=0):
        stream = StringIO()
        with redirect_stdout(stream):
            code = cli.dispatch(["prepare", "--client", "demo", "--json", *args])
        value = json.loads(stream.getvalue())
        if code != expected:
            raise RuntimeError(
                value.get("message"), value.get("issues"), value.get("readiness")
            )
        return value

    try:
        compose("up", "-d")
        for _ in range(40):
            if (
                existing.discover({"app": root}, local=local)[1]["db"]["state"]
                == "healthy"
            ):
                break
            time.sleep(1)
        before = compose("ps", "-q").stdout.split()
        assert len(before) == 2

        def query(sql):
            return compose(
                "exec", "-T", "db", "psql", "-U", "postgres", "-qAt", "-c", sql
            ).stdout.strip()

        query("create table public.items (id int)")
        assert kit()["existing_projects"] == [name]
        args = [
            "--existing",
            "--input",
            str(spec),
            "--image",
            os.environ["KIT_TEST_IMAGE"],
        ]
        assert kit(*args)["ownership"] == "external"
        if services_image:
            partial = kit(*args, "--apply", "--trust", expected=1)
            assert not partial["ready"] and partial["indexes"] == {"app": "created"}
            missing = partial["readiness"]["gates"]["app"]["counts"]
            assert missing["reason"] == "unapproved_skips" and missing["executed"] == 1
            cfg["projects"] = {
                "app": {
                    "image": services_image,
                    "services": ["postgres", "azurite"],
                    "workers": 2,
                    "parallel": True,
                    "min_tests": 2,
                    "required_suites": ["tests.test_storage"],
                }
            }
            spec.write_text(json.dumps(cfg))
            assert kit(*args)["checks"]["projects"] == cfg["projects"]
        run = kit(*args, "--apply", "--trust")
        assert run["indexes"] == {"app": "current" if services_image else "created"}
        verified = run["readiness"]
        assert verified["gates"]["app"]["counts"]["executed"] == (
            2 if services_image else 1
        )
        assert verified["verified"] and verified["database"]["offer_seed"]
        assert query("select count(*) from public.items") == "0"
        assert [r["status"] for r in verified["endpoints"]] == [
            "passed",
            "expected_negative",
            "passed",
        ]
        if modules:
            assert verified["browser"]["status"] == "passed"
        query("insert into public.items values (1)")
        state = existing.discover({"app": root}, local=local)[1]
        assert preparation.probes.database(cfg["database"], state) == {
            "status": "populated",
            "offer_seed": False,
        }
        content = file.read_text()
        try:
            file.write_text(content.replace("::8000", "::8001"))
            drift = kit(*args, "--apply", "--trust", expected=2)
            assert (
                drift["drift"]["web"] == "ports" and not drift["readiness"]["verified"]
            )
            assert drift["readiness"]["application_available"]
            if integrated:
                file.write_text(content.replace("../app", "../app/ausente"))
                assert not kit(*args, "--apply", "--trust", expected=2)["readiness"][
                    "verified"
                ]
            file.write_text(content)
            assert not kit(*args, expected=2)["readiness"]["verified"]
            print(
                "Configuração alterada bloqueada. Contêineres preservados.", flush=True
            )
        finally:
            file.write_text(content)
        assert sorted(compose("ps", "-q").stdout.split()) == sorted(before)
        return verified
    finally:
        # Exclusivamente os recursos com o nome aleatório gerados pelo próprio ensaio.
        compose(
            "down", "-v", "--timeout", "4", *(["--rmi", "local"] if integrated else [])
        )


if __name__ == "__main__":
    if os.getenv("KIT_DOCKER_TESTS") != "1" or not os.getenv("KIT_TEST_IMAGE"):
        raise SystemExit("Confirme Docker e uma imagem de gates de teste.")
    with workspace(prefix="kit-rc3-") as tmp:
        print(json.dumps(journey(Path(tmp).resolve())))
