"""Contrato do relatório, mudanças de política e checks opcionais."""
from __future__ import annotations

import json

import pytest
from helpers import git, make_repo, run_gates, write
from quality_gates import cli
from quality_gates.common import SetupError

CONFIG = """source = "src"
test_command = "node test.cjs"
coverage_report = "coverage.info"
duplication_format = "javascript"
"""
TEST = r"""require('node:fs').writeFileSync('coverage.info',
  'SF:src/sample.js\nDA:1,1\nend_of_record\n');
"""


@pytest.fixture
def repo(tmp_path):
    return make_repo(tmp_path, {
        "quality-gates.toml": CONFIG,
        "src/sample.js": "console.log('ok');\n",
        "test.cjs": TEST,
        "legacy/config.yml": "policy\n",
        "frontend/pnpm-lock.yaml": "baseline\n",
        ".gitignore": "coverage.info\n",
    })


def run_with_report(repo, tmp_path, **kwargs):
    path = tmp_path / "quality-gates.json"
    code, statuses, output = run_gates(repo, "--report-json", str(path), **kwargs)
    report = json.loads(path.read_text(encoding="utf-8"))
    assert report["exit_code"] == code, output
    return code, statuses, report


def test_green_report_records_checked_revision(repo, tmp_path):
    code, statuses, report = run_with_report(repo, tmp_path)
    assert code == 0
    assert report["error"] is None
    assert report["head_sha"] != report["base_sha"]
    assert report["worktree_dirty"] is False
    assert report["reproduce"] == ["quality-gates", "--base", report["base_sha"]]
    assert {entry["gate"]: entry["status"] for entry in report["gates"]} == statuses


def test_violation_report_preserves_evidence_and_continues(repo, tmp_path):
    write(repo, "test.cjs", "throw Error('fixture falhou');\n")
    code, statuses, report = run_with_report(repo, tmp_path)
    assert code == 1
    assert report["error"] is None
    assert statuses["duplicacao"] == "PASSOU"
    gate = report["gates"][0]
    assert gate["gate"] == "testes"
    assert any("fixture falhou" in finding["message"] for finding in gate["findings"])


def test_report_distinguishes_configuration_and_lists_pending_gates(repo, tmp_path):
    write(repo, "quality-gates.toml", CONFIG + 'duplication_renamed = "yes"\n')
    summary = tmp_path / "summary.md"
    code, _, report = run_with_report(repo, tmp_path, env={"GITHUB_STEP_SUMMARY": str(summary)})
    assert code == 2
    assert report["error"]["kind"] == "configuracao"
    assert report["error"]["gate"] == "duplicacao"
    assert [result["status"] for result in report["gates"]] == [
        "PASSOU", "ERRO", "NAO_EXECUTADO", "NAO_EXECUTADO",
    ]
    assert "| testes | PASSOU |" in summary.read_text(encoding="utf-8")
    assert "| dependencias | NAO_EXECUTADO |" in summary.read_text(encoding="utf-8")


def test_partial_report_on_tool_failure_preserves_lint_location(repo, tmp_path, monkeypatch):
    def missing_tool(ctx):
        raise SetupError("ferramenta indisponivel")

    monkeypatch.setattr(cli.core, "GATES", [
        ("lint", lambda ctx: ("FALHOU", ["src/sample.js:1:2 lint/correctness/noUnusedImports: exemplo"])),
        ("testes", missing_tool),
        ("dependencias", lambda ctx: ("PASSOU", [])),
    ])
    monkeypatch.chdir(repo)
    monkeypatch.setenv("GIT_CONFIG_COUNT", "0")
    for key in ("GIT_CONFIG_KEY_0", "GIT_CONFIG_VALUE_0"):
        monkeypatch.setenv(key, "")
    # Sem --base, o CLI usa a base do PR em que o CI esta rodando: num PR empilhado (ou cuja base foi
    # apagada) ela nao existe neste repositorio de teste. O teste nao trata da base.
    for key in ("GITHUB_BASE_REF", "SYSTEM_PULLREQUEST_TARGETBRANCH"):
        monkeypatch.delenv(key, raising=False)
    path = tmp_path / "quality-gates.json"
    monkeypatch.setattr("sys.argv", ["quality-gates", "--report-json", str(path)])
    assert cli.main() == 2
    report = json.loads(path.read_text(encoding="utf-8"))
    assert report["error"]["kind"] == "ambiente"
    assert report["gates"][0]["findings"] == [{
        "file": "src/sample.js", "line": 1, "column": 2,
        "rule": "lint/correctness/noUnusedImports",
        "message": "src/sample.js:1:2 lint/correctness/noUnusedImports: exemplo",
    }]
    assert report["gates"][2]["status"] == "NAO_EXECUTADO"


@pytest.mark.parametrize("mode, status, code", [("warn", "AVISO", 0), ("block", "FALHOU", 1)])
def test_optional_checks_warn_or_block(repo, tmp_path, mode, status, code):
    write(repo, "quality-gates.toml", CONFIG + f"""
[checks.build]
command = ["node", "-e", "process.exit(0)"]

[checks.typecheck]
command = ["node", "-e", "process.exit(5)"]
mode = "{mode}"

[checks.migrations]
command = ["node", "-e", "process.exit(0)"]

[checks.api_contract]
command = ["node", "-e", "process.exit(0)"]
""")
    actual, statuses, report = run_with_report(repo, tmp_path)
    assert actual == code
    assert statuses["typecheck"] == status
    assert all(statuses[check] == "PASSOU" for check in ("build", "migrations", "api_contract"))
    assert report["policy_changes"] == ["quality-gates.toml"]


def test_invalid_check_is_a_configuration_error(repo, tmp_path):
    write(repo, "quality-gates.toml", CONFIG + '\n[checks.build]\ncommand = "node --version"\nmode = "typo"\n')
    code, _, report = run_with_report(repo, tmp_path)
    assert code == 2
    assert "checks.build.mode" in report["error"]["message"]


def test_policy_reports_nested_removed_file_and_both_sides_of_rename(repo, tmp_path):
    git(repo, "rm", "frontend/pnpm-lock.yaml")
    git(repo, "mv", "legacy/config.yml", "legacy/renamed.yml")
    write(repo, "quality-gates.toml", CONFIG + 'policy_paths = ["legacy/*.yml"]\n')
    code, _, report = run_with_report(repo, tmp_path)
    assert code == 0
    assert report["policy_changes"] == [
        "frontend/pnpm-lock.yaml", "legacy/config.yml", "legacy/renamed.yml", "quality-gates.toml",
    ]


def test_redacts_report_and_terminal_before_limiting_check_output(repo, tmp_path):
    write(repo, "quality-gates.toml", CONFIG + """
[checks.secrets]
command = "node secret-output.cjs"
finding_exit_code = 10
""")
    write(repo, "secret-output.cjs", """
console.error('Authorization: Bearer header-fixture');
console.error('request cookie: session=cookie-fixture');
console.error('postgres://test:uri-fixture@localhost/test');
console.error('api_key="quoted-fixture value"');
console.error('known: ' + process.env.TEST_ACCESS_TOKEN);
console.error('custom: ' + process.env.OTHER_SETTING);
console.error('encoded: ' + encodeURIComponent(process.env.OTHER_SETTING));
console.error('-----BEGIN PRIVATE KEY-----');
for (let index = 0; index < 20; index++) console.error('private-fixture-' + index);
console.error('-----END PRIVATE KEY-----');
console.error('##vso[task.setvariable variable=fixture]marker');
console.error('::warning::command from a tool');
process.exit(10);
""")
    path = tmp_path / "report.json"
    env = {"TEST_ACCESS_TOKEN": "environment-fixture", "OTHER_SETTING": "custom-fixture/value",
           "QUALITY_GATES_REDACT_ENV": "OTHER_SETTING"}
    code, statuses, terminal = run_gates(repo, "--report-json", str(path), env=env)
    artifact = path.read_text(encoding="utf-8")
    assert code == 0
    assert statuses["secrets"] == "AVISO"
    for output in (terminal, artifact):
        assert "[REDACTED]" in output
        assert "localhost/test" in output
        for secret in ("header-fixture", "cookie-fixture", "uri-fixture", "quoted-fixture",
                       "environment-fixture", "custom-fixture", "private-fixture", "##vso[", "::warning::"):
            assert secret not in output


def test_redacts_configuration_errors_in_terminal_and_report(repo, tmp_path):
    write(repo, "quality-gates.toml", 'profile = "profile-fixture"\n')
    path = tmp_path / "report.json"
    code, _, terminal = run_gates(repo, "--report-json", str(path),
                                 env={"PROFILE_SECRET": "profile-fixture"})
    artifact = path.read_text(encoding="utf-8")
    assert code == 2
    assert "profile-fixture" not in terminal + artifact
    assert "[REDACTED]" in terminal and "[REDACTED]" in artifact
    assert json.loads(artifact)["error"]["kind"] == "configuracao"


@pytest.mark.parametrize("tool_code, exit_code, expected", [
    (0, 0, "PASSOU"), (10, 1, "FALHOU"), (9, 2, "ERRO"),
])
def test_defensive_check_distinguishes_findings_and_scan_errors(
    repo, tmp_path, tool_code, exit_code, expected,
):
    write(repo, "quality-gates.toml", CONFIG + """
[checks.dependency_audit]
command = "node audit.cjs"
mode = "block"
finding_exit_code = 10
""")
    write(repo, "audit.cjs", f"""
const assert = require('node:assert/strict');
assert.match(process.env.QUALITY_GATES_BASE_SHA, /^[a-f0-9]{{40}}$/);
process.exit({tool_code});
""")
    code, _, report = run_with_report(repo, tmp_path)
    gates = {item["gate"]: item["status"] for item in report["gates"]}
    assert code == exit_code
    assert gates["dependency_audit"] == expected
    if expected == "ERRO":
        assert report["error"]["kind"] == "ambiente"


def test_scanner_policy_files_are_reported(repo, tmp_path):
    write(repo, "frontend/.gitleaksignore", "# fixture\n")
    write(repo, "frontend/osv-scanner.toml", "# fixture\n")
    code, _, report = run_with_report(repo, tmp_path)
    assert code == 0
    assert report["policy_changes"] == ["frontend/.gitleaksignore", "frontend/osv-scanner.toml"]
