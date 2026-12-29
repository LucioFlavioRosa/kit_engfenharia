"""A instalação conjunta e o exemplo de consultoria precisam concordar com o wheel."""

import tomllib
from pathlib import Path

from quality_gates import VERSION
from quality_gates.cross_review import Policy

ROOT = Path(__file__).resolve().parents[2]


def test_workstation_dependencies_and_example_follow_installed_gates():
    with (ROOT / "workstation/pyproject.toml").open("rb") as stream:
        package = tomllib.load(stream)["project"]
    with (ROOT / "examples/consultoria/kit.toml").open("rb") as stream:
        profile = tomllib.load(stream)["kit"]
    assert f"quality-gates=={VERSION}" in package["dependencies"]
    assert profile["version"] == VERSION
    assert Policy().progressive is False
