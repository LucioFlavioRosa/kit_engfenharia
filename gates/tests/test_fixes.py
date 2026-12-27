"""A correção exige um novo commit e a repetição do teste original."""

import json
import os
from unittest.mock import Mock

import pytest
from helpers import commit, make_repo, write
from quality_gates import regression as reg
from quality_gates import regression_runner as runner
from quality_gates.ai_review import AIReview, Feedback, Finding
from quality_gates.common import git
from quality_gates.fixes import checked, verify
from quality_gates.report import Report

SPEC = "Preço total. total(5) deve retornar 10."
EXAMPLE = {
    "intent": "preserve",
    "function": "total",
    "args_json": "[5]",
    "expected_json": "10",
    "requirement": SPEC,
}
FAIL = "fail:" + "d" * 64


@pytest.fixture
def change(tmp_path, monkeypatch):
    source = "def total(n):\n    return n * 2\n"
    repo = make_repo(tmp_path, {"orders.py": source})
    monkeypatch.chdir(repo)
    base = git("rev-parse", "HEAD").strip()

    def snapshot(label, code, item=None):
        write(repo, "orders.py", code)
        commit(repo, label)
        path = tmp_path / (label + ".json")
        review = AIReview(findings=(item,)) if item else None
        Report(
            base=base,
            commit=git("rev-parse", "HEAD").strip(),
            worktree_dirty=False,
            ai_review=review,
        ).write(path, 0)
        return json.loads(path.read_text())

    item = Finding(
        finding_id="A",
        category="functional",
        severity="high",
        reviewer="codex",
        evidence="5 retorna 7",
        file="orders.py",
        line=2,
        decision="confirmed",
        feedback=Feedback(addressed=True),
    )
    old = snapshot("old", source.replace("*", "+"), item)
    plan = reg.generate(old, "A", SPEC, example=EXAMPLE)
    new = snapshot("new", source + "# fixed\n")
    return old, new, plan


@pytest.mark.parametrize(
    "final,status",
    [
        (["pass"] * 3, "resolved"),
        ([FAIL] * 3, "pending"),
        (["error"] * 3, "inconclusive"),
        ([FAIL, "pass", FAIL], "inconclusive"),
    ],
)
def test_repeat(change, monkeypatch, final, status):
    old, new, plan = change
    execute = Mock(side_effect=["pass"] * 3 + [FAIL] * 3 + final)
    monkeypatch.setattr(runner, "execute", execute)
    monkeypatch.setattr(runner, "image_id", lambda _: "sha256:" + "f" * 64)
    result = verify(old, new, SPEC, [plan])
    assert (
        execute.call_count == 9
        and len({call.args[1] for call in execute.call_args_list}) == 1
    )
    assert checked(result)["A"]["status"] == status
    assert (
        result["exit_code"] == 0
        and "fix_verification" not in old
        and "fix_verification" not in new
    )
    result["head_sha"] = old["head_sha"]
    with pytest.raises(ValueError):
        checked(result)


def test_missing_plan_or_silence_is_not_proof(change):
    old, new, _ = change
    item = checked(verify(old, new, SPEC, []))["A"]
    assert item["status"] == "inconclusive" and item["declared"] is True
    repeated = {**new, "ai_review": old["ai_review"]}
    assert checked(verify(old, repeated, SPEC, []))["A"]["status"] == "pending"


def test_any_new_failure_is_not_a_fix(change, monkeypatch):
    old, new, plan = change
    monkeypatch.setattr(runner, "image_id", lambda _: "sha256:" + "b" * 64)
    monkeypatch.setattr(runner, "execute", Mock(side_effect=["pass"] * 6))
    assert checked(verify(old, new, SPEC, [plan]))["A"]["status"] == "inconclusive"


@pytest.mark.parametrize(
    "bad", ["plan", "id", "spec", "base", "same", "behind", "duplicate", "dirty"]
)
def test_invalid_input_fails_before_execution(change, monkeypatch, bad):
    old, new, plan = change
    if bad == "plan":
        plan["test"] = "untrusted"
    if bad == "id":
        plan["finding_id"] = "other"
    if bad == "spec":
        plan["spec_sha256"] = "0" * 64
    if bad == "base":
        new["base_sha"] = "0" * 40
    if bad == "same":
        new["head_sha"] = old["head_sha"]
    if bad == "behind":
        new["head_sha"] = old["base_sha"]
    if bad == "dirty":
        new["worktree_dirty"] = True
    monkeypatch.setattr(runner, "run", lambda *_: pytest.fail("entrada inválida"))
    with pytest.raises(ValueError):
        verify(old, new, SPEC, [plan] * (2 if bad == "duplicate" else 1))


def test_command_without_docker(change, monkeypatch, tmp_path):
    _old, _new, plan = change
    monkeypatch.setattr(runner, "image_id", Mock(side_effect=FileNotFoundError()))
    (tmp_path / "plan").write_text(json.dumps(plan))
    (tmp_path / "spec").write_text(SPEC)
    dest = tmp_path / "out"
    args = [
        "verify",
        str(tmp_path / "old.json"),
        str(tmp_path / "new.json"),
        "--spec",
        str(tmp_path / "spec"),
        "--plan",
        str(tmp_path / "plan"),
        "--output",
        str(dest),
    ]
    assert reg.cli(args) == 2
    item = checked(json.loads(dest.read_text()))["A"]
    assert item["status"] == "inconclusive"
    assert reg.cli(args) == 2


@pytest.mark.skipif(
    os.environ.get("KIT_DOCKER_TESTS") != "1", reason="requer imagem local"
)
def test_real_fix(change):
    old, new, plan = change
    assert checked(verify(old, new, SPEC, [plan]))["A"]["status"] == "resolved"
