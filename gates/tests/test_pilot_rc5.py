"""Regressões reais do CLI da candidata, inclusive no caminho usado pelo CI."""

import json
import sys
from types import SimpleNamespace

import pytest
from helpers import append, make_repo, run_gates
from quality_gates import checks
from quality_gates.common import ConfigurationError
from test_core_only import PROJECT, add_logic_and_page


@pytest.mark.parametrize(
    "pattern",
    [
        "src/domian/**",
        "src/empty/**",
        "src/domain",
        "../outside.js",
        "src/*/../domain/**",
    ],
)
def test_each_pattern_requires_a_file(tmp_path, pattern):
    repo = make_repo(tmp_path, PROJECT)
    add_logic_and_page(repo, tested="pages")
    (repo / "src/empty").mkdir()
    (tmp_path / "outside.js").touch()
    append(
        repo,
        "quality-gates.toml",
        f'diff_coverage_include = ["src/pages/**", "{pattern}"]\n',
    )
    code, _, output = run_gates(repo)
    assert code == 2 and "diff_coverage_include" in output, output


@pytest.mark.parametrize("mode,status", [("block", "FALHOU"), ("warn", "AVISO")])
def test_literal_arguments(tmp_path, mode, status):
    path = tmp_path / "com acentuação"
    path.mkdir()
    cmd = [
        sys.executable,
        "-c",
        'import sys;sys.exit(5 if sys.argv[1] == "um \' & dois" else 0)',
        "um ' & dois",
    ]
    config = {"checks": {"typecheck": {"mode": mode, "command": cmd}}}
    _, gate = checks.configured_checks(config)[0]
    assert gate(SimpleNamespace(root=path, merge_base="abc"))[0] == status


def test_windows_ambiguous_command(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    with pytest.raises(ConfigurationError, match="aspas"):
        checks.configured_checks(
            {"checks": {"build": {"command": "node -e 'process.exit(5)'"}}}
        )
    assert checks.configured_checks(
        {"checks": {"build": {"command": "node -e \"console.log('ok')\""}}}
    )


@pytest.mark.parametrize(
    "setting",
    [
        "min_tests = 0",
        'required_suites = ["*"]',
        "min_test = 2",
        "allowed_skips = true",
    ],
)
def test_invalid_proof_settings(tmp_path, setting):
    repo = make_repo(tmp_path, PROJECT)
    append(repo, "quality-gates.toml", f"[test_evidence]\n{setting}\n")
    code, _, out = run_gates(repo)
    assert code == 2 and "test_evidence" in out, out


@pytest.mark.parametrize(
    "case,reason",
    [
        ("ok", ""),
        ("missing", "missing_report"),
        ("zero", "below_minimum"),
        ("low", "below_minimum"),
        ("absent", "missing_suites"),
        ("skip", "unapproved_skips"),
        ("allowed", ""),
    ],
)
def test_ci_direct_enforces_proof(tmp_path, case, reason):
    repo = make_repo(tmp_path, PROJECT)
    options = '[test_evidence]\nrequired_suites = ["tests.db"]\n'
    if case == "low":
        options += "min_tests = 2\n"
    if case == "allowed":
        options += 'allowed_skips = ["tests.extra"]\n'
    append(repo, "quality-gates.toml", options)
    module = "tests.other" if case == "absent" else "tests.db"
    body = "" if case == "zero" else f'<testcase classname="{module}" name="ok"/>'
    if case in ("skip", "allowed"):
        body += '<testcase classname="tests" name="extra"><skipped/></testcase>'
    if case != "missing":
        xml = json.dumps("<testsuite>" + body + "</testsuite>")
        append(
            repo,
            "test/app.test.js",
            f"require('fs').writeFileSync(process.env.KIT_JUNIT_FILE, {xml});\n",
        )
    code, states, output = run_gates(repo, "--base", "origin/main")
    assert reason in output and code == int(bool(reason)), output
    assert states["testes"] == ("FALHOU" if reason else "PASSOU")


def test_no_skip_of_required_proof(tmp_path):
    repo = make_repo(tmp_path, PROJECT)
    append(repo, "quality-gates.toml", "[test_evidence]\nmin_tests = 1\n")
    code, _, _ = run_gates(repo, "--skip", "testes")
    assert code == 2


@pytest.mark.parametrize("ci", ["GITHUB_ACTIONS", "TF_BUILD"])
@pytest.mark.parametrize("skip", [True, False])
def test_ci_pytest_proof_without_station(tmp_path, ci, skip):
    from helpers import write

    repo = make_repo(
        tmp_path,
        {
            "quality-gates.toml": 'source = "app"\ntest_command = "{python} -m pytest --cov=app --cov-report=xml:{coverage_report}"\n',
            "app/example.py": "number = 5\n",
            "test_ok.py": "from app.example import number\ndef test_ok(): assert number == 5\n",
        },
    )
    if skip:
        write(
            repo,
            "test_db.py",
            "import pytest\npytest.skip('No database',allow_module_level=True)\n",
        )
    report = tmp_path / "ci.json"
    code, states, output = run_gates(
        repo, "--base", "origin/main", "--report-json", str(report), env={ci: "true"}
    )
    proof = json.loads(report.read_bytes())["tests"]
    assert proof["passed"] == 1 and proof["skipped"] == int(skip), output
    assert code == int(skip) and proof["complete"] == (not skip), output
