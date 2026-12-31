"""O check `project_lint`, o `--skip` e o hook de pre-push opcional.

O projeto de exemplo muda so o README, entao os gates do nucleo passam sem rodar nada; o
`project_lint` falha quando existe o arquivo BAD. Assim cada cenario controla o resultado.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from helpers import GATES_DIR, append, commit, failed, git, make_repo, run_gates, write

from quality_gates.checks import CHECK_NAMES

# cada comando falha quando existe o arquivo que o cenario cria
LINT_SCRIPT = 'import pathlib, sys\nsys.exit(1 if pathlib.Path("BAD").exists() else 0)\n'
TESTS_SCRIPT = 'import pathlib, sys\nsys.exit(1 if pathlib.Path("TESTS_FAIL").exists() else 0)\n'
CONFIG = f"""source = "src"
test_command = '"{sys.executable}" tests.py'

[checks.project_lint]
command = '"{sys.executable}" lint.py'
mode = "block"
finding_exit_code = 1
"""
PROJECT = {
    "quality-gates.toml": CONFIG,
    "lint.py": LINT_SCRIPT,
    "tests.py": TESTS_SCRIPT,
    "src/app.js": "module.exports = {};\n",
    "README.md": "# exemplo\n",
}
# o hook procura `quality-gates` no PATH; aqui ele aponta para esta copia do kit
LAUNCHER = f'#!/bin/sh\nPYTHONPATH="{GATES_DIR}" exec "{sys.executable}" -m quality_gates.cli "$@"\n'


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return make_repo(tmp_path, PROJECT)


@pytest.fixture
def launcher(tmp_path: Path) -> Path:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    script = bin_dir / "quality-gates"
    script.write_text(LAUNCHER)
    script.chmod(0o755)
    return bin_dir


def break_lint(repo: Path) -> None:
    write(repo, "BAD", "x\n")


def push(repo: Path, *args: str, path: str) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GITHUB_", "TF_BUILD"))}
    env["PATH"] = path
    return subprocess.run(["git", "push", *args], cwd=repo, text=True, capture_output=True, env=env)


def remote_branches(repo: Path) -> str:
    remote = git_output(repo, "remote", "get-url", "origin")
    return subprocess.run(["git", "ls-remote", "--heads", remote], text=True, capture_output=True).stdout


def git_output(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, text=True, capture_output=True, check=True).stdout.strip()


# --- project_lint: o lint do proprio projeto, o mesmo comando do CI -------------------------------


def test_project_lint_does_not_share_a_name_with_the_lint_gate_of_the_python_module():
    assert "project_lint" in CHECK_NAMES and "lint" not in CHECK_NAMES


def test_project_lint_blocks_when_the_command_of_the_project_reports_a_finding(repo):
    append(repo, "README.md", "mais uma linha\n")
    break_lint(repo)
    code, statuses, output = run_gates(repo, "--skip", "testes")  # o exemplo nao gera cobertura
    assert code == 1, output
    assert failed(statuses) == {"project_lint"}, output


def test_project_lint_passes_when_the_command_of_the_project_is_clean(repo):
    append(repo, "README.md", "mais uma linha\n")
    code, statuses, output = run_gates(repo, "--skip", "testes")
    assert code == 0, output
    assert statuses["project_lint"] == "PASSOU", output


# --- --skip ---------------------------------------------------------------------------------------


def test_skip_leaves_a_gate_out_and_says_so(repo):
    append(repo, "README.md", "mais uma linha\n")
    write(repo, "TESTS_FAIL", "x\n")  # sem --skip o gate de testes reprovaria
    code, statuses, output = run_gates(repo, "--skip", "testes")
    assert code == 0, output
    assert statuses["testes"] == "PULADO", output
    assert "ignorado por --skip" in output
    assert "pulados por --skip: testes" in output


def test_skip_with_an_unknown_gate_is_a_configuration_error_not_a_silent_skip(repo):
    append(repo, "README.md", "mais uma linha\n")
    code, _, output = run_gates(repo, "--skip", "tests")
    assert code == 2
    assert "gate desconhecido: tests" in output
    assert "testes" in output and "project_lint" in output  # lista os nomes validos


def test_the_json_report_reproduces_the_run_with_the_same_skip(repo, tmp_path):
    append(repo, "README.md", "mais uma linha\n")
    report = tmp_path / "quality-gates.json"
    run_gates(repo, "--skip", "testes,duplicacao", "--report-json", str(report))
    reproduce = json.loads(report.read_text(encoding="utf-8"))["reproduce"]
    assert reproduce[-2:] == ["--skip", "testes,duplicacao"]


# --- instalar e remover o hook ---------------------------------------------------------------------


def hook_file(repo: Path) -> Path:
    return repo / ".git" / "hooks" / "pre-push"


def test_install_writes_an_executable_lf_script_that_leaves_the_tests_out_by_default(repo):
    code, _, output = run_gates(repo, "--install-hook", commit_first=False)
    assert code == 0, output
    raw = hook_file(repo).read_bytes()
    assert b"\r" not in raw  # CRLF quebraria o sh do git no Windows
    assert b"# quality-gates: pre-push" in raw
    assert raw.decode().rstrip().endswith("exec quality-gates --skip testes")
    assert os.access(hook_file(repo), os.X_OK)


def test_install_with_a_chosen_skip_list_replaces_the_hook_of_the_kit(repo):
    run_gates(repo, "--install-hook", commit_first=False)
    code, _, output = run_gates(repo, "--install-hook", "--skip", "testes,project_lint", commit_first=False)
    assert code == 0, output
    assert hook_file(repo).read_text().rstrip().endswith("exec quality-gates --skip testes,project_lint")


def test_install_with_an_empty_skip_runs_every_gate(repo):
    code, _, output = run_gates(repo, "--install-hook", "--skip", "", commit_first=False)
    assert code == 0, output
    assert hook_file(repo).read_text().rstrip().endswith("exec quality-gates")


def test_install_refuses_a_typo_in_the_skip_list_and_writes_nothing(repo):
    code, _, output = run_gates(repo, "--install-hook", "--skip", "tests", commit_first=False)
    assert code == 2
    assert "gate desconhecido: tests" in output
    assert not hook_file(repo).exists()


def test_install_never_overwrites_a_pre_push_hook_that_is_not_of_the_kit(repo):
    hook_file(repo).write_text("#!/bin/sh\necho meu hook\n")
    code, _, output = run_gates(repo, "--install-hook", commit_first=False)
    assert code == 2
    assert "nao e do kit" in output
    assert hook_file(repo).read_text() == "#!/bin/sh\necho meu hook\n"


def test_install_leaves_a_repository_with_a_hooks_manager_alone(repo):
    git(repo, "config", "core.hooksPath", str(repo / ".meus-hooks"))
    code, _, output = run_gates(repo, "--install-hook", commit_first=False)
    assert code == 2
    assert "core.hooksPath" in output
    assert not (repo / ".meus-hooks").exists()


def test_remove_deletes_only_the_hook_of_the_kit(repo):
    run_gates(repo, "--install-hook", commit_first=False)
    code, _, output = run_gates(repo, "--remove-hook", commit_first=False)
    assert code == 0 and "Hook removido" in output
    assert not hook_file(repo).exists()
    hook_file(repo).write_text("#!/bin/sh\necho meu hook\n")
    code, _, output = run_gates(repo, "--remove-hook", commit_first=False)
    assert code == 0 and "Nenhum hook do kit" in output
    assert hook_file(repo).exists()


# --- o hook em um push de verdade -------------------------------------------------------------------


@pytest.fixture
def hooked(repo, launcher):
    """Repositorio com o hook instalado e o PATH em que `quality-gates` existe."""
    code, _, output = run_gates(repo, "--install-hook", commit_first=False)
    assert code == 0, output
    return repo, os.pathsep.join([str(launcher), os.environ["PATH"]])


def test_push_goes_through_when_the_gates_pass(hooked):
    repo, path = hooked
    append(repo, "README.md", "mais uma linha\n")
    commit(repo, "docs")
    done = push(repo, "origin", "pr", path=path)
    assert done.returncode == 0, done.stderr
    assert "refs/heads/pr" in remote_branches(repo)


def test_the_hook_leaves_the_slow_tests_to_the_ci(hooked):
    repo, path = hooked
    append(repo, "README.md", "mais uma linha\n")
    write(repo, "TESTS_FAIL", "x\n")
    commit(repo, "teste que so o CI roda")
    done = push(repo, "origin", "pr", path=path)
    assert done.returncode == 0, done.stdout + done.stderr


def test_push_is_blocked_when_a_gate_fails_and_the_branch_does_not_reach_the_remote(hooked):
    repo, path = hooked
    append(repo, "README.md", "mais uma linha\n")
    break_lint(repo)
    commit(repo, "quebra o lint")
    done = push(repo, "origin", "pr", path=path)
    assert done.returncode != 0
    assert "project_lint" in done.stdout + done.stderr
    assert "refs/heads/pr" not in remote_branches(repo)


def test_push_is_blocked_with_a_clear_message_when_the_tool_is_not_in_the_path(hooked, tmp_path):
    repo, _ = hooked
    only_git = tmp_path / "so-git"
    only_git.mkdir()
    try:
        (only_git / "git").symlink_to(shutil.which("git"))
    except OSError as exc:
        if getattr(exc, "winerror", None) != 1314:
            raise
        pytest.skip("Esta conta Windows não pode criar links simbólicos.")
    if shutil.which("quality-gates", path=str(only_git)):
        pytest.skip("quality-gates esta no mesmo diretorio do git")
    append(repo, "README.md", "mais uma linha\n")
    commit(repo, "docs")
    done = push(repo, "origin", "pr", path=str(only_git))
    assert done.returncode != 0
    assert "quality-gates nao foi encontrado" in done.stderr
    assert "--no-verify" not in done.stderr  # a mensagem nao ensina o caminho de fuga
    assert "refs/heads/pr" not in remote_branches(repo)


def test_deleting_a_branch_and_sending_a_tag_do_not_run_the_gates(hooked):
    repo, path = hooked
    append(repo, "README.md", "mais uma linha\n")
    commit(repo, "docs")
    assert push(repo, "origin", "pr", path=path).returncode == 0
    break_lint(repo)  # a partir daqui os gates falhariam
    git(repo, "tag", "v1")
    assert push(repo, "origin", "v1", path=path).returncode == 0
    assert push(repo, "origin", "--delete", "pr", path=path).returncode == 0
    assert "refs/heads/pr" not in remote_branches(repo)


def test_no_verify_still_skips_the_hook_and_the_ci_is_the_net(hooked):
    repo, path = hooked
    append(repo, "README.md", "mais uma linha\n")
    break_lint(repo)
    commit(repo, "quebra o lint")
    done = push(repo, "--no-verify", "origin", "pr", path=path)
    assert done.returncode == 0, done.stderr
