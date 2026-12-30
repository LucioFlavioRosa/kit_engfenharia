"""Jornada Docker pela CLI instalada. Requer autorização e usa apenas o exemplo local."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

SAMPLE = Path(__file__).resolve().parents[2] / "examples/consultoria"


def journey(folder):
    env = dict(
        os.environ,
        KIT_HOME=str(folder / "state"),
        GIT_TERMINAL_PROMPT="0",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_CONFIG_NOSYSTEM="1",
        PYTHONUTF8="1",
    )
    env["PATH"] = str(Path(sys.executable).parent) + os.pathsep + env.get("PATH", "")
    env.pop("PYTHONPATH", None)
    src = folder / "source"
    shutil.copytree(
        SAMPLE,
        src,
        ignore=shutil.ignore_patterns(".git", "__pycache__", ".venv", ".env*"),
    )
    for args in (
        ["init", "-q", "-b", "main"],
        ["add", "."],
        [
            "-c",
            "user.email=kit@example.invalid",
            "-c",
            "user.name=Kit",
            "commit",
            "-qm",
            "base",
        ],
    ):
        subprocess.run(
            ["git", *args],
            cwd=src,
            env=env,
            timeout=45,
            check=True,
            capture_output=True,
        )
    target = folder / "Ateliê"
    count = 0

    def kit(*args, expected=0):
        nonlocal count
        count += 1
        p = subprocess.run(
            [sys.executable, "-I", "-m", "kit_local.cli", "--json", *args],
            env=env,
            cwd=folder,
            timeout=900,
            check=False,
            capture_output=True,
        )
        data = json.loads(p.stdout)
        if p.returncode != expected:
            raise RuntimeError(
                f"{args[0]} ({p.returncode}) {data.get('message')} {data.get('issues', [])}"
            )
        return data

    kit(
        "init",
        "--client",
        "loja",
        "--local",
        "--repo",
        "app=" + str(src),
        "--root",
        str(target),
        "--apply",
    )
    assert kit("prepare")["required"] == ["test"]
    price = target / "app/value.txt"
    original = price.read_bytes()
    try:
        start = kit("prepare", "--apply", "--trust", "--no-index")
        assert start["ready"] and start["validations"]["test"]["ok"]
        assert sorted(start["services"]) == ["backend", "db", "frontend", "worker"]
        assert kit("seed", "--service", "db", "--apply", "--confirm", "loja")["ok"]
        assert kit("finish", "--apply")["persistent_volumes_preserved"]
        assert kit("start", "--apply", "--validate")["ready"]
        assert kit("smoke", "--apply", "--service", "db")["ok"]
        price.write_bytes(b"13")
        regression = kit("test", "--apply", expected=1)
        assert not regression["ok"] and price.read_bytes() == b"13"
        price.write_bytes(original)
        assert kit("test", "--apply")["ok"]
        assert kit("finish", "--apply")["persistent_volumes_preserved"]
    finally:
        kit("reset", "--apply", "--confirm", "loja")
    return {
        "result": "passed",
        "commands": count,
        "services": 4,
        "regression_detected": True,
        "persistence": True,
    }


if __name__ == "__main__":
    with TemporaryDirectory(prefix="kit-flow-") as temp:
        print(json.dumps(journey(Path(temp).resolve())))
