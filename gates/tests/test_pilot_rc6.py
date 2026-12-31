"""Contratos dos adaptadores e da coleta paralela."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from quality_gates import suite_evidence as proof


@pytest.mark.parametrize(
    "command",
    [
        "pnpm --dir frontend run test:coverage",
        "pnpm -C frontend test:coverage",
        "npm --prefix=frontend run test:coverage",
        "yarn --cwd frontend run test:coverage",
        "bun --cwd frontend run test:coverage",
        "bun run --cwd frontend test:coverage",
    ],
)
def test_managers(command, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CI", "true")
    folder = Path("frontend")
    folder.mkdir()
    (folder / "package.json").write_text(
        json.dumps({"scripts": {"test:coverage": "vitest run --coverage"}})
    )
    ctx = SimpleNamespace(config={"test_command": command}, tmp=tmp_path)
    assert proof.vitest(command, ctx.config)
    assert proof.policy(ctx.config)

    def gate(ctx):
        cmd = ctx.config["test_command"]
        assert " --reporter=junit " in cmd and "--maxWorkers=3" in cmd
        assert (" -- " in cmd) == command.startswith("npm ")
        return "OK", []

    obs = {}
    proof.run_suite(ctx, gate, {"capacity": 4}, obs)
    assert obs["tests"]["reason"] == "missing_report"


def test_no_unknown_runner_without_contract(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    ctx = SimpleNamespace(
        config={"test_command": "pnpm --dir frontend run test:coverage"}, tmp=tmp_path
    )
    obs = {}
    status, _ = proof.run_suite(
        ctx, lambda _: pytest.fail("executou sem evidência"), {}, obs
    )
    assert status == "FALHOU" and obs["tests"]["reason"] == "unsupported_runner"


def test_no_parent_or_wrong_script(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    Path("package.json").write_text('{"scripts":{"test":"vitest run"}}')
    assert not proof.vitest("pnpm --dir wrong test", {})
    assert not proof.vitest("npm --prefix ../ run test", {})
    assert not proof.vitest("npm --prefix . run test && echo ok", {})


@pytest.mark.parametrize("mixed", [True, False])
def test_xdist_collection_is_not_a_test(tmp_path, mixed):
    xml = tmp_path / "e.xml"
    fail = '<testcase name="broken"><failure/></testcase>' if mixed else ""
    xml.write_text(
        '<testsuite><testcase name="gw1"><error message="collection failure">Different tests were collected between gw0 and gw1. token=example</error></testcase>'
        + fail
        + "</testsuite>"
    )
    result = proof.evidence(xml, {})
    assert not result["complete"] and result["executed"] == int(mixed)
    assert result["reason"] == ("test_failures" if mixed else "parallel_collection")
    assert "example" not in json.dumps(result)


def test_skip_explanation(tmp_path):
    xml = tmp_path / "e.xml"
    xml.write_text(
        '<testsuite><testcase name="db"><skipped message="collection skipped">Skipped: Postgres indisponivel token=forbidden</skipped></testcase></testsuite>'
    )
    report = proof.evidence(xml, {})
    assert "Postgres" in report["skips"][0]["reason"]
    assert "forbidden" not in json.dumps(report)


def test_interruption_not_retried(tmp_path):
    xml = tmp_path / "e.xml"
    xml.write_text(
        '<testsuite><testcase name="gw1"><error message="worker crashed"/></testcase></testsuite>'
    )
    result = proof.evidence(xml, {})
    assert result["reason"] == "worker_interrupted" and result["executed"] == 0


def test_collection_reason_hides_path(tmp_path):
    xml = tmp_path / "e.xml"
    xml.write_text(
        """<testsuite><testcase name="test_db"><skipped message="collection skipped">('/private/dir/test_db.py', 2, 'Skipped: No database')</skipped></testcase></testsuite>"""
    )
    assert proof.evidence(xml, {})["skips"][0]["reason"] == "No database"
