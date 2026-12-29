"""Regressões da candidata. Não exigem CLI, acesso à rede ou credenciais."""

import subprocess
import sys
from types import SimpleNamespace

import pytest
from quality_gates import executables as exe
from quality_gates import typed_review as typed
from test_refinement import check4, value


def simulated(label="read", result="true", function="get_label"):
    return {
        "scope": "call",
        "function": function,
        "arguments": [],
        "stub": [{"function": function, "returns": value(label, "text")}],
        "actual": value(result, "boolean"),
    }


def decide(rows, **changes):
    vote = dict(
        simulated(),
        decision="confirmed",
        expected=value("false", "boolean"),
        reason="teste",
    )
    vote.update(changes)
    return check4({"reason": "teste", "observations": rows}, vote=vote)[0]


def test_zero_arguments_independent_of_return_order():
    rows = [simulated("wrong", "false"), simulated()]
    for order in (rows, rows[::-1]):
        assert decide(order).decision == "confirmed"
    assert decide([simulated(result="false")]).cause == "disagreement"
    assert decide([simulated("other")]).cause == "unbound_input"
    assert decide([simulated(function="other")]).cause == "unbound_input"
    assert decide([simulated(), simulated()]).cause == "unbound_input"
    assert (
        decide([simulated()], arguments=[value("read", "text")], stub=[]).cause
        == "unbound_input"
    )
    assert decide([simulated()], decision="rejected").decision == "rejected"


def test_typed_return_and_arguments_are_separate():
    row = simulated("1")
    vote = dict(row, arguments=[value("7")])
    assert (
        decide([vote], arguments=[value("7")], stub=row["stub"]).decision == "confirmed"
    )
    assert (
        decide([row], arguments=[value("7")], stub=row["stub"]).cause == "unbound_input"
    )
    assert (
        decide([row], stub=[{"function": "get_label", "returns": value("1")}]).cause
        == "unbound_input"
    )
    assert typed.inputs(dict(row, stub=[])) != ""
    assert typed.inputs(dict(row, scope="static", function="", stub=[])) == ""


@pytest.mark.parametrize(
    "stub",
    [
        None,
        "read",
        [{}, {}],
        [{"function": "", "returns": value("1")}],
        [{"function": "a()", "returns": value("1")}],
        [{"function": "a", "returns": value("", "unknown")}],
        [{"function": "a", "returns": value("1"), "unexpected": 1}],
    ],
)
def test_reject_bad_scenario(stub):
    with pytest.raises(typed.Invalid):
        typed.inputs(dict(simulated(), stub=stub))
    with pytest.raises(typed.Invalid):
        typed.inputs(dict(simulated(), scope="static", function=""))


def bundle(home, version):
    path = (
        home
        / "Library/Application Support/Claude/claude-code"
        / version
        / "abc123"
        / "claude.app/Contents/MacOS/claude"
    )
    path.parent.mkdir(parents=True)
    path.write_text("fake")
    path.chmod(0o755)
    return path


@pytest.fixture
def mac(monkeypatch, tmp_path):
    monkeypatch.setattr(exe, "sys", SimpleNamespace(platform="darwin"))
    monkeypatch.setattr(exe.shutil, "which", lambda name: None)
    monkeypatch.setattr(exe.Path, "home", lambda: tmp_path)
    return tmp_path


def test_signed_bundle_version_and_priority(mac, monkeypatch):
    old = bundle(mac, "2.1.9")
    new = bundle(mac, "2.1.10")
    bundle(mac, "beta")
    attempts = []

    def verify(cmd, **kw):
        assert cmd[0] == "/usr/bin/codesign" and "--verify" in cmd
        assert "Q6L2SF6YDW" in str(cmd) and "com.anthropic.claude-code" in str(cmd)
        attempts.append(cmd[-1])
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(exe.subprocess, "run", verify)
    assert exe.locate("claude") == str(new)
    assert exe.executable("claude") == str(new)
    assert str(old) not in attempts
    assert exe.locate("codex") is None
    monkeypatch.setattr(exe.shutil, "which", lambda name: str(old))
    assert exe.locate("claude") == str(old)
    assert str(old) not in attempts


def test_unsafe_or_unavailable_bundle(mac, monkeypatch):
    safe = bundle(mac, "2.1.10")
    invalid = bundle(mac, "2.2.1")
    if sys.platform != "win32":
        link = bundle(mac, "2.3.0")
        link.unlink()
        link.symlink_to(safe)
    checked = []

    def verify(cmd, **kw):
        checked.append(cmd[-1])
        return subprocess.CompletedProcess(cmd, int(cmd[-1] != str(safe)))

    monkeypatch.setattr(exe.subprocess, "run", verify)
    assert exe.locate("claude") == str(safe)
    assert checked == [str(invalid), str(safe)]

    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired("codesign", 1)

    monkeypatch.setattr(exe.subprocess, "run", timeout)
    assert exe.locate("claude") is None
    monkeypatch.setattr(exe.sys, "platform", "linux")
    monkeypatch.setattr(
        exe.subprocess, "run", lambda *a, **k: pytest.fail("não consultar o Mac")
    )
    assert exe.locate("claude") is None


def test_correct_behavior_does_not_pass_as_a_defect():
    row = simulated(result="false")
    result = decide([row], actual=row["actual"])
    assert (result.decision, result.cause) == ("inconclusive", "no_difference")
    assert (
        decide([row], actual=row["actual"], decision="rejected").decision == "rejected"
    )


def test_static_result_cannot_substitute_for_no_arg_call():
    static = dict(simulated(), scope="static", function="", stub=[])
    assert decide([static], stub=[]).cause == "unbound_input"
    assert decide([dict(simulated(), stub=[])]).cause == "unbound_input"
    assert decide([dict(simulated(), stub=[])], stub=[]).decision == "confirmed"
    assert decide([simulated(), static]).decision == "confirmed"


def test_mac_diagnosis_and_cli_use_same_signed_executable(mac, monkeypatch):
    from quality_gates.adoption import doctor
    from quality_gates.review_cli import CLI

    selected = str(bundle(mac, "2.1.358"))
    events = []

    def run(args, **kwargs):
        if args[0] == "/usr/bin/codesign":
            assert args[-1] == selected
            return subprocess.CompletedProcess(args, 0)
        assert args[0] == selected and not kwargs.get("shell")
        events.append(args[1])
        output = (
            '{"loggedIn":true}'
            if args[1] == "auth"
            else '{"is_error":false,"structured_output":{"ok":true}}'
        )
        return subprocess.CompletedProcess(args, 0, output, "")

    monkeypatch.setattr(exe.subprocess, "run", run)
    assert doctor.login("claude") == "active"
    cli = CLI(provider="claude", model=None, timeout=10)
    assert cli("simulação", {}, {}) == {"ok": True}
    assert events == ["auth", "-p"]
