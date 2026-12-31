"""Comprovar divergência genuína de coleta, retomada e bloqueio de falha em série."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from kit_local import validation
from kit_local.core import run


def check(folder):
    root = Path(folder) / "project"
    root.mkdir()
    (root / "app").mkdir()
    (root / "app/__init__.py").touch()
    (root / "app/sample.py").write_text("def value():\n    return 42\n")
    (root / "quality-gates.toml").write_text(
        'source="app"\ntest_command="{python} -m pytest --cov=app --cov-report=xml:{coverage_report} -q"\n'
    )
    source = root / "test_sample.py"
    for expected in (42, 41):
        source.write_text(f"""import uuid
import pytest
from app.sample import value
@pytest.mark.parametrize('case', [str(uuid.uuid4())])
def test_total(case):
    assert value()=={expected}
""")
        if expected == 42:
            run(["git", "init", "-q", "-b", "main"], cwd=root)
        run(["git", "add", "."], cwd=root)
        run(
            [
                "git",
                "-c",
                "user.name=Kit",
                "-c",
                "user.email=kit@example.invalid",
                "commit",
                "-qm",
                "case",
            ],
            cwd=root,
        )
        report = validation.isolated(
            root,
            "HEAD",
            os.environ["KIT_TEST_IMAGE"],
            {"parallel": True, "workers": 2, "min_tests": 1},
        )
        print(
            json.dumps(
                {
                    "result": report["exit_code"],
                    "attempts": report.get("attempts"),
                    "resources": report.get("resources"),
                }
            ),
            flush=True,
        )
        assert report["exit_code"] == int(expected != 42), report
        assert report["tests"]["executed"] == 1
        if report["capacity"] > 1:
            first, second = report["attempts"]
            assert (
                first["tests"]["executed"] == 0
                and first["tests"]["reason"] == "parallel_collection"
            )
            assert second["tests"]["failed"] == int(expected != 42)


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        check(folder)
