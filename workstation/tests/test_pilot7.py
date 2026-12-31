"""Regressões do Windows e do contrato de operação sem IA."""

import json

import pytest
from kit_local import images, integration, plans, preparation, probes
from kit_local.core import Blocked


def pnpm(root, extra=""):
    (root / "package.json").write_text(
        json.dumps({"devDependencies": {"@playwright/test": "1.66.1"}})
    )
    (root / "pnpm-lock.yaml").write_text(
        """lockfileVersion: '9.0'
packages:
  '@playwright/test@1.66.1':
    resolution: {integrity: sha512-AAAA}
    deprecated: 'Leia https://example.org/aviso'
"""
        + extra
    )


def test_warning_is_not_a_source(tmp_path):
    pnpm(tmp_path)
    assert "pnpm-lock.yaml" in images.inputs(tmp_path, "pnpm")[0]
    pnpm(tmp_path, '    source: "https://example.org/data"\n')
    with pytest.raises(Blocked):
        images.inputs(tmp_path, "pnpm")


@pytest.mark.parametrize(
    "change",
    [
        "vitest.config.ts",
        "Dockerfile",
        "pnpm-workspace.yaml",
        "kit.validation.toml",
        "openapi.yaml",
    ],
)
def test_plan_invalidates(tmp_path, change):
    roots = {"web": tmp_path}
    before = plans.fingerprint(roots)
    (tmp_path / change).touch()
    assert plans.fingerprint(roots) != before


def test_missing_browser_cannot_be_green(tmp_path, monkeypatch):
    pnpm(tmp_path)
    (tmp_path / "playwright.config.ts").touch()
    monkeypatch.setattr(preparation, "record", lambda r: None)
    result = preparation.summarize(
        {"required": ["test"], "validations": {"test": {"ok": True}}},
        {},
        {"web": tmp_path},
        {"web": {"state": "healthy"}},
    )
    assert not result["ready"] and "browser" in result["readiness"]["pending"]
    assert result["readiness"]["decision"] == "incomplete"


def test_windows_paths_and_two_users(tmp_path, monkeypatch):
    from kit_local.native import native_env

    monkeypatch.setenv("PROGRAMFILES", "win")
    monkeypatch.setenv("PROGRAMFILES(X86)", "x86")
    monkeypatch.setenv("SECRET_TOKEN", "xxx")
    env = native_env(tmp_path)
    assert (
        env["PROGRAMFILES"] == "win"
        and env["PROGRAMFILES(X86)"] == "x86"
        and "SECRET_TOKEN" not in env
    )
    probes.validate(
        {
            "browser": {
                "project": "web",
                "service": "web",
                "port": 80,
                "dependencies": [
                    {"service": "web", "port": 80, "url_env": "E2E_URL_SEGUNDO"}
                ],
            }
        },
        {"web": tmp_path},
    )
    integration.policy({"allowed_skips": ["form.ts:ação, página inicial"]})
    with pytest.raises(Blocked):
        integration.policy({"allowed_skips": ["*"]})


def test_declared_contract(tmp_path):
    (tmp_path / "kit.validation.toml").write_text("""schema = 1
[api]
service = "api"
port = 8000
[database]
service = "db"
database = "local"
table = "public.products"
""")
    (tmp_path / "openapi.json").write_text(
        json.dumps(
            {
                "openapi": "3.1.0",
                "paths": {
                    "/products": {"get": {"responses": {"200": {}}}},
                    "/search": {
                        "get": {
                            "parameters": [
                                {"in": "query", "name": "page", "required": True}
                            ]
                        }
                    },
                    "/write": {"post": {}},
                },
            }
        )
    )
    plan = plans.generate({"api": tmp_path})
    assert [r["path"] for r in plan["endpoints"]] == ["/products"]
    assert plan["database"]["service"] == "db"
    assert "api:contract" in plans.pending({"api": tmp_path}, plan)


def test_preflight_all(tmp_path, monkeypatch):
    monkeypatch.setattr(
        preparation.validation,
        "isolated",
        lambda *a: pytest.fail("testes iniciados antes de validar receitas"),
    )
    with pytest.raises(Blocked):
        preparation.gates(
            {"api": tmp_path, "web": tmp_path}, "kit:base", {"web": {"build": "pnpm"}}
        )


def test_no_policy_override(tmp_path):
    from kit_local.contracts import enforce

    (tmp_path / "quality-gates.toml").write_text(
        "[test_evidence]\nmin_tests=10\nrequired_suites=['app']\n"
    )
    roots = {"api": tmp_path}
    valid = plans.generate(roots)
    enforce(roots, valid)
    for override in [
        {"min_tests": 9},
        {"allowed_skips": ["anything"]},
        {"required_suites": []},
    ]:
        with pytest.raises(Blocked):
            enforce(
                roots,
                {
                    "gates": True,
                    "projects": {"api": {**valid["projects"]["api"], **override}},
                },
            )


def test_contract_no_auth_or_mutating_calls(tmp_path):
    from kit_local.contracts import discover

    (tmp_path / "openapi.yaml").write_text("""openapi: 3.1.0
security: [{bearer: []}]
paths:
  /read:
    get:
      responses: {200: {}}
  /unsafe:
    post: {}
  /local:
    get:
      security: []
      responses: {204: {}}
""")
    assert discover(tmp_path) == {"/read": None, "/local": 204}


def test_ci_comparison_requires_same_evidence():
    from kit_local.validation import compare

    counts = {
        "complete": True,
        "passed": 3,
        "executed": 3,
        "failed": 0,
        "skipped": 0,
        "skips": [],
        "minimum": 3,
    }
    report = {
        "kit_version": "2.1.1rc2",
        "schema_version": 1,
        "head_sha": "a" * 40,
        "base_sha": "b" * 40,
        "profile": "python",
        "worktree_dirty": False,
        "exit_code": 0,
        "gates": [{"gate": "testes", "status": "PASSOU"}],
        "tests": counts,
    }
    assert compare(report, report)["ok"]
    for patch in [
        {"kit_version": "2.1.0"},
        {"tests": None},
        {"tests": {**counts, "minimum": 1}},
        {"tests": {**counts, "complete": False}},
    ]:
        assert not compare(report, {**report, **patch})["ok"]


def test_only_resume_pending_batch(tmp_path, monkeypatch):
    from kit_local import checkpoints

    monkeypatch.setenv("KIT_HOME", str(tmp_path / "store"))
    monkeypatch.setattr(
        checkpoints, "identity", lambda *a: {"head": "a", "image": "b", "base": "c"}
    )
    spec = {"gates": True}
    cache = checkpoints.Round("lab", {}, spec, False)
    cache.roots = {"web": tmp_path}
    stamp, hit = cache.start("web", {}, "tag:ok")
    assert not hit
    cache.save(
        "web",
        stamp,
        {},
        "tag:ok",
        {"head_sha": "a", "base_sha": "c", "image_id": "b"},
        {"status": "passed", "tests": "passed", "checks": {"testes": "PASSOU"}},
    )
    cache = checkpoints.Round("lab", {"web": tmp_path}, spec, True)
    assert cache.start("web", {}, "tag:ok")[1]["resumed"]
    monkeypatch.setattr(checkpoints, "identity", lambda *a: None)
    assert not cache.start("web", {}, "tag:ok")[1]
    cache.finish()
    assert not cache.path.exists()


def test_qualify_three_channels(env, capsys, monkeypatch):
    from kit_local import cli, projects

    root = projects.verified(env)["api"]
    ids = []
    for channel in ["standalone", "claude", "codex"]:
        monkeypatch.setenv("KIT_CALLER", channel)
        assert cli.dispatch(["qualify", "--repo", f"api={root}", "--json"]) == 0
        report = json.loads(capsys.readouterr().out)
        assert report["verified"] is False and report["state"] == "prévia"
        ids.append(report["plan_id"])
    assert len(set(ids)) == 1


def test_disposable_target_is_not_live_stack(tmp_path, monkeypatch):
    from contextlib import contextmanager

    from kit_local import runtime, stack

    config = stack.Stack("demo", "kit-test", True)
    config.compose["services"] = {"web": {}}
    events = []

    @contextmanager
    def compose(c):
        assert c.testing and c.compose["services"]["web"]["ports"] == ["127.0.0.1::80"]
        events.append("created")
        try:
            yield None
        finally:
            events.append("removed")

    monkeypatch.setattr(stack, "plan", lambda env, testing: config if testing else None)
    monkeypatch.setattr(runtime, "compose", compose)
    monkeypatch.setattr(
        runtime,
        "start",
        lambda *a: {
            "services": {"web": {"state": "healthy", "ports": {"80": "39210"}}}
        },
    )

    def check(row, services, roots):
        assert probes.host_port(row, services) == 39210
        return {"status": "failed"}

    monkeypatch.setattr(probes, "browser", check)
    result = preparation.isolated_browser(
        {}, {"service": "web", "port": 80, "project": "web"}, {"web": tmp_path}
    )
    assert result == {"status": "failed", "target": "disposable"}
    assert events == ["created", "removed"]


def test_pnpm_blocks_decoded_origin(tmp_path):
    pnpm(tmp_path, r'    tarball: "https\x3a//example.org/fake"')
    with pytest.raises(Blocked):
        images.inputs(tmp_path, "pnpm")


def test_browser_diagnostic_excludes_private_output(tmp_path, monkeypatch):
    from types import SimpleNamespace

    pnpm(tmp_path)
    (tmp_path / "playwright.config.ts").touch()
    runner = tmp_path / probes.RUNNERS[0]
    runner.parent.mkdir(parents=True)
    runner.touch()
    monkeypatch.setattr(probes.shutil, "which", lambda n: "node")
    monkeypatch.setattr(probes, "probe", lambda *a: "v22.24.0")
    doc = {
        "errors": ["Executable doesn't exist -> private.example"],
        "stats": {"unexpected": 1, "expected": 0, "skipped": 0, "flaky": 0},
    }
    monkeypatch.setattr(
        probes,
        "run",
        lambda *a, **kw: SimpleNamespace(stdout=json.dumps(doc), returncode=1),
    )
    result = probes.browser(
        {"project": "web", "service": "web", "port": 80},
        {"web": {"state": "healthy", "ports": {"80": "8000"}}},
        {"web": tmp_path},
    )
    assert result["reason"] == "missing_browser" and "private.example" not in str(
        result
    )


def test_pnpm_install_rejects_two_locks(tmp_path):
    from kit_local import browser_setup

    pnpm(tmp_path)
    (tmp_path / "package-lock.json").write_text("{}")
    assert browser_setup.provision(tmp_path, {}, {}, {})["status"] == "review_lock"


def test_no_test_report_is_not_equivalence():
    from kit_local.validation import compare

    data = {
        "head_sha": "d" * 40,
        "base_sha": "e" * 40,
        "profile": "python",
        "kit_version": "1.0",
        "schema_version": 1,
        "worktree_dirty": False,
        "exit_code": 0,
        "gates": [{"gate": "testes", "status": "PASSOU"}],
    }
    assert "test_evidence" in compare(data, data)["differences"]


def test_reject_unknown_project_early(tmp_path):
    with pytest.raises(Blocked):
        preparation.read_ci(["bad=missing.json"], {"api": tmp_path})


def test_provision_automatically_uses_node(monkeypatch, tmp_path):
    from types import SimpleNamespace

    from kit_local import platform_check

    calls = []
    monkeypatch.setattr(platform_check, "ensure_node", lambda: calls.append("node"))
    pnpm(tmp_path)
    args = SimpleNamespace(provision=True, apply=False, trust=False)
    preparation.provision(args, {"web": tmp_path}, {})
    assert not calls
    args.apply = args.trust = True
    preparation.provision(args, {"web": tmp_path}, {})
    assert calls == ["node"]


def test_all_images_before_tests(tmp_path, monkeypatch):
    events = []
    from kit_local import projects

    monkeypatch.setattr(projects, "check_credentials", lambda root: None)
    monkeypatch.setattr(
        images,
        "prepare",
        lambda root, mode: events.append(root.name) or ("kit:demo", "built"),
    )
    roots = {n: tmp_path / n for n in ("one", "two")}
    for root in roots.values():
        root.mkdir()
    prepared = preparation.preflight(
        roots, {n: {"build": "base"} for n in roots}, build=True
    )
    assert events == ["one", "two"] and set(prepared) == set(roots)


def test_qualify_requires_consent(env, capsys):
    from kit_local import cli

    assert (
        cli.dispatch(["qualify", "--client", env["client"], "--apply", "--json"]) == 2
    )
    assert "trust" in capsys.readouterr().out


def test_portable_plan_does_not_depend_on_clone_path(tmp_path):
    roots = [tmp_path / "first", tmp_path / "segundo"]
    for i, root in enumerate(roots):
        root.mkdir()
        (root / "quality-gates.toml").write_bytes(
            b'profile="python"' + (b"\n" if i else b"\r\n")
        )
    assert len({plans.plan_id({"api": r}, {}) for r in roots}) == 1
    assert len({plans.fingerprint({"api": r}) for r in roots}) == 2


def test_evidence_mismatch_stops_verification(tmp_path, monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setattr(preparation, "record", lambda r: None)
    proof = {
        "schema_version": 1,
        "head_sha": "a" * 40,
        "base_sha": "a" * 40,
        "profile": "python",
        "kit_version": "2.1.1rc2",
        "worktree_dirty": False,
        "exit_code": 0,
    }
    counts = {
        "executed": 2,
        "passed": 2,
        "failed": 0,
        "skips": [],
        "skipped": 0,
        "complete": True,
    }
    monkeypatch.setattr(
        preparation,
        "gates",
        lambda *a: {
            "api": {
                "evidence": proof,
                "checks": {"testes": "PASSOU"},
                "counts": counts,
                "status": "passed",
                "tests": "passed",
            }
        },
    )
    remote = {
        **proof,
        "kit_version": "2.1.0",
        "tests": counts,
        "gates": [{"gate": "testes", "status": "PASSOU"}],
    }
    args = SimpleNamespace(reviewed_ci={"api": remote})
    r = preparation.summarize(
        {"required": ["test"], "validations": {"test": {"ok": True}}},
        {"gates": True},
        {"api": tmp_path},
        {"api": {"state": "healthy"}},
        execution=(args, {"mode": "docker"}),
    )
    assert not r["ready"] and "ci" in r["readiness"]["pending"]
    assert r["readiness"]["ci_equivalence"] == "different"


def test_disallowed_install_commands(tmp_path):
    from kit_local import qualification

    (tmp_path / "requirements.txt").write_text("--extra-index-url https://example.org")
    with pytest.raises(Blocked):
        qualification.recipe(tmp_path)
