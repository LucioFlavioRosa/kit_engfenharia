"""O caminho local não reduz as garantias do CI."""

import json

import pytest
from helpers import commit, make_repo, write
from quality_gates import graph_context
from quality_gates.adoption import impact


@pytest.fixture
def repo(tmp_path, monkeypatch):
    repo = make_repo(
        tmp_path,
        {
            "app/service.py": "def total(n):\n    return n + 1\n",
            "tests/test_service.py": "def test_it(): assert True",
            "quality-gates.toml": 'profile="python"\n',
            "README.md": "Documento",
        },
    )
    monkeypatch.chdir(repo)
    for key in (
        "CI",
        "TF_BUILD",
        "GITHUB_ACTIONS",
        "GITHUB_BASE_REF",
        "SYSTEM_PULLREQUEST_TARGETBRANCH",
    ):
        monkeypatch.delenv(key, raising=False)
    return repo


def preview(capsys, *opts):
    assert impact.quick(["--plan", *opts]) == 0
    return json.loads(capsys.readouterr().out)


def test_docs_only(repo, capsys):
    write(repo, "README.md", "Uma frase.")
    result = preview(capsys)
    assert result["mode"] == "static" and result["tests"] == []


@pytest.mark.parametrize(
    "item",
    [
        "quality-gates.toml",
        "app/auth.py",
        "migrations/run.py",
        "app/data.sql",
        ".github/workflows/test.yml",
        "tests/conftest.py",
        "app/new.py",
        "CODEOWNERS",
        "docs/unsafe.html",
    ],
)
def test_fallback(repo, item, capsys):
    if item == "quality-gates.toml":
        write(repo, item, 'profile="python"\n# modificado')
    else:
        write(repo, item, "change = 1")
    assert preview(capsys)["mode"] == "full"


@pytest.mark.parametrize("key", ["CI", "TF_BUILD", "GITHUB_ACTIONS"])
def test_ci_always_complete(repo, monkeypatch, capsys, key):
    write(repo, "README.md", "Texto.")
    monkeypatch.setenv(key, "true")
    assert preview(capsys)["mode"] == "full"


def test_critical_and_deleted(repo, capsys):
    write(repo, "README.md", "Texto.")
    assert preview(capsys, "--risk", "critical")["mode"] == "full"
    (repo / "app/service.py").unlink()
    assert preview(capsys)["mode"] == "full"


def test_affected_and_direct(repo, monkeypatch, capsys):
    write(repo, "app/service.py", "def total(n):\n    return n + 2\n")
    write(repo, "tests/test_b.py", "def test_second(): assert True")
    commit(repo, "mudança")
    monkeypatch.setattr(graph_context, "_ready", lambda _: True)

    def affected(cmd, *args):
        assert cmd == "affected" and "app/service.py" in args
        return {
            "changedFiles": ["app/service.py"],
            "affectedTests": ["tests/test_service.py"],
        }

    monkeypatch.setattr(graph_context, "_query", affected)
    result = preview(capsys)
    assert result["mode"] == "targeted" and result["tests"] == [
        "tests/test_b.py",
        "tests/test_service.py",
    ]
    monkeypatch.setattr(graph_context, "_ready", lambda _: False)
    assert preview(capsys)["mode"] == "full"


@pytest.mark.parametrize(
    "bad", [[], ["../test.py"], ["tests/not_found.py"], ["app/service.py"], "a"]
)
def test_never_trust_graph_paths(repo, monkeypatch, capsys, bad):
    write(repo, "app/service.py", "x = 2")
    commit(repo, "editor")
    monkeypatch.setattr(graph_context, "_ready", lambda _: True)
    monkeypatch.setattr(
        graph_context,
        "_query",
        lambda *a: {"changedFiles": ["app/service.py"], "affectedTests": bad},
    )
    assert preview(capsys)["mode"] == "full"


def test_only_test_runs_selected_file(repo, monkeypatch, capsys):
    write(repo, "tests/test_service.py", "def test_it(): assert False")
    result = preview(capsys)
    assert result["mode"] == "targeted"
    seen = []
    monkeypatch.setattr(
        impact, "run_checks", lambda base, report, skip: seen.append(skip) or 0
    )
    assert impact.quick([]) == 1
    assert seen == [["testes"]]


def test_custom_command_and_critical_lines(repo, monkeypatch, capsys):
    write(repo, "app/service.py", "def check(organization_id): return True")
    commit(repo, "change")
    monkeypatch.setattr(graph_context, "_ready", lambda _: pytest.fail("não consultar"))
    assert preview(capsys)["mode"] == "full"
    write(repo, "quality-gates.toml", 'profile="python"\ntest_command="custom"')
    commit(repo, "config")
    write(repo, "tests/test_service.py", "def test_it(): pass")
    assert preview(capsys, "--base", "HEAD")["mode"] == "full"


def test_failed_static_gate_propagates(repo, monkeypatch):
    write(repo, "README.md", "Outra frase.")
    monkeypatch.setattr(impact, "run_checks", lambda *a: 1)
    assert impact.quick([]) == 1
