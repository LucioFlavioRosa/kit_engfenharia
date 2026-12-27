"""Relatório consultivo, emissões explícitas e idempotência nas duas plataformas."""

import json
from unittest.mock import Mock

import pytest
from quality_gates import pr_comments
from quality_gates import pr_summary as summary
from quality_gates.ai_review import AIReview, Finding
from quality_gates.pr_hosts import adapter

BASE = "a" * 40
HEAD = "b" * 40


@pytest.fixture
def report():
    item = Finding(
        finding_id="one",
        file="price.py",
        line=5,
        severity="high",
        category="functional",
        reviewer="codex",
        decision="confirmed",
        evidence="Cobrança em duplicidade. password=confidencial\n@team <b> [x](dest)",
    )
    finding = item.to_dict()
    return {
        "head_sha": HEAD,
        "base_sha": BASE,
        "schema_version": 1,
        "worktree_dirty": False,
        "error": None,
        "exit_code": 1,
        "gates": [
            {"gate": "testes", "status": "FALHOU", "evidence": ["Coverage: 63.5%"]}
        ],
        "ai_review": AIReview(findings=(item,)).to_dict(),
        "cross_review": {
            "status": "completed",
            "author": "claude",
            "reviewer": "codex",
            "risk": "critical",
            "original": {"findings": [finding, {**finding, "finding_id": "copy"}]},
            "duration_ms": 300,
            "selection": {"mode": "auto", "planned_calls": 2},
            "calls": [
                {
                    "role": "reviewer",
                    "provider": "codex",
                    "model": "m",
                    "tokens": {"input_tokens": 200, "output_tokens": 10},
                }
            ],
            "reviewers": [
                {"id": "general", "status": "completed", "finding_ids": ["one"]},
                {"id": "logic", "status": "completed", "finding_ids": ["copy"]},
                {
                    "id": "tests",
                    "status": "skipped",
                    "reason": "no_match",
                    "finding_ids": [],
                },
            ],
            "decisions": [
                {"finding_id": "one", "decision": "confirmed", "route": "judge"},
                {
                    "finding_id": "copy",
                    "decision": "skipped",
                    "route": "duplicate",
                    "duplicate_of": "one",
                },
            ],
        },
    }


def test_render(report):
    text = summary.render(report, {})
    for value in (
        "claude",
        "codex",
        "critical",
        "FALHOU",
        "63.5%",
        "price.py",
        "general",
        "logic",
        "tests",
        "no_match",
        "300 ms",
        "200",
        "10",
        "Cópias",
        "indisponível",
    ):
        assert value in text
    assert (
        "@team" not in text
        and "<b>" not in text
        and "confidencial" not in text
        and "[x](dest)" not in text
    )
    assert "USD 0.000220" in summary.render(
        report, {"codex/m": {"input_tokens": 1, "output_tokens": 2}}
    )


def test_local_command_without_network_or_overwrite(tmp_path, report, monkeypatch):
    monkeypatch.setattr(summary, "transport", lambda *_: pytest.fail("offline"))
    src = tmp_path / "in.json"
    out = tmp_path / "out.md"
    src.write_text(json.dumps(report))
    args = ["summary", str(src), "--output", str(out)]
    assert pr_comments.cli(args) == 0 and out.read_text() == summary.render(report, {})
    assert pr_comments.cli(args) == 2
    assert json.loads(src.read_text()) == report


@pytest.mark.parametrize(
    ("state", "label"),
    [("incomplete", "incompleta"), ("skipped", "dispensada"), (None, "sem revisão")],
)
def test_states(report, state, label):
    report.pop("ai_review")
    if state:
        report["cross_review"] = {
            "status": state,
            "reason": "TimeoutExpired" if state == "incomplete" else "risk",
        }
    else:
        report.pop("cross_review")
    report["gates"] = []
    text = summary.render(report, {})
    assert "Revisão sem revisão" not in text
    assert label in text and "não informada" in text and "USD 0" not in text


def test_evidence_not_a_vote(report):
    report["fix_verification"] = {
        "version": 1,
        "head_sha": HEAD,
        "source_sha": "d" * 40,
        "base_sha": BASE,
        "items": {
            "old": {
                "status": "inconclusive",
                "declared": True,
                "repeated": False,
                "reason": "no_test",
            }
        },
    }
    text = summary.render(report, {})
    assert "inconclusivo" in text and "declarado" in text
    report["fix_verification"]["items"]["old"]["status"] = "resolved"
    with pytest.raises(ValueError):
        summary.render(report, {})


@pytest.mark.parametrize("provider", ["github", "azure"])
def test_upsert_own_summary_only(monkeypatch, report, provider):
    store = []
    writes = []

    def request(method, url, data=None):
        if method != "GET":
            writes.append((method, url))
            body = (
                data.get("body")
                or data.get("content")
                or data["comments"][0]["content"]
            )
            store[:] = [body]
            return {}
        if url == "/user":
            return {"id": 9}
        if "connectionData" in url:
            return {"authenticatedUser": {"id": "me"}}
        if "/issues/" in url:
            return [
                {"id": 41, "user": {"id": actor}, "body": body}
                for actor, body in [
                    (8, summary.MARKER + " another"),
                    *[(9, v) for v in store],
                ]
            ]
        if "/threads?" in url:
            return {
                "value": [
                    {
                        "id": 12,
                        "comments": [{"id": 41, "author": {"id": "me"}, "content": v}],
                    }
                    for v in store
                ]
            }
        raise AssertionError(url)

    host = adapter(provider, "o/r" if provider == "github" else "o/p/r", 18, request)
    monkeypatch.setattr(host, "commits", lambda: (BASE, HEAD))
    monkeypatch.setattr(summary, "added_lines", lambda *_: {"price.py": [5]})
    assert summary.publish(report, host, {}) == "created"
    assert summary.publish(report, host, {}) == "unchanged"
    report["exit_code"] = 0
    assert summary.publish(report, host, {}) == "updated"
    assert [x[0] for x in writes] == ["POST", "PATCH"]
    assert "/comments/41" in writes[-1][1]
    assert ("/issues/" in writes[0][1]) == (provider == "github")
    assert ("/threads?" in writes[0][1]) == (provider == "azure")


def test_changed_pr_and_dirty_report_fail_closed(report, monkeypatch):
    host = adapter("github", "o/r", 2, Mock(side_effect=[{"id": 1}, []]))
    monkeypatch.setattr(summary, "added_lines", lambda *_: {"price.py": [5]})
    host.commits = Mock(side_effect=[(BASE, HEAD), (BASE, "d" * 40)])
    with pytest.raises(ValueError):
        summary.publish(report, host, {})
    assert all(c.args[0] == "GET" for c in host.request.call_args_list)
    report["worktree_dirty"] = True
    with pytest.raises(ValueError):
        summary.publish(report, host, {})
