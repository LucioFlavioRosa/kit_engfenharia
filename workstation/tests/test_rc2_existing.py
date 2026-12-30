import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from kit_local import cli, existing, preparation, probes
from kit_local.core import Blocked


def example(root):
    file = root / "compose.yaml"
    file.write_text("services: {}")
    return {
        "Config": {
            "Labels": {
                existing.WORK: str(root),
                existing.PROJECT: "loja",
                existing.SERVICE: "web",
                existing.FILES: str(file),
            },
            "Image": "app:demo",
        },
        "Id": "c" * 64,
        "HostConfig": {},
        "State": {"Running": True},
        "NetworkSettings": {
            "Ports": {"80/tcp": [{"HostIp": "127.0.0.1", "HostPort": "8181"}]}
        },
    }


@pytest.mark.parametrize(
    "bad", ["port", "host", "privileged", "socket", "file", "origin", "project", "id"]
)
def test_refuses_unsafe_or_unrelated_containers(tmp_path, bad):
    root = tmp_path / "api"
    root.mkdir()
    row = example(root)
    label = row["Config"]["Labels"]
    if bad == "port":
        row["NetworkSettings"]["Ports"]["80/tcp"][0]["HostIp"] = "0.0.0.0"
    elif bad == "host":
        row["HostConfig"]["NetworkMode"] = "host"
    elif bad == "privileged":
        row["HostConfig"]["Privileged"] = True
    elif bad == "socket":
        row["Mounts"] = [{"Source": "/var/run/docker.sock"}]
    elif bad == "file":
        label[existing.FILES] = str(tmp_path / "compose.yaml")
    elif bad == "origin":
        label[existing.WORK] = str(tmp_path)
    elif bad == "project":
        label[existing.PROJECT] = "outro"
    elif bad == "id":
        row["Id"] = "other"
    with pytest.raises(Blocked):
        existing.checked_service(row, "loja", {"api": root})


def test_ambiguous_stack_no_selection(monkeypatch):
    monkeypatch.setattr(existing, "engine", lambda: None)
    monkeypatch.setattr(existing, "candidates", lambda roots: ["loja", "outra"])
    with pytest.raises(Blocked):
        existing.discover({})
    with pytest.raises(Blocked):
        existing.discover({}, "projeto-nao-listado")


def test_detect_inspect_and_summary(env, monkeypatch, capsys, tmp_path):
    root = Path(env["root"]) / "api"
    key, service = existing.checked_service(example(root), "loja", {"api": root})
    monkeypatch.setattr(preparation, "candidates", lambda roots: ["loja"])
    monkeypatch.setattr(preparation, "discover", lambda *a: ("loja", {key: service}))
    monkeypatch.setattr(
        cli.runtime, "execute", lambda *a, **k: pytest.fail("não alterar pilha")
    )
    monkeypatch.setattr(cli, "diagnostic", lambda env: {"issues": [], "warnings": []})
    monkeypatch.setattr(probes, "request", lambda *args: (200, "text/html"))
    monkeypatch.setattr(
        preparation,
        "gates",
        lambda *a: {"api": {"status": "passed", "tests": "passed"}},
    )

    def call(*args, code=0):
        assert cli.dispatch(["prepare", "--json", *args]) == code
        data = capsys.readouterr().out
        assert "c" * 64 not in data
        return json.loads(data)

    assert call()["next"] == "inspect_existing"
    assert call("--apply", "--trust", code=2)["readiness"]["verified"] is False
    assert call("--existing")["state"] == "prévia"
    req = tmp_path / "plano.json"
    route = {"service": "web", "port": 80, "path": "/"}
    plan = {"endpoints": [route]}
    req.write_text(json.dumps(plan))
    args = ("--existing", "--input", str(req), "--apply", "--trust")
    half = call(*args, code=2)["readiness"]
    assert half["application_available"] and not half["verified"]
    assert "gates" in half["pending"]
    plan["gates"] = True
    req.write_text(json.dumps(plan))
    assert call(*args)["readiness"]["verified"]
    route["expect"] = 422
    req.write_text(json.dumps(plan))
    monkeypatch.setattr(probes, "request", lambda *a: (422, "application/json"))
    assert not call(*args, code=2)["readiness"]["application_available"]


@pytest.mark.parametrize("wrong", ["table", "user", "database"])
def test_database_no_sql_from_input(wrong):
    row = {
        "service": "db",
        "user": "tester",
        "database": "demo",
        "table": "public.items",
    }
    row[wrong] = "not valid"
    with pytest.raises(Blocked):
        probes.validate({"database": row}, {})


def test_unknown_and_unavailable_never_offer_seed(monkeypatch):
    row = {"service": "db", "database": "demo", "table": "public.items"}
    db = {"db": {"state": "healthy", "id": "b" * 64, "image": "postgres:17"}}
    for output in ("", "false", "2", "t\nf"):
        monkeypatch.setattr(
            probes,
            "docker",
            lambda *a, out=output, **k: SimpleNamespace(stdout=out, returncode=0),
        )
        assert probes.database(row, db) == {"status": "unknown", "offer_seed": False}


def test_gates_must_have_real_evidence(monkeypatch):
    monkeypatch.setattr(preparation.maintenance, "policy", lambda root: {})
    for data in (
        [],
        [{"gate": "testes", "status": "NAO_EXECUTADO"}],
        [{"gate": "testes", "status": "PASSOU"}] * 2,
    ):
        monkeypatch.setattr(
            preparation.validation,
            "isolated",
            lambda *a, d=data: {"exit_code": 0, "gates": d},
        )
        assert (
            preparation.gates({"api": "here"}, "kit:demo")["api"]["status"] == "failed"
        )


def test_result_respects_failed_check_even_with_healthy_service():
    result = {
        "ready": False,
        "ok": False,
        "required": ["test"],
        "validations": {"test": {"ok": False}},
    }
    view = preparation.summarize(result, {}, {}, {"api": {"state": "healthy"}})
    assert view["readiness"]["application_available"]
    assert not view["ready"] and view["readiness"]["required_checks"] == "failed"


@pytest.mark.parametrize(
    "state, skipped, outcome",
    [
        ("DESLIGADO", False, "passed"),
        ("FALHOU", False, "failed"),
        ("PULADO", False, "failed"),
        ("DESLIGADO", True, "failed"),
    ],
)
def test_disabled_optional_gates_are_visible_but_skipping_is_not_accepted(
    tmp_path, monkeypatch, state, skipped, outcome
):
    report = {
        "exit_code": 0,
        "gates": [
            {"gate": "testes", "status": "PASSOU"},
            {"gate": "docstring", "status": state},
        ],
        "reproduce": ["--skip"] if skipped else [],
    }
    monkeypatch.setattr(preparation.validation, "isolated", lambda *a: report)
    check = preparation.gates({"api": tmp_path}, "gates:test")["api"]
    assert check["status"] == outcome
    assert check["checks"]["docstring"] == state


def test_apply_cannot_assume_empty_docker(tmp_path, monkeypatch):
    (tmp_path / "compose.yml").touch()

    def offline(roots):
        raise Blocked("indisponível")

    monkeypatch.setattr(preparation, "candidates", offline)
    assert preparation.active_stacks({"api": tmp_path}) == []
    with pytest.raises(Blocked):
        preparation.active_stacks({"api": tmp_path}, applying=True)


@pytest.mark.parametrize(
    "body, status",
    [
        (b"not json", "invalid_json"),
        (b"0" * (1024 * 1024 + 1), "oversized_json"),
        (b"{}", "passed"),
    ],
)
def test_json_response_is_checked_locally(monkeypatch, body, status):
    class Connection:
        def request(self, method, path):
            assert method == "GET" and path == "/items"

        def getresponse(self):
            return SimpleNamespace(
                status=200,
                getheader=lambda *a: "application/json; charset=utf-8",
                read=lambda limit: body[:limit],
            )

        def close(self):
            pass

    monkeypatch.setattr(
        probes.http.client, "HTTPConnection", lambda *a, **kw: Connection()
    )
    row = {"service": "api", "port": 80, "path": "/items", "json": True}
    result = probes.endpoint(
        row, {"api": {"state": "healthy", "ports": {"80": "8010"}}}
    )
    assert result["status"] == status
