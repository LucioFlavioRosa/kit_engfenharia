import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from kit_local import ci, cli, experience, pilot, projects, runtime, stack
from kit_local.core import Blocked, home
from test_local_cli import call


def test_batch_atomic_preview_and_sample(env, tmp_path, capsys):
    path = tmp_path / "lista.json"
    command = ["pilot", "sync", "--input", str(path)]
    day = datetime.now(UTC).date()
    rows = [{"pr": i, "day": str(day), "eligible": i != 3} for i in (1, 2, 3)]
    path.write_text(json.dumps(rows))
    assert call(capsys, *command)["planned"] == 3
    assert call(capsys, "pilot")["registered"] == 0
    for bad in [
        dict(rows[0]),
        {"pr": 4, "day": str(day), "title": "privado"},
        {"pr": 4, "day": str(day), "eligible": 1},
    ]:
        path.write_text(json.dumps([*rows, bad]))
        call(capsys, *command, "--apply", code=2)
        assert call(capsys, "pilot")["registered"] == 0
    path.write_text(json.dumps(rows))
    assert call(capsys, *command, "--apply")["missed"] == 2
    call(
        capsys,
        "pilot",
        "add",
        "--pr",
        "1",
        "--outcome",
        "silent",
        "--omissions",
        "1",
        "--apply",
    )
    result = call(capsys, *command, "--apply")
    assert result["eligible"] == 2 and result["registered"] == 3
    assert result["coverage"] == 0.5 and result["omissions"] == 1
    assert result["missed"] == 1


@pytest.mark.parametrize(
    "url,provider",
    [
        ("https://github.com/a/test.git", "gh"),
        ("https://dev.azure.com/org/project/_git/repo", "az"),
    ],
)
def test_inventory_remote_minimal_and_capped(url, provider, monkeypatch):
    now = datetime.now(UTC)

    def get(args):
        assert args[0] == provider and "list" in args
        return (
            [{"number": 9, "createdAt": now.isoformat()}]
            if provider == "gh"
            else [{"pullRequestId": 9, "creationDate": now.isoformat()}]
        )

    monkeypatch.setattr(ci, "fetch", get)
    assert ci.inventory(url, now.date()) == [{"pr": 9, "day": str(now.date())}]
    monkeypatch.setattr(ci, "fetch", lambda args: get(args) * 501)
    with pytest.raises(Blocked):
        ci.inventory(url, now.date())


def test_review_outcome_is_never_inferred_from_absence():
    audit = {
        "source": "live",
        "status": "completed",
        "counts": {"confirmed": 0, "inconclusive": 0},
    }
    data = {
        "schema_version": 1,
        "cross_review": audit,
        "ai_review": {"schema_version": 1, "findings": []},
    }
    assert pilot.outcome(data) == "silent"
    audit["counts"]["inconclusive"] = 1
    assert pilot.outcome(data) == "inconclusive"
    audit["counts"]["confirmed"] = 1
    with pytest.raises(Blocked):
        pilot.outcome(data)
    audit["status"] = "incomplete"
    assert pilot.outcome(data) == "failed"
    audit["status"] = "skipped"
    assert pilot.outcome(data) == "missed"
    audit["source"] = "sample"
    with pytest.raises(Blocked):
        pilot.outcome(data)


def test_review_linkage(env, capsys, monkeypatch):
    monkeypatch.setattr(cli.manager, "compatible", lambda *a: None)

    def stub(args, **kw):
        p = Path(args[args.index("--output") + 1])
        p.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "cross_review": {"source": "live", "status": "incomplete"},
                }
            )
        )
        return SimpleNamespace(returncode=2, stdout="")

    monkeypatch.setattr(cli, "run", stub)
    cmd = ["review", "--pr", "3", "--trust", "--allow-ai", "--apply"]
    call(capsys, *cmd, "--", "--sample", code=2)
    assert call(capsys, "pilot")["registered"] == 0
    assert call(capsys, *cmd, code=1)["pilot"] == "failed"
    assert call(capsys, "pilot")["failed"] == 1


def test_implicit_selection_and_interrupted_clone(source, env, monkeypatch):
    other = source.parent / "distinto"
    with monkeypatch.context() as m:

        def interrupt(*args):
            raise KeyboardInterrupt

        m.setattr(projects, "ensure", interrupt)
        with pytest.raises(KeyboardInterrupt):
            projects.register(
                "outro", other, ["api=" + str(source)], local=True, apply=True
            )
    assert projects.select("outro")["blocked"] == ["api"]
    assert projects.register("outro", apply=True)["cloned"] == ["api"]
    monkeypatch.chdir(other / "api")
    assert projects.select()["client"] == "outro"
    projects.activate("loja")
    with pytest.raises(Blocked, match="cliente"):
        projects.select()
    assert projects.select("loja") == env


def test_daily_validation_and_failed_readiness(env, monkeypatch, capsys):
    monkeypatch.setattr(
        stack,
        "plan",
        lambda *a, **k: SimpleNamespace(authorize=lambda trust: None, summary=dict),
    )
    monkeypatch.setattr(
        cli, "diagnostic", lambda *a: {"issues": [], "warnings": [], "tools": {}}
    )
    runs = []

    def execute(e, action, **kwargs):
        runs.append(action)
        return (
            {"ready": True, "state": "pronto", "ok": True}
            if action == "up"
            else {"ok": False}
        )

    monkeypatch.setattr(runtime, "execute", execute)
    assert call(capsys, "start", "--validate")["required"] == ["test"]
    assert not runs
    r = call(capsys, "start", "--validate", "--apply", code=1)
    assert runs == ["up", "test"] and not r["ready"] and r["state"] == "bloqueado"
    assert experience.resume(env)["tests"] == "failed"
    call(capsys, "start", "--validate", "--service", "api", "--apply", code=2)
    assert runs == ["up", "test"]


def test_session_auto_timings_are_local_and_explicit(
    env, capsys, monkeypatch, tmp_path
):
    session = ["--session", "demo-82"]
    start = ["metrics", "start", *session]
    call(capsys, *start)
    assert not (home() / "metrics").exists()
    call(capsys, *start, "--apply")
    call(capsys, "metrics", "start", "--session", "outra", "--apply", code=2)
    clock = datetime.now(UTC) + timedelta(seconds=25)
    experience.milestone("loja", "first_test_s", now=clock)
    experience.milestone("loja", "first_test_s", now=clock + timedelta(seconds=10))
    draft = call(capsys, "metrics", "draft", *session)["observed"]
    assert 24 <= draft["first_test_s"] <= 26 and "pr_s" not in draft
    assert "demo-82" not in str(draft)
    call(capsys, "remember", "--pr", "7", "--apply")
    assert "pr_s" not in call(capsys, "metrics", "draft", *session)["observed"]
    experience.milestone("loja", "pr_s", now=clock + timedelta(seconds=20))
    path = tmp_path / "form.json"
    row = {
        "agent": "claude",
        "version": "candidate",
        "first": True,
        "installed": True,
        "support": False,
    }
    path.write_text(json.dumps(row))
    r = call(capsys, "metrics", "--input", str(path), *session, "--apply")
    assert r["sessions"][0]["pr_s_n"] == 1
    assert r["assessment"]["decision"] == "insufficient"
    call(capsys, "metrics", "draft", *session, code=2)
    assert all(
        "demo-82" not in p.read_text() for p in (home() / "metrics").glob("*.json")
    )


def test_incomplete_observations_are_not_comparable():
    item = {
        "agent": "claude",
        "version": "candidate",
        "platform": "windows",
        "first": True,
        "installed": True,
        "support": False,
        "verified": True,
        "first_test_s": 4,
        "pr_s": 8,
    }
    other = {**item, "version": "baseline"}
    for version in ("baseline", "candidate"):
        rows = [item, other, {**item, "version": version, "pr_s": None}]
        assert (
            experience.assessment(experience.summarize(rows))["decision"]
            == "insufficient"
        )


def test_workspace_minimum_input_and_resume(source, capsys):
    workspace = source.parent / "equipe.json"
    root = source.parent / "local"
    data = {"schema": 1, "client": "cliente", "repos": {"api": str(source)}}
    workspace.write_text(json.dumps(data))
    cmd = ["prepare", "--workspace", str(workspace), "--root", str(root), "--local"]
    preview = call(capsys, *cmd)
    assert (
        preview["mode"] == "docker"
        and preview["planned"] == ["api"]
        and not root.exists()
    )
    assert preview["root"] == str(root)
    call(capsys, *cmd, "--apply", "--trust", code=2)
    assert not root.exists()
    done = call(capsys, *cmd, "--apply")
    assert done["state"] == "parcial" and done["cloned"] == ["api"]
    assert not (root / "api" / ".quality-kit.json").exists()
    assert call(capsys, "init", "--workspace", str(workspace), "--local")["reused"] == [
        "api"
    ]
    for bad in (
        {**data, "trust": True},
        {**data, "repos": {"api": "https://token@github.com/u/r"}},
        {**data, "schema": True},
    ):
        workspace.write_text(json.dumps(bad))
        assert "token" not in str(call(capsys, *cmd, "--apply", code=2))


def test_validation_policy_is_explicit(env, capsys):
    root = Path(env["root"]) / "api"
    path = root / "kit.toml"

    def configure(flag):
        path.write_text(
            f'[kit]\nvalidate_on_start={flag}\nvalidation=["quick"]\n[services.api]\nimage="node:22-slim"\n'
        )

    configure("true")
    assert call(capsys, "start")["required"] == ["quick"]
    configure("false")
    assert "required" not in call(capsys, "start")
    configure("1")
    call(capsys, "start", code=2)


def test_already_installed_tools_are_not_a_pending_install(monkeypatch):
    pc = cli.platform_check
    monkeypatch.setattr(pc, "usable", lambda k: True)
    monkeypatch.setattr(
        pc, "dependency_command", lambda k: pytest.fail("instalação desnecessária")
    )
    for apply in (True, False):
        assert pc.dependencies(["codex", "node", "codex"], apply=apply) == [
            {"tool": key, "command": [], "applied": False, "verified": True}
            for key in ("codex", "node")
        ]
    with pytest.raises(Blocked):
        pc.dependencies(["fora-do-catalogo"])


def test_preview_shows_checks_and_partial_scope_not_a_pass(env, monkeypatch, capsys):
    monkeypatch.setattr(
        stack,
        "plan",
        lambda *a, **k: SimpleNamespace(authorize=lambda trust: None, summary=dict),
    )
    monkeypatch.setattr(runtime, "execute", lambda *a, **k: {"ok": True, "ready": True})
    assert cli.dispatch(["start", "--validate"]) == 0
    assert "test" in capsys.readouterr().out
    call(capsys, "test", "--service", "web", "--apply")
    assert experience.resume(env)["tests"] == "unknown"


def test_pilot_bad_inputs_fail_before_writing(env, capsys):
    for extra in (["--omissions", "1"], ["--ineligible"], ["--omissions", "-1"]):
        call(capsys, "pilot", "add", "--pr", "1", "--outcome", "alerts", *extra, code=2)
    assert call(capsys, "pilot")["registered"] == 0


def test_session_starts_before_clone_and_records_only_test_success(
    source, capsys, monkeypatch
):
    cmd = ["metrics", "start", "--client", "loja", "--session", "demo", "--apply"]
    call(capsys, *cmd)
    call(
        capsys,
        "init",
        "--client",
        "loja",
        "--root",
        str(source.parent / "loja"),
        "--repo",
        "api=" + str(source),
        "--local",
        "--apply",
    )
    monkeypatch.setattr(stack, "plan", lambda *a, **k: SimpleNamespace())
    responses = iter([False, True, True])
    monkeypatch.setattr(runtime, "execute", lambda *a, **k: {"ok": next(responses)})
    draft = ["metrics", "draft", "--session", "demo"]
    call(capsys, "test", "--apply", code=1)
    call(capsys, "quick", "--apply")
    assert "first_test_s" not in call(capsys, *draft)["observed"]
    call(capsys, "test", "--apply")
    assert "first_test_s" in call(capsys, *draft)["observed"]


def test_pilot_link_respects_ineligible_and_preserves_prior_sample(tmp_path):
    path = tmp_path / "p.db"
    today = pilot.today()
    pilot.record(path, "1", today, False, "missed", None)
    assert pilot.attach(path, 1, today, "silent") == "ineligible"
    pilot.record(path, "2", today, True, "silent", 2)
    assert pilot.attach(path, 2, today, "failed") == "retained"
    assert pilot.evaluate(path, today)["eligible"] == 1
    assert pilot.evaluate(path, today)["sampled"] == 1


def test_summary_first_action_and_json(env, capsys):
    assert cli.dispatch(["prepare", "--apply"]) == 2
    out = capsys.readouterr().out
    assert "kit.toml" in out and "{" not in out
    assert call(capsys, "prepare", "--apply", code=2)["state"] == "bloqueado"


def test_summary_registration_keeps_target_and_reason(env, capsys):
    assert (
        cli.dispatch(
            [
                "init",
                "--client",
                "loja",
                "--local",
                "--repo",
                "missing=" + str(Path(env["root"]).parent / "inexistente"),
                "--apply",
            ]
        )
        == 2
    )
    out = capsys.readouterr().out
    assert "missing" in out and "kit init" in out and "{" not in out


def test_validation_cannot_borrow_test_from_another_repo(env, source, capsys):
    projects.register("loja", repos=["web=" + str(source)], local=True, apply=True)
    for alias in ("api", "web"):
        p = Path(env["root"]) / alias / "kit.toml"
        p.write_text(
            '[kit]\nvalidation=["test"]\n[services.'
            + alias
            + ']\nimage="node:22-slim"\n'
            + ('test=["node","-v"]\n' if alias == "api" else "")
        )
    result = call(capsys, "prepare", code=2)
    assert "web" in result["message"] and "test" in result["message"]


def test_project_mandatory_index_is_planned(env, capsys):
    p = Path(env["root"]) / "api" / "kit.toml"
    p.write_text(
        '[kit]\ntools=["codegraph"]\n[services.api]\nimage="python:3.12-slim"\ntest=["python","-V"]\n'
    )
    r = call(capsys, "prepare")
    assert r["indexes"] == ["api"]
    assert not (p.parent / ".codegraph").exists()
