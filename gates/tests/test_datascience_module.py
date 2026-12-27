"""Cenarios do modulo de ciencia de dados: os gates de Python mais notebooks, arquivos e modelo.

O projeto de exemplo e o mesmo do modulo Python, com um notebook antigo, um arquivo de
dados antigo e, nos cenarios do modelo, um avaliador de mentira que so copia as
metricas de um arquivo.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from helpers import append, failed, git, make_repo, run_gates, write
from test_python_module import PROJECT as PYTHON_PROJECT

OUTPUT = [{"output_type": "stream", "name": "stdout", "text": ["cliente,cpf\n", "Ana,000\n"]}]


def notebook(*cells: str, outputs: bool = False) -> str:
    """Um notebook do Jupyter com as celulas de codigo dadas."""
    return json.dumps({
        "cells": [{"cell_type": "code", "metadata": {}, "execution_count": None,
                   "source": cell.splitlines(keepends=True), "outputs": OUTPUT if outputs else []}
                  for cell in cells],
        "metadata": {}, "nbformat": 4, "nbformat_minor": 5,
    }, indent=1) + "\n"


OLD_FUNCTION = "def antiga(valor):\n    return valor * 2\n"

PROJECT = {
    **PYTHON_PROJECT,
    "quality-gates.toml": 'profile = "datascience"\n',
    # o que ja estava no repositorio antes do kit nao pode barrar ninguem
    "notebooks/legado.ipynb": notebook("import math\n", OLD_FUNCTION),
    "notebooks/legado_com_resultado.ipynb": notebook("print('ok')\n", outputs=True),
    "dados/legado.csv": "cliente,valor\nAna,10\n",
}


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return make_repo(tmp_path, PROJECT)


def test_untouched_project_passes_and_the_model_gate_is_off(repo):
    write(repo, "README.md", "# Projeto de dados\n")
    code, statuses, output = run_gates(repo)
    assert code == 0, output
    assert statuses.pop("modelo") == "DESLIGADO", output
    assert set(statuses.values()) - {"DESLIGADO"} == {"PASSOU"}, output
    assert {"notebooks", "arquivos", "lint", "testes", "complexidade"} <= set(statuses), output
    assert "modulo datascience" in output


# --- notebooks ---

def test_clean_notebook_passes(repo):
    write(repo, "notebooks/analise.ipynb", notebook(
        "%matplotlib inline\nimport pandas as pd\n",
        "%%bash\necho 'def nao_e_python'\n",
        "!pip list\ntotal = 1 + 1\n"))
    code, statuses, output = run_gates(repo)
    assert code == 0, output
    assert statuses["notebooks"] == "PASSOU", output
    assert "1 notebook(s) conferido(s)" in output


def test_notebook_with_saved_output_fails(repo):
    write(repo, "notebooks/analise.ipynb", notebook("clientes.head()\n", "total = 1\n", outputs=True))
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"notebooks"}, output
    assert "notebooks/analise.ipynb: 2 celula(s) com resultado salvo" in output


def test_new_function_or_class_in_a_notebook_fails(repo):
    write(repo, "notebooks/analise.ipynb", notebook(
        "!pip list\ndef limpar(tabela):\n    return tabela\n",
        "class Modelo:\n    pass\n"))
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"notebooks"}, output
    assert "funcao ou classe nova no notebook: Modelo, limpar" in output


def test_old_function_in_a_touched_notebook_does_not_block(repo):
    write(repo, "notebooks/legado.ipynb", notebook("import math\n", OLD_FUNCTION, "total = antiga(2)\n"))
    code, statuses, output = run_gates(repo)
    assert code == 0, output
    assert statuses["notebooks"] == "PASSOU", output


def test_new_function_in_an_old_notebook_names_only_the_new_one(repo):
    write(repo, "notebooks/legado.ipynb", notebook(
        "import math\n", OLD_FUNCTION, "def recente(valor):\n    return valor + 1\n"))
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"notebooks"}, output
    assert "funcao ou classe nova no notebook: recente" in output
    assert "antiga" not in output


def test_touching_an_old_notebook_with_output_asks_to_clean_it(repo):
    # limpar e um comando: quem mexe no notebook deixa ele sem resultado
    write(repo, "notebooks/legado_com_resultado.ipynb", notebook("print('ok')\n", "x = 1\n", outputs=True))
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"notebooks"}, output


def test_notebook_in_a_folder_allowed_to_keep_outputs_passes(repo):
    append(repo, "quality-gates.toml", 'notebook_outputs_allowed = ["relatorios/**"]\n')
    write(repo, "relatorios/resultado.ipynb", notebook("grafico()\n", outputs=True))
    code, statuses, output = run_gates(repo)
    assert code == 0, output
    assert statuses["notebooks"] == "PASSOU", output


def test_broken_notebook_fails(repo):
    write(repo, "notebooks/quebrado.ipynb", '{"cells": [\n')
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"notebooks"}, output
    assert "notebooks/quebrado.ipynb: nao e um notebook valido" in output


# --- arquivos ---

def test_data_file_outside_the_tests_folder_fails(repo):
    write(repo, "dados/clientes.csv", "cliente,valor\nBia,20\n")
    write(repo, "modelos/classificador.pkl", "binario de mentira\n")
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"arquivos"}, output
    assert "dados/clientes.csv: arquivo de dados ou de modelo (.csv) dentro do git" in output
    assert "modelos/classificador.pkl: arquivo de dados ou de modelo (.pkl) dentro do git" in output
    assert "legado.csv" not in output


def test_small_sample_inside_the_tests_folder_passes(repo):
    write(repo, "tests/amostras/clientes.csv", "cliente,valor\nBia,20\n")
    code, statuses, output = run_gates(repo)
    assert code == 0, output
    assert statuses["arquivos"] == "PASSOU", output


def test_file_above_the_size_limit_fails(repo):
    append(repo, "quality-gates.toml", "max_file_kb = 2\n")
    write(repo, "docs/guia.md", "linha de documentacao\n" * 200)  # cerca de 4 KB
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"arquivos"}, output
    assert "docs/guia.md: 4 KB, acima do limite de 2 KB" in output


def test_sample_in_the_tests_folder_still_has_a_size_limit(repo):
    append(repo, "quality-gates.toml", "max_file_kb = 2\n")
    write(repo, "tests/amostras/grande.csv", "cliente,valor\n" + "Bia,20\n" * 600)
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"arquivos"}, output
    assert "tests/amostras/grande.csv" in output and "acima do limite" in output


def test_file_tracked_by_git_lfs_passes(repo, monkeypatch):
    # O gate consulta git check-attr. O filtro global da máquina pode exigir o binário
    # git-lfs já no git add, antes de o gate receber o ponteiro sintético do teste.
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    write(repo, ".gitattributes", "*.pkl filter=lfs diff=lfs merge=lfs -text\n")
    write(repo, "modelos/classificador.pkl", "version https://git-lfs.github.com/spec/v1\n")
    code, statuses, output = run_gates(repo)
    assert code == 0, output
    assert statuses["arquivos"] == "PASSOU", output


# --- modelo ---

EVALUATOR = '''"""Avaliador de mentira: as metricas do "modelo" estao em modelo.json."""
import shutil
import sys

shutil.copy("modelo.json", sys.argv[1])
'''

MODEL_CONFIG = '''profile = "datascience"
model_command = "{python} avaliar.py {model_report}"
model_baseline = "metricas/referencia.json"
model_higher_is_better = ["auc"]
model_lower_is_better = ["rmse"]
'''


def metrics(auc: float = 0.9, rmse: float = 2.0) -> str:
    return json.dumps({"auc": auc, "rmse": rmse, "observacao": "campo que nao e numero"}) + "\n"


@pytest.fixture
def model_repo(tmp_path: Path) -> Path:
    return make_repo(tmp_path, {**PROJECT, "quality-gates.toml": MODEL_CONFIG, "avaliar.py": EVALUATOR,
                                "modelo.json": metrics(), "metricas/referencia.json": metrics()})


def test_metric_equal_to_the_reference_passes(model_repo):
    write(model_repo, "README.md", "# Projeto de dados\n")
    code, statuses, output = run_gates(model_repo)
    assert code == 0, output
    assert statuses["modelo"] == "PASSOU", output
    assert "auc: 0.9 (referencia 0.9, maior e melhor)" in output
    assert "rmse: 2 (referencia 2, menor e melhor)" in output


def test_worse_metric_fails(model_repo):
    write(model_repo, "modelo.json", metrics(auc=0.85))
    code, statuses, output = run_gates(model_repo)
    assert code == 1
    assert failed(statuses) == {"modelo"}, output
    assert "a metrica piorou: auc" in output
    assert "auc: 0.85 (referencia 0.9, maior e melhor)" in output


def test_metric_where_lower_is_better_fails_when_it_goes_up(model_repo):
    write(model_repo, "modelo.json", metrics(rmse=2.5))
    code, statuses, output = run_gates(model_repo)
    assert code == 1
    assert failed(statuses) == {"modelo"}, output
    assert "a metrica piorou: rmse" in output


def test_small_drop_inside_the_tolerance_passes(model_repo):
    append(model_repo, "quality-gates.toml", "model_tolerance = 0.02\n")  # 2% da referencia
    write(model_repo, "modelo.json", metrics(auc=0.89))
    code, statuses, output = run_gates(model_repo)
    assert code == 0, output
    assert statuses["modelo"] == "PASSOU", output


def test_better_metric_passes_and_asks_to_lock_the_gain(model_repo):
    write(model_repo, "modelo.json", metrics(auc=0.95))
    code, statuses, output = run_gates(model_repo)
    assert code == 0, output
    assert statuses["modelo"] == "PASSOU", output
    assert "melhorou: auc. Atualize metricas/referencia.json para travar o ganho." in output


def test_lowering_the_reference_in_the_same_pr_is_a_warning(model_repo):
    write(model_repo, "modelo.json", metrics(auc=0.85))
    write(model_repo, "metricas/referencia.json", metrics(auc=0.85))
    code, statuses, output = run_gates(model_repo)
    assert code == 0, output  # nao bloqueia: quem aprova e o revisor obrigatorio do arquivo
    assert statuses["modelo"] == "AVISO", output
    assert "a referencia foi afrouxada neste PR: auc de 0.9 para 0.85" in output


def test_evaluation_does_not_run_when_no_model_file_changed(model_repo):
    append(model_repo, "quality-gates.toml", 'model_paths = ["treino/**", "modelo.json"]\n')
    write(model_repo, "avaliar.py", "raise SystemExit('nao deveria rodar')\n")
    code, statuses, output = run_gates(model_repo)
    assert code == 0, output
    assert statuses["modelo"] == "PULADO", output
    assert "nenhum arquivo do modelo mudou: a avaliacao nao rodou." in output


def test_evaluation_runs_when_a_model_file_changed(model_repo):
    append(model_repo, "quality-gates.toml", 'model_paths = ["treino/**", "modelo.json"]\n')
    write(model_repo, "modelo.json", metrics(auc=0.5))
    code, statuses, output = run_gates(model_repo)
    assert code == 1
    assert failed(statuses) == {"modelo"}, output


def test_evaluation_that_breaks_fails(model_repo):
    write(model_repo, "avaliar.py", "raise SystemExit('conjunto de validacao nao encontrado')\n")
    code, statuses, output = run_gates(model_repo)
    assert code == 1
    assert failed(statuses) == {"modelo"}, output
    assert "a avaliacao do modelo falhou:" in output
    assert "conjunto de validacao nao encontrado" in output


def test_missing_reference_fails_and_shows_what_was_measured(model_repo):
    git(model_repo, "rm", "-q", "metricas/referencia.json")
    code, statuses, output = run_gates(model_repo)
    assert code == 1
    assert failed(statuses) == {"modelo"}, output
    assert 'referencia nao encontrada em metricas/referencia.json' in output
    assert '{"auc": 0.9, "rmse": 2.0}' in output


def test_metric_missing_from_the_evaluation_fails(model_repo):
    write(model_repo, "modelo.json", json.dumps({"auc": 0.9}) + "\n")
    code, statuses, output = run_gates(model_repo)
    assert code == 1
    assert failed(statuses) == {"modelo"}, output
    assert "metrica sem valor na avaliacao ou na referencia: rmse" in output


def test_model_command_without_reference_or_metrics_is_a_setup_error(repo):
    append(repo, "quality-gates.toml", 'model_command = "{python} avaliar.py {model_report}"\n')
    code, _, output = run_gates(repo)
    assert code == 2, output
    assert "o gate do modelo precisa" in output
