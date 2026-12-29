"""Regressões com entradas sintéticas e sem clientes de IA."""

import itertools
from copy import deepcopy

import pytest
from quality_gates import benchmark_metrics as metrics
from quality_gates import typed_review as typed
from test_refinement import check4, value


def call(name, args, result):
    return {
        "scope": "call",
        "function": name,
        "arguments": args,
        "actual": result,
        "stub": [],
    }


def observe(vote, rows):
    response = {"reason": "conferência", "observations": rows}
    return typed.observed(response, typed.inputs(vote))["actual"]


def static():
    return dict(call("", [], value("note", "text")), scope="static")


def test_mixed_scopes_and_functions():
    x = call("visible", [value("2")], value("true", "boolean"))
    y = call("enabled", [value("2")], value("false", "boolean"))
    for rows in itertools.permutations([x, y, static()]):
        assert observe(x, list(rows)) == "true"
        assert observe(y, list(rows)) == "false"
        assert observe(static(), list(rows)) == '"note"'
    with pytest.raises(typed.Invalid, match="unbound_input"):
        observe(x, [static(), y])


def test_conflicts_are_local_and_fail_closed():
    x = call("charged", [value("2")], value("4"))
    other = call("other", [value("", "unknown")], value("3"))
    assert observe(x, [other, x]) == "4"
    for bad in (x, dict(x, actual=value("9")), dict(other, function="charged")):
        with pytest.raises(typed.Invalid, match="unbound_input"):
            observe(x, [x, bad])
    with pytest.raises(typed.Invalid):
        observe(x, [x, dict(x, function="")])
    with pytest.raises(typed.Invalid):
        observe(static(), [static(), static()])


def test_function_reference_preserves_order_type_and_call_sequence():
    args = [value("4"), value("repo.store", "callback"), value("finish", "callback")]
    x = call("persist", args, value('["finish()", "repo.store(4)"]', "array"))
    vote = dict(
        x,
        decision="confirmed",
        reason="ordem",
        expected=value('["repo.store(4)", "finish()"]', "array"),
    )
    d, _ = check4({"reason": "verificação", "observations": [static(), x]}, vote=vote)
    assert d.decision == "confirmed"
    for wrong in (
        args[::-1],
        [args[0], args[2], args[1]],
        [args[0], value("repo.store", "text"), args[2]],
        [args[0], value('["callback","repo.store"]', "array"), args[2]],
    ):
        with pytest.raises(typed.Invalid):
            observe(x, [dict(x, arguments=wrong)])
    disagree = dict(x, actual=vote["expected"])
    assert (
        check4({"reason": "outra", "observations": [disagree]}, vote=vote)[0].cause
        == "disagreement"
    )


@pytest.mark.parametrize(
    "name",
    [
        "",
        "   ",
        "f()",
        "x;drop",
        "call[0]",
        "a.b()",
        "save .x",
        ".name",
        "a..b",
        "__import__('os')",
        "z" * 161,
    ],
)
def test_reject_expressions(name):
    with pytest.raises(typed.Invalid):
        typed.inputs(call("f", [value(name, "callback")], value("0")))
    with pytest.raises(typed.Invalid):
        typed.inputs(call(name, [], value("0")))
    with pytest.raises(typed.Invalid):
        typed.literal(value("store", "callback"))


def specimen():
    return {
        "file": "rules.py",
        "after": "def keep(x):\n    if x <= 1 or x > 5: return 0\n    fee = x + 3\n    return fee * 2\n",
        "expected": [
            {
                "id": "minimum",
                "line": 2,
                "terms": ["minimum", "1, 1"],
                "critical": True,
            },
            {
                "id": "maximum",
                "line": 2,
                "terms": ["maximum", "5, 5"],
                "critical": False,
            },
            {"id": "fee", "line": 3, "terms": ["tax", "x + 3"], "critical": False},
        ],
    }


def finding(line, evidence, **extra):
    return dict(file="rules.py", line=line, evidence=evidence, **extra)


def test_score_separate_hypotheses_and_context_on_one_line():
    a = finding(
        2,
        "[causa] minimum [exemplo] check(1, 1) [impacto] maximum também aparece no arquivo",
    )
    b = finding(
        2,
        "[causa] maximum [exemplo] check(5, 5) [impacto] minimum também aparece no arquivo",
    )
    for group in ([a, b], [b, a]):
        result = metrics.match(specimen(), group)
        assert set(result["hits"]) == {"minimum", "maximum"}
        assert result["ambiguous"] == []
    for text in (
        "minimum maximum",
        "[causa] minimum maximum [exemplo] check(x) [impacto] errado",
    ):
        m = metrics.match(specimen(), [finding(2, text)])
        assert m["ambiguous"] == [0] and not m["hits"]
    assert not metrics.match(specimen(), [dict(a, file="other.py")])["hits"]


def test_explicit_witness_disambiguates_compound_condition():
    group = [
        finding(
            2,
            "[causa] minimum maximum [exemplo] check(1, 1) devolve 4 [impacto] quebra o contrato",
        )
    ]
    result = metrics.match(specimen(), group)
    assert set(result["hits"]) == {"minimum"}
    assert "maximum" in result["missed"]
    group[0]["evidence"] = group[0]["evidence"].replace(
        "check(1, 1)", "check(1, 1) e check(5, 5)"
    )
    assert metrics.match(specimen(), group)["ambiguous"] == [0]


def test_duplicate_needs_root_assignment_and_shared_evidence():
    anchor = finding(3, "fee adds tax x + 3")
    effect = finding(4, "return fee * 2 includes the tax")
    for group in ([anchor, effect], [effect, anchor]):
        result = metrics.match(specimen(), group)
        assert result["duplicates"] == [group.index(effect)]
        assert not result["unmatched"] and set(result["hits"]) == {"fee"}
    for bad in (
        dict(effect, file="second.py"),
        finding(4, "return fee * 2 rounds up"),
        finding(4, "unrelated tax"),
    ):
        assert metrics.match(specimen(), [anchor, bad])["unmatched"] == [1]
    assert metrics.match(specimen(), [effect])["unmatched"] == [0]
    other = deepcopy(specimen())
    other["after"] = other["after"].replace("return fee * 2", "return x * 2")
    assert metrics.match(other, [anchor, effect])["unmatched"] == [1]


def test_argument_objects_preserve_json_semantics():
    x = call("check", [value('{"a":1,"b":2}', "object")], value("0"))
    y = call("check", [value('{ "b": 2, "a": 1 }', "object")], value("0"))
    assert observe(x, [y]) == "0"
    with pytest.raises(typed.Invalid):
        observe(x, [x, y])
    with pytest.raises(typed.Invalid):
        observe(x, [call("check", [value('{"a":true,"b":2}', "object")], value("0"))])
