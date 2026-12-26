"""Casos controlados do revisor de lógica e do avaliador."""

import json
from unittest.mock import Mock

import pytest
from quality_gates.ai_review import read_ai_review
from quality_gates.logic_review import review, run
from quality_gates.report import Report

DIFF = """--- a/shop.py
+++ b/shop.py
@@ -1,2 +1,2 @@
 def free(total):
-    return total >= 100
+    return total > 100
"""
SPEC = "Frete grátis a partir de 100 inclusive."
BUG = {"file": "shop.py", "line": 2, "severity": "high", "evidence": "100 perdeu o frete grátis."}


def model(*items):
    return Mock(return_value={"check": "exemplo", "findings": list(items)})


@pytest.mark.parametrize(
    ("decision", "reason"),
    [
        ("confirmed", "Em 100, > retorna falso e a regra exige verdadeiro."),
        ("rejected", "A nova regra exige valor estritamente maior que 100."),
        ("inconclusive", "Falta a regra para o limite exato de 100."),
    ],
)
def test_independent_decision_preserves_candidate(decision, reason):
    spec = {"confirmed": SPEC, "rejected": "Grátis somente acima de 100.", "inconclusive": ""}[decision]
    author = model(BUG)
    judge = Mock(return_value={"expected": "True", "actual": "False", "decision": decision, "reason": reason})
    result = review(DIFF, spec, reviewer=author, judge=judge)
    (original,) = result.original.findings
    assert original.decision is None and original.evidence == BUG["evidence"]
    assert reason == result.decisions[0].judge_reason
    assert result.decisions[0].decision == decision
    assert result.decisions[0].finding_id == original.finding_id
    assert len(result.confirmed.findings) == int(decision == "confirmed")
    assert author.call_args.args[0] != judge.call_args.args[0]
    assert "return total > 100" in judge.call_args_list[0].args[1]["NEW"]
    assert result == review(DIFF, spec, reviewer=author, judge=judge)


def test_correct_change_needs_no_judge():
    judge = Mock()
    result = review(DIFF.replace("> 100", ">= 100"), SPEC, reviewer=model(), judge=judge)
    assert not result.original.findings and not result.decisions and not result.confirmed.findings
    judge.assert_not_called()


def test_no_history_or_secrets_cross_calls(monkeypatch):
    monkeypatch.setenv("SAMPLE_TOKEN", "demo_secret")
    reviewer = model(BUG, BUG | {"evidence": "demo_secret segundo caso"})
    judge = Mock(
        return_value={
            "expected": "True",
            "actual": "False",
            "decision": "inconclusive",
            "reason": "falta demo_secret",
        }
    )
    result = review(DIFF, "demo_secret", reviewer=reviewer, judge=judge)
    assert judge.call_count == 2 and len(result.decisions) == 2
    assert "segundo caso" not in str(judge.call_args_list[0])
    assert "demo_secret" not in str((reviewer.call_args, judge.call_args_list, result))


@pytest.mark.parametrize(
    "answer",
    [
        {},
        {"expected": "True", "actual": "False", "decision": "confirmed", "reason": " "},
        {"expected": "True", "actual": "False", "decision": "maybe", "reason": "?"},
        {"findings": None},
    ],
)
def test_invalid_judge_fails_closed(answer):
    with pytest.raises(ValueError):
        review(DIFF, SPEC, reviewer=model(BUG), judge=Mock(return_value=answer))


@pytest.mark.parametrize(
    "bad",
    [
        {},
        BUG | {"expected": "True", "actual": "False", "decision": "confirmed"},
        BUG | {"line": False},
        BUG | {"file": "other.py"},
        BUG | {"line": 1},
    ],
)
def test_invalid_candidate(bad):
    with pytest.raises(ValueError):
        review(DIFF, SPEC, reviewer=model(bad), judge=Mock())


def test_original_report_and_output_are_preserved(tmp_path, monkeypatch):
    path, out = tmp_path / "report.json", tmp_path / "new.json"
    Report(base="a" * 40, commit="b" * 40, worktree_dirty=False).write(path, 1)
    before = path.read_bytes()
    monkeypatch.setattr("quality_gates.logic_review._diff", lambda *_: DIFF)
    judge = Mock(
        return_value={"expected": "True", "actual": "False", "decision": "confirmed", "reason": "100 falha"}
    )
    run(path, out, SPEC, reviewer=model(BUG), judge=judge)
    data = json.loads(out.read_text())
    assert path.read_bytes() == before and data["exit_code"] == 1
    assert read_ai_review(data).findings[0].decision == "confirmed"
    assert "100 falha" in data["logic_audit"]["decisions"][0]["reason"]
    assert "decision" not in data["logic_audit"]["original"]["findings"][0]
    with pytest.raises(FileExistsError):
        run(path, out, SPEC, reviewer=model(), judge=judge)
    with pytest.raises(TimeoutError):
        run(path, tmp_path / "failed.json", SPEC, reviewer=model(BUG), judge=Mock(side_effect=TimeoutError))
    assert not (tmp_path / "failed.json").exists()


def test_committed_diff_only(tmp_path, monkeypatch):
    from helpers import commit, make_repo, write
    from quality_gates.common import git

    repo = make_repo(tmp_path, {"shop.py": "def free(total):\n    return total >= 100\n"})
    monkeypatch.chdir(repo)
    base = git("rev-parse", "HEAD").strip()
    write(repo, "shop.py", "def free(total):\n    return total > 100\n")
    commit(repo, "change")
    head = git("rev-parse", "HEAD").strip()
    write(repo, "shop.py", "unrelated working tree")
    path = tmp_path / "gates.json"
    out = tmp_path / "review.json"
    Report(base=base, commit=head, worktree_dirty=False).write(path, 0)
    reviewer = model(BUG)
    run(
        path,
        out,
        SPEC,
        reviewer=reviewer,
        judge=Mock(
            return_value={"expected": "True", "actual": "False", "decision": "rejected", "reason": "OK"}
        ),
    )
    assert "unrelated" not in str(reviewer.call_args)
    data = json.loads(out.read_text())
    assert not read_ai_review(data).findings
    assert data["logic_audit"]["decisions"][0]["decision"] == "rejected"
    assert data["head_sha"] == head and data["base_sha"] == base


@pytest.mark.parametrize(
    "fields", [{"worktree_dirty": True}, {"commit": "--stat"}, {"error": {"kind": "setup"}}]
)
def test_no_review_of_unreproducible_report(fields, tmp_path):
    path = tmp_path / "gates.json"
    opts = {"commit": "a" * 40, "base": "b" * 40, "worktree_dirty": False}
    Report(**(opts | fields)).write(path, 0)
    reviewer = model()
    with pytest.raises(ValueError):
        run(path, tmp_path / "other.json", SPEC, reviewer=reviewer, judge=Mock())
    reviewer.assert_not_called()


def test_ollama_uses_isolated_requests(monkeypatch):
    from quality_gates.logic_review import Ollama

    connect = Mock()
    response = connect.return_value.getresponse.return_value
    response.status = 200
    response.read.side_effect = [
        json.dumps({"done_reason": "stop", "message": {"content": json.dumps(item)}}).encode()
        for item in [{"check": "exemplo", "findings": [BUG]}]
        + [{"expected": "True", "actual": "False", "decision": "confirmed", "reason": "100 é o limite"}] * 2
    ]
    monkeypatch.setattr("quality_gates.logic_review.HTTPConnection", connect)
    result = review(DIFF, SPEC, reviewer=Ollama(model="first"), judge=Ollama(model="second"))
    assert len(result.confirmed.findings) == 1
    requests = [json.loads(call.args[2]) for call in connect.return_value.request.call_args_list]
    assert [r["model"] for r in requests] == ["first", "second", "second"]
    for req in requests:
        assert [m["role"] for m in req["messages"]] == ["system", "user"]
    assert "severity" not in requests[1]["messages"][1]["content"]
    assert "hypothesis" not in requests[2]["messages"][1]["content"]
    assert connect.return_value.close.call_count == 3


@pytest.mark.parametrize("expected", ["False", "?"])
def test_unsupported_confirmation(expected):
    judge = Mock(
        return_value={
            "expected": expected,
            "actual": "False",
            "decision": "confirmed",
            "reason": "A hipótese foi aceita.",
        }
    )
    result = review(DIFF, SPEC, reviewer=model(BUG), judge=judge)
    assert not result.confirmed.findings
    assert result.decisions[0].decision == "inconclusive"
    assert "A hipótese foi aceita." in result.decisions[0].judge_reason


def test_probe_disagrees():
    judge = Mock(
        side_effect=[
            {"expected": "True", "actual": "False", "decision": "confirmed", "reason": "problema"},
            {"actual": "True", "reason": "reprodução contradiz a hipótese"},
        ]
    )
    result = review(DIFF, SPEC, reviewer=model(BUG), judge=judge)
    assert result.decisions[0].decision == "inconclusive"
    assert not result.confirmed.findings


def test_missing_diff_or_malformed_response():
    with pytest.raises(ValueError):
        review("", SPEC, reviewer=model(), judge=Mock())
    with pytest.raises(ValueError):
        review(DIFF, SPEC, reviewer=Mock(return_value={}), judge=Mock())


@pytest.mark.parametrize("actual,probe,equal", [
    ("[3,4]", "[3, 4]", True),
    ('{"a":[1],"b":false}', '{"b": false,"a":[1]}', True),
    ('"false"', 'false', False),
    ('[true]', '[1]', False),
    ('[1]', '[1.0]', False),
    ('["a b"]', '["ab"]', False),
    ('[1,2]', '[2,1]', False),
    ('{"a":0,"a":1}', '{"a":1}', False),
    ('[1.00000000000000001]', '[1.0]', False),
    ('not json', 'not  json', False),
])
def test_blind_result_comparison(actual, probe, equal):
    vote = {"decision": "confirmed", "expected": "other", "actual": actual, "reason": "defeito"}
    judge = Mock(side_effect=[vote, {"actual": probe, "reason": "resultado"}])
    result = review(DIFF, SPEC, reviewer=model(BUG), judge=judge)
    assert bool(result.confirmed.findings) == equal


def test_format_alone_is_not_a_defect():
    vote = {"decision": "confirmed", "expected": "[3, 4]", "actual": "[3,4]", "reason": "espaços"}
    judge = Mock(return_value=vote)
    result = review(DIFF, SPEC, reviewer=model(BUG), judge=judge)
    assert result.decisions[0].decision == "inconclusive"
    assert judge.call_count == 1


def test_logic_duplicates_judged_once():
    judge = Mock(side_effect=[
        {"decision": "confirmed", "expected": "true", "actual": "false", "reason": "limite"},
        {"actual": "false", "reason": "limite"},
    ])
    result = review(DIFF, SPEC, reviewer=model(BUG, BUG), judge=judge)
    assert judge.call_count == 2
    assert result.decisions[1].duplicate_of == result.confirmed.findings[0].finding_id
    assert result.decisions[1].decision == "skipped"
