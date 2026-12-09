"""Cenarios do modulo Python: nucleo + lint, arquitetura e sem-uso.

Cada teste monta um projeto de exemplo em um repositorio git temporario, aplica uma
mudanca em uma branch e confere que o gate certo, e so ele, acusa o problema.
"""
from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace

import pytest
from helpers import append, commit, failed, git, make_repo, run_gates, write
from quality_gates.common import Context
from quality_gates.profiles import python as python_profile

CUSTOMERS = '''def display_name(first: str, last: str) -> str:
    return f"{first.strip()} {last.strip()}".strip()
'''

PROJECT = {
    "quality-gates.toml": 'profile = "python"\n',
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


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return make_repo(tmp_path, PROJECT)


def test_clean_change_passes(repo):
    append(repo, "app/features/customers/service.py", INITIALS)
    use_in_main(repo, "initials", 'initials("Ana", "Lima")')
    write(repo, "tests/test_initials.py", INITIALS_TEST)
    code, statuses, output = run_gates(repo)
    assert code == 0, output
    assert set(statuses.values()) - {"DESLIGADO"} == {"PASSOU"}, output
    assert len(statuses) == 8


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


# O miolo de `order_total`, copiado como esta.
COPIED_BLOCK = '''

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
'''

# O mesmo miolo com todos os nomes trocados: nenhuma linha fica identica a original.
RENAMED_COPY = '''

def lifetime_value(purchases: list[dict]) -> float:
    amount = 0.0
    for purchase in purchases:
        if purchase["quantity"] <= 0:
            continue
        cost = purchase["price"] * purchase["quantity"]
        if purchase.get("discount"):
            cost = cost * (1 - purchase["discount"])
        amount += cost
    return round(amount, 2)
'''

# Um bloco repetido que ja estava na branch de destino antes do PR.
OLD_CLONE = '''def describe(rows: list[dict]) -> list[str]:
    labels = []
    for row in rows:
        if not row.get("name"):
            continue
        label = row["name"].strip().title()
        if row.get("code"):
            label = f"{label} ({row['code']})"
        if row.get("region"):
            label = f"{label} - {row['region'].upper()}"
        labels.append(label)
    return sorted(labels)
'''


def add_lifetime_value(repo: Path, source: str) -> None:
    append(repo, "app/features/customers/service.py", source)
    use_in_main(repo, "lifetime_value", "lifetime_value([])")
    write(repo, "tests/test_ltv.py", '''from app.features.customers.service import lifetime_value


def test_lifetime_value():
    items = [{"price": 10.0, "quantity": 1, "discount": 0.5}, {"price": 1.0, "quantity": 0}]
    assert lifetime_value(items) == 5.0
''')


def test_copied_block_fails_duplication(repo):
    add_lifetime_value(repo, COPIED_BLOCK)
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"duplicacao"}, output


def test_duplication_detail_points_to_the_new_block(repo):
    add_lifetime_value(repo, COPIED_BLOCK)
    _, statuses, output = run_gates(repo)
    assert failed(statuses) == {"duplicacao"}, output
    # o lado que a branch escreveu vem na frente, com o caminho a partir da raiz
    assert re.search(r"app/features/customers/service\.py:\d+-\d+ repete "
                     r"app/features/orders/service\.py:\d+-\d+ \(\d+ linhas, \d+ da branch\)", output), output


def test_duplication_detail_leaves_out_what_was_already_copied(tmp_path):
    repo = make_repo(tmp_path, {**PROJECT, "app/shared/report_a.py": OLD_CLONE,
                                "app/shared/report_b.py": OLD_CLONE})
    add_lifetime_value(repo, COPIED_BLOCK)
    _, statuses, output = run_gates(repo)
    assert failed(statuses) == {"duplicacao"}, output
    assert "app/features/customers/service.py:" in output
    assert "report_a.py" not in output and "report_b.py" not in output, output


def test_renamed_copy_passes_duplication_by_default(repo):
    add_lifetime_value(repo, RENAMED_COPY)
    code, statuses, output = run_gates(repo)
    assert code == 0, output
    assert statuses["duplicacao"] == "PASSOU"


def test_renamed_copy_fails_duplication_when_the_project_asks(repo):
    write(repo, "quality-gates.toml", 'profile = "python"\nduplication_renamed = true\n')
    add_lifetime_value(repo, RENAMED_COPY)
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"duplicacao"}, output
    assert re.search(r"app/features/customers/service\.py:\d+-\d+ repete com nomes ou valores "
                     r"trocados app/features/orders/service\.py:\d+-\d+", output), output


def test_old_renamed_copy_does_not_block(tmp_path):
    repo = make_repo(tmp_path, {
        **PROJECT,
        "quality-gates.toml": 'profile = "python"\nduplication_renamed = true\n',
        "app/features/customers/service.py": CUSTOMERS + RENAMED_COPY,
    })
    append(repo, "app/features/customers/service.py", INITIALS)
    use_in_main(repo, "initials", 'initials("Ana", "Lima")')
    write(repo, "tests/test_initials.py", INITIALS_TEST)
    code, statuses, output = run_gates(repo)
    assert code == 0, output
    assert statuses["duplicacao"] == "PASSOU"


def clone_that_grew_by_one_line(tmp_path: Path, config: str = "") -> Path:
    # Os dois arquivos ja repetiam `describe` na base. A branch acrescenta uma linha antes do
    # bloco em um deles, igual a que vem antes do bloco no outro: o bloco copiado cresce uma
    # linha, o jscpd o ve como novo, e so essa linha e da branch. Nenhum teste importa os dois
    # arquivos, entao a cobertura minima fica em zero: o cenario e so do gate de duplicacao.
    repo = make_repo(tmp_path, {**PROJECT,
                                "quality-gates.toml": 'profile = "python"\ndiff_coverage_min = 0\n' + config,
                                "app/shared/report_a.py": "TOTAL = 1\n" + OLD_CLONE,
                                "app/shared/report_b.py": "LIMIT = 2\n" + OLD_CLONE})
    write(repo, "app/shared/report_b.py", "TOTAL = 1\n" + OLD_CLONE)
    return repo


def test_old_clone_that_grew_by_one_line_blocks_by_default(tmp_path):
    # O comportamento de sempre: uma linha da branch no bloco basta para ele contar.
    repo = clone_that_grew_by_one_line(tmp_path)
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"duplicacao"}, output
    assert re.search(r"\(\d+ linhas, 1 da branch\)", output), output


def test_old_clone_that_grew_by_one_line_passes_with_a_minimum_share(tmp_path):
    repo = clone_that_grew_by_one_line(tmp_path, "duplication_min_new_share = 0.5\n")
    code, statuses, output = run_gates(repo)
    assert code == 0, output
    assert statuses["duplicacao"] == "PASSOU"
    assert "blocos em que a branch escreveu menos de 50% das linhas (1)" in output, output


def test_copied_block_still_fails_duplication_with_a_minimum_share(repo):
    write(repo, "quality-gates.toml", 'profile = "python"\nduplication_min_new_share = 0.5\n')
    add_lifetime_value(repo, COPIED_BLOCK)
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"duplicacao"}, output
    assert re.search(r"\(\d+ linhas, \d+ da branch\)", output), output


@pytest.mark.parametrize("value", ['"metade"', "1.5", "-0.1", "true"])
def test_duplication_min_new_share_must_be_a_number_from_0_to_1(repo, value):
    write(repo, "quality-gates.toml", f'profile = "python"\nduplication_min_new_share = {value}\n')
    code, _, output = run_gates(repo)
    assert code == 2
    assert "`duplication_min_new_share` em quality-gates.toml deve ser um numero de 0 a 1" in output


def test_old_clone_that_only_shrank_does_not_block(tmp_path):
    # Os dois arquivos ja repetiam o bloco na base. A branch so apaga linhas de dentro de um
    # deles: o conteudo do bloco muda e o jscpd o ve como novo, mas ninguem copiou nada.
    repo = make_repo(tmp_path, {**PROJECT, "app/shared/report_a.py": OLD_CLONE,
                                "app/shared/report_b.py": OLD_CLONE})
    sem_regiao = "".join(linha for linha in OLD_CLONE.splitlines(keepends=True) if "region" not in linha)
    write(repo, "app/shared/report_b.py", sem_regiao)
    code, statuses, output = run_gates(repo)
    assert code == 0, output
    assert statuses["duplicacao"] == "PASSOU"
    assert "so blocos antigos que a branch encolheu" in output


# Duas listas de import iguais nao sao copia de nada: cada arquivo importa o que usa. Os
# `noqa` so existem porque o exemplo nao usa os nomes; o filtro ignora o comentario.
IMPORT_BLOCK = '''from collections import (  # noqa: F401
    ChainMap,
    Counter,
    OrderedDict,
    defaultdict,
    deque,
    namedtuple,
)
from itertools import (  # noqa: F401
    chain,
    count,
    cycle,
    groupby,
    islice,
    repeat,
)
'''


RENAMED_PROJECT = 'profile = "python"\nduplication_renamed = true\n'


def add_modules_with_the_same_imports(repo: Path, double_body: str, triple_body: str,
                                      check: str = "double(2) + triple(2) == 10") -> None:
    write(repo, "app/shared/doubling.py", IMPORT_BLOCK + double_body)
    write(repo, "app/shared/tripling.py", IMPORT_BLOCK + triple_body)
    main = repo / "app/main.py"
    text = main.read_text().replace(
        "import sys\n", "import sys\n\nfrom app.shared.doubling import double\n"
        "from app.shared.tripling import triple\n", 1)
    main.write_text(text + '    sys.stdout.write(str(double(2) + triple(2)) + "\\n")\n')
    write(repo, "tests/test_multiples.py", '''from app.shared.doubling import double
from app.shared.tripling import triple


def test_multiples():
    assert %s
''' % check)


SMALL_DOUBLE = "\n\ndef double(value: int) -> int:\n    return value * 2\n"
SMALL_TRIPLE = "\n\ndef triple(value: int) -> int:\n    return value * 3\n"
LONG_DOUBLE = '''

def double(value: int) -> int:
    total = 0
    extra = 0
    for step in range(value):
        if step % 2:
            total += step * 3
            extra += 1
        elif step % 3:
            total += step * 5
            extra -= 1
        else:
            total += step * 2
        total -= 1
    if extra > 10:
        total = total - extra
    return value * 2 + total
'''
LONG_TRIPLE = LONG_DOUBLE.replace("double", "triple").replace("value * 2", "value * 3")


def test_copied_import_block_does_not_fail_duplication(tmp_path):
    # Com `duplication_renamed`, duas listas de import iguais, coladas em funcoes pequenas,
    # viram um bloco novo para o jscpd. Nao ha o que reaproveitar nelas: o gate nao as cobra.
    repo = make_repo(tmp_path, {**PROJECT, "quality-gates.toml": RENAMED_PROJECT})
    add_modules_with_the_same_imports(repo, SMALL_DOUBLE, SMALL_TRIPLE)
    code, statuses, output = run_gates(repo)
    assert code == 0, output
    assert statuses["duplicacao"] == "PASSOU"
    assert "blocos so de import, que nao se reaproveitam" in output, output


def test_copied_function_next_to_the_same_imports_still_fails_duplication(tmp_path):
    # O import nao serve de abrigo: a funcao copiada ao lado dele continua sendo cobrada.
    repo = make_repo(tmp_path, {**PROJECT, "quality-gates.toml": RENAMED_PROJECT})
    add_modules_with_the_same_imports(repo, LONG_DOUBLE, LONG_TRIPLE,
                                      check="double(40) >= 0 and triple(40) >= 0")
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"duplicacao"}, output
    assert re.search(r"app/shared/(doubling|tripling)\.py:\d+-\d+ repete com nomes ou valores "
                     r"trocados app/shared/(doubling|tripling)\.py:\d+-\d+", output), output


def test_copy_accepted_in_review_warns_and_names_who_accepted(repo):
    add_lifetime_value(repo, COPIED_BLOCK)
    code, statuses, output = run_gates(repo, env={"QUALITY_GATES_DUPLICACAO_ACEITA": "revisora"})
    assert code == 0, output
    assert statuses["duplicacao"] == "AVISO"
    assert "app/features/customers/service.py:" in output
    assert "aceito na revisao por revisora (rotulo `duplicacao-aceita` e aprovacao neste commit)" in output


def test_duplication_renamed_must_be_true_or_false(repo):
    write(repo, "quality-gates.toml", 'profile = "python"\nduplication_renamed = "sim"\n')
    code, _, output = run_gates(repo)
    assert code == 2
    assert "`duplication_renamed` em quality-gates.toml deve ser true ou false" in output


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


LEGACY = '''

def safe_div(a: float, b: float) -> float:
    try:
        return a / b
    except Exception:
        return 0.0


def never_called() -> int:
    return 1
'''


def test_old_problems_in_a_touched_file_do_not_block(tmp_path):
    """Lint em linha antiga e funcao antiga sem uso ja existiam: so o que e novo e cobrado."""
    files = {**PROJECT, "app/features/customers/service.py": CUSTOMERS + LEGACY}
    repo = make_repo(tmp_path, files)
    append(repo, "app/features/customers/service.py", INITIALS)
    use_in_main(repo, "initials", 'initials("Ana", "Lima")')
    write(repo, "tests/test_initials.py", INITIALS_TEST)
    code, statuses, output = run_gates(repo)
    assert code == 0, output
    assert set(statuses.values()) - {"DESLIGADO"} == {"PASSOU"}, output


def test_new_lint_problem_on_a_changed_line_blocks(tmp_path):
    files = {**PROJECT, "app/features/customers/service.py": CUSTOMERS + LEGACY}
    repo = make_repo(tmp_path, files)
    append(repo, "app/features/customers/service.py", '''

def to_int(value: str) -> int:
    try:
        return int(value)
    except Exception:
        return 0
''')
    use_in_main(repo, "to_int", 'to_int("3")')
    write(repo, "tests/test_to_int.py", '''from app.features.customers.service import to_int


def test_to_int():
    assert to_int("3") == 3
    assert to_int("x") == 0
''')
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"lint"}, output
    assert output.count("BLE001") == 1, output  # so o except novo, nao o antigo


def test_old_unused_import_in_a_touched_file_blocks(tmp_path):
    """Codigo sem uso vale no arquivo inteiro que a branch tocou, mesmo em linha antiga."""
    files = {**PROJECT, "app/features/customers/service.py": "import os\n\n\n" + CUSTOMERS}
    repo = make_repo(tmp_path, files)
    append(repo, "app/features/customers/service.py", INITIALS)
    use_in_main(repo, "initials", 'initials("Ana", "Lima")')
    write(repo, "tests/test_initials.py", INITIALS_TEST)
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"lint"}, output
    assert "F401" in output


# --- argumento sem uso: so em linha nova, e nunca em funcao registrada por decorador ---

ROUTER = '''class Router:
    """Imita o roteador de um framework: registra a funcao pelo decorador."""

    def get(self, path: str):
        def register(function):
            function.path = path
            return function

        return register


rotas = Router()
'''

ROUTE = '''

@rotas.get("/customers")
def list_customers(usuario: str) -> list[str]:
    return ["Ana Lima"]
'''

LABEL = '''

def label(first: str, last: str) -> str:
    return first.strip().title()
'''


def test_unused_argument_of_a_function_registered_by_decorator_is_not_charged(repo):
    # como a dependencia de login de uma rota: o corpo nao usa, e nao e codigo morto
    write(repo, "app/shared/router.py", ROUTER)
    write(repo, "app/features/customers/service.py",
          "from app.shared.router import rotas\n\n\n" + CUSTOMERS + ROUTE)
    write(repo, "tests/test_route.py", '''from app.features.customers.service import list_customers


def test_list_customers():
    assert list_customers("ana") == ["Ana Lima"]
    assert list_customers.path == "/customers"
''')
    code, statuses, output = run_gates(repo)
    assert code == 0, output
    assert set(statuses.values()) - {"DESLIGADO"} == {"PASSOU"}, output


def test_unused_argument_on_a_new_line_blocks(repo):
    write(repo, "app/features/customers/service.py", CUSTOMERS + LABEL)
    use_in_main(repo, "label", 'label("ana", "lima")')
    write(repo, "tests/test_label.py", '''from app.features.customers.service import label


def test_label():
    assert label(" ana ", "lima") == "Ana"
''')
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"lint"}, output
    assert "ARG001" in output and "`last`" in output


def test_old_unused_argument_in_a_touched_file_does_not_block(tmp_path):
    # tirar um argumento antigo muda a assinatura e quem chama: nao e conta deste PR
    project = dict(PROJECT)
    project["app/features/customers/service.py"] = CUSTOMERS + LABEL
    project["app/main.py"] = PROJECT["app/main.py"].replace(
        "import display_name", "import display_name, label").replace(
        "{display_name(first, last)}", "{display_name(first, last)}{label(first, last)[:0]}")
    repo = make_repo(tmp_path, project)
    append(repo, "app/features/customers/service.py", INITIALS)
    use_in_main(repo, "initials", 'initials("ana", "lima")')
    write(repo, "tests/test_initials.py", INITIALS_TEST)
    code, statuses, output = run_gates(repo)
    assert code == 0, output
    assert set(statuses.values()) - {"DESLIGADO"} == {"PASSOU"}, output


# --- ponto de entrada fora da pasta do codigo ---

ROOT_MAIN = '''from app.features.customers.service import initials

print(initials("ana", "lima"))
'''


def test_code_used_only_by_the_entry_point_outside_source_counts_as_used(repo):
    write(repo, "app/features/customers/service.py", CUSTOMERS + INITIALS)
    write(repo, "tests/test_initials.py", INITIALS_TEST)
    write(repo, "main.py", ROOT_MAIN)
    code, statuses, output = run_gates(repo)
    assert code == 0, output
    assert statuses["sem-uso"] == "PASSOU", output


def test_without_the_entry_point_the_same_code_is_unused(repo):
    write(repo, "app/features/customers/service.py", CUSTOMERS + INITIALS)
    write(repo, "tests/test_initials.py", INITIALS_TEST)
    write(repo, "main.py", ROOT_MAIN)
    append(repo, "quality-gates.toml", "entry_points = []\n")
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"sem-uso"}, output
    assert "function 'initials' sem uso" in output


# --- Lint fora de `source` e de `tests`: o CI do projeto lint o repositorio todo ---------------

def clean_change(repo: Path) -> None:
    """Uma mudanca limpa em `source`, com uso e teste: nenhum gate acusa."""
    append(repo, "app/features/customers/service.py", INITIALS)
    use_in_main(repo, "initials", 'initials("Ana", "Lima")')
    write(repo, "tests/test_initials.py", INITIALS_TEST)


def test_lint_reaches_a_changed_python_file_outside_source_and_tests(repo):
    write(repo, "scripts/tool.py", "import os\n")
    code, statuses, output = run_gates(repo)
    assert code == 1, output
    assert failed(statuses) == {"lint"}, output
    assert "scripts/tool.py" in output


def test_lint_leaves_an_old_script_alone_when_the_branch_did_not_touch_it(tmp_path):
    repo = make_repo(tmp_path, {**PROJECT, "scripts/old.py": "import os\n"})
    clean_change(repo)
    code, statuses, output = run_gates(repo)
    assert code == 0, output
    assert set(statuses.values()) - {"DESLIGADO"} == {"PASSOU"}, output


def test_lint_outside_source_honors_the_exclude_of_the_project(tmp_path):
    pyproject = PROJECT["pyproject.toml"] + '\n[tool.ruff]\nextend-exclude = ["scripts/generated"]\n'
    repo = make_repo(tmp_path, {**PROJECT, "pyproject.toml": pyproject})
    write(repo, "scripts/generated/out.py", "import os\n")
    code, statuses, output = run_gates(repo)
    assert code == 0, output
    assert statuses["lint"] == "PASSOU", output


def test_lint_reads_the_backslash_paths_that_ruff_prints_on_windows(tmp_path, monkeypatch):
    (tmp_path / "app").mkdir()
    ctx = Context(tmp_path, {"source": "app", "tests": "tests"}, python_profile, "origin/main", {"app/x.py"}, tmp_path)
    windows = SimpleNamespace(returncode=1, stdout="app\\x.py:3:1: E501 Line too long\n", stderr="")
    monkeypatch.setattr(python_profile, "run", lambda cmd, **kw: windows)
    monkeypatch.setattr(Context, "is_new_line", lambda self, path, line: path == "app/x.py" and line == "3")
    status, detail = python_profile.gate_lint(ctx)
    assert status == "FALHOU"
    assert detail == ["app/x.py:3:1: E501 Line too long"]  # e o relatorio sai com a barra normal


def test_unused_reads_the_backslash_paths_that_vulture_prints_on_windows(tmp_path, monkeypatch):
    (tmp_path / "app").mkdir()
    config = {"source": "app", "tests": "tests", "entry_points": [], "ignore_decorators": ["@*.get"]}
    ctx = Context(tmp_path, config, python_profile, "origin/main", {"app/x.py"}, tmp_path)
    windows = SimpleNamespace(returncode=3, stdout="app\\x.py:3: unused function 'orfao' (60% confidence)\n", stderr="")
    monkeypatch.setattr(python_profile, "run", lambda cmd, **kw: windows)
    monkeypatch.setattr(Context, "is_new_line", lambda self, path, line: path == "app/x.py" and line == "3")
    status, detail = python_profile.gate_unused(ctx)
    assert status == "FALHOU"
    assert detail == ["app/x.py:3: function 'orfao' sem uso"]


# --- O gate nao suja a arvore com o `.coverage` -------------------------------------------------

def test_gates_keep_the_coverage_data_file_out_of_the_project(tmp_path, monkeypatch):
    monkeypatch.delenv("COVERAGE_FILE", raising=False)
    # sem `.coverage` no .gitignore: se o arquivo nascesse na raiz, o git o veria
    files = {**PROJECT, ".gitignore": PROJECT[".gitignore"].replace(".coverage\n", "")}
    repo = make_repo(tmp_path, files)
    clean_change(repo)
    code, statuses, output = run_gates(repo)
    assert code == 0, output
    assert statuses["testes"] == "PASSOU", output
    assert not (repo / ".coverage").exists()


def test_a_coverage_file_declared_in_the_environment_is_respected(tmp_path, monkeypatch):
    monkeypatch.delenv("COVERAGE_FILE", raising=False)
    mine = tmp_path / "meus-dados.coverage"
    repo = make_repo(tmp_path, PROJECT)
    clean_change(repo)
    code, _, output = run_gates(repo, env={"COVERAGE_FILE": str(mine)})
    assert code == 0, output
    assert mine.is_file()
    assert not (repo / ".coverage").exists()


# --- Arquivos lidos como UTF-8 qualquer que seja o idioma da maquina (o padrao do Windows e cp1252) ---

# Sem UTF-8 por padrao e com a localidade "C": `read_text()` sem `encoding` le como ASCII e quebra no acento.
NOT_UTF8 = {"PYTHONUTF8": "0", "PYTHONCOERCECLOCALE": "0", "LC_ALL": "C", "LANG": "C", "PYTHONIOENCODING": "utf-8"}


def test_gates_read_the_project_files_as_utf8_whatever_the_machine_locale(tmp_path):
    files = {**PROJECT,
             "quality-gates.toml": '# configuração do projeto\nprofile = "python"\n',
             "pyproject.toml": PROJECT["pyproject.toml"].replace(
                 'version = "0.1.0"', 'version = "0.1.0"\ndescription = "Serviço de pedidos"'),
             "requirements.txt": "# dependências do serviço\ntenacity>=8\n"}
    repo = make_repo(tmp_path, files)
    clean_change(repo)
    code, statuses, output = run_gates(repo, env=NOT_UTF8)
    assert code == 0, output
    assert statuses["dependencias"] == "PASSOU", output  # o manifesto nao mudou: sem falso aviso
    assert set(statuses.values()) - {"DESLIGADO"} == {"PASSOU"}, output

