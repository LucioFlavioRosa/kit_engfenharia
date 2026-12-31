"""CodeGraph é um localizador. Só trechos Git aprovados podem chegar aos CLIs."""

import json
import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest
from quality_gates import graph_context as graph
from quality_gates.cross_review import Policy, preview, run
from quality_gates.report import Report
from quality_gates.review_cli import CLI


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    def git(*args):
        return subprocess.check_output(["git", *args], text=True).strip()

    git("init", "-q")
    git("config", "user.email", "local@example.invalid")
    git("config", "user.name", "Kit")
    for f in ("src", "tests", "private"):
        Path(f).mkdir()
    Path("src/pricing.py").write_text("def total(n):\n    return n\n")
    Path("src/client.py").write_text(
        "def call():\n    return total(2)\npassword='sensitive-content'\n"
    )
    Path("src/contracts.py").write_text("class Result:\n    value: int\n")
    Path("tests/test_order.py").write_text(
        "def test_total():\n    assert total(2)==2\n"
    )
    Path("private/notes.py").write_text("NEVER_INCLUDE\n")
    try:
        Path("src/link.py").symlink_to("../private/notes.py")
    except OSError as exc:
        if getattr(exc, "winerror", None) != 1314:
            raise
        pass  # O caso de link externo é exercitado nas plataformas com permissão.
    git("add", ".")
    git("commit", "-qm", "base")
    base = git("rev-parse", "HEAD")
    Path("src/pricing.py").write_text("def total(n):\n    return n+1\n")
    git("commit", "-qam", "head")
    head = git("rev-parse", "HEAD")
    Report(base=base, commit=head, worktree_dirty=False).write(Path("in.json"), 0)
    monkeypatch.setenv("QUALITY_HISTORY", "off")
    return head


def fake(command, *args):
    if command == "status":
        return {
            "initialized": True,
            "version": "1.6.7",
            "projectPath": str(Path.cwd()),
            "pendingChanges": {"modified": 0},
            "index": {"state": "complete"},
        }
    if command == "affected":
        return {
            "affectedTests": [
                "tests/test_order.py",
                "../external.py",
                "src/link.py",
                "private/notes.py",
            ]
        }
    key = "callers" if command == "callers" else "affected"
    filename = "src/client.py" if command == "callers" else "src/contracts.py"
    return {
        "targets": [{"filePath": "src/pricing.py"}],
        key: [{"filePath": filename, "startLine": 1}],
    }


@pytest.mark.parametrize(
    "paths",
    [
        ("..",),
        ("src/../private",),
        ("/abs",),
        ("foo\\bar",),
        ("",),
        ("src", "src"),
        ("src* ",),
        True,
    ],
)
def test_paths(paths):
    with pytest.raises(ValueError):
        Policy(codegraph_paths=paths)


@pytest.mark.parametrize("limit", [False, 0, 257, 12001])
def test_budget(limit):
    with pytest.raises(ValueError):
        Policy(codegraph_bytes=limit)


def test_resolves_and_filters(repo, monkeypatch):
    monkeypatch.setattr(graph, "_query", fake)
    policy = Policy(codegraph_paths=("src", "tests"))
    plan = preview(
        Path("in.json"), "regra", author="claude", risk="critical", policy=policy
    )
    assert plan["codegraph"]["status"] == "included"
    model = Mock(return_value={"check": "ok", "findings": []})
    monkeypatch.setattr(CLI, "__call__", lambda self, *args: model(*args))
    assert (
        run(
            Path("in.json"),
            Path("out.json"),
            "regra",
            author="claude",
            risk="critical",
            policy=policy,
        )
        == 0
    )
    snippets = model.call_args.args[1]["related"]
    assert {s["kind"] for s in snippets} == {"test", "contract", "caller"}
    assert "sensitive-content" not in str(snippets) and "[REDACTED]" in str(snippets)
    assert "NEVER_INCLUDE" not in str(snippets)
    text = Path("out.json").read_text()
    assert "src/client.py" not in text and "return total(2)" not in text
    assert json.loads(text)["cross_review"]["codegraph"] == plan["codegraph"]


def test_bounds_and_pinned_revision(repo, monkeypatch):
    monkeypatch.setattr(graph, "_query", fake)
    Path("src/client.py").write_text("NEVER_INCLUDE\n")
    rows, meta = graph.load(repo, {"src/pricing.py": [2]}, ("src", "tests"), 512)
    assert "NEVER_INCLUDE" not in str(rows)
    assert len(json.dumps(rows, ensure_ascii=False).encode()) <= 512
    assert meta["status"] == "included"
    assert not graph.load("a" * 40, {"src/pricing.py": [2]}, (".",), 512)[0]


@pytest.mark.parametrize("problem", ["timeout", "missing", "stale", "mismatch"])
def test_fallback(repo, monkeypatch, problem):
    def broken(command, *args):
        if problem == "timeout":
            raise subprocess.TimeoutExpired("codegraph", 1)
        if problem == "missing":
            raise FileNotFoundError("sensitive-content")
        data = fake(command, *args)
        if problem == "stale":
            data["pendingChanges"] = {"added": 1}
        if problem == "mismatch":
            data["version"] = "0"
        return data

    monkeypatch.setattr(graph, "_query", broken)
    model = Mock(return_value={"check": "ok", "findings": []})
    monkeypatch.setattr(CLI, "__call__", lambda self, *args: model(*args))
    assert (
        run(
            Path("in.json"),
            Path("out.json"),
            "regra",
            author="claude",
            risk="critical",
            policy=Policy(codegraph_paths=("src",)),
        )
        == 0
    )
    assert "related" not in model.call_args.args[1]
    assert json.loads(Path("out.json").read_text())["cross_review"]["codegraph"][
        "status"
    ] in ("stale", "unavailable")
    assert "sensitive-content" not in Path("out.json").read_text()


def test_off_and_risk_do_not_query(repo, monkeypatch):
    monkeypatch.setattr(graph, "_query", lambda *_: pytest.fail("não consultar"))
    for risk, paths in (("light", (".",)), ("critical", ())):
        plan = preview(
            Path("in.json"),
            "regra",
            author="claude",
            risk=risk,
            policy=Policy(codegraph_paths=paths),
        )
        assert "codegraph" not in plan
