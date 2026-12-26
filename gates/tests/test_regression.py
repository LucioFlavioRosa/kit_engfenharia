"""Testes do fluxo optativo. Usa apenas código sintético fixo nos testes locais."""

import json
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest
from helpers import commit, make_repo, write
from quality_gates import regression as reg
from quality_gates import regression_runner as runner
from quality_gates.ai_review import AIReview, Finding
from quality_gates.common import git
from quality_gates.report import Report

SPEC = "Dobrar o valor. price(5) deve retornar 10."
CASE = {
    "intent": "preserve",
    "function": "price",
    "args_json": "[5]",
    "expected_json": "10",
    "requirement": SPEC,
}
PASS = "pass"
FAIL = "fail:" + "a" * 64


@pytest.fixture
def project(tmp_path, monkeypatch):
    path = make_repo(tmp_path, {"cart.py": "def price(n):\n    return n * 2\n"})
    monkeypatch.chdir(path)
    base = git("rev-parse", "HEAD").strip()
    write(path, "cart.py", "def price(n):\n    return n + 2\n")
    commit(path, "change")
    item = Finding(
        finding_id="f1",
        file="cart.py",
        line=2,
        reviewer="codex",
        category="functional",
        severity="high",
        evidence="5 recebeu 7",
        decision="confirmed",
        introduced_by_change=True,
    )
    report = tmp_path / "review.json"
    Report(
        commit=git("rev-parse", "HEAD").strip(),
        base=base,
        worktree_dirty=False,
        ai_review=AIReview(findings=(item,)),
    ).write(report, 1)
    return json.loads(report.read_text())


@pytest.mark.parametrize(
    "base,head,status",
    [
        ([PASS] * 3, [FAIL] * 3, "reproduced"),
        ([PASS] * 3, [PASS] * 3, "not_reproduced"),
        ([FAIL] * 3, [PASS] * 3, "changed_as_expected"),
        ([FAIL] * 3, [FAIL] * 3, "preexisting"),
        ([PASS] * 3, [FAIL, PASS, FAIL], "unstable"),
        ([PASS, FAIL, PASS], [FAIL] * 3, "unstable"),
        ([PASS] * 3, [FAIL, "fail:" + "b" * 64, FAIL], "unstable"),
        (["error"] * 3, [FAIL] * 3, "inconclusive"),
        ([PASS] * 3, ["timeout"] * 3, "inconclusive"),
    ],
)
def test_outcomes(base, head, status):
    assert runner.verdict(base, head) == status


def test_only_committed_versions(project, monkeypatch):
    Path("cart.py").write_text("private content")
    plan = reg.generate(project, "f1", SPEC, example=CASE)
    execute = Mock(side_effect=[PASS] * 3 + [FAIL] * 3)
    monkeypatch.setattr(runner, "execute", execute)
    monkeypatch.setattr(runner, "image_id", lambda _: "sha256:" + "a" * 64)
    result = reg.check(project, plan, SPEC)
    record = result["regression"]["f1"]
    assert record["status"] == "reproduced"
    assert "regression" not in project and result["exit_code"] == 1
    assert execute.call_count == 6
    calls = execute.call_args_list
    assert len({c.args[1] for c in calls}) == 1
    assert "n * 2" in calls[0].args[0] and "n + 2" in calls[-1].args[0]
    assert Path("cart.py").read_text() == "private content"


@pytest.mark.parametrize("intent", ["intentional", "unclear"])
def test_no_test_for_changed_or_unclear_spec(project, monkeypatch, intent):
    no = Mock(side_effect=AssertionError)
    monkeypatch.setattr(runner, "execute", no)
    plan = reg.generate(project, "f1", SPEC, example=CASE | {"intent": intent})
    assert reg.check(project, plan, SPEC)["regression"]["f1"]["status"] == intent
    no.assert_not_called()


@pytest.mark.parametrize(
    "field,value",
    [
        ("function", "price()"),
        ("function", "__import__"),
        ("args_json", "{}"),
        ("expected_json", "NaN"),
        ("expected_json", '{"x":1,"x":2}'),
        ("expected_json", "1e400"),
        ("requirement", "antiga regra"),
        ("intent", "other"),
        ("args_json", "[true,]"),
        ("command", "anything"),
    ],
)
def test_invalid_proposal(project, field, value):
    with pytest.raises(ValueError):
        reg.generate(project, "f1", SPEC, example=CASE | {field: value})


@pytest.mark.parametrize(
    "change",
    [
        {"line": 1},
        {"decision": "inconclusive"},
        {"decision": "rejected"},
        {"introduced_by_change": False},
        {"file": "../cart.py"},
        {"file": "/cart.py"},
        {"file": "cart.rb"},
    ],
)
def test_reject_ineligible_before_spending(project, change):
    project["ai_review"]["findings"][0].update(change)
    model = Mock()
    with pytest.raises(ValueError):
        reg.generate(project, "f1", SPEC, client=model)
    model.assert_not_called()


def test_stale_plan(project):
    plan = reg.generate(project, "f1", SPEC, example=CASE)
    with pytest.raises(ValueError):
        reg.check(project, plan, SPEC + " alterada")
    with pytest.raises(ValueError):
        reg.check(project, plan | {"head_sha": "a" * 40}, SPEC)
    with pytest.raises(ValueError):
        reg.check(project, plan | {"test": "untrusted"}, SPEC)


def test_generated_python_artifact_is_data_only(tmp_path):
    token = "'); raise SystemExit(5); #"
    test = runner.render(".py", "price", [token], token)
    script = tmp_path / "generated.py"
    script.write_text(test)
    target = tmp_path / "subject.py"
    target.write_text("def price(n): return n")
    assert (
        subprocess.run(
            [sys.executable, "-I", str(script), str(target)], check=False, capture_output=True
        ).returncode
        == 0
    )


def test_docker_command_never_mounts_checkout():
    command = runner.command("sha256:" + "a" * 64, ".py", "kit-test")
    assert "--network=none" in command and "--read-only" in command
    assert "--cap-drop=ALL" in command and "--pull=never" in command
    assert not set(command).intersection({"--mount", "-v", "--privileged", "--env", "-e"})


@pytest.mark.skipif(os.environ.get("KIT_DOCKER_TESTS") != "1", reason="imagens locais necessárias")
@pytest.mark.parametrize("suffix", [".py", ".ts", ".js"])
def test_isolated_runtimes(suffix):
    if suffix == ".py":
        source = "def price(n): return n * 2"
    else:
        arg = "n: number" if suffix == ".ts" else "n"
        source = f"export function price({arg}) {{return n * 2}}"
    image = runner.image_id(suffix)
    script = runner.render(suffix, "price", [5], 10)
    assert runner.execute(source, script, suffix, image) == "pass"
    assert runner.execute(source.replace("*", "+"), script, suffix, image).startswith("fail:")
    assert runner.execute("invalid code !", script, suffix, image) == "error"


def test_cli_no_overwrite_or_unstable_export(project, tmp_path, monkeypatch):
    spec = tmp_path / "spec.txt"
    spec.write_text(SPEC)
    example = tmp_path / "example.json"
    example.write_text(json.dumps(CASE))
    plan = tmp_path / "plan.json"
    output = tmp_path / "proof.json"
    script = tmp_path / "test.py"
    report = tmp_path / "review.json"
    args = [str(report), "--spec", str(spec)]
    generate = ["generate", *args, "--finding", "f1", "--example", str(example), "--output", str(plan)]
    assert reg.cli(generate) == 0 and reg.cli(generate) == 2
    monkeypatch.setattr(runner, "image_id", lambda _: "sha256:" + "a" * 64)
    monkeypatch.setattr(runner, "execute", Mock(side_effect=[PASS] * 3 + [FAIL, PASS, FAIL]))
    check = ["check", *args, str(plan), "--output", str(output), "--test-output", str(script)]
    assert reg.cli(check) == 0 and not script.exists()
    assert json.loads(output.read_text())["regression"]["f1"]["status"] == "unstable"
    assert json.loads(report.read_text()) == project


def test_timeout_and_bad_protocol(monkeypatch):
    process = Mock(
        side_effect=[
            subprocess.TimeoutExpired("docker", 15),
            None,
            subprocess.CompletedProcess([], 1, b"Traceback...", b""),
        ]
    )
    monkeypatch.setattr(subprocess, "run", process)
    assert runner.execute("body", "test", ".py", "image") == "timeout"
    name = process.call_args_list[0].args[0]
    assert process.call_args_list[1].args[0] == ["docker", "rm", "-f", name[name.index("--name") + 1]]
    assert runner.execute("body", "test", ".py", "image") == "error"


def test_proof_must_match(project, monkeypatch):
    client = Mock(return_value=CASE)
    plan = reg.generate(project, "f1", SPEC, client=client)
    assert "n + 2" in client.call_args.args[1]["NEW"]
    monkeypatch.setattr(
        runner, "run", lambda *_: {"status": "reproduced", "base": [PASS] * 3, "head": [FAIL] * 3}
    )
    data = reg.check(project, plan, SPEC)
    assert reg.reproduced_ids(data) == {"f1"}
    assert not reg.reproduced_ids(data | {"head_sha": "b" * 40})
    data["regression"]["f1"]["head"][1] = PASS
    assert not reg.reproduced_ids(data)


@pytest.mark.skipif(os.environ.get("KIT_DOCKER_TESTS") != "1", reason="imagens locais necessárias")
def test_docker_git_end_to_end(project, tmp_path):
    plan = reg.generate(project, "f1", SPEC, example=CASE)
    result = reg.check(project, plan, SPEC)
    assert reg.reproduced_ids(result) == {"f1"}
    changed = "Agora somar dois. price(5) deve retornar 7."
    revised = reg.generate(
        project, "f1", changed, example=CASE | {"expected_json": "7", "requirement": changed}
    )
    assert reg.check(project, revised, changed)["regression"]["f1"]["status"] == "changed_as_expected"
