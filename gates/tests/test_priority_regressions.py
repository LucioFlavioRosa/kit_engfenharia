"""Regressões dos gates que comparam a mudança com a base."""
from pathlib import Path

import pytest

from helpers import commit, git, make_repo, write
from quality_gates.common import Context, SetupError, changed_files
from quality_gates.core import gate_complexity, gate_dependencies, gate_tests
from quality_gates.profiles import datascience, python


@pytest.fixture
def context(tmp_path, monkeypatch):
    root = make_repo(tmp_path, {"requirements.txt": "requests==2.31.0\n"})
    monkeypatch.chdir(root)
    artifacts = tmp_path / "reports"
    artifacts.mkdir()
    return Context(root, {"source": "app", "complexity_limit": 15,
                          "manifests": ["requirements*.txt"]}, python, "origin/main", set(), artifacts)


def method(class_name: str, branches: int) -> str:
    conditions = "".join(f"        if x == {i}:\n            return {i}\n" for i in range(branches))
    return f"class {class_name}:\n    def calculate(self, x):\n{conditions}        return -1\n\n"


def test_methods_with_same_name_keep_separate_complexity(context):
    path = "app/service.py"
    write(context.root, path, method("A", 20) + method("B", 15))
    commit(context.root, "baseline")
    context.merge_base = "HEAD"
    write(context.root, path, method("A", 20) + method("B", 18))
    context.changed = {path}
    assert gate_complexity(context) == (
        "FALHOU", ["app/service.py: B.calculate piorou de 16 para 19 (limite 15)"]
    )


def test_complexity_uses_previous_file_on_rename(context):
    write(context.root, "app/original.py", method("A", 20))
    commit(context.root, "baseline")
    context.merge_base = "HEAD"
    git(context.root, "mv", "app/original.py", "app/renamed.py")
    context.changed = changed_files(context.merge_base)
    assert gate_complexity(context) == ("PASSOU", [])


@pytest.mark.parametrize("version", ["requests==2.32.0\n", None])
def test_manifest_version_change_or_deletion_warns(context, version):
    path = context.root / "requirements.txt"
    if version is None:
        path.unlink()
    else:
        path.write_text(version)
    status, details = gate_dependencies(context)
    assert status == "AVISO"
    assert "requirements.txt" in details[0]


@pytest.mark.parametrize("metric", ["NaN", "Infinity", "-Infinity", "1e1000"])
def test_model_metrics_must_be_finite(metric):
    with pytest.raises(SetupError, match="deve ser finita"):
        datascience._metrics(f'{{"auc": {metric}}}', "referencia")


def test_model_rechecks_reference_outside_model_paths(context):
    context.config.update(datascience.DEFAULTS, model_command="exit 19",
                          model_baseline="metrics.json", model_higher_is_better=["auc"],
                          model_paths=["app/**"])
    context.changed = {"metrics.json"}
    status, details = datascience.gate_model(context)
    assert status == "FALHOU"
    assert details[0] == "a avaliacao do modelo falhou:"


def test_skipped_coverage_preserves_existing_file(context):
    context.config.update(test_command="echo {changed_files}", coverage_report="old.info")
    write(context.root, "old.info", "existing contents")
    assert gate_tests(context)[0] == "PULADO"
    assert Path("old.info").read_text() == "existing contents"


def test_coverage_requires_fresh_report_without_removing_the_old_one(context):
    context.config.update(test_command="echo no report", coverage_report="old.info")
    write(context.root, "old.info", "existing contents")
    status, details = gate_tests(context)
    assert status == "FALHOU"
    assert "nao gerou o relatorio" in details[0]
    assert Path("old.info").read_text() == "existing contents"


def test_fixed_coverage_report_cannot_be_a_tracked_file(context):
    context.config.update(test_command="echo no report", coverage_report="requirements.txt")
    with pytest.raises(SetupError, match="fora dos arquivos versionados"):
        gate_tests(context)
    assert Path("requirements.txt").read_text() == "requests==2.31.0\n"


@pytest.mark.skipif(__import__("sys").platform == "win32", reason="NTFS não aceita tabulação no nome via Win32")
def test_changed_files_keeps_git_paths_with_tabs(context):
    path = "app/with\ttab.py"
    write(context.root, path, "# versão inicial\n")
    assert path in changed_files(context.merge_base)
    commit(context.root, "tab in file name")
    assert path in changed_files(context.merge_base)
