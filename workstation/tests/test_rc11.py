"""Controles de desenvolvimento. Os mesmos contratos valem para os dois assistentes."""

from pathlib import Path

import pytest
from kit_local import autonomy, cli, core, projects, session


def test_dirty_diagnostic():
    with pytest.raises(core.Blocked, match="sem commit.*loja"):
        session.recipe(
            {},
            {"components": {}, "blockers": [{"code": "git.dirty", "project": "loja"}]},
        )


@pytest.mark.parametrize("http,health", [(503, True), (200, True), (403, False)])
def test_explain_failure(http, health):
    proof = {
        "status": "failed",
        "health": {"/ready": {"status": http, "checks": {"ready": False}}}
        if health
        else {},
        "routes": {"failed": [] if health else [["/public", http]]},
    }
    rows = autonomy.requests({"viable": True}, {"independent": {"stack": proof}})
    assert len(rows) == 1 and str(http) in str(rows[0]["evidence"])
    assert ("/ready" if health else "/public") in str(rows[0]["evidence"])
    if http == 403:
        assert rows[0]["code"] == "profile.refused"


def test_obsolete_request_removed():
    report = {
        "blockers": [
            {
                "project": "*",
                "operation": "start",
                "code": "runtime.unresolved",
                "action": "falta front",
            },
            {
                "project": "api",
                "operation": "tests",
                "code": "gates.missing",
                "action": "falta política",
            },
        ],
        "project_recipe": {"reason": "falta front"},
    }
    assert [
        i["code"]
        for i in autonomy.requests(
            report, {"independent": {"stack": {"status": "passed"}}}
        )
    ] == ["gates.missing"]


def test_develop_approval_tracks_content(env, monkeypatch):
    root = projects.verified(env)["api"]
    monkeypatch.setattr(
        session,
        "recipe",
        lambda *_: {
            "kind": "compose",
            "plan": {"api": {"project": "api", "service": "svc"}},
            "health": ["/health"],
        },
    )
    args = cli.parse(
        [
            "work",
            "start",
            "auto",
            "--client",
            "loja",
            "--read-route",
            "/items",
            "--develop",
        ]
    )
    (root / "app/x.py").write_text("value=43")
    before = session.run(args)
    assert before["draft"] and not before["verified"] and not before["can_work"]
    (root / "app/x.py").write_text("value=44")
    assert before["plan_id"] != session.run(args)["plan_id"]
    args.apply = args.trust = True
    args.approved_plan = before["plan_id"]
    with pytest.raises(core.Blocked, match="prévia"):
        session.run(args)


def test_content_creation_rename_delete(source):
    from kit_local import draft

    old = draft.files(source)
    (source / "app/x.py").rename(source / "app/y.py")
    (source / "tests/test_x.py").unlink()
    (source / "new.py").write_text("a=1")
    assert draft.diff(old, draft.files(source)) == {
        "created": ["new.py"],
        "modified": [],
        "deleted": ["tests/test_x.py"],
        "renamed": [["app/x.py", "app/y.py"]],
    }


def test_untracked_secret_is_blocked(source):
    from kit_local import draft

    (source / "new.py").write_text("example='ghp_" + "A" * 30 + "'")
    with pytest.raises(core.Blocked, match="credencial"):
        draft.files(source)


def test_metrics_separate_simulation_from_release():
    import runpy

    activity_metrics = runpy.run_path(str(Path(__file__).parents[1] / "trial.py"))[
        "activity_metrics"
    ]
    base = {
        "project": "one",
        "sha": "abc",
        "platform": "Mac",
        "caller": "codex",
        "cohort": "links",
        "preserved": True,
        "eligible": True,
        "interventions": 0,
        "verified": False,
    }
    rows = [
        {**base, "activity": "open", "can_work": True},
        {**base, "activity": "edit", "can_work": False},
        {**base, "activity": "edit", "can_work": True},
    ]
    stats = activity_metrics(rows)
    assert stats["open"]["successful"] == 1 and stats["edit"]["successful"] == 0
    assert stats["open"]["homologated"] == 0


@pytest.mark.parametrize(
    "path,kind",
    [
        ("Dockerfile", "infrastructure"),
        (".github/workflows/check.yml", "infrastructure"),
        ("ui/package-lock.json", "dependencies"),
        ("ui/vite.config.ts", "configuration"),
        ("migrations/new.sql", "migration"),
        ("migrations/seed.sql", "migration"),
        ("seed.sql", "sample"),
        ("src/view.tsx", "code"),
    ],
)
def test_classification(path, kind):
    from kit_local import draft

    assert draft.classify(path) == kind


def test_staged_new_and_deleted_in_private_copy(source, tmp_path):
    from kit_local import draft, validation

    prior = draft.files(source)
    stage = tmp_path / "private"
    validation.snapshot(source, stage, working_only=True)
    before = source / "app/x.py"
    after = source / "app/z.py"
    before.rename(after)
    projects.git(source, "add", "-A")
    after.write_text("after_index")
    update = {"changes": draft.diff(prior, draft.files(source))}
    draft.sync_files(source, stage, update)
    assert after.read_text() == (stage / "app/z.py").read_text() == "after_index"
    assert not (stage / "app/x.py").exists()
    assert projects.git(source, "show", ":app/z.py").stdout == "value=42"


def test_secret_alias(source, monkeypatch):
    from kit_local import draft

    (source / ".env.LOCAL").write_text("private")
    with pytest.raises(core.Blocked, match="credencial"):
        draft.files(source)


def test_new_dependency_and_invalidated_origin(source):
    from kit_local import draft

    report = {"revisions": {"api": ["1", "main", "src"]}}
    spec = {"kind": "compose", "plan": {"api": {"project": "api", "service": "app"}}}
    prior = draft.describe({"api": source}, report, spec, {})
    (source / "requirements.txt").write_text("")
    state = draft.describe({"api": source}, report, spec, prior)
    assert state["content"] != prior["content"] and state["updates"]["api"][
        "kinds"
    ] == ["dependencies"]
    (source / "Dockerfile").write_text("FROM scratch")
    with pytest.raises(core.Blocked, match="infraestrutura"):
        draft.describe({"api": source}, report, spec, prior)
    report["revisions"]["api"][2] = "other"
    with pytest.raises(core.Blocked, match="Origem"):
        draft.describe({"api": source}, report, spec, prior)


def test_migration_must_be_new(source):
    from kit_local import draft

    report = {"revisions": {"api": ["1", "main", "src"]}}
    spec = {"kind": "compose", "plan": {"api": {"project": "api", "service": "app"}}}
    prior = draft.describe({"api": source}, report, spec, {})
    (source / "migrations").mkdir()
    file = source / "migrations/01.sql"
    file.write_text("ALTER TABLE sales ADD COLUMN comment text;")
    now = draft.describe({"api": source}, report, spec, prior)
    assert now["migrations"] == [["api", "migrations/01.sql"]]
    file.write_text("DROP TABLE sales;")
    with pytest.raises(core.Blocked, match="estrutural"):
        draft.describe({"api": source}, report, spec, now)


@pytest.mark.parametrize(
    "sample,sql",
    [
        (True, "DELETE FROM regions;"),
        (False, "CREATE TABLE x (id integer); DROP TABLE y;"),
        (False, "ALTER TABLE x ADD COLUMN id integer NOT NULL;"),
        (True, "INSERT INTO records(id) VALUES (func());"),
        (False, "ALTER TABLE x DROP COLUMN id;"),
        (True, "INSERT INTO records (id) VALUES (1); COMMIT;"),
        (False, "CREATE TABLE x (id integer)"),
        (False, "ALTER TABLE goods ADD COLUMN color text DEFAULT 'x';"),
    ],
)
def test_unsafe_operations_rejected(sample, sql):
    from kit_local import local_data

    with pytest.raises(core.Blocked):
        local_data.statements(sql, sample)


def test_seed_locked_and_transactional(monkeypatch):
    from types import SimpleNamespace

    from kit_local import local_data

    calls = []

    def run(*args, **kw):
        calls.append(args)
        return SimpleNamespace(returncode=1)

    monkeypatch.setattr(local_data, "sql", run)
    ticket = {
        "launch": {"database": "test"},
        "name": "local",
        "ids": {"local-postgres0": ["dbid"]},
    }
    rows = local_data.statements(
        "INSERT INTO regions (id,title) VALUES (1,'Demo');", True
    )
    with pytest.raises(core.Blocked):
        local_data.apply(ticket, rows, True)
    assert len(calls) == 1 and calls[0][:3] == ("dbid", "postgres", "test")
    query = calls[0][-1]
    assert (
        query.index("BEGIN")
        < query.index("LOCK TABLE")
        < query.index("EXISTS")
        < query.index("INSERT INTO")
        < query.index("COMMIT")
    )


def test_only_owned_stopped_containers(monkeypatch):
    from kit_local import refresh

    calls = []
    monkeypatch.setattr(refresh, "docker", lambda args, **kw: calls.append(args))
    ticket = {"ids": {"api": ["1", "img", "running"], "db": ["2", "pg", "running"]}}
    for current in ({}, {"api": ["1", "img", "exited"], "db": ["3", "pg", "running"]}):
        with pytest.raises(core.Blocked):
            refresh.recover(ticket, current)
    assert not calls
    assert (
        refresh.recover(ticket, {**ticket["ids"], "api": ["1", "img", "exited"]}) == 1
    )
    assert calls == [["start", "1"]]


def test_health_evidence_both_modes():
    failure = {
        "operation": {
            "status": "failed",
            "health_failed": "/ready",
            "health": {"/ready": {"status": "failed", "code": 503}},
        }
    }
    (item,) = autonomy.requests({}, failure)
    assert "503" in item["evidence"][0] and "/ready" in item["evidence"][0]
    assert item["owner"] and not item["sent"]


def test_draft_never_promoted_and_metrics_are_local(env):
    report = {"revisions": {"api": ["1", "main", "src"]}, "plan_id": "one"}
    result = {
        "activity_type": "edit",
        "scope": "persistent",
        "draft": True,
        "verified": True,
        "status": "passed",
        "readiness": {"verified": True},
        "operation": {"status": "passed"},
        "session_ready": True,
    }
    first = autonomy.record("loja", report, result, "edit")
    assert first["decisions"]["homologation"] == "pending"
    assert first["decisions"]["contribution"] == "pending"
    assert autonomy.activity_totals("outro") == {}
    autonomy.record("loja", report, result, "edit")
    assert autonomy.activity_totals("loja")["edit"] == {
        "attempts": 2,
        "retests": 1,
        "available": 2,
        "contribution": 0,
        "homologated": 0,
    }


def test_generated_template_keeps_no_environment_values(tmp_path):
    from kit_local import refresh

    path = tmp_path / "plan.json"
    refresh.template(
        path, {"web0": {"environment": {"SESSION": "private-value"}}}, "local"
    )
    assert "private-value" not in path.read_text()
    assert core.load(path)["services"]["web0"]["environment"] == ["SESSION"]


def test_resume_interrupted_partial_copy():
    from kit_local import draft

    spec = {"kind": "compose", "plan": {"api": {"project": "api", "service": "app"}}}
    state = {"updates": {}, "tree": {"api": {"restored.py": "unchanged"}}}
    ticket = {"pending": {"api": ["restored.py", "obsolete.py"]}}
    draft.retry_changes(state, ticket, spec)
    assert state["updates"]["api"]["changes"]["deleted"] == ["obsolete.py"]
    assert state["updates"]["api"]["changes"]["modified"] == ["restored.py"]
    assert draft.intent(state) == {"api": ["obsolete.py", "restored.py"]}
    with pytest.raises(core.Blocked, match="Migração interrompida"):
        draft.retry_changes(state, {"pending": {"api": ["migrations/002.sql"]}}, spec)


def test_draft_output_text(capsys):
    args = cli.parse(["work", "start", "auto", "--client", "loja", "--develop"])
    cli.present(
        args,
        {
            "services": ["api", "web"],
            "can_work": True,
            "state": "concluído",
            "message": "ok",
        },
    )
    assert "api, web" in capsys.readouterr().out


def test_discard_only_retired_images_from_verified_session(monkeypatch):
    from types import SimpleNamespace

    own = "sha256:" + "1" * 64
    tagged = "sha256:" + "2" * 64
    other = "sha256:" + "3" * 64
    name = "kit-day-" + "a" * 32
    changes = []

    def fake(args, **kwargs):
        if args[:2] == ["image", "ls"]:
            assert "dangling=true" in args and "label=io.kit.local=" + name in args
            return SimpleNamespace(stdout=own + "\n" + other + "\n")
        if args[:2] == ["image", "rm"]:
            changes.append(args)
            return SimpleNamespace(returncode=0)
        pytest.fail(str(args))

    monkeypatch.setattr(session, "docker", fake)
    session.discard_retired({"name": name, "retired": [tagged, own]})
    assert changes == [["image", "rm", "--no-prune", own]]
