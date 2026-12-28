from pathlib import Path

import pytest
from kit_local import cli, maintenance, projects, stack
from kit_local.core import Blocked


def root_for(env):
    return Path(env["root"]) / "api"


def test_covered_credentials_in_index_no_contents(env):
    root = root_for(env)
    marker = "ghp_" + "example" * 4
    (root / "tracked.env").write_text("GITHUB_TOKEN=" + marker)
    projects.git(root, "add", "tracked.env")
    with pytest.raises(Blocked) as err:
        maintenance.configure(env, "api", apply=True)
    assert marker not in str(err.value) and not (root / ".quality-kit.json").exists()
    with pytest.raises(Blocked):
        stack.plan(env)
    assert (root / "tracked.env").read_text().endswith(marker)
    (root / "tracked.env").write_text("GITHUB_TOKEN=example")
    projects.git(root, "add", "tracked.env")
    maintenance.configure(env, "api", apply=True)


def test_policy_hash_on_second_clone_and_branch(env, source):
    from quality_gates.adoption.files import digest

    projects.register(
        "segundo",
        source.parent / "pasta2",
        ["api=" + str(source)],
        local=True,
        apply=True,
    )
    second = projects.select("segundo")
    policy = '[kit.hashes]\n"app/x.py"="' + digest(b"value=42") + '"\n'
    for client in (env, second):
        (root_for(client) / "kit.toml").write_text(policy)
        assert not maintenance.audit(
            root_for(client), maintenance.policy(root_for(client))["kit"]
        )
    (root_for(second) / "app/x.py").write_text("personalizacao")
    with pytest.raises(Blocked):
        maintenance.configure(second, "api", apply=True)
    assert (root_for(second) / "app/x.py").read_text() == "personalizacao"
    assert (root_for(env) / "app/x.py").read_text() == "value=42"


@pytest.mark.parametrize(
    "bad",
    [
        "validation=[]",
        'validation=["start"]',
        'tools="git"',
        'ci="private"',
        'library="false"',
        "hashes=[]",
        "language=123",
        'tools=["unavailable"]',
    ],
)
def test_reject_bad_policy_before_any_writes(env, bad):
    root = root_for(env)
    (root / "kit.toml").write_text("[kit]\n" + bad + "\n")
    with pytest.raises(Blocked):
        maintenance.configure(env, "api", apply=True)
    assert not (root / ".quality-kit.json").exists()


def test_forbid_host_review_of_outside_file(env, monkeypatch, tmp_path):
    external = tmp_path / "external"
    external.write_text("placeholder")
    args = cli.parse(["review", "--", "report.json", "--spec", str(external)])
    monkeypatch.setattr(cli, "run", lambda *a, **kw: pytest.fail("leitura externa"))
    with pytest.raises(Blocked):
        cli.local_command(args, env)


def test_json_credential_not_in_output(env, capsys):
    root = root_for(env)
    (root / "kit.toml").write_text(
        '[services.db]\nimage="postgres:17-alpine"\nenvironment={POSTGRES_PASSWORD="not-for-output"}'
    )
    assert cli.dispatch(["up", "--json"]) == 2
    assert "not-for-output" not in capsys.readouterr().out


def test_branch_mismatch_never_prevents_recovery(env):
    root = root_for(env)
    (root / "kit.toml").write_text(
        '[kit]\nbranch="expected"\n[services.api]\nimage="python:3.12-slim"'
    )
    with pytest.raises(Blocked):
        stack.plan(env)
    assert stack.plan(env, stopping=True).client == "loja"


def test_postgres_auth_method_only_in_private_synthetic_network(env):
    root = root_for(env)
    pg = '[services.db]\nimage="postgres:17-alpine"\nenvironment={POSTGRES_HOST_AUTH_METHOD="trust"}\n'
    for spec in (
        pg + "port=5432\n",
        pg.replace("postgres:17-alpine", "node:22-slim"),
        pg.replace('"trust"', '"password"'),
    ):
        (root / "kit.toml").write_text(spec)
        with pytest.raises(Blocked):
            stack.plan(env)
    (root / "kit.toml").write_text(pg)
    assert stack.plan(env).compose["services"]["db"]["ports"] == []
