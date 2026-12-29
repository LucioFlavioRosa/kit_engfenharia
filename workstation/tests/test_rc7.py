"""Regressões de distribuição reproduzíveis sem um host Windows."""

import io
import json
from contextlib import redirect_stdout
from pathlib import PurePosixPath, PureWindowsPath
from types import SimpleNamespace

import pytest
from kit_local import cli, projects
from test_bootstrap import bootstrap


@pytest.mark.parametrize("encoding", ["cp1252", "cp850", "ascii", "utf-8"])
@pytest.mark.parametrize("state", ["concluído", "bloqueado"])
def test_redirected_json_roundtrip(encoding, state):
    data = {"state": state, "authentication": "não consultada", "pasta": "João / 東京"}
    buf = io.BytesIO()
    with io.TextIOWrapper(buf, encoding=encoding, write_through=True) as stream:
        with redirect_stdout(stream):
            cli.present(SimpleNamespace(json=True), data)
        assert json.loads(buf.getvalue().decode("utf-8")) == data


def test_doctor_cp1252(monkeypatch, tmp_path):
    monkeypatch.setenv("KIT_HOME", str(tmp_path / "Área"))
    monkeypatch.setattr(
        cli, "perform", lambda args: {"authentication": "não consultada"}
    )
    buf = io.BytesIO()
    with io.TextIOWrapper(buf, encoding="cp1252", write_through=True) as stream:
        with redirect_stdout(stream):
            assert cli.dispatch(["doctor", "--mode", "native", "--json"]) == 0
        assert json.loads(buf.getvalue())["authentication"] == "não consultada"


@pytest.mark.parametrize("host", [PureWindowsPath, PurePosixPath])
@pytest.mark.parametrize(
    "remote, expected, same",
    [
        ("/a/app", "/a/app.git", False),
        ("/A/app", "/a/app", False),
        ("pasta/app.git", "pasta/app", False),
        ("C:/Área/app.git", "C:/Área/app", False),
        ("C:/Área/app", r"c:\área\APP", True),
        ("C:/Área/app", r"d:\área\APP", False),
        (r"\\Servidor\Pasta\app", "//servidor/pasta/app.git", False),
        ("https://github.com/org/app", "https://github.com/org/app.git", True),
        ("git@github.com:org/app.git", "git@github.com:org/app", True),
        ("https://github.com/org/app", "https://github.com/org/outro", False),
        (
            "https://dev.azure.com/a/b/_git/c",
            "https://dev.azure.com/a/b/_git/c.git",
            True,
        ),
    ],
)
def test_origin_on_either_host(monkeypatch, host, remote, expected, same):
    monkeypatch.setattr(projects, "Path", host)
    assert projects.same_origin(remote, expected) is same
    assert projects.same_origin(expected, remote) is same


@pytest.mark.parametrize("explicit", [True, False])
def test_windows_unicode_home_and_prefix(monkeypatch, tmp_path, explicit):
    b = bootstrap()
    monkeypatch.setattr(b, "WIN", True)
    user = tmp_path / "João da Silva"
    monkeypatch.setattr(b.Path, "home", lambda: user)
    prefix = user / "Área de teste" if explicit else None
    folder = (prefix or user) / ".kit-engenharia/versions" / ("b" * 24)
    body = b.files_for(folder, prefix)[b.launcher(prefix)]
    assert body.isascii() and b"%~dp0" in body
    assert b"-I -X utf8 -m kit_local.cli" in body


def test_windows_custom_home_refuses_unrepresentable_literal(monkeypatch, tmp_path):
    b = bootstrap()
    monkeypatch.setattr(b, "WIN", True)
    custom = tmp_path / "Espaço personalizado"
    monkeypatch.setenv("KIT_HOME", str(custom))
    monkeypatch.setattr(b.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(b, "fingerprint", lambda wheels: "c" * 24)
    with pytest.raises(ValueError, match="-Prefix"):
        b.manage("install", True, None)
    assert not custom.exists() and not b.launcher().exists()


def test_pwsh_missing_explains_requirement_before_extraction(monkeypatch, capsys):
    import sys

    import ci_bundle

    monkeypatch.setattr(sys, "argv", ["ci_bundle.py", "absent.zip", "--powershell"])
    monkeypatch.setattr(ci_bundle.shutil, "which", lambda name: None)
    with pytest.raises(SystemExit) as stop:
        ci_bundle.main()
    assert stop.value.code == 2
    error = capsys.readouterr().err
    assert "PowerShell 7" in error and "pwsh" in error and "PATH" in error


def test_cli_redirected_to_legacy_pipe(monkeypatch, tmp_path):
    import subprocess
    import sys

    monkeypatch.setenv("KIT_HOME", str(tmp_path / "Área de trabalho"))
    monkeypatch.setenv("PYTHONIOENCODING", "cp1252")
    monkeypatch.setenv("PYTHONUTF8", "0")
    proc = subprocess.run(
        [sys.executable, "-m", "kit_local.cli", "status", "--json"],
        cwd=tmp_path,
        check=False,
        capture_output=True,
        timeout=30,
    )
    assert proc.returncode == 2
    result = json.loads(proc.stdout.decode("utf-8"))
    assert result["state"] == "bloqueado"
    assert result["message"]


def test_text_only_stdout():
    output = io.StringIO()
    with redirect_stdout(output):
        cli.present(SimpleNamespace(json=True), {"name": "Ação"})
    assert json.loads(output.getvalue()) == {"name": "Ação"}


@pytest.mark.parametrize("outcome", ["absent", "skipped", "failure", "error", "passed"])
def test_native_shim_is_mandatory_on_windows(tmp_path, outcome):
    from ci_compatibility import SHIM, check_tests

    xml = tmp_path / "pytest.xml"
    content = "" if outcome == "passed" else f"<{outcome}/>"
    case = (
        "" if outcome == "absent" else f'<testcase name="{SHIM}">{content}</testcase>'
    )
    xml.write_text(f"<testsuite>{case}</testsuite>")
    if outcome == "passed":
        assert check_tests(xml, True) == {"passed": 1, "skipped": []}
    else:
        with pytest.raises(ValueError):
            check_tests(xml, True)
    if outcome == "skipped":
        assert check_tests(xml, False)["skipped"] == [SHIM]


def test_bundle_must_match_interpreter_before_install(monkeypatch, tmp_path):
    import sys

    b = bootstrap()
    monkeypatch.setattr(b, "SOURCE", tmp_path)
    marker = tmp_path / "python-version.txt"
    expected = f"{sys.version_info.major}.{sys.version_info.minor}"
    marker.write_text(expected, encoding="ascii")
    b.check_python()
    marker.write_text("3.99", encoding="ascii")
    with pytest.raises(ValueError, match="3.99"):
        b.check_python()
    marker.write_text("3.11 extra", encoding="ascii")
    with pytest.raises(ValueError):
        b.check_python()
