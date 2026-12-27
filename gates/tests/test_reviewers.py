"""Contrato e integração de revisores com perfis sintéticos, sem chamadas externas."""

import json
import subprocess
import sys
from dataclasses import replace
from datetime import UTC, datetime
from unittest.mock import Mock

import pytest
from quality_gates import benchmark, history, reviewers
from quality_gates.ai_review import read_ai_review
from quality_gates.calibration import markdown
from quality_gates.cross_review import Policy, run
from quality_gates.history_metrics import summarize
from quality_gates.report import Report
from quality_gates.reviewers import GENERAL, Registry, Reviewer

DIFF = """--- a/cart.py
+++ b/cart.py
@@ -1 +1 @@
-return total >= 100
+return total > 100
"""
BUG = {
    "file": "cart.py",
    "line": 1,
    "severity": "medium",
    "evidence": "100 perde o desconto.",
    "kind": "functional",
    "gate_rule": "",
}
OTHER = BUG | {"severity": "high", "evidence": "O limite exato ficou de fora."}
YES = {
    "decision": "confirmed",
    "expected": "True",
    "actual": "False",
    "reason": "100 é elegível.",
}
PROBE = {"actual": "False", "reason": "O limite foi excluído."}
MATCH = {
    "pairs": [
        {
            "pair": 0,
            "cause": "same",
            "impact": "same",
            "fix": "same",
            "reason": "Mesmo limite.",
        }
    ]
}
FIRST = Reviewer(
    id="example",
    responsibility="Exercitar o contrato com o requisito.",
    prompt="Exemplo A",
    categories=("functional",),
    inputs=("spec",),
    requires=("spec",),
)
SECOND = Reviewer(
    id="lint_example",
    responsibility="Exercitar diagnósticos.",
    prompt="Exemplo B",
    categories=("standard",),
    inputs=("gates",),
    requires=("gates",),
)


def answer(*items):
    return {"check": "Análise interna password=confidencial", "findings": list(items)}


def test_default_catalog_matches_previous_contract():
    assert reviewers.REGISTRY.select(()) == (GENERAL,)
    assert (
        benchmark.versions()["reviewer"] == "50735e7134e74012db14509223b750dffad701a885889a3613dbc7294b0c97c9"
    )
    result = subprocess.run(
        [sys.executable, "-m", "quality_gates.reviewers"],
        capture_output=True,
        text=True,
        check=True,
    )
    catalog = json.loads(result.stdout)
    assert [r["id"] for r in catalog] == [r.id for r in (GENERAL, *reviewers.REGISTRY.specialists)]
    assert all(r["activation"] == "opt_in" for r in catalog[1:])
    assert catalog[1]["activation"] == "opt_in"
    assert catalog[1]["requires"] == ["spec"] and catalog[1]["categories"] == ["functional"]
    assert catalog[0]["activation"] == "default"
    assert catalog[0]["categories"] == list(GENERAL.categories)
    assert catalog[0]["responsibility"] and GENERAL.prompt not in result.stdout


@pytest.mark.parametrize(
    "change",
    [
        {"id": "a/b"},
        {"id": " "},
        {"id": "a" * 60},
        {"prompt": " "},
        {"responsibility": ""},
        {"categories": ()},
        {"categories": ["functional"]},
        {"categories": ("unexpected",)},
        {"categories": ("functional", "functional")},
        {"requires": ("gates",)},
        {"inputs": ("secret",)},
        {"inputs": ("spec", "spec")},
        {"requires": "spec"},
    ],
)
def test_invalid_definition(change):
    with pytest.raises(ValueError):
        replace(FIRST, **change)


def test_registry_order_and_identity():
    for invalid in [(FIRST, FIRST), (GENERAL,), (replace(FIRST, id="general"),)]:
        with pytest.raises(ValueError):
            Registry(specialists=invalid)
    registry = Registry(specialists=(FIRST, SECOND))
    assert registry.select((SECOND.id, FIRST.id)) == (GENERAL, FIRST, SECOND)
    assert registry.select(()) == (GENERAL,)
    for change in (
        {"prompt": "Outro"},
        {"categories": ("advice",)},
        {"requires": ()},
        {"inputs": ("gates", "spec")},
    ):
        assert replace(FIRST, **change).version != FIRST.version


@pytest.mark.parametrize(
    "value",
    [
        '"example"',
        "true",
        '["general"]',
        '["../file"]',
        '["example", "example"]',
        "[1]",
        '["unknown"]',
        '[{cmd="sh"}]',
    ],
)
def test_invalid_config_before_any_call(tmp_path, monkeypatch, value):
    monkeypatch.setattr(reviewers, "REGISTRY", Registry(specialists=(FIRST,)))
    path = tmp_path / "quality-gates.toml"
    path.write_text(f"[cross_review]\nspecialists = {value}\n")
    with pytest.raises(ValueError):
        Policy.load(path)


@pytest.fixture
def review(tmp_path, monkeypatch):
    monkeypatch.setattr(reviewers, "REGISTRY", Registry(specialists=(FIRST, SECOND)))
    src = tmp_path / "gates.json"
    report = Report(base="a" * 40, commit="b" * 40, worktree_dirty=False)
    monkeypatch.setattr("quality_gates.cross_review._diff", lambda *_: DIFF)
    monkeypatch.setattr(history, "location", lambda: tmp_path / "history.sqlite")
    monkeypatch.delenv("QUALITY_HISTORY", raising=False)

    def execute(
        *responses,
        names=("example",),
        author="claude",
        mode="off",
        spec="Limite inclusivo.",
        risk="critical",
        judge=True,
        status=0,
        diagnostics=False,
    ):
        if diagnostics:
            report.record("lint", "AVISO", ["cart.py:1: F401 password=confidencial"])
        report.write(src, 1)
        before = src.read_bytes()
        mock = Mock(side_effect=responses)
        monkeypatch.setattr(
            "quality_gates.review_cli.CLI.__call__",
            lambda self, *args: mock(self.provider, *args),
        )
        dst = tmp_path / f"out-{len(list(tmp_path.glob('out-*.json')))}.json"
        config = tmp_path / "quality-gates.toml"
        config.write_text(
            f"[cross_review]\nspecialists = {json.dumps(names)}\n"
            f'semantic_dedup = "{mode}"\njudge = {json.dumps(judge)}\n'
        )
        policy = Policy.load(config)
        assert policy.specialists == tuple(names)
        assert run(src, dst, spec, author=author, risk=risk, policy=policy) == status
        assert before == src.read_bytes()
        content = dst.read_text()
        assert "confidencial" not in content
        data = json.loads(content)
        assert data["exit_code"] == 1 and len(responses) == mock.call_count
        return (
            data["cross_review"],
            read_ai_review(data),
            [c.args for c in mock.call_args_list],
        )

    return execute


@pytest.mark.parametrize("author,provider", [("claude", "codex"), ("codex", "claude")])
def test_separate_input_and_shared_judgment(review, author, provider):
    audit, result, calls = review(answer(BUG), answer(BUG), YES, PROBE, author=author)
    assert [c[0] for c in calls] == [provider, provider, author, author]
    assert calls[0][1] == GENERAL.prompt and calls[1][1] == FIRST.prompt
    assert set(calls[0][2]) == {"previous", "NEW", "spec", "added_lines", "gates"}
    assert set(calls[1][2]) == {"previous", "NEW", "spec", "added_lines"}
    assert BUG["evidence"] not in str(calls[1][2])
    assert calls[1][3]["properties"]["findings"]["items"]["properties"]["kind"]["enum"] == ["functional"]
    primary, copy = audit["original"]["findings"]
    assert (
        primary["finding_id"] != copy["finding_id"]
        and audit["decisions"][1]["duplicate_of"] == primary["finding_id"]
    )
    assert [entry["finding_ids"] for entry in audit["reviewers"]] == [
        [primary["finding_id"]],
        [copy["finding_id"]],
    ]
    assert [c.get("reviewer_id") for c in audit["calls"]] == [
        "general",
        "example",
        None,
        None,
    ]
    assert result.findings[0].reviewer == provider and len(result.findings) == 1
    assert "hypothesis" not in calls[-1][2]


@pytest.mark.parametrize("mode", ["off", "observe", "apply"])
def test_dedup_across_reviewers(review, mode):
    votes = [YES, PROBE] * (1 if mode == "apply" else 2)
    responses = [] if mode == "off" else [MATCH]
    audit, result, calls = review(answer(BUG), answer(OTHER), *responses, *votes, mode=mode)
    assert len(calls) == {"off": 6, "observe": 7, "apply": 5}[mode]
    assert [f.severity for f in result.findings] == (["high"] if mode == "apply" else ["medium", "high"])
    if mode == "apply":
        assert audit["decisions"][0]["duplicate_of"] == audit["reviewers"][1]["finding_ids"][0]


def test_requirements_checked_before_spending(review):
    audit, result, _ = review(answer(), names=(SECOND.id, FIRST.id), spec="")
    assert not result.findings
    assert [d["status"] for d in audit["reviewers"]] == [
        "completed",
        "skipped",
        "skipped",
    ]
    assert [d.get("reason") for d in audit["reviewers"]] == [
        None,
        "missing_spec",
        "missing_gates",
    ]


@pytest.mark.parametrize("risk", ["normal", "light"])
def test_specialist_does_not_override_global_risk(review, risk):
    audit, result, _ = review(risk=risk)
    assert audit["status"] == "skipped" and result is None
    assert [r["reason"] for r in audit["reviewers"]] == ["risk", "risk"]
    assert all(r["status"] == "skipped" for r in audit["reviewers"])


def test_no_accidental_activation(review):
    audit, _, _ = review(answer(), names=())
    assert [r["id"] for r in audit["reviewers"]] == ["general"]


@pytest.mark.parametrize(
    "bad",
    [
        answer(BUG | {"kind": "security"}),
        answer(BUG | {"file": "x.py"}),
        answer(BUG | {"line": 7}),
        answer(BUG | {"gate_rule": "F401"}),
        answer(BUG | {"source": "fake"}),
        answer(BUG | {"reviewer": "fake"}),
        {"check": "", "findings": []},
        {"check": "ok", "findings": False},
        FileNotFoundError("confidencial"),
        subprocess.TimeoutExpired("confidencial", 1),
    ],
)
def test_partial_failure_never_publishes(review, bad):
    audit, result, _ = review(answer(BUG), bad, names=(FIRST.id, SECOND.id), status=2)
    assert result is None and audit["status"] == "incomplete"
    assert audit["calls"][-1]["status"] in ("invalid", "unavailable", "timeout")
    assert [item["status"] for item in audit["reviewers"]] == [
        "completed",
        "incomplete",
        "not_run",
    ]
    assert audit["decisions"] == []


def test_judge_off_preserves_candidates(review):
    audit, result, _ = review(answer(), answer(BUG), judge=False)
    assert not result.findings and audit["counts"]["candidates"] == 1
    assert audit["decisions"][0]["reason"] == "disabled"


def test_history_counts_each_module_without_copying_content(review):
    review(answer(BUG), answer(OTHER), MATCH, YES, PROBE, mode="apply")
    review(answer(), names=(SECOND.id,))
    review(answer(), FileNotFoundError(), status=2)
    rows = history.load(history.location(), datetime(2020, 1, 1, tzinfo=UTC), datetime.now(UTC))
    assert len(rows) == 3
    for text in [
        "cart.py",
        "confidencial",
        "perde o desconto",
        "Análise interna",
        "Exemplo A",
        "Limite inclusivo",
    ]:
        assert text not in json.dumps(rows, ensure_ascii=False)
    summary = summarize(rows, {})
    assert summary["total"]["calls"] == 8
    modules = summary["review_modules"]
    assert modules["general"]["calls"] == 3 and modules["general"]["duplicates"] == 1
    assert modules[FIRST.id]["confirmed"] == 1 and modules[FIRST.id]["incomplete"] == 1
    assert modules[SECOND.id]["skipped"] == 1 and modules[SECOND.id]["calls"] == 0
    assert len(summary["version"]) == 3
    assert "| example | 1 | 1 | 0 | 0 | 2 | 1 | 1 | 0 |" in markdown(summary, 7)


def test_multiple_active_modules_in_registry_order_with_separate_inputs(review):
    lint = BUG | {"kind": "standard", "gate_rule": "F401", "evidence": "Importação sem uso."}
    audit, result, calls = review(
        answer(), answer(BUG), answer(lint), YES, PROBE, names=(SECOND.id, FIRST.id), diagnostics=True
    )
    assert [r["id"] for r in audit["reviewers"]] == ["general", FIRST.id, SECOND.id]
    assert [c[1] for c in calls[:3]] == [GENERAL.prompt, FIRST.prompt, SECOND.prompt]
    assert "gates" not in calls[1][2] and "spec" not in calls[2][2]
    assert "confidencial" not in str(calls) and calls[2][2]["gates"][0]["rule"] == "F401"
    assert [d["route"] for d in audit["decisions"]] == ["judge", "gate"]
    assert len(result.findings) == 1


def test_versions_separate_runs_with_same_global_prompts(review):
    review(answer(), names=())
    review(answer(), answer())
    rows = history.load(history.location(), datetime(2020, 1, 1, tzinfo=UTC), datetime.now(UTC))
    assert len(summarize(rows, {})["version"]) == 2
    assert all(r["prompts"] == benchmark.versions() for r in rows)


def test_role_separation_survives_identical_findings_in_one_response(review):
    audit, result, _ = review(answer(BUG, BUG), answer(BUG), YES, PROBE)
    ids = [f["finding_id"] for f in audit["original"]["findings"]]
    assert len(set(ids)) == 3 and len(result.findings) == 1
    assert [r["finding_ids"] for r in audit["reviewers"]] == [ids[:2], ids[2:]]
    assert all(d["duplicate_of"] == ids[0] for d in audit["decisions"][1:])


def test_invalid_metadata_is_not_imported(review):
    audit, result, _ = review(answer(BUG), answer(BUG), YES, PROBE)
    audit["reviewers"][1]["finding_ids"] = audit["reviewers"][0]["finding_ids"]
    data = {
        "schema_version": 1,
        "kit_version": "1.2.0rc1",
        "cross_review": audit,
        "ai_review": result.to_dict(),
    }
    with pytest.raises(ValueError, match="Origem"):
        history.save(history.location(), data)


def test_promptfoo_uses_production_reviewer_without_judge(monkeypatch):
    from pathlib import Path
    from runpy import run_path

    mock = Mock(return_value=answer(BUG | {"line": 2, "severity": "high"}))
    monkeypatch.setattr("quality_gates.review_cli.CLI.__call__", lambda self, *args: mock(*args))
    monkeypatch.setenv("REVIEW_CLI", "codex")
    adapter = Path(__file__).resolve().parents[2] / "evals/cross/provider.py"
    api = run_path(str(adapter))["call_api"]
    result = json.loads(api("O preço deve dobrar.", {}, {})["output"])
    mock.assert_called_once()
    assert mock.call_args.args[0] == GENERAL.prompt
    assert mock.call_args.args[1]["added_lines"] == {"cart.py": [2]}
    assert result["findings"][0]["reviewer"] == "codex"
    assert result["findings"][0]["severity"] == "high"
