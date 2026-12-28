"""Revisão cruzada sem rede ou credenciais."""

import json
import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest
from quality_gates.ai_review import read_ai_review
from quality_gates.cross_review import Policy, run
from quality_gates.report import Report
from quality_gates.review_cli import CLI


@pytest.fixture(autouse=True)
def isolate_history(tmp_path,monkeypatch):
    monkeypatch.setattr("quality_gates.history.location",lambda:tmp_path/"history.sqlite3")


DIFF = """--- a/cart.py
+++ b/cart.py
@@ -1 +1 @@
-return total >= 100
+return total > 100
"""
BUG = {
    "file": "cart.py",
    "line": 1,
    "severity": "high",
    "evidence": "100 perdeu o desconto",
    "kind": "functional",
    "gate_rule": "",
}
VOTE = {"decision": "confirmed", "expected": "True", "actual": "False", "reason": "100 é elegível."}
PROBE = {"actual": "False", "reason": "100 > 100 é falso."}


@pytest.fixture
def inputs(tmp_path, monkeypatch):
    report = Report(base="a" * 40, commit="b" * 40, worktree_dirty=False)
    report.record("lint", "AVISO", ["cart.py:1: F401 unused"])
    report.write(tmp_path / "gates.json", 1)
    monkeypatch.setattr("quality_gates.cross_review._diff", lambda *_: DIFF)
    return tmp_path / "gates.json", tmp_path / "review.json"


def simulate(inputs, monkeypatch, *answers, author="codex", risk="critical", **kwargs):
    mock = Mock(side_effect=answers)
    monkeypatch.setattr(
        "quality_gates.review_cli.CLI.__call__", lambda self, *args: mock(self.provider, *args)
    )
    before = inputs[0].read_bytes()
    status = run(*inputs, author=author, risk=risk, spec="A partir de 100", **kwargs)
    assert inputs[0].read_bytes() == before
    data = json.loads(inputs[1].read_text())
    assert data["exit_code"] == 1
    return status, data, mock


def answer(*items):
    return {"check": "total=100", "findings": list(items)}


@pytest.mark.parametrize("author,other", [("claude", "codex"), ("codex", "claude")])
def test_opposite_reviewer_fresh_judge(inputs, monkeypatch, author, other):
    status, data, calls = simulate(inputs, monkeypatch, answer(BUG), VOTE, PROBE, author=author)
    assert status == 0
    assert [call.args[0] for call in calls.call_args_list] == [other, author, author]
    assert read_ai_review(data).findings[0].reviewer == other
    audit = data["cross_review"]
    assert audit["status"] == "completed" and audit["counts"]["confirmed"] == 1
    assert [c["role"] for c in audit["calls"]] == ["reviewer", "judge", "probe"]
    assert all(c["duration_ms"] >= 0 for c in audit["calls"])
    assert "hypothesis" not in calls.call_args_list[-1].args[2]


@pytest.mark.parametrize("risk", ["light", "normal"])
def test_policy_skips_without_any_call(inputs, monkeypatch, risk):
    status, data, calls = simulate(inputs, monkeypatch, risk=risk)
    assert status == 0 and data["cross_review"]["status"] == "skipped"
    assert read_ai_review(data) is None
    calls.assert_not_called()


def test_normal_with_grave_and_no_findings(inputs, monkeypatch):
    status, data, calls = simulate(inputs, monkeypatch, answer(), risk="normal", grave=True)
    assert status == 0 and calls.call_count == 1 and not read_ai_review(data).findings


@pytest.mark.parametrize(
    "changes,judge",
    [
        ({"severity": "low"}, False),
        ({"kind": "advice", "severity": "medium"}, False),
        ({"severity": "medium", "kind": "uncertain"}, True),
        ({"severity": "medium"}, True),
        ({"severity": "critical"}, True),
        ({"gate_rule": "F401"}, False),
        ({"gate_rule": "F402"}, True),
    ],
)
def test_triage(inputs, monkeypatch, changes, judge):
    status, data, calls = simulate(
        inputs, monkeypatch, answer(BUG | changes), VOTE | {"decision": "rejected"}
    )
    assert status == 0 and calls.call_count == 1 + int(judge)
    assert not read_ai_review(data).findings
    assert data["cross_review"]["original"]["findings"]
    assert data["cross_review"]["decisions"][0]["decision"] == ("rejected" if judge else "skipped")


def test_disputed_medium(inputs, monkeypatch):
    _status, data, calls = simulate(
        inputs,
        monkeypatch,
        answer(BUG | {"severity": "medium", "kind": "advice"}),
        VOTE | {"decision": "inconclusive"},
        disputes=("cart.py:1",),
    )
    assert calls.call_count == 2 and data["cross_review"]["counts"]["inconclusive"] == 1


@pytest.mark.parametrize(
    "failure",
    [
        FileNotFoundError("secret"),
        subprocess.TimeoutExpired("secret", 5),
        ValueError("secret"),
        {},
        {"findings": [], "check": ""},
    ],
)
def test_reviewer_failure_is_not_empty_success(inputs, monkeypatch, failure):
    status, data, _calls = simulate(inputs, monkeypatch, failure)
    assert status == 2 and "ai_review" not in data and "secret" not in str(data)
    assert data["cross_review"]["status"] == "incomplete"


def test_judge_unavailable_preserves_original(inputs, monkeypatch):
    status, data, _calls = simulate(inputs, monkeypatch, answer(BUG), FileNotFoundError())
    assert status == 2 and read_ai_review(data) is None
    assert data["cross_review"]["original"]["findings"][0]["evidence"] == BUG["evidence"]
    assert data["cross_review"]["calls"][-1]["status"] == "unavailable"


@pytest.mark.parametrize("provider", ["codex", "claude"])
def test_isolated_cli_protocol(provider, monkeypatch, tmp_path):
    monkeypatch.setattr("quality_gates.review_cli.executable", lambda name: str(tmp_path / name))
    def fake(argv, **options):
        assert options["cwd"] != Path.cwd() and options["timeout"] == 30
        assert "secret-demo" not in options["input"] and "dados" in options["input"]
        assert "dados" not in str(argv)
        assert "GH_TOKEN" not in options["env"] and "AZURE_DEVOPS_EXT_PAT" not in options["env"]
        assert ("OPENAI_API_KEY" in options["env"]) == (provider == "codex")
        assert ("ANTHROPIC_API_KEY" in options["env"]) == (provider == "claude")
        if provider == "codex":
            assert "--ephemeral" in argv and "read-only" in argv
            Path(argv[argv.index("--output-last-message") + 1]).write_text(json.dumps(answer()))
            stdout = json.dumps({"type": "turn.completed", "usage": {"input_tokens": 7, "output_tokens": 2}})
        else:
            assert "--no-session-persistence" in argv and argv[argv.index("--tools") + 1] == ""
            stdout = json.dumps(
                {
                    "is_error": False,
                    "structured_output": answer(),
                    "usage": {"input_tokens": 7, "output_tokens": 2},
                }
            )
        return subprocess.CompletedProcess(argv, 0, stdout, "")

    monkeypatch.setenv("TEST_TOKEN", "secret-demo")
    for name in ("GH_TOKEN", "AZURE_DEVOPS_EXT_PAT", "ANTHROPIC_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.setenv(name, "placeholder")
    monkeypatch.setattr(subprocess, "run", fake)
    client = CLI(provider=provider, model="example", timeout=30)
    assert client("instrução", {"dados": "secret-demo"}, {}) == answer()
    assert client.usage["input_tokens"] == 7 and client.usage["output_tokens"] == 2


def test_settings(tmp_path):
    path = tmp_path / "quality-gates.toml"
    path.write_text('[cross_review]\ntimeout=30\nclaude_model="sonnet"\n')
    assert Policy.load(path).claude_model == "sonnet"
    path.write_text("[cross_review]\ntimeout=-1\n")
    with pytest.raises(ValueError):
        Policy.load(path)


def test_mixed_findings_one_judgment(inputs, monkeypatch):
    rows = [
        BUG | {"severity": "low", "evidence": "estilo"},
        BUG | {"severity": "medium", "kind": "advice", "evidence": "ideia"},
        BUG | {"gate_rule": "F401", "evidence": "importação"},
        BUG,
    ]
    status, data, calls = simulate(inputs, monkeypatch, answer(*rows), VOTE, PROBE)
    assert status == 0 and calls.call_count == 3
    audit = data["cross_review"]
    assert audit["counts"]["skipped"] == 3 and audit["counts"]["confirmed"] == 1
    assert audit["calls"][1]["finding_id"] == read_ai_review(data).findings[0].finding_id
    assert [d["route"] for d in audit["decisions"]] == ["low", "advice", "gate", "judge"]


def test_disabled_judge_keeps_review(inputs, monkeypatch):
    status, data, calls = simulate(inputs, monkeypatch, answer(BUG), policy=Policy(judge=False))
    assert status == 0 and calls.call_count == 1
    assert data["cross_review"]["decisions"][0]["reason"] == "disabled"
    assert len(data["cross_review"]["original"]["findings"]) == 1


def test_failure_does_not_publish_partial_results(inputs, monkeypatch):
    status, data, _calls = simulate(
        inputs,
        monkeypatch,
        answer(BUG, BUG | {"evidence": "outro"}),
        VOTE,
        PROBE,
        subprocess.CalledProcessError(1, "private"),
    )
    assert status == 2 and len(data["cross_review"]["decisions"]) == 1
    assert data["cross_review"]["counts"]["confirmed"] == 1
    assert data["cross_review"]["calls"][-1]["status"] == "unavailable"
    assert "ai_review" not in data and "private" not in str(data)


def test_disagreement_triggers_normal_review(inputs, monkeypatch):
    status, data, calls = simulate(
        inputs, monkeypatch, answer(BUG), VOTE, PROBE, risk="normal", disputes=("cart.py:1",)
    )
    assert status == 0 and calls.call_count == 3
    assert data["cross_review"]["decisions"][0]["route"] == "disputed"


def test_no_gates_mutation_and_no_retry_on_invalid_cli(inputs, monkeypatch):
    status, data, calls = simulate(inputs, monkeypatch, answer(BUG | {"line": 9999}))
    assert status == 2 and calls.call_count == 1 and data["cross_review"]["status"] == "incomplete"
    assert data["gates"] == json.loads(inputs[0].read_text())["gates"]
    with pytest.raises(FileExistsError):
        run(*inputs, author="codex", risk="critical", spec="x")


@pytest.mark.parametrize(
    "provider,raw",
    [
        ("codex", '{"type":"turn.failed"}'),
        ("claude", '{"is_error":true}'),
        ("claude", '{"is_error":false,"result":"ok"}'),
        ("codex", "[]"),
    ],
)
def test_invalid_cli_output(provider, raw, monkeypatch):
    monkeypatch.setattr(subprocess, "run", Mock(return_value=subprocess.CompletedProcess([], 0, raw, "")))
    with pytest.raises(ValueError):
        CLI(provider=provider, model=None, timeout=20)("test", {}, {})


def test_cli_smoke_project_policy(tmp_path, monkeypatch):
    monkeypatch.setattr("quality_gates.review_cli.executable", lambda name: str(tmp_path / name))
    from helpers import commit, make_repo, write
    from quality_gates.common import git
    from quality_gates.cross_review import main

    project = make_repo(
        tmp_path,
        {"cart.py": "return total >= 100\n", "quality-gates.toml": '[cross_review]\nclaude_model="sonnet"\n'},
    )
    monkeypatch.chdir(project)
    base = git("rev-parse", "HEAD").strip()
    write(project, "cart.py", "return total > 100\n")
    commit(project, "boundary")
    path = tmp_path / "gates.json"
    output = tmp_path / "review.json"
    spec = tmp_path / "spec.md"
    spec.write_text("100 inclusive")
    Report(base=base, commit=git("rev-parse", "HEAD").strip(), worktree_dirty=False).write(path, 0)
    monkeypatch.setattr(
        "sys.argv",
        [
            "cross_review",
            str(path),
            str(output),
            "--spec",
            str(spec),
            "--risk",
            "critical",
            "--author",
            "codex",
        ],
    )

    real = subprocess.run

    def fake(argv, **options):
        if argv[0] == "git":
            return real(argv, **options)
        assert Path(argv[0]).stem == "claude" and "sonnet" in argv and "100 inclusive" in options["input"]
        return subprocess.CompletedProcess(
            argv, 0, json.dumps({"is_error": False, "structured_output": answer()}), ""
        )

    monkeypatch.setattr(subprocess, "run", fake)
    main()
    assert json.loads(output.read_text())["cross_review"]["calls"][0]["model"] == "sonnet"


def test_unmatched_dispute_is_visible(inputs, monkeypatch):
    status, data, calls = simulate(inputs, monkeypatch, answer(), risk="normal", disputes=("cart.py:1",))
    assert status == 0 and calls.call_count == 1
    assert data["cross_review"]["unmatched_disputes"] == ["cart.py:1"]


def test_bad_location_prevents_sending(inputs, monkeypatch):
    with pytest.raises(ValueError):
        simulate(inputs, monkeypatch, disputes=("cart.py:0",))
    assert not inputs[1].exists()


def test_secret_is_removed_from_review_and_judge_input(inputs, monkeypatch):
    monkeypatch.setenv("DEMO_TOKEN", "secret-demo")
    status, data, calls = simulate(
        inputs,
        monkeypatch,
        answer(BUG | {"evidence": "secret-demo"}),
        VOTE | {"reason": "secret-demo"},
        PROBE,
    )
    assert status == 0 and "secret-demo" not in json.dumps(data)
    assert "secret-demo" not in str(calls.call_args_list[1].args[2])


def test_duplicate_occurrences_preserve_critical_and_audit(inputs, monkeypatch):
    critical = BUG | {"severity": "critical", "gate_rule": "F401"}
    rows = [BUG, BUG, critical, BUG | {"evidence": " 100 perdeu o desconto "}]
    status, data, calls = simulate(inputs, monkeypatch, answer(*rows), VOTE, PROBE)
    assert status == 0 and calls.call_count == 3
    audit = data["cross_review"]
    ids = [f["finding_id"] for f in audit["original"]["findings"]]
    assert len(set(ids)) == 4
    assert audit["counts"]["skipped"] == 3
    assert [d.get("duplicate_of") for d in audit["decisions"]] == [ids[2], ids[2], None, ids[2]]
    (kept,) = read_ai_review(data).findings
    assert kept.severity == "critical" and kept.finding_id == ids[2]


@pytest.mark.parametrize("kind", ["security", "contract"])
def test_sensitive_categories_even_when_low(inputs, monkeypatch, kind):
    row = BUG | {"severity": "low", "kind": kind, "gate_rule": "F401"}
    status, data, _ = simulate(inputs, monkeypatch, answer(row), VOTE, PROBE)
    assert status == 0 and read_ai_review(data).findings


def test_distinct_issues_on_same_line(inputs, monkeypatch):
    rows = [BUG, BUG | {"kind": "contract"}, BUG | {"evidence": "100 perdeu  o desconto"}]
    status, data, _ = simulate(inputs, monkeypatch, answer(*rows), *([VOTE, PROBE] * 3))
    assert status == 0 and len(read_ai_review(data).findings) == 3


def test_disputed_duplicate_keeps_one_judgment(inputs, monkeypatch):
    low = BUG | {"severity": "low"}
    status, data, _ = simulate(inputs, monkeypatch, answer(low, low), VOTE, PROBE, disputes=("cart.py:1",))
    assert status == 0
    assert [d["route"] for d in data["cross_review"]["decisions"]] == ["disputed", "duplicate"]


def test_gate_on_more_severe_copy_keeps_judgment(inputs, monkeypatch):
    rows = [BUG | {"severity": "medium"}, BUG | {"gate_rule": "F401"}]
    status, data, calls = simulate(inputs, monkeypatch, answer(*rows), VOTE, PROBE)
    assert status == 0 and calls.call_count == 3
    assert read_ai_review(data).findings[0].severity == "high"


def test_redaction_does_not_merge_different_evidence(inputs, monkeypatch):
    rows = [BUG | {"evidence": f"password={value}"} for value in ("demo123", "demo234")]
    status, data, _ = simulate(inputs, monkeypatch, answer(*rows), *([VOTE, PROBE] * 2))
    assert status == 0 and len(read_ai_review(data).findings) == 2
    assert "demo123" not in str(data) and "demo234" not in str(data)


@pytest.mark.parametrize("sample", [True, False])
def test_cross_history_source(inputs,monkeypatch,tmp_path,sample):
    from datetime import UTC, datetime

    from quality_gates import history
    monkeypatch.delenv("QUALITY_HISTORY",raising=False)
    status,_data,_=simulate(inputs,monkeypatch,answer(BUG),VOTE,PROBE,sample=sample)
    assert status==0
    rows=history.load(tmp_path/"history.sqlite3",datetime(2020,1,1,tzinfo=UTC),datetime.now(UTC))
    assert len(rows)==int(not sample)
    if not sample:
        assert rows[0]["issues"][0]["decision"]=="confirmed"
        assert [c["role"] for c in rows[0]["calls"]]==["reviewer","judge","probe"]


@pytest.mark.parametrize("author", ["codex", "claude"])
def test_missing_executable_with_legacy_report(inputs, monkeypatch, author):
    from quality_gates import VERSION

    source, output = inputs
    legacy = json.loads(source.read_text())
    legacy["kit_version"] = "0.7.14"
    source.write_text(json.dumps(legacy))
    monkeypatch.setenv("PATH", str(source.parent))
    assert run(source, output, "limite", author=author, risk="critical") == 2
    data = json.loads(output.read_text())
    assert json.loads(source.read_text()) == legacy
    audit = data.pop("cross_review")
    assert data == legacy
    assert audit["status"] == "incomplete" and audit["kit_version"] == VERSION
    assert [call["status"] for call in audit["calls"]] == ["unavailable"]


@pytest.mark.parametrize("provider", ["codex", "claude"])
def test_invalid_nesting_in_provider_output(provider, monkeypatch):
    raw = "[" * 20000 + "]" * 20000
    monkeypatch.setattr(subprocess, "run", Mock(return_value=subprocess.CompletedProcess([], 0, raw, "")))
    with pytest.raises(ValueError):
        CLI(provider=provider, model=None, timeout=20)("test", {}, {})
