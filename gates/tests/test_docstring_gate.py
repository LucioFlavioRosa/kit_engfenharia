"""Cenarios do gate `docstring` do modulo Python (opcional, desligado por padrao).

Funcao, metodo e classe publicos novos precisam de docstring: e o texto que a busca do
CodeGraph enxerga. O gate cobra so o que nasce no PR e confere que o docstring existe,
nao que e bom.
"""
from __future__ import annotations

from pathlib import Path

import pytest
from helpers import append, failed, make_repo, run_gates, write
from test_python_module import INITIALS, INITIALS_TEST, PROJECT, use_in_main

DOCUMENTED = '''

def initials(first: str, last: str) -> str:
    """Iniciais do nome: primeira letra de cada parte, em maiusculas (sigla, monograma)."""
    return f"{first.strip()[:1]}{last.strip()[:1]}".upper()
'''

GREETER = '''

class Greeter:
    """Saudacao ao cliente: monta a mensagem de boas-vindas (cumprimento, ola)."""

    def __init__(self, name: str) -> None:
        self.name = name

    def greet(self) -> str:
        return f"Ola, {self.name}"
'''

GREETER_TEST = '''from app.features.customers.service import Greeter


def test_greet():
    assert Greeter("Ana").greet() == "Ola, Ana"
'''


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return make_repo(tmp_path, {**PROJECT, "quality-gates.toml": 'profile = "python"\nrequire_docstring = true\n'})


def add_initials(repo: Path, body: str = INITIALS) -> None:
    append(repo, "app/features/customers/service.py", body)
    use_in_main(repo, "initials", 'initials("Ana", "Lima")')
    write(repo, "tests/test_initials.py", INITIALS_TEST)


def test_off_by_default_the_gate_is_reported_as_off(tmp_path):
    repo = make_repo(tmp_path, PROJECT)  # sem require_docstring
    add_initials(repo)  # funcao nova sem docstring
    code, statuses, output = run_gates(repo)
    assert code == 0, output
    assert statuses["docstring"] == "DESLIGADO"
    assert "require_docstring = true" in output


def test_new_public_function_without_docstring_fails_only_this_gate(repo):
    add_initials(repo)
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"docstring"}, output
    assert "app/features/customers/service.py:" in output
    assert "funcao 'initials' sem docstring" in output
    assert "sinonimos" in output  # a linha "Como corrigir" pede o vocabulario do negocio


def test_new_function_with_docstring_passes(repo):
    add_initials(repo, DOCUMENTED)
    code, statuses, output = run_gates(repo)
    assert code == 0, output
    assert statuses["docstring"] == "PASSOU"
    assert set(statuses.values()) == {"PASSOU"}, output


def test_empty_docstring_counts_as_missing(repo):
    add_initials(repo, DOCUMENTED.replace(
        '"""Iniciais do nome: primeira letra de cada parte, em maiusculas (sigla, monograma)."""',
        '"""   """'))
    _code, statuses, output = run_gates(repo)
    # o ruff tambem acusa docstring vazio (D419) no gate lint; aqui importa o gate docstring
    assert "docstring" in failed(statuses), output
    assert "funcao 'initials' sem docstring" in output


def test_old_function_without_docstring_in_a_touched_file_does_not_block(repo):
    # display_name ja existia sem docstring e fica no mesmo arquivo que o PR altera
    add_initials(repo, DOCUMENTED)
    code, statuses, output = run_gates(repo)
    assert code == 0 and statuses["docstring"] == "PASSOU", output
    assert "display_name" not in output


def test_class_without_docstring_and_method_without_docstring_are_both_reported(repo):
    append(repo, "app/features/customers/service.py", GREETER.replace(
        '    """Saudacao ao cliente: monta a mensagem de boas-vindas (cumprimento, ola)."""\n\n', ""))
    use_in_main(repo, "Greeter", 'Greeter("Ana").greet()')
    write(repo, "tests/test_greeter.py", GREETER_TEST)
    _code, statuses, output = run_gates(repo)
    assert failed(statuses) == {"docstring"}, output
    assert "classe 'Greeter' sem docstring" in output
    assert "metodo 'greet' sem docstring" in output
    assert "__init__" not in output  # dunder e privado


def test_documented_class_with_a_documented_method_passes(repo):
    append(repo, "app/features/customers/service.py", GREETER.replace(
        "    def greet(self) -> str:\n",
        '    def greet(self) -> str:\n        """Texto de boas-vindas para o cliente."""\n'))
    use_in_main(repo, "Greeter", 'Greeter("Ana").greet()')
    write(repo, "tests/test_greeter.py", GREETER_TEST)
    code, statuses, output = run_gates(repo)
    assert code == 0 and statuses["docstring"] == "PASSOU", output


def test_private_nested_setter_and_inner_class_are_not_required(repo):
    append(repo, "app/features/customers/service.py", '''

def build_label(first: str, last: str) -> str:
    """Rotulo do cliente: nome e sobrenome juntos (etiqueta, identificacao)."""
    def _join(a: str, b: str) -> str:
        return f"{a} {b}"
    return _join(first, last)


def _helper(value: str) -> str:
    return value.strip()


class Badge:
    """Crachá: texto exibido para o cliente (identificacao, etiqueta)."""

    class Config:
        frozen = True

    def __init__(self) -> None:
        self._text = _helper(" x ")

    @property
    def text(self) -> str:
        """Texto atual do cracha."""
        return self._text

    @text.setter
    def text(self, value: str) -> None:
        self._text = value
''')
    use_in_main(repo, "build_label", 'build_label("Ana", "Lima")')
    main = (repo / "app/main.py").read_text().replace("import build_label", "import Badge, build_label")
    (repo / "app/main.py").write_text(main + '    badge = Badge()\n    badge.text = "x"\n')
    write(repo, "tests/test_label.py", '''from app.features.customers.service import Badge, build_label


def test_label():
    badge = Badge()
    badge.text = "y"
    assert build_label("Ana", "Lima") == "Ana Lima" and badge.text == "y"
''')
    _code, statuses, output = run_gates(repo)
    assert statuses["docstring"] == "PASSOU", output


def test_test_files_inside_the_source_folder_are_not_required_to_have_docstrings(repo):
    add_initials(repo, DOCUMENTED)
    # teste ao lado do codigo, dentro de `source`: o nome do arquivo o identifica como teste
    write(repo, "app/features/customers/test_inline.py", "def test_inline():\n    assert True\n")
    _code, statuses, output = run_gates(repo)
    assert statuses["docstring"] == "PASSOU", output
    assert "test_inline" not in output.split("[PASSOU] docstring")[0].split("[FALHOU] docstring")[-1]


def test_value_that_is_not_true_or_false_is_a_configuration_error(tmp_path):
    repo = make_repo(tmp_path, {**PROJECT, "quality-gates.toml": 'profile = "python"\nrequire_docstring = "sim"\n'})
    add_initials(repo)
    code, _statuses, output = run_gates(repo)
    assert code == 2
    assert "`require_docstring`" in output and "true ou false" in output


def test_gate_is_listed_right_after_lint(repo):
    add_initials(repo, DOCUMENTED)
    _, statuses, _ = run_gates(repo)
    names = list(statuses)
    assert names.index("docstring") == names.index("lint") + 1
