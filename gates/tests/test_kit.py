"""Testes do proprio kit: configuracao, modulos disponiveis e coerencia de versao."""
from __future__ import annotations

import re

from helpers import GATES_DIR, KIT_ROOT, make_repo, run_gates


def test_reusable_workflow_points_to_this_version():
    init = (GATES_DIR / "quality_gates" / "__init__.py").read_text()
    version = re.search(r'^VERSION = "(.+)"$', init, re.M).group(1)
    workflow = (KIT_ROOT / ".github/workflows/quality-gates.yml").read_text()
    assert f"/gates@v{version}\n" in workflow


def test_missing_config_file_is_a_setup_error(tmp_path):
    repo = make_repo(tmp_path, {"README.md": "projeto sem configuracao\n"})
    code, statuses, output = run_gates(repo)
    assert code == 2
    assert statuses == {}
    assert "quality-gates.toml nao encontrado" in output


def test_unknown_language_module_is_a_setup_error(tmp_path):
    repo = make_repo(tmp_path, {"quality-gates.toml": 'profile = "cobol"\n'})
    code, _, output = run_gates(repo)
    assert code == 2
    assert "modulo de linguagem 'cobol' nao existe. Disponiveis: datascience, python, typescript" in output


def test_core_alone_requires_the_source_folder(tmp_path):
    repo = make_repo(tmp_path, {"quality-gates.toml": 'test_command = "true"\n'})
    code, _, output = run_gates(repo)
    assert code == 2
    assert "declare `source`" in output


def test_core_alone_requires_a_test_command(tmp_path):
    repo = make_repo(tmp_path, {"quality-gates.toml": 'source = "src"\n', "src/a.txt": "x\n"})
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert statuses["testes"] == "FALHOU"
    assert "`test_command` nao declarado" in output
