"""Regressões de decisões, pontuação e experiência local da candidata."""

import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from helpers import make_repo, write
from quality_gates import benchmark
from quality_gates import benchmark_metrics as metrics
from quality_gates import logic_review as logic
from quality_gates.adoption import doctor, impact
from quality_gates.cross_review import Policy, Tracked
from test_judge21 import DIFF, ITEM


def case():
    return {
        "id": "a",
        "category": "logic",
        "split": "holdout",
        "spec": "Testar limites.",
        "file": "x.py",
        "before": "x=1",
        "after": "x=2",
        "expected": [
            {
                "id": "min",
                "rule": "amount",
                "line": 1,
                "terms": ["minimum"],
                "critical": False,
            },
            {
                "id": "acl",
                "rule": "access",
                "line": 1,
                "terms": ["owner"],
                "critical": True,
            },
        ],
    }


def test_empty_same_line():
    assert metrics.score(case(), []) == (0, 0, 2, 1)


def test_defects_independent_of_order():
    c = case()
    f = {"file": "x.py", "line": 1, "evidence": "minimum"}
    g = dict(f, evidence="owner")
    for _ in range(2):
        benchmark.validate([c])
        assert metrics.score(c, [f, g]) == (2, 0, 0, 0)
        assert metrics.score(c, [f]) == (1, 0, 1, 1)
        result = metrics.match(c, [g, f, f, dict(g, evidence="noise")])
        assert len(result["duplicates"]) == len(result["unmatched"]) == 1
        assert sorted(result["hits"]) == ["acl", "min"]
        assert metrics.match(c, [dict(g, evidence="owner minimum")])["ambiguous"] == [0]
        c["expected"].reverse()


def test_multifile_and_invalid_spans():
    c = case()
    c["files"] = [{"file": "y.py", "before": "x=0", "after": "x=2\ny=3"}]
    c["expected"][1].update(file="y.py", end_line=2)
    benchmark.validate([c])
    f = {"file": "x.py", "line": 1, "evidence": "owner"}
    assert metrics.score(c, [f]) == (0, 1, 2, 1)
    assert metrics.score(c, [dict(f, file="y.py", line=2)]) == (1, 0, 1, 0)
    c["expected"][1].update(end_line=3)
    with pytest.raises(ValueError):
        benchmark.validate([c])


def value(raw, kind="number"):
    return {"kind": kind, "value": raw}


def observation(x, actual):
    return {
        "scope": "call",
        "function": "price",
        "stub": [],
        "arguments": [value(x)],
        "actual": value(actual),
    }


def check4(*blind, retry=False, vote=None):
    reviewer = Mock(return_value={"check": "ok", "findings": [ITEM]})
    client = Mock(
        protocol=4,
        provider="claude",
        model=None,
        observed_model=None,
        usage={},
        timeout=30,
        retry_format=retry,
        side_effect=[
            vote
            or dict(
                observation("7", "14"),
                decision="confirmed",
                expected=value("21"),
                reason="a",
            ),
            *blind,
        ],
    )
    calls = []
    d = logic.review(
        DIFF,
        "price(7)=21, price(9)=27",
        reviewer=reviewer,
        judge=Tracked(client, calls, "judge"),
    ).decisions[0]
    for call in client.call_args_list[1:]:
        assert "hypothesis" not in call.args[1] and ITEM["evidence"] not in str(
            call.args[1]
        )
    return d, calls


def test_typed_association():
    rows = [observation("7", "14"), observation("9", "18")]
    for _ in range(2):
        d, calls = check4({"reason": "ok", "observations": rows})
        assert d.decision == "confirmed" and d.probe_actual == "14"
        assert [r["role"] for r in calls] == ["judge", "probe"]
        rows.reverse()


@pytest.mark.parametrize(
    "rows,code",
    [
        ([], "missing_evidence"),
        ([observation("9", "14")], "unbound_input"),
        ([observation("7", "18"), observation("9", "14")], "disagreement"),
        ([observation("7", "14")] * 2, "unbound_input"),
        ([dict(observation("7", "14"), actual=value("14", "text"))], "disagreement"),
        ([observation("7", '"14"')], "format"),
    ],
)
def test_no_false_confirmation(rows, code):
    d, calls = check4({"reason": "ok", "observations": rows})
    assert d.decision == "inconclusive" and d.cause == code and len(calls) == 2


def test_one_retry_and_no_vote_shopping():
    empty = {"reason": "no", "observations": []}
    ok = {"reason": "ok", "observations": [observation("7", "14")]}
    d, calls = check4(empty, ok, retry=True)
    assert d.decision == "confirmed" and d.initial_cause == "missing_evidence"
    assert len(calls) == 3 and calls[-1]["retry"]
    d, calls = check4(empty, empty, ok, retry=True)
    assert d.decision == "inconclusive" and len(calls) == 3
    d, calls = check4(
        {"reason": "wrong", "observations": [observation("7", "18")]}, ok, retry=True
    )
    assert d.decision == "inconclusive" and len(calls) == 2


def test_policy_opt_in():
    assert Policy().protocol == 3 and not Policy().retry_format
    for kwargs in [
        {"protocol": True},
        {"protocol": 5},
        {"retry_format": True},
        {"required": "yes"},
    ]:
        with pytest.raises(ValueError):
            Policy(**kwargs)


def test_front_risk(tmp_path, monkeypatch):
    assert impact.signal("eSuperusuario") == "auth"
    assert impact.signal("isSuperUser") == "auth"
    assert impact.signal("author") is None
    name = "src/example.ts"
    content = "import type {Customer} from '@/api/schema';\n"
    repo = make_repo(tmp_path, {name: content + "export const size=3"})
    monkeypatch.chdir(repo)
    write(repo, name, content + "export const size=4")
    assert impact.high_risk("HEAD", [name]) is None
    for text in [
        content.replace("Customer", "Account"),
        content.replace("import type", "import"),
        content + "const eSuperusuario=true",
    ]:
        write(repo, name, text)
        assert impact.high_risk("HEAD", [name])


def test_pnpm_safe_runner(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    command = "pnpm --dir frontend run test:coverage"
    project = {
        "source": "frontend/src",
        "test_command": command,
        "coverage_report": "frontend/coverage/lcov.info",
    }
    mod = SimpleNamespace(
        NAME="typescript", DEFAULTS={"test_command": "npm run test:coverage"}
    )
    write(
        tmp_path,
        "frontend/package.json",
        json.dumps({"scripts": {"test:coverage": "vitest run --coverage"}}),
    )
    write(tmp_path, "frontend/node_modules/vitest/vitest.mjs", "")
    assert impact.runner(mod, project)
    assert impact.runner(mod, dict(project, project_dir="frontend"))
    assert not impact.runner(mod, dict(project, project_dir="other"))
    assert not impact.runner(mod, dict(project, test_command=command + " ; echo"))
    assert not impact.runner(mod, dict(project, coverage_report="different.info"))
    write(
        tmp_path,
        "frontend/package.json",
        json.dumps({"scripts": {"test:coverage": "custom --coverage"}}),
    )
    assert not impact.runner(mod, project)


def test_doctor_required_and_optional(tmp_path, monkeypatch):
    repo = make_repo(
        tmp_path,
        {
            "src/a.txt": "ok",
            "quality-gates.toml": "source='src'\ntest_command='true'\n[cross_review]\n",
        },
    )
    monkeypatch.chdir(repo)
    monkeypatch.setattr(
        doctor,
        "agent_check",
        lambda c: doctor.check(c, False, "incompatível", optional=True),
    )
    for required in (False, True):
        write(
            repo,
            "quality-gates.toml",
            f"source='src'\ntest_command='true'\n[cross_review]\nrequired={str(required).lower()}\n",
        )
        out = doctor.diagnose(repo, "HEAD")
        assert out["readiness"]["gates"] and not out["readiness"]["review"]
        assert out["ready"] is not required


@pytest.mark.parametrize(
    ("kind", "raw", "result"),
    [
        ("text", "0015", '"0015"'),
        ("text", "true", '"true"'),
        ("boolean", "true", "true"),
        ("number", "1.50", "1.50"),
        ("null", "null", "null"),
        ("object", '{"count":2}', '{"count":2}'),
        ("array", "[[1],2]", "[[1],2]"),
    ],
)
def test_literals(kind, raw, result):
    from quality_gates import typed_review as t

    assert t.literal(value(raw, kind)) == result


@pytest.mark.parametrize(
    ("kind", "raw"),
    [
        ("number", "true"),
        ("number", "0015"),
        ("boolean", '"true"'),
        ("array", '"[7]"'),
        ("object", '{"x":1,"x":2}'),
        ("number", "NaN"),
        ("text", "[REDACTED]"),
    ],
)
def test_bad_literals(kind, raw):
    from quality_gates import typed_review as t

    with pytest.raises(t.Invalid):
        t.literal(value(raw, kind))


def test_nested_lists_and_static_scope():
    from quality_gates import typed_review as t

    nested = {
        "scope": "call",
        "function": "price",
        "stub": [],
        "arguments": [value("[1,2,3,4,5]", "array"), value("2")],
        "actual": value("5"),
    }
    row = {"observations": [nested], "reason": "conta"}
    assert t.observed(row, t.inputs(nested))["actual"] == "5"
    nested["function"] = ""
    nested["scope"] = "static"
    nested["arguments"] = []
    assert t.observed(row, "")["actual"] == "5"
    with pytest.raises(t.Invalid):
        t.observed(row, t.inputs(observation("2", "4")))


def test_retry_is_global_and_bounded():
    from quality_gates import typed_review as t

    timeouts = []

    class Client:
        protocol = 4
        retry_format = True
        provider = "codex"
        model = observed_model = None

        def __init__(self):
            self.usage = {}

        timeout = 180

        def __call__(self, *args):
            timeouts.append(self.timeout)
            return {"reason": "indeterminado", "observations": []}

    original = Client()
    calls = []
    for _ in range(2):
        with pytest.raises(t.Invalid):
            t.read(
                Tracked(original, calls, "judge"),
                t.PROBE,
                {},
                t.BLIND,
                lambda row: t.observed(row, t.inputs(observation("1", "2"))),
            )
    assert timeouts == [180, 30, 180] and original.timeout == 180
    assert sum(bool(c.get("retry")) for c in calls) == 1


@pytest.mark.parametrize(
    ("auth", "ok"),
    [
        (False, False),
        ({"codex": "active", "claude": "active"}, True),
        ({"codex": "active", "claude": "login_required"}, False),
    ],
)
def test_login_state_is_separate(auth, ok):
    checks = [doctor.check("review_tools", True, "")]
    info = doctor.readiness(checks, True, True, auth)
    assert info["review"] == info["environment"] == ok
    assert info["gates"] and info["review_tools"]


def test_pnpm_plan_no_index_ci_and_uncertain(tmp_path, monkeypatch):
    cfg = 'profile="typescript"\nsource="frontend/src"\ntest_command="pnpm --dir frontend run test:coverage"\ncoverage_report="frontend/coverage/lcov.info"'
    root = make_repo(
        tmp_path,
        {
            "quality-gates.toml": cfg,
            "frontend/package.json": json.dumps(
                {"scripts": {"test:coverage": "vitest run --coverage"}}
            ),
            "frontend/src/cart.ts": "export const size=2",
            "frontend/tests/cart.test.ts": "test()",
            "frontend/node_modules/vitest/vitest.mjs": "// fake",
        },
    )
    monkeypatch.chdir(root)
    for key in impact.CI:
        monkeypatch.delenv(key, raising=False)
    write(root, "frontend/src/cart.ts", "export const size=3")
    monkeypatch.setattr(impact.graph, "_ready", lambda *_: False)
    assert "Índice" in impact.choose("HEAD", "normal")[0]["reason"]
    monkeypatch.setattr(impact.graph, "_ready", lambda *_: True)
    monkeypatch.setattr(
        impact.graph,
        "_query",
        lambda *_: {
            "affectedTests": ["frontend/tests/cart.test.ts"],
            "changedFiles": ["frontend/src/cart.ts"],
        },
    )
    plan, _ = impact.choose("HEAD", "normal")
    assert plan["cwd"] == "frontend" and plan["mode"] == "targeted"
    monkeypatch.setenv("CI", "1")
    assert impact.choose("HEAD", "normal")[0]["mode"] == "full"
