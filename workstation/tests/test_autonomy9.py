"""Aceite fixado antes de corrigir as decisões complementares da RC8."""

from types import SimpleNamespace

import pytest
from kit_local import discovery
from kit_local import own_stack as stack
from kit_local.core import Blocked


@pytest.mark.parametrize(
    ("code", "ready", "outcome"),
    [
        (200, True, "passed"),
        (200, False, "failed"),
        (404, True, "failed"),
        (403, True, "failed"),
        (429, True, "failed"),
        (503, True, "failed"),
    ],
)
def test_mandatory_read(code, ready, outcome):
    proof = {
        "health": {"/ready": {"status": 200, "checks": {"ready": ready}}},
        "web": {"status": 200, "media": "text/html"},
        "routes": [["/items", code, "application/json"]],
    }
    assert stack.verdict(proof, True)["status"] == outcome


def test_missing_sibling_is_never_replaced(tmp_path):
    api = tmp_path / "api"
    web = tmp_path / "site"
    api.mkdir()
    web.mkdir()
    (api / "compose.yml").write_text(
        "services: {api: {build: .}, report: {build: ../relatorios}}"
    )
    with pytest.raises(Blocked):
        stack.choose(
            {"api": api, "site": web}, {"api": {"role": "api"}, "site": {"role": "web"}}
        )


def test_indirect_dependency(tmp_path):
    (tmp_path / "compose.yml").write_text(
        'services: {db: {image: "postgres:16-alpine"}, cache: {image: "redis:7"}}'
    )
    (tmp_path / "requirements.txt").write_text("asyncpg==0.30.0")
    row = discovery.inspect({"api": tmp_path})["components"]["api"]
    assert "service.unused_by_code:cache" not in row["resolved"]


def test_partial_schema(tmp_path, monkeypatch):
    monkeypatch.setattr(
        stack.projects,
        "git",
        lambda *args: SimpleNamespace(stdout="dev/a.dump\0migrations/01_init.sql\0"),
    )
    monkeypatch.setattr(stack, "docker", lambda *a, **k: None)
    monkeypatch.setattr(
        stack,
        "sql",
        lambda *a, **k: SimpleNamespace(
            returncode=int("pg_restore" in a or "-Xq" in a)
        ),
    )
    monkeypatch.setattr(stack, "tables", lambda *a: 0)
    data = stack.schema(
        {"services": {"db": {"image": "postgres:16-alpine"}}}, "sample", tmp_path
    )
    assert data["status"] != "ready"
