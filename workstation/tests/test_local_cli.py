import json
from pathlib import Path

import pytest
from kit_local import cli
from kit_local.core import home


def call(capsys, *args, code=0):
    ret = cli.dispatch(["--json", *args])
    raw = capsys.readouterr().out
    assert ret == code, raw
    return json.loads(raw)


def test_cli_clone_prepare_and_no_network(source, capsys):
    dest = source.parent / "projeto"
    options = [
        "--client",
        "loja",
        "--root",
        str(dest),
        "--repo",
        "api=" + str(source),
        "--local",
        "--mode",
        "native",
    ]
    assert call(capsys, "init", *options)["state"] == "prévia" and not dest.exists()
    call(capsys, "init", *options, "--apply")
    state = call(capsys, "environments")
    assert "loja" in state["clients"]
    assert call(capsys, "use", "loja", "--apply")["client"] == "loja"
    result = call(capsys, "install", "--apply", code=2)
    assert "architecture" in str(result)
    assert (dest / "api/.quality-kit.json").is_file()
    assert call(capsys, "status", code=2)["state"] == "bloqueado"
    assert call(capsys, "uninstall", code=0)["state"] == "prévia"
    call(capsys, "uninstall", "--apply", code=2)
    call(capsys, "uninstall", "--apply", "--confirm", "loja")
    assert not (dest / "api/.quality-kit.json").exists()


def test_cli_secret_in_url_not_echoed(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("KIT_HOME", str(tmp_path / "data"))
    r = call(
        capsys,
        "init",
        "--client",
        "a",
        "--repo",
        "api=https://ghp_example@github.com/a/b",
        "--root",
        str(tmp_path / "clone"),
        code=2,
    )
    assert "ghp_example" not in str(r) and not (tmp_path / "clone").exists()


def test_no_hidden_approval(env, capsys):
    for level in ["guided", "summary", "direct"]:
        result = call(capsys, "env", "reset", "--apply", "--level", level, code=2)
        assert "--confirm" in result["message"]


def test_empty_pilot_and_observation(env, capsys):
    result = call(capsys, "pilot", "report")
    assert result["eligible"] == 0 and result["coverage"] is None
    call(
        capsys,
        "pilot",
        "add",
        "--pr",
        "18",
        "--outcome",
        "silent",
        "--omissions",
        "0",
        "--apply",
    )
    assert call(capsys, "pilot", "report")["sampled"] == 1
    assert call(capsys, "metrics")["sessions"] == []


def test_context_and_guide(env, capsys):
    call(capsys, "remember", "--pr", "71", "--ci", "passed", "--apply")
    assert call(capsys, "resume")["pr"] == 71
    assert call(capsys, "guide")["repositories"]["api"]["commit"]


def test_auto_review_forbidden(env, capsys):
    call(capsys, "review", "--apply", "--", "--run", code=2)
    call(capsys, "review", "--", "--run", code=2)


def test_doctor_and_cli_fallback(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("KIT_HOME", str(tmp_path / "empty"))
    monkeypatch.setattr(
        cli.platform_check,
        "diagnose",
        lambda *a, **k: {"state": "parcial", "issues": [], "warnings": ["ausente"]},
    )
    assert call(capsys, "doctor")["state"] == "parcial"
    assert not home().exists()


def test_no_partial_flags_for_review(env, capsys, monkeypatch):
    monkeypatch.setattr(cli, "run", lambda *a, **kw: pytest.fail("revisão indevida"))
    for flag in ("--r", "--ru", "--o", "--output=local", "--plan", "--remote", "--"):
        call(capsys, "review", "--", flag, code=2)


def test_trust_requires_explicit_apply(env, capsys):
    call(capsys, "up", "--dry-run", "--trust", code=2)
    call(capsys, "status", "--trust", code=2)
    assert not (home() / "trust").exists()


def test_native_does_not_require_docker(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("KIT_HOME", str(tmp_path / "state"))
    monkeypatch.setattr(
        cli.platform_check, "software", lambda key: "2.48.1" if key == "git" else None
    )
    assert call(capsys, "doctor", "--mode", "native")["mode"] == "native"


def test_bad_config_does_not_exit_or_echo(env, capsys):
    repo = Path(env["root"]) / "api"
    (repo / "kit.toml").write_text('[kit]\ntier="private-marker"')
    msg = call(capsys, "install", code=2)
    assert "private-marker" not in str(msg) + capsys.readouterr().err
    assert not (repo / ".quality-kit.json").exists()


def test_guide_is_resumable(env, capsys):
    data = call(capsys, "guide")
    assert data["first_use"] and data["next"]
    call(capsys, "guide", "--skip", "--apply")
    assert call(capsys, "guide")["skipped"]
    call(capsys, "guide", "--resume", "--apply")
    assert not call(capsys, "guide")["skipped"]


def test_no_cross_client_target(env, capsys):
    call(capsys, "install", "--apply", "--client", "outro", code=2)
    assert not (Path(env["root"]) / "api/.quality-kit.json").exists()


def test_versioned_branch_policy(env, capsys):
    repo = Path(env["root"]) / "api"
    (repo / "kit.toml").write_text('[kit]\nbranch="feature"')
    assert "Branch" in call(capsys, "install", "--apply", code=2)["message"]
    assert not (repo / ".quality-kit.json").exists()


def test_reject_scope_widening(env, capsys, monkeypatch):
    monkeypatch.setattr(
        cli.runtime, "execute", lambda *a, **kw: pytest.fail("execução indevida")
    )
    for args in [
        ["down", "--project", "api"],
        ["clean", "--service", "other"],
        ["install", "--service", "api"],
        ["down", "--root", str(env["root"])],
        ["use", "loja", "--client", "other"],
        ["env", "reset", "--project", "api", "--confirm", "loja"],
    ]:
        result = call(capsys, *args, "--apply", code=2)
        assert "destino" in result["message"]


def test_invalid_client_before_installing_tools(env, capsys, monkeypatch, tmp_path):
    monkeypatch.setattr(
        cli.platform_check, "missing", lambda *a, **kw: pytest.fail("ação indevida")
    )
    for key in ("prod", "cliente-prod", "loja-production", "prod-eu"):
        call(
            capsys,
            "prepare",
            "--client",
            key,
            "--repo",
            "api=https://github.com/example/projeto",
            "--root",
            str(tmp_path / "novo"),
            "--provision",
            "--apply",
            code=2,
        )


def test_preview_repeated_for_each_level(env, capsys):
    root = Path(env["root"]) / "api"
    (root / "kit.toml").write_text('[services.api]\nimage="node:22-slim"')
    plans = [
        call(capsys, "up", "--level", level)
        for level in ["guided", "direct", "summary"]
    ]
    assert plans[0] == plans[1] == plans[2] and not (home() / "trust").exists()
