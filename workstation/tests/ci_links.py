"""Ensaio opt-in de três links simulados, Git real offline e Docker local."""

import json
import os
import subprocess
import sys
from kit_local.core import workspace
from pathlib import Path

SERVICES = [
    ("otimizador_capex", "solver"),
    ("back-capex", "api"),
    ("front-capex", "web"),
]


def example(kit, root):
    base = "https://github.com/laboratorio/"
    fixtures = root / "origens"
    projects = root / "Projetos"
    fixtures.mkdir()
    env = dict(os.environ)
    env.update(
        GIT_ALLOW_PROTOCOL="file",
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_CONFIG_COUNT="1",
        GIT_CONFIG_KEY_0="url." + fixtures.as_uri() + "/.insteadOf",
        GIT_CONFIG_VALUE_0=base,
        KIT_HOME=str(root / "privado"),
        KIT_METRICS="1",
    )
    calls = []

    def run(*cmd):
        p = subprocess.run(
            [*kit, *cmd, "--json"],
            env=env,
            cwd=root,
            capture_output=True,
            timeout=240,
            check=False,
        )
        data = json.loads(p.stdout)
        calls.append((cmd[0], data["state"]))
        if p.returncode:
            raise RuntimeError(
                cmd[0], data.get("message"), data.get("issues"), data.get("reasons")
            )
        return data

    def git(repo, *args):
        subprocess.run(
            [
                "git",
                "-c",
                "user.name=Teste",
                "-c",
                "user.email=qa@example.invalid",
                *args,
            ],
            env=env,
            cwd=repo,
            check=True,
            capture_output=True,
        )

    for name, service in SERVICES:
        repo = fixtures / name
        repo.mkdir()
        git(repo, "init", "-qb", "main")
        (repo / "app").mkdir()
        (repo / "tests").mkdir()
        (repo / "app/__init__.py").touch()
        (repo / "app/domain.py").write_text("price = 18\n")
        (repo / "app/ui.py").write_text("title='Teste'\n")
        (repo / "tests/test_price.py").write_text(
            "from app.domain import price\ndef test_cost(): assert price==18\n"
        )
        (repo / "check.py").write_text(
            "from app.domain import price\nassert price==18\n"
        )
        (repo / "index.html").write_text(service)
        git(repo, "add", ".")
        git(repo, "commit", "-qm", "Inicial")
    urls = [base + name for name, _ in SERVICES]
    label = ("--client", "capex")
    result = run("connect", *urls, "--root", str(projects))
    assert (
        result["client"] == "capex"
        and len(result["planned"]) == 3
        and not projects.exists()
    )
    clones = run("connect", *urls, "--root", str(projects), "--apply")
    assert len(clones["cloned"]) == 3 and clones["next"] == "inspect"
    previous = None
    for name, service in SERVICES:
        file = root / (service + ".toml")
        lines = [
            "[kit]",
            'language="python"',
            'source="app"',
            'forbid="app.domain:app.ui"',
            "[services." + service + "]",
            'image="python:3.12-slim"',
            'command=["python","-B","-m","http.server","8000","-d","/code"]',
            'volumes=["./:/code:ro"]',
            'health=["python","-c","from urllib.request import urlopen; assert urlopen(\'http://localhost:8000\').read() == b\''
            + service
            + "'\"]",
            'test=["python","-B","/code/check.py"]',
        ]
        if previous:
            lines += [
                'depends_on=["' + previous + '"]',
                'smoke=["python","-c","from urllib.request import urlopen; assert urlopen(\'http://'
                + previous
                + ":8000').read() == b'"
                + previous
                + "'\"]",
            ]
        if service == "web":
            lines.append("port=8000")
        file.write_text("\n".join(lines))
        params = (
            "profile",
            *label,
            "--project",
            name.replace("_", "-"),
            "--input",
            str(file),
        )
        run(*params)
        run(*params, "--apply")
        previous = service
    mapped = run("connect", *label, "--apply")
    assert mapped["next"] == "prepare" and len(mapped["reused"]) == 3
    flags = ["--no-index"] if os.getenv("KIT_OFFLINE_TEST") == "1" else []
    preview = run("prepare", *label, *flags)
    assert len(preview["services"]) == 3
    try:
        first = run("prepare", *label, "--apply", "--trust", *flags)
        if not flags:
            assert len(first["indexes"]) == 3
        assert first["ready"] and first["validations"]["test"]["ok"]
        second = run("start", *label, "--validate", "--apply")
        assert second["ready"] and second["validations"]["test"]["ok"]
    finally:
        run("finish", *label, "--apply")
    return {
        "result": "passed",
        "repos": 3,
        "services": 3,
        "links": 2,
        "commands": len(calls),
        "agent_calls": 0,
    }


if __name__ == "__main__":
    if os.environ.get("KIT_DOCKER_TESTS") != "1":
        raise SystemExit("Requer Docker local autorizado e KIT_DOCKER_TESTS=1.")
    with workspace(prefix="kit-links-") as tmp:
        print(
            json.dumps(
                example(
                    [sys.executable, "-I", "-m", "kit_local.cli"], Path(tmp).resolve()
                )
            )
        )
