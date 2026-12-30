"""Regressões do piloto de atualização RC2 → RC3. Somente projetos fictícios."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from kit_local import cli, existing, preparation, probes, projects
from kit_local.core import Blocked

URL = "https://" + "user:pass@host"
COMMENT = "/**\n * Recusa \x60" + URL + "\x60.\n */"
EXPRESSION = "const n = 2\n * \x60" + URL + "\x60.length;"


@pytest.mark.parametrize("where", ["index", "worktree"])
def test_js_expression_is_not_a_comment_in_either_revision(env, where):
    root = Path(env["root"]) / "api"
    path = root / "app/code.js"
    path.write_text(EXPRESSION if where == "index" else COMMENT)
    projects.git(root, "add", "app/code.js")
    path.write_text(COMMENT if where == "index" else EXPRESSION)
    with pytest.raises(Blocked) as failure:
        projects.check_credentials(root)
    assert [f["location"] for f in failure.value.findings] == [where]
    assert URL not in str(failure.value)


@pytest.mark.parametrize(
    "content",
    [
        " * \x60" + URL + "\x60",
        "/* fechou */ const texto = \x60" + URL + "\x60;",
        "/**\n * \x60legenda\x60 " + URL + "\n */",
        "/**\n * \x60" + URL + "\n */",
        "const s = \x60\n/**\n * \x60" + URL + "\x60\n */",
        "/*\n * \x60" + URL + "\x60",
    ],
)
def test_unproven_comment_stays_blocked(env, content):
    root = Path(env["root"]) / "api"
    (root / "app/links.ts").write_text(content)
    projects.git(root, "add", "app/links.ts")
    with pytest.raises(Blocked):
        projects.check_credentials(root)


def test_comment_after_quoted_markers(env):
    root = Path(env["root"]) / "api"
    (root / "app/links.ts").write_text("const s = '/*'; // */\n" + COMMENT)
    projects.git(root, "add", "app/links.ts")
    assert projects.check_credentials(root) == {"examples": 1}


@pytest.fixture
def layout(tmp_path):
    repo = tmp_path / "app"
    folder = tmp_path / "ambiente-local"
    repo.mkdir()
    (repo / "Dockerfile").write_text("FROM scratch\n")
    folder.mkdir()
    path = folder / "pilha.yaml"
    path.write_text("services:\n  web:\n    build: ../app\n")
    return {"app": repo}, folder, path


@pytest.mark.parametrize(
    "build",
    [
        "target: '\x24{STAGE}'",
        "args: {X: '\x24VALUE'}",
        "args: ['X=\x24{VALUE}']",
        "args: {'\x24{KEY}': 'fixed'}",
        "args: ['UNSET']",
        "args: {X: null}",
        "args: {X: ['nested']}",
        "target: ['bad']",
        "args: ['X=\x24\x24HOME']",
    ],
)
def test_no_variable_or_implicit_environment_in_build(layout, build):
    roots, _, path = layout
    path.write_text(
        "services:\n  web:\n    build:\n      context: ../app\n      " + build + "\n"
    )
    with pytest.raises(Blocked):
        existing.local_services([path], roots)


@pytest.mark.parametrize(
    "build", ["args: {X: 'demo', COUNT: 2}", "args: ['X=a=b']", "target: runner"]
)
def test_literal_settings_are_allowed(layout, build):
    roots, _, path = layout
    path.write_text(
        "services:\n  web:\n    build:\n      context: ../app\n      " + build + "\n"
    )
    assert existing.local_services([path], roots) == {"web"}


@pytest.mark.parametrize(
    "build",
    [
        "../app/ausente",
        "../app/Dockerfile",
        "{context: ../app, dockerfile: Ausente}",
        "{context: ../app, dockerfile: .}",
    ],
)
def test_missing_inputs(layout, build):
    roots, _, path = layout
    path.write_text("services:\n  web:\n    build: " + build + "\n")
    with pytest.raises(Blocked):
        existing.local_services([path], roots)


@pytest.mark.parametrize("name", ["pilha.yaml", "servicos.YML", "local-dev.yml"])
def test_auto_discovers_by_label_without_conventional_name(layout, monkeypatch, name):
    roots, folder, path = layout
    path.rename(folder / name)
    monkeypatch.setattr(
        existing, "docker", lambda *a: SimpleNamespace(stdout=f"loja|{folder}\n")
    )
    assert preparation.active_stacks(roots, local=folder, applying=True) == ["loja"]


def test_config_changed_prevents_green_but_retains_availability(
    env, monkeypatch, tmp_path, capsys
):
    service = {
        "state": "healthy",
        "ports": {"80": "9001"},
        "addresses": [],
        "drift": "ports",
        "id": "b" * 64,
    }
    monkeypatch.setattr(preparation, "discover", lambda *a: ("loja", {"web": service}))
    monkeypatch.setattr(cli, "diagnostic", lambda env: {"issues": [], "warnings": []})
    monkeypatch.setattr(probes, "request", lambda *a: (200, "text/html"))
    monkeypatch.setattr(
        preparation,
        "gates",
        lambda *a: pytest.fail("não executar gates em configuração divergente"),
    )
    file = tmp_path / "checks.json"
    file.write_text(
        json.dumps(
            {"endpoints": [{"service": "web", "port": 80, "path": "/"}], "gates": True}
        )
    )
    assert (
        cli.dispatch(
            [
                "prepare",
                "--existing",
                "--no-index",
                "--input",
                str(file),
                "--apply",
                "--trust",
                "--json",
            ]
        )
        == 2
    )
    data = json.loads(capsys.readouterr().out)
    assert data["readiness"]["application_available"]
    assert not data["readiness"]["verified"] and data["reason"] == "compose_drift"
    assert "web" in data["message"] and "b" * 64 not in data["message"]


@pytest.mark.parametrize(
    "overrides, expected",
    [
        ({}, True),
        ({"published": "8181"}, True),
        ({"published": 8181}, True),
        ({"published": "8111"}, False),
        ({"target": 81}, False),
        ({"host_ip": "0.0.0.0"}, False),
        ({"protocol": "udp"}, False),
        ({"host_ip": None}, False),
    ],
)
def test_compare_dynamic_and_fixed_ports(overrides, expected):
    from kit_local import compose_check

    row = {"target": 80, "host_ip": "127.0.0.1", **overrides}
    assert compose_check.ports_match([row], {"80": "8181"}) == expected
    assert not compose_check.ports_match([row, row], {"80": "8181"})
    assert not compose_check.ports_match([row], {})


@pytest.mark.parametrize(
    "key,value,reason",
    [
        ("image", "img:old", "image"),
        ("command", ["echo"], "command"),
        ("entrypoint", ["other"], "entrypoint"),
        ("ports", [{"target": 81, "host_ip": "127.0.0.1"}], "ports"),
        ("image", "img:demo", None),
    ],
)
def test_compose_must_match_live_container(layout, key, value, reason):
    from kit_local import compose_check

    _, _, path = layout
    data = {
        "Created": "2099-03-05T03:00:00.123456789Z",
        "Config": {"Image": "img:demo", "Entrypoint": ["start"], "Cmd": ["run"]},
    }
    assert compose_check.divergence({key: value}, data, {"ports": {}}, [path]) == reason


@pytest.mark.parametrize(
    "stamp,status",
    [
        (None, "unconfirmed"),
        ("not-date", "unconfirmed"),
        ("2001-01-01T00:00:00Z", "newer_file"),
    ],
)
def test_creation_evidence_required(layout, stamp, status):
    from kit_local import compose_check

    _, _, path = layout
    assert (
        compose_check.divergence(
            {}, {"Created": stamp, "Config": {}}, {"ports": {}}, [path]
        )
        == status
    )


def test_invalid_compose_does_not_show_values(layout, monkeypatch):
    from kit_local import compose_check

    _, _, path = layout

    def stub(cmd, **kwargs):
        assert cmd[-3:] == ["config", "--format", "json"]
        return SimpleNamespace(stdout="private-value")

    monkeypatch.setattr(compose_check, "docker", stub)
    with pytest.raises(Blocked) as failure:
        compose_check.normalized("loja", [path])
    assert "private-value" not in str(failure.value)


def test_drift_while_tests_run(env, monkeypatch, capsys, tmp_path):
    base = {"state": "healthy", "ports": {"80": "8100"}, "addresses": []}
    snapshots = iter([("loja", {"web": dict(base, id=c * 64)}) for c in ("a", "b")])
    monkeypatch.setattr(preparation, "discover", lambda *a: next(snapshots))
    monkeypatch.setattr(cli, "diagnostic", lambda env: {"issues": [], "warnings": []})
    monkeypatch.setattr(probes, "request", lambda *a: (200, "text/html"))
    monkeypatch.setattr(
        preparation,
        "gates",
        lambda *a: {"api": {"status": "passed", "tests": "passed"}},
    )
    file = tmp_path / "checks.json"
    file.write_text(
        json.dumps(
            {"endpoints": [{"service": "web", "port": 80, "path": "/"}], "gates": True}
        )
    )
    assert (
        cli.dispatch(
            [
                "prepare",
                "--existing",
                "--no-index",
                "--input",
                str(file),
                "--apply",
                "--trust",
                "--json",
            ]
        )
        == 2
    )
    data = json.loads(capsys.readouterr().out)
    assert not data["ready"] and data["reason"] == "compose_drift"
