"""Política de seleção e prévia local, sem credenciais nem acesso à rede."""

import json
import subprocess
import sys
from datetime import UTC, datetime
from unittest.mock import Mock

import pytest
from quality_gates import cross_review, history, reviewers
from quality_gates.calibration import markdown
from quality_gates.cross_review import Policy, run
from quality_gates.history_metrics import summarize
from quality_gates.report import Report
from quality_gates.review_cli import CLI

ALL = tuple(r.id for r in reviewers.REGISTRY.specialists)
EMPTY = {"check": "OK", "findings": []}


def change(path, new="return result", old="return previous", context=""):
    return f"diff --git a/{path} b/{path}\n--- a/{path}\n+++ b/{path}\n@@ -1,2 +1,2 @@\n {context}\n-{old}\n+{new}\n"


@pytest.fixture
def review(tmp_path, monkeypatch):
    src, dst = tmp_path / "gates.json", tmp_path / "result.json"
    Report(base="a" * 40, commit="b" * 40, worktree_dirty=False).write(src, 1)
    before = src.read_bytes()
    monkeypatch.setattr(history, "location", lambda: tmp_path / "history.sqlite3")
    monkeypatch.delenv("QUALITY_HISTORY", raising=False)

    def execute(
        diff,
        *,
        auto=ALL,
        manual=(),
        spec="regra",
        risk="critical",
        author="claude",
        replies=None,
        status=0,
        **kwargs,
    ):
        policy = Policy(specialists=manual, auto_specialists=auto)
        read_diff = Mock(return_value=diff)
        monkeypatch.setattr(cross_review, "_diff", read_diff)
        calls = Mock(side_effect=replies, return_value=EMPTY)
        monkeypatch.setattr(
            CLI, "__call__", lambda self, *args: calls(self.provider, *args)
        )
        assert (
            run(src, dst, spec, policy=policy, author=author, risk=risk, **kwargs)
            == status
        )
        data = json.loads(dst.read_text())
        audit = data["cross_review"]
        assert src.read_bytes() == before and data["exit_code"] == 1
        assert calls.call_count == len(audit["calls"])
        assert read_diff.call_count == int(audit["status"] != "skipped")
        return audit, calls, data

    return execute


def active(audit):
    return [
        entry["id"] for entry in audit["reviewers"] if entry["status"] == "completed"
    ]


@pytest.mark.parametrize(
    ("path", "line", "expected"),
    [
        ("src/Painel.tsx", "return <Cards />", ["tests"]),
        (
            "db/migrations/001.sql",
            "ALTER TABLE t ADD COLUMN n INT",
            ["data_integrity", "performance"],
        ),
        (
            "service/api/routes.py",
            "@router.post('/x')",
            ["security", "contracts", "tests"],
        ),
        (
            "billing/payments.py",
            "charge(order)",
            ["logic", "data_integrity", "security"],
        ),
        ("prompts/system.md", "Responda em português.", ["ai_engineering"]),
        ("infra/stage/main.tf", 'resource "x" "y" {}', ["security", "architecture"]),
        ("src/queue.py", "await tx.commit()", ["data_integrity"]),
        ("src/k.py", "return has_permission(actor)", ["security"]),
        ("openapi.yaml", "version: 2", ["contracts"]),
        ("src/a.py", "assert actual == expected", ["tests"]),
        ("src/k.py", "from adapters import Mailer", ["architecture"]),
        (
            "src/k.py",
            "values = db.execute('SELECT key FROM t')",
            ["data_integrity", "performance"],
        ),
        ("src/k.py", "logger.error('failed')", ["observability"]),
        ("src/k.py", "system_prompt = template", ["ai_engineering"]),
        ("logic/rules.ts", "return total >= 3", ["logic"]),
        ("docs/payments.md", "SELECT title FROM news", []),
        ("src/README.md", "security, terraform, role, endpoint", []),
        ("src/plain.py", "return result", []),
        ("src/foo.py", "# tx.commit()", []),
        ("tests/test_payments.py", "assert value", ["tests"]),
        ("src/app.css", "color: red", []),
    ],
)
def test_signals(review, path, line, expected):
    audit, calls, _ = review(change(path, line), spec="payment prompt select role")
    assert active(audit) == ["general", *expected]
    assert len(audit["reviewers"]) == 10
    assert audit["selection"]["planned_calls"] == calls.call_count == len(expected) + 1
    assert audit["selection"]["mode"] == "auto"
    for entry in audit["reviewers"][1:]:
        assert entry["selection"] == "auto"
        if entry["status"] == "completed":
            assert entry["signals"]
        else:
            assert entry["reason"] == "no_match"


def test_only_changes_not_context_or_whole_spec(review):
    audit, _, _ = review(
        change(
            "src/plain.py", context="logger.error(name)", old="if has_permission(user):"
        )
    )
    assert active(audit) == ["general", "security"]
    assert "access" in audit["reviewers"][3]["signals"]


def test_union_order_and_provenance(review):
    diff = change("dir with spaces/api/items.py") + change("x.sql") + change("more.sql")
    audit, calls, _ = review(
        diff,
        manual=("logic", "tests"),
        auto=("performance", "tests", "contracts"),
        author="codex",
    )
    assert active(audit) == ["general", "logic", "contracts", "tests", "performance"]
    assert [r["reviewer_id"] for r in audit["calls"]] == active(audit)
    assert all(c.args[0] == "claude" for c in calls.call_args_list)
    entries = {r["id"]: r for r in audit["reviewers"]}
    assert entries["tests"]["selection"] == "manual"
    assert entries["security"]["reason"] == "policy"
    assert entries["performance"]["signals"] == ["sql"]
    assert audit["selection"]["mode"] == "mixed"


@pytest.mark.parametrize(
    "risk,opts",
    [
        ("light", {"grave": True, "disputes": ("main.py:1",)}),
        ("normal", {}),
    ],
)
def test_risk_before_diff(review, risk, opts):
    audit, calls, _ = review("", risk=risk, **opts)
    assert audit["status"] == "skipped" and not calls.called
    assert audit["selection"]["planned_calls"] == 0
    assert {e["reason"] for e in audit["reviewers"]} == {"risk"}


@pytest.mark.parametrize("opts", [{"grave": True}, {"disputes": ("api/cart.py:2",)}])
def test_normal_uses_direct_signals_and_critical_adds_tests(review, opts):
    audit, _, _ = review(change("api/cart.py"), risk="normal", **opts)
    assert active(audit) == ["general", "security", "contracts"]
    tests = next(r for r in audit["reviewers"] if r["id"] == "tests")
    assert tests["reason"] == "critical_only" and tests["signals"] == ["endpoint"]


def test_missing_spec_disables_matches_and_manual(review):
    audit, calls, _ = review(change("m.sql"), manual=("logic",), spec="   ")
    assert active(audit) == ["general"] and calls.call_count == 1
    assert (
        audit["reviewers"][1]["reason"]
        == audit["reviewers"][2]["reason"]
        == "missing_spec"
    )


def test_review_failure_keeps_whole_plan_without_partial_approval(review):
    audit, calls, data = review(
        change("m.sql"), replies=[EMPTY, subprocess.TimeoutExpired("cli", 1)], status=2
    )
    assert audit["status"] == "incomplete" and "ai_review" not in data
    assert audit["selection"]["planned_calls"] == 3 and calls.call_count == 2
    entries = {r["id"]: r for r in audit["reviewers"]}
    assert entries["data_integrity"]["status"] == "incomplete"
    assert entries["performance"]["status"] == "not_run"
    assert entries["security"]["reason"] == "no_match"


@pytest.mark.parametrize(
    "value", ["true", '"all"', '["general"]', '["logic","logic"]', '["../x"]', "[1]"]
)
def test_auto_ids_are_validated(tmp_path, value):
    cfg = tmp_path / "quality-gates.toml"
    cfg.write_text(f"[cross_review]\nauto_specialists = {value}\n")
    with pytest.raises(ValueError):
        Policy.load(cfg)


def test_auditable_history_without_paths_or_payloads(review):
    audit, _, data = review(
        change("client-private/queries.sql", "SELECT x FROM private_abc")
    )
    rows = history.load(
        history.location(), datetime(2020, 1, 1, tzinfo=UTC), datetime.now(UTC)
    )
    assert len(rows) == 1 and not any(
        s in json.dumps(rows) for s in ("private", "queries.sql", "SELECT")
    )
    report = summarize(rows, {})
    assert report["selection"]["auto"]["calls"] == report["total"]["calls"] == 3
    assert report["review_modules"]["data_integrity"]["signals"] == {"sql": 1}
    assert report["review_modules"]["tests"]["skip_reasons"] == {"no_match": 1}
    assert "Seleção" in markdown(report, 7)
    audit["reviewers"][2]["signals"] = ["client-private/queries.sql"]
    with pytest.raises(ValueError):
        history.save(history.location(), data)


def test_plan_never_invokes_provider_or_writes_history(
    review, tmp_path, monkeypatch, capsys
):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "quality-gates.toml").write_text(
        '[cross_review]\nauto_specialists = ["performance"]\n'
    )
    monkeypatch.setattr(cross_review, "_diff", lambda *_: change("queries.sql"))
    monkeypatch.setattr(
        Policy, "client", lambda *args: pytest.fail("não criar cliente")
    )
    monkeypatch.setattr(
        history, "automatic", lambda *_: pytest.fail("não registrar prévia")
    )
    (tmp_path / "spec").write_text("private_abc")
    args = [
        "review",
        "gates.json",
        "--risk",
        "critical",
        "--author",
        "claude",
        "--spec",
        "spec",
        "--plan",
    ]
    monkeypatch.setattr(sys, "argv", args)
    cross_review.main()
    text = capsys.readouterr().out
    plan = json.loads(text)
    assert plan["selection"]["planned_calls"] == 2
    assert [e["id"] for e in plan["reviewers"] if e["selected"]] == [
        "general",
        "performance",
    ]
    assert "private_abc" not in text and "queries.sql" not in text
    for invalid in (args[:-1], [*args, "output.json"]):
        monkeypatch.setattr(sys, "argv", invalid)
        with pytest.raises(SystemExit) as exited:
            cross_review.main()
        assert exited.value.code == 2 and not (tmp_path / "output.json").exists()


@pytest.mark.parametrize(
    ("path", "old", "new", "expected"),
    [
        ("handler.ts", "return {price: p}", "return {value: p}", ["contracts"]),
        ("handler.py", "return {'price': p}", "return {'price': p + 2}", []),
        (
            "core.py",
            "return data",
            "if subtotal >= cutoff: apply_discount()",
            ["logic"],
        ),
        (
            "core.py",
            "return data",
            'return {"role": "assistant", "content": text}',
            ["ai_engineering"],
        ),
        (
            "core.py",
            "return data",
            'return {"role": "assistant", "content": organization_id}',
            ["security", "ai_engineering"],
        ),
        (
            ".github/workflows/build.yml",
            "name: old",
            "name: new",
            ["security", "architecture"],
        ),
        ("src/main.py", "return old", "return article", []),
        (
            "src/api/payments.py",
            "return old",
            "return submit()",
            ["logic", "data_integrity", "security", "contracts", "tests"],
        ),
    ],
)
def test_boundaries_of_direct_and_indirect_signals(review, path, old, new, expected):
    audit, _, _ = review(change(path, new, old))
    assert active(audit) == ["general", *expected]


def test_plan_matches_execution_with_grave_and_manual_pin(
    review, tmp_path, monkeypatch
):
    diff = change(
        "src/plain.py", "return {'new': event}", "return {'old': event}"
    ) + change("log.py", "logger.info('x')")
    monkeypatch.setattr(cross_review, "_diff", lambda *_: diff)
    policy = Policy(specialists=("performance",), auto_specialists=ALL)
    plan = cross_review.preview(
        tmp_path / "gates.json",
        "regra",
        policy=policy,
        author="claude",
        risk="normal",
        grave=True,
    )
    audit, _, _ = review(diff, risk="normal", grave=True, manual=policy.specialists)
    assert [m["id"] for m in plan["reviewers"] if m["selected"]] == active(audit)
    assert active(audit) == ["general", "performance", "observability"]
    assert plan["selection"] == audit["selection"]
    assert audit["reviewers"][4]["reason"] == "critical_only"


def test_exact_groups_and_history_under_auto_selection(review):
    row = {
        "file": "m.sql",
        "line": 2,
        "evidence": "Uma gravação repetida.",
        "kind": "functional",
        "severity": "high",
        "gate_rule": "",
    }
    replies = [
        {"check": "ok", "findings": [row]},
        {"check": "ok", "findings": [row]},
        EMPTY,
        {
            "decision": "confirmed",
            "expected": "1",
            "actual": "2",
            "reason": "duas gravações",
        },
        {"actual": "2", "reason": "contagem"},
    ]
    audit, calls, data = review(change("m.sql"), replies=replies)
    assert calls.call_count == 5 and audit["selection"]["planned_calls"] == 3
    assert len(data["ai_review"]["findings"]) == 1
    assert audit["decisions"][1]["route"] == "duplicate"
    rows = history.load(
        history.location(), datetime(2020, 1, 1, tzinfo=UTC), datetime.now(UTC)
    )
    report = summarize(rows, {})
    assert report["selection"]["auto"]["calls"] == 5
    assert report["selection"]["auto"]["confirmed"] == 1
    assert report["review_modules"]["data_integrity"]["duplicates"] == 1


@pytest.mark.parametrize(
    "operation",
    ["charge(key)", "payments.issue_refund(order)", "capture_payment(order)"],
)
@pytest.mark.parametrize("risk", ["critical", "normal"])
def test_payment_operation_outside_billing_paths(review, operation, risk):
    audit, _, _ = review(change("orders.py", operation), risk=risk, grave=True)
    expected = ["general", "logic", "data_integrity"]
    if risk == "critical":
        expected.append("security")
    assert active(audit) == expected
