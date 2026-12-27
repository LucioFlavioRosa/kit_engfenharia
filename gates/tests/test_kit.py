"""Testes do proprio kit: configuracao, modulos disponiveis e coerencia de versao."""
from __future__ import annotations

import re

from helpers import GATES_DIR, KIT_ROOT, make_repo, run_gates


def test_reusable_workflow_points_to_this_version():
    init = (GATES_DIR / "quality_gates" / "__init__.py").read_text()
    version = re.search(r'^VERSION = "(.+)"$', init, re.MULTILINE).group(1)
    workflow = (KIT_ROOT / ".github/workflows/quality-gates.yml").read_text()
    refs = re.findall(r"^ *- uses: LucioFlavioRosa/kit_engfenharia/gates@(\S+)$", workflow, re.MULTILINE)
    if re.fullmatch(r"\d+\.\d+\.\d+rc\d+", version):
        assert len(refs) == 1 and re.fullmatch("[0-9a-f]{40}", refs[0])
    else:
        assert refs == [f"v{version}"]


def test_reusable_workflow_and_service_example_check_out_the_pr_head():
    for name in (".github/workflows/quality-gates.yml", "examples/github-workflow.com-servicos.yml"):
        workflow = (KIT_ROOT / name).read_text()
        assert "ref: ${{ github.event.pull_request.head.sha || github.sha }}" in workflow
        assert "fetch-depth: 0" in workflow
        assert "persist-credentials: false" in workflow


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
