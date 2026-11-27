"""Cenarios de regressao dos gates.

Cada teste monta um projeto de exemplo em um repositorio git temporario, aplica uma
mudanca em uma branch e confere que o gate certo, e so ele, acusa o problema.
Rode antes de publicar uma versao do kit:  pytest gates/tests -q
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "run_gates.py"
CI_VARIABLES = ("GITHUB_ACTIONS", "GITHUB_BASE_REF", "GITHUB_STEP_SUMMARY",
                "TF_BUILD", "SYSTEM_PULLREQUEST_TARGETBRANCH", "AGENT_TEMPDIRECTORY")

CUSTOMERS = '''def display_name(first: str, last: str) -> str:
    return f"{first.strip()} {last.strip()}".strip()
'''

PROJECT = {
    "pyproject.toml": '''[project]
name = "sample"
version = "0.1.0"
requires-python = ">=3.11"

[tool.importlinter]
root_package = "app"

[[tool.importlinter.contracts]]
name = "Funcionalidades nao importam umas das outras"
type = "independence"
modules = ["app.features.*"]

[[tool.importlinter.contracts]]
name = "Camadas: main > features > shared"
type = "layers"
layers = ["app.main", "app.features", "app.shared"]
''',
    ".gitignore": "__pycache__/\n.pytest_cache/\n.coverage\n.ruff_cache/\n",
    "app/__init__.py": "",
    "app/shared/__init__.py": "",
    "app/features/__init__.py": "",
    "app/features/orders/__init__.py": "",
    "app/features/customers/__init__.py": "",
    "tests/__init__.py": "",
    "app/shared/money.py": '''def round_money(value: float) -> float:
    return round(value + 1e-9, 2)
''',
    "app/features/orders/service.py": '''from app.shared.money import round_money


def order_total(items: list[dict]) -> float:
    total = 0.0
    for item in items:
        if item["quantity"] <= 0:
            continue
        price = item["price"] * item["quantity"]
        if item.get("discount"):
            price = price * (1 - item["discount"])
        total += price
    return round_money(total)
''',
    "app/features/customers/service.py": CUSTOMERS,
    "app/main.py": '''import sys

from app.features.customers.service import display_name
from app.features.orders.service import order_total


def summary(first: str, last: str, items: list[dict]) -> str:
    return f"{display_name(first, last)}: {order_total(items)}"


if __name__ == "__main__":  # pragma: no cover
    sys.stdout.write(summary("Ana", "Lima", [{"price": 10.0, "quantity": 2}]) + "\\n")
''',
    "tests/test_app.py": '''from app.main import summary


def test_summary():
    items = [{"price": 10.0, "quantity": 2, "discount": 0.5}, {"price": 1.0, "quantity": 0}]
    assert summary(" Ana ", "Lima", items) == "Ana Lima: 10.0"
''',
}

INITIALS = '''

def initials(first: str, last: str) -> str:
    return f"{first.strip()[:1]}{last.strip()[:1]}".upper()
'''

INITIALS_TEST = '''from app.features.customers.service import initials


def test_initials():
    assert initials("ana", "lima") == "AL"
'''


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True)


def write(repo: Path, relative: str, content: str) -> None:
    path = repo / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)


def append(repo: Path, relative: str, content: str) -> None:
    with open(repo / relative, "a") as handle:
        handle.write(content)


def commit(repo: Path, message: str) -> None:
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--allow-empty", "-m", message)


def use_in_main(repo: Path, function: str, call: str) -> None:
    """Chama a funcao nova a partir do ponto de entrada, para ela contar como usada."""
    main = repo / "app/main.py"
    names = ", ".join(sorted(["display_name", function]))
    text = main.read_text().replace("import display_name", f"import {names}")
    main.write_text(text + f'    sys.stdout.write(str({call}) + "\\n")\n')


def classify(branches: int) -> str:
    lines = ["", "", "def classify(score: int) -> str:"]
    for index in range(branches):
        lines.append(f"    {'if' if index == 0 else 'elif'} score < {(index + 1) * 5}:")
        lines.append(f"        return 'faixa-{index}'")
    lines.append("    return 'topo'")
    return "\n".join(lines) + "\n"


CLASSIFY_TEST = '''from app.features.customers.service import classify


def test_classify():
    results = {classify(score) for score in range(0, 120, 5)}
    assert "faixa-0" in results
'''


def add_classify(repo: Path, branches: int) -> None:
    write(repo, "app/features/customers/service.py", CUSTOMERS + classify(branches))
    if "classify" not in (repo / "app/main.py").read_text():
        use_in_main(repo, "classify", "classify(3)")
    write(repo, "tests/test_classify.py", CLASSIFY_TEST)


def run_gates(repo: Path, *args: str, env: dict | None = None):
    """Commita o que mudou e roda os gates. Devolve (codigo de saida, {gate: status}, saida)."""
    commit(repo, "mudanca do PR")
    clean = {k: v for k, v in os.environ.items() if k not in CI_VARIABLES}
    proc = subprocess.run([sys.executable, str(SCRIPT), *args], cwd=repo, text=True,
                          capture_output=True, env={**clean, **(env or {})})
    output = proc.stdout + proc.stderr
    statuses = {name: status for status, name in
                re.findall(r"^\[(PASSOU|FALHOU|AVISO)\] (\S+)$", output, re.M)}
    return proc.returncode, statuses, output


def failed(statuses: dict) -> set[str]:
    return {name for name, status in statuses.items() if status == "FALHOU"}


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """Projeto de exemplo na branch `pr`, com `main` publicada em um remoto local."""
    project = tmp_path / "project"
    for relative, content in PROJECT.items():
        write(project, relative, content)
    git(project, "init", "-q", "-b", "main")
    git(project, "config", "user.email", "kit@example.com")
    git(project, "config", "user.name", "kit")
    commit(project, "base")
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    git(project, "remote", "add", "origin", str(remote))
    git(project, "push", "-q", "-u", "origin", "main")
    git(project, "checkout", "-q", "-b", "pr")
    return project


def test_clean_change_passes(repo):
    append(repo, "app/features/customers/service.py", INITIALS)
    use_in_main(repo, "initials", 'initials("Ana", "Lima")')
    write(repo, "tests/test_initials.py", INITIALS_TEST)
    code, statuses, output = run_gates(repo)
    assert code == 0, output
    assert set(statuses.values()) == {"PASSOU"}, output
    assert len(statuses) == 7


def test_untested_change_fails_only_the_tests_gate(repo):
    append(repo, "app/features/customers/service.py", INITIALS)
    use_in_main(repo, "initials", 'initials("Ana", "Lima")')
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"testes"}, output


def test_feature_importing_another_feature_fails_architecture(repo):
    write(repo, "app/features/customers/service.py",
          "from app.features.orders.service import order_total\n\n\n" + CUSTOMERS + '''

def customer_total(items: list[dict]) -> float:
    return order_total(items)
''')
    use_in_main(repo, "customer_total", "customer_total([])")
    write(repo, "tests/test_total.py", '''from app.features.customers.service import customer_total


def test_customer_total():
    assert customer_total([{"price": 5.0, "quantity": 2}]) == 10.0
''')
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"arquitetura"}, output


def test_copied_block_fails_duplication(repo):
    append(repo, "app/features/customers/service.py", '''

def lifetime_value(items: list[dict]) -> float:
    total = 0.0
    for item in items:
        if item["quantity"] <= 0:
            continue
        price = item["price"] * item["quantity"]
        if item.get("discount"):
            price = price * (1 - item["discount"])
        total += price
    return round(total, 2)
''')
    use_in_main(repo, "lifetime_value", "lifetime_value([])")
    write(repo, "tests/test_ltv.py", '''from app.features.customers.service import lifetime_value


def test_lifetime_value():
    items = [{"price": 10.0, "quantity": 1, "discount": 0.5}, {"price": 1.0, "quantity": 0}]
    assert lifetime_value(items) == 5.0
''')
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"duplicacao"}, output


def test_function_born_above_the_limit_fails_complexity(repo):
    add_classify(repo, 17)
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"complexidade"}, output
    assert "nasceu com complexidade 18" in output


def test_complex_function_cannot_get_worse(repo):
    git(repo, "checkout", "-q", "main")
    add_classify(repo, 17)
    commit(repo, "funcao complexa ja existente")
    git(repo, "push", "-q", "origin", "main")
    git(repo, "checkout", "-q", "-B", "pr")
    add_classify(repo, 19)
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"complexidade"}, output
    assert "piorou de 18 para 20" in output


def test_complex_function_may_improve(repo):
    git(repo, "checkout", "-q", "main")
    add_classify(repo, 17)
    commit(repo, "funcao complexa ja existente")
    git(repo, "push", "-q", "origin", "main")
    git(repo, "checkout", "-q", "-B", "pr")
    add_classify(repo, 16)
    code, statuses, output = run_gates(repo)
    assert code == 0, output
    assert statuses["complexidade"] == "PASSOU"


def test_code_nobody_calls_fails_unused(repo):
    append(repo, "app/features/customers/service.py", INITIALS)
    write(repo, "tests/test_initials.py", INITIALS_TEST)
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"sem-uso"}, output
    assert "function 'initials' sem uso" in output


def test_new_dependency_only_warns(repo):
    write(repo, "requirements.txt", "tenacity>=8\n")
    code, statuses, output = run_gates(repo)
    assert code == 0, output
    assert statuses["dependencias"] == "AVISO"
    assert "tenacity" in output


def test_undeclared_architecture_fails(repo):
    pyproject = (repo / "pyproject.toml").read_text().split("[tool.importlinter]")[0]
    write(repo, "pyproject.toml", pyproject)
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"arquitetura"}, output
    assert "arquitetura nao declarada" in output


@pytest.mark.parametrize("env", [
    {"GITHUB_ACTIONS": "true", "GITHUB_BASE_REF": "main"},
    {"TF_BUILD": "True", "SYSTEM_PULLREQUEST_TARGETBRANCH": "refs/heads/main"},
    {"TF_BUILD": "True", "SYSTEM_PULLREQUEST_TARGETBRANCH": "main"},
], ids=["github-actions", "azure-repos", "azure-pipelines-com-github"])
def test_target_branch_is_detected_in_ci(repo, tmp_path, env):
    append(repo, "app/features/customers/service.py", INITIALS)
    use_in_main(repo, "initials", 'initials("Ana", "Lima")')
    code, statuses, output = run_gates(repo, env={**env, "AGENT_TEMPDIRECTORY": str(tmp_path)})
    assert code == 1
    assert failed(statuses) == {"testes"}, output


def test_explicit_base_overrides_detection(repo):
    append(repo, "app/features/customers/service.py", INITIALS)
    use_in_main(repo, "initials", 'initials("Ana", "Lima")')
    write(repo, "tests/test_initials.py", INITIALS_TEST)
    code, _, output = run_gates(repo, "--base", "main")
    assert code == 0, output


def test_missing_base_is_a_setup_error(repo):
    code, statuses, output = run_gates(repo, "--base", "origin/nao-existe")
    assert code == 2
    assert statuses == {}
    assert "Ambiente incompleto" in output


def test_reusable_workflow_points_to_this_version():
    version = re.search(r'^VERSION = "(.+)"$', SCRIPT.read_text(), re.M).group(1)
    workflow = (SCRIPT.parents[1] / ".github/workflows/quality-gates.yml").read_text()
    assert f"/gates@v{version}\n" in workflow
