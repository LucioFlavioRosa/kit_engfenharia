"""Regressões de prévia RC7. Nenhum repositório de cliente é necessário."""

import json

import pytest

from kit_local import images, probes, qualification
from kit_local.core import Blocked


def front(root, option="false"):
    folder = root / "uma aplicação"
    folder.mkdir(parents=True)
    (folder / "package.json").write_text(
        json.dumps(
            {"scripts": {"test": "vitest run"}, "devDependencies": {"vitest": "2.0.0"}}
        )
    )
    (folder / "pnpm-lock.yaml").write_text(
        "lockfileVersion: '9.0'\npackages:\n  vitest@2.0.0:\n    resolution: {integrity: sha512-AAAA}\n"
    )
    (folder / "pnpm-workspace.yaml").write_text(
        "onlyBuiltDependencies: [esbuild]\nstrictDepBuilds: " + option
    )
    return folder


@pytest.mark.parametrize("value", ["true", "false"])
def test_w01(tmp_path, value):
    files, cmd = images.inputs(front(tmp_path, value), "pnpm")
    assert "--ignore-scripts" in cmd
    assert b"esbuild" not in files["pnpm-workspace.yaml"]


def test_w01_bad(tmp_path):
    with pytest.raises(Blocked, match="pnpm-workspace.yaml.*strictDepBuilds"):
        images.inputs(front(tmp_path, '"false"'), "pnpm")


def test_w03(tmp_path):
    folder = front(tmp_path)
    assert probes.browser_root(tmp_path) == folder
    assert qualification.recipe(tmp_path)[0] == "pnpm"
    (tmp_path / "z").mkdir()
    (tmp_path / "z" / "package.json").write_text("{}")
    with pytest.raises(Blocked):
        probes.browser_root(tmp_path)
    (tmp_path / "quality-gates.toml").write_text(
        'project_dir="uma aplicação"', encoding="utf8"
    )
    assert qualification.recipe(tmp_path)[0] == "pnpm"


def test_w02_w05(tmp_path):
    from kit_local import discovery

    web = tmp_path / "ui"
    front(web, "unsafe")
    api = tmp_path / "srv"
    api.mkdir()
    compose = api / "compose.yaml"
    compose.write_text(
        "services:\n  db:\n    image: postgres:17-alpine\n    container_name: fixed\n    privileged: true\n"
    )
    report = discovery.inspect({"a": api, "b": web})
    assert report == discovery.inspect({"b": web, "a": api})
    assert {"compose.unsafe", "dependency.invalid"} <= {
        item["code"] for item in report["blockers"]
    }
    compose.write_text(compose.read_text().replace("    privileged: true\n", ""))
    assert (
        discovery.inspect({"a": api})["components"]["a"]["services"]["db"]["role"]
        == "postgres"
    )


@pytest.mark.parametrize(("version", "legacy"), [("2.1.4", True), ("4.1.11", False)])
def test_vitest_flags(tmp_path, version, legacy):
    folder = front(tmp_path)
    package = folder / "package.json"
    data = json.loads(package.read_bytes())
    data["devDependencies"]["vitest"] = "^" + version
    package.write_text(json.dumps(data))
    lock = folder / "pnpm-lock.yaml"
    lock.write_text(lock.read_text().replace("vitest@2.0.0", "vitest@" + version))
    command = qualification.recipe(tmp_path)[3]
    assert ("--minWorkers" in command) == legacy
    assert "--maxWorkers=2" in command and "--reporter=junit" in command
