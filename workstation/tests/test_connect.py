"""Os links informados na conversa bastam. Não há rede nestes testes."""

import json
from pathlib import Path

import pytest
from kit_local import cli, projects
from kit_local.core import Blocked, home

BACK = "https://github.com/time/back-capex"
FRONT = "https://github.com/time/front-capex"
ENGINE = "https://github.com/time/otimizador_capex.git"


def invoke(capsys, *args, code=0):
    assert cli.dispatch(["connect", *args, "--json"]) == code
    return json.loads(capsys.readouterr().out)


@pytest.fixture
def desktop(source, monkeypatch):
    previous = projects.ensure
    monkeypatch.setattr(Path, "home", lambda: source.parent / "Lúcio Rosa")

    def clone(dest, url, apply):
        if not apply or (dest / ".git").exists():
            return previous(dest, url, apply)
        previous(dest, str(source), True)
        projects.git(dest, "remote", "set-url", "origin", url)
        return "cloned"

    monkeypatch.setattr(projects, "ensure", clone)
    return source


def test_links_preview_clone_resume_preserving_edits(desktop, capsys):
    links = [FRONT + "/", BACK, ENGINE]
    pre = invoke(capsys, *links)
    assert pre["client"] == "capex" and len(pre["planned"]) == 3
    assert not Path(pre["root"]).exists() and not (home() / "clients.json").exists()
    result = invoke(capsys, *links, "--apply")
    assert len(result["cloned"]) == 3 and result["state"] == "parcial"
    assert not result.get("ready")
    env = projects.select("capex")
    projects.verified(env)
    folder = Path(env["root"]) / "otimizador_capex"
    edit = folder / "meu trabalho.txt"
    edit.write_text("preservar")
    resumed = invoke(capsys, ENGINE, BACK + ".git", FRONT, "--apply")
    assert len(resumed["reused"]) == 3 and not resumed["cloned"]
    assert resumed["projects"]["otimizador-capex"]["dirty"]
    assert edit.read_text() == "preservar"
    assert len(invoke(capsys, "--client", "capex", "--apply")["reused"]) == 3
    assert len(invoke(capsys, "--client", "capex", "--apply")["projects"]) == 3


def test_add_only_with_explicit_client(desktop, capsys):
    first = invoke(capsys, FRONT, BACK, "--apply")
    invoke(capsys, FRONT, BACK, ENGINE, "--apply", code=2)
    result = invoke(capsys, "--client", first["client"], ENGINE, "--apply")
    assert len(result["reused"]) == 2 and len(result["cloned"]) == 1
    assert result["root"] == first["root"]


def test_inventory_flags_compose_without_running(desktop, capsys):
    (desktop / "docker-compose.pilha.yml").write_text("services: {}")
    (desktop / "README.md").write_text("NÃO EXECUTAR")
    (desktop / "pyproject.toml").write_text("")
    projects.git(desktop, "add", ".")
    projects.git(
        desktop,
        "-c",
        "user.name=QA",
        "-c",
        "user.email=q@example.org",
        "commit",
        "-qm",
        "fixture",
    )
    data = invoke(capsys, BACK, "--apply")
    item = data["projects"]["back-capex"]
    assert (
        item["compose"] == ["docker-compose.pilha.yml"]
        and "Python" in item["languages"]
    )
    assert item["guides"] == ["README.md"] and not item["policy"]
    assert data["next"] == "inspect" and "NÃO EXECUTAR" not in json.dumps(data)
    assert not (Path(data["root"]) / "back-capex" / ".quality-kit.json").exists()


@pytest.mark.parametrize(
    "value",
    [
        "https://alice:confidencial@github.com/time/client",
        "https://github.com/time/a?token=confidencial",
        "https://github.com/time/a/blob/main/LICENSE",
        "https://github.com/time/..",
        "file:///tmp/repo",
        "https://github.com/time/NUL",
        "https://github.com/time/PRN.txt",
        "https://github.com/equipe/pasta.",
    ],
)
def test_refuse_unsafe_urls(desktop, capsys, value):
    result = invoke(capsys, value, "--apply", code=2)
    assert "confidencial" not in json.dumps(result)
    assert not projects.registry()["clients"]


def test_collision_trust_and_invalid_roots(desktop, capsys, tmp_path):
    invoke(capsys, BACK, BACK + ".git", "--apply", code=2)
    invoke(capsys, BACK, "https://github.com/outro/back-capex", "--apply", code=2)
    invoke(capsys, BACK, "--apply", "--trust", code=2)
    assert not projects.registry()["clients"]
    with pytest.raises(Blocked):
        projects.destinations(
            {
                "root": str(tmp_path),
                "folders": {"api": "../fora"},
                "repos": {"api": BACK},
            }
        )


def test_access_failure_resumes(desktop, capsys, monkeypatch):
    clone = projects.ensure

    def one(dest, url, apply):
        if "front-" in url:
            raise Blocked("Falta acesso ao front.")
        return clone(dest, url, apply)

    monkeypatch.setattr(projects, "ensure", one)
    data = invoke(capsys, BACK, FRONT, "--apply", code=2)
    assert data["blocked"] == ["front-capex"]
    monkeypatch.setattr(projects, "ensure", clone)
    retry = invoke(capsys, "--client", "capex", "--apply")
    assert retry["reused"] == ["back-capex"] and retry["cloned"] == ["front-capex"]


def test_local_profile_for_three_repos_without_touching_git(desktop, capsys, tmp_path):
    invoke(capsys, BACK, FRONT, ENGINE, "--apply")
    profile = tmp_path / "perfil.toml"
    from kit_local import maintenance, stack

    env = projects.select("capex")
    roots = projects.verified(env)
    for i, (key, root) in enumerate(roots.items()):
        profile.write_text(
            f'[kit]\nlanguage="python"\nsource="app"\n[services.s{i}]\nimage="python:3.12-slim"\ntest=["python","-m","pytest"]\n'
        )
        args = [
            "profile",
            "--client",
            "capex",
            "--project",
            key,
            "--input",
            str(profile),
            "--json",
        ]
        assert cli.dispatch(args) == 0
        assert not maintenance.policy(root)
        assert cli.dispatch([*args, "--apply"]) == 0
        assert not (root / "kit.toml").exists()
        assert not projects.describe(root)["dirty"]
        assert maintenance.policy(root)["kit"]["language"] == "python"
    capsys.readouterr()
    data = invoke(capsys, "--client", "capex", "--apply")
    assert data["next"] == "prepare"
    assert all(p["profile"] == "local" for p in data["projects"].values())
    assert len(stack.plan(env).meta) == 3
    profile.write_text('[kit]\nmode="native"')
    assert cli.dispatch([*args, "--apply"]) == 2
    (root / "kit.toml").write_text('[kit]\nsource="src"')
    assert maintenance.policy(root)["kit"] == {"source": "src"}
    assert cli.dispatch([*args, "--apply"]) == 2


def test_profile_rejects_unapproved_inputs(desktop, capsys, tmp_path):
    invoke(capsys, BACK, "--client", "loja", "--apply")
    profile = tmp_path / "perfil.toml"
    for body in (
        '[kit]\nci="github"\nref="v1"',
        '[services.web]\nenvironment={SECRET="example"}',
        "[services.web]\nprivileged=true",
        '[kit]\nbranch="main"',
        "[bad]",
    ):
        profile.write_text(body)
        assert (
            cli.dispatch(
                [
                    "profile",
                    "--client",
                    "loja",
                    "--project",
                    "back-capex",
                    "--input",
                    str(profile),
                    "--apply",
                    "--json",
                ]
            )
            == 2
        )
        assert "example" not in capsys.readouterr().out
