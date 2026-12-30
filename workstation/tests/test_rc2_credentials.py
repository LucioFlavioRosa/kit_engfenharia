"""Regressões com índice e árvore de trabalho Git reais. Somente dados sintéticos."""

import json
from pathlib import Path

import pytest
from kit_local import cli, projects
from kit_local.core import Blocked


def put(root, path, body):
    f = root / path
    f.parent.mkdir(exist_ok=True, parents=True)
    f.write_text(body, encoding="utf-8")
    projects.git(root, "add", "--", path)
    return f


@pytest.mark.parametrize(
    "path,example",
    [
        (
            "app/check.py",
            '"""Recusa um link com credenciais: ' + "https://" + 'user:pass@host"""',
        ),
        ("docs/api.md", "Amostra " + "http://" + "user:pass@host"),
        ("tests/test_api.py", "url='https://" + "u:p@host/doc'"),
        ("tests/a.py", "url='http://" + "fulano:segredo@wiki.exemplo/'"),
        ("tests/b.py", "https://" + "user:senha@wiki"),
        ("src/link.spec.ts", "it('https://" + "user:pass@exemplo.invalid')"),
        ("manual.md", "https://" + "usuario:exemplo@exemplo.invalid"),
    ],
)
def test_documented_example_keeps_preflight_open(env, path, example):
    root = Path(env["root"]) / "api"
    put(root, path, example)
    assert projects.check_credentials(root)["examples"] == 1


@pytest.mark.parametrize(
    "value",
    [
        "https://" + "user:pass@host.real.invalid",
        "https://" + "user:pass@host:8123",
        "https://" + "user:pass@host@another.invalid",
        "https://" + "user:not-example@host",
        "https://" + "u:p@host.externo",
        "https://" + "user:pass@host.evil",
        "ghp_" + "private" * 4,
        "-----BEGIN " + "PRIVATE KEY-----",
        "AKIA" + "Z" * 16,
        "HTTPS://" + "user:not-example@exemplo.invalid",
    ],
)
def test_unknown_or_mixed_alert_is_not_suppressed(env, value):
    root = Path(env["root"]) / "api"
    put(root, "tests/test_api.py", "https://" + "u:p@host " + " " + value)
    with pytest.raises(Blocked) as failure:
        projects.check_credentials(root)
    assert value not in str(failure.value)


def test_app_literal_not_accepted(env):
    root = Path(env["root"]) / "api"
    put(root, "app/api.py", 'url="https://' + 'user:pass@host"')
    with pytest.raises(Blocked):
        projects.check_credentials(root)


@pytest.mark.parametrize("where", ["index", "worktree"])
def test_stage_and_location_are_reported_without_source(env, capsys, where):
    root = Path(env["root"]) / "api"
    raw = "https://" + "user:sensitive-value@out.example.org"
    f = put(root, "docs/note.md", "line1\n" + (raw if where == "index" else "nothing"))
    f.write_text("line1\n" + ("nothing" if where == "index" else raw))
    assert cli.dispatch(["prepare", "--json"]) == 2
    output = capsys.readouterr().out
    assert all(t not in output for t in ("sensitive-value", "out.example.org", "line1"))
    r = json.loads(output)
    assert r["reason"] == "credentials"
    assert r["findings"][0] == {
        "path": "docs/note.md",
        "line": 2,
        "kind": "url",
        "location": where,
    }
    assert not (root / ".quality-kit.json").exists()
