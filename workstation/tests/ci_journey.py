"""Aceitação da CLI instalada, com dois repositórios locais e sem IA."""

import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory


class JourneyFailure(RuntimeError):
    """Apenas códigos fixos no resumo compartilhável."""


def failure(data, default):
    reason = data.get("reason")
    if reason in (
        "index_timeout",
        "index_unavailable",
        "index_stale",
        "validation_not_run",
        "configuration",
    ):
        return JourneyFailure(reason)
    return JourneyFailure(default)


def expect_test_failure(data):
    test = data.get("validations", {}).get("test")
    if not isinstance(test, dict):
        raise failure(data, "validation_not_run")
    if data.get("ready") is not False or test.get("ok") is not False:
        raise JourneyFailure("regression_not_detected")


def journey(root, *, index=False):
    env = dict(
        os.environ,
        KIT_HOME=str(root / "estado"),
        GIT_TERMINAL_PROMPT="0",
        PYTHONUTF8="1",
    )
    env["PATH"] = str(Path(sys.executable).parent) + os.pathsep + env["PATH"]
    env.pop("PYTHONPATH", None)
    steps = []

    def call(*args, code=0):
        result = subprocess.run(
            [sys.executable, "-I", "-m", "kit_local.cli", "--json", *args],
            cwd=root,
            env=env,
            capture_output=True,
            check=False,
            timeout=180,
        )
        data = json.loads(result.stdout)
        if result.returncode != code:
            raise failure(data, "unexpected_exit")
        steps.append([args[0], data["state"]])
        return data

    def git(folder, *args):
        subprocess.run(
            [
                "git",
                "-c",
                "core.hooksPath=" + os.devnull,
                "-c",
                "commit.gpgSign=false",
                "-c",
                "user.email=kit@example.invalid",
                "-c",
                "user.name=Kit",
                *args,
            ],
            env=env,
            cwd=folder,
            check=True,
            capture_output=True,
            timeout=30,
        )

    def origin(alias):
        folder = root / alias
        folder.mkdir()
        git(folder, "init", "-q", "-b", "main")
        for part in ("app", "tests"):
            (folder / part).mkdir()
        (folder / "app" / "__init__.py").write_bytes(b"")
        (folder / "app" / "domain.py").write_bytes(b"x = 2\n")
        (folder / "app" / "ui.py").write_bytes(b"y = 3\n")
        (folder / "tests" / "test_a.py").write_bytes(b"def test_a(): assert True\n")
        (folder / "kit.toml").write_text(
            (
                "[kit]\n"
                + ('tools=["codegraph"]\n' if index else "")
                + 'language="python"\nsource="app"\nforbid="app.domain:app.ui"\nmode="native"\n'
                'validation=["test","quick"]\n'
                f'[services.{alias}]\ncommand=["python","-c","import time; time.sleep(240)"]\n'
                'health=["python","-V"]\nquick=["python","-V"]\n'
                'test=["python","-c","import os; raise SystemExit(int(os.path.exists(\'broken\')))"]\n'
            ),
            encoding="utf-8",
        )
        git(folder, "add", ".")
        git(folder, "commit", "-qm", "base")
        return folder

    dest = root / "Projeto local"
    api = origin("api")
    workspace = root / "equipe.json"
    workspace.write_text(
        json.dumps(
            {
                "schema": 1,
                "client": "loja",
                "mode": "native",
                "repos": {"api": str(api), "web": str(root / "web")},
            }
        ),
        encoding="utf-8",
    )
    setup = ["--workspace", str(workspace), "--root", str(dest), "--local"]
    session = ["--session", "ensaio"]
    call("metrics", "start", "--client", "loja", *session, "--apply")
    assert call("init", *setup)["planned"] == ["api", "web"] and not dest.exists()
    first = call("init", *setup, "--apply", code=2)
    assert first["cloned"] == ["api"] and first["blocked"] == ["web"]
    origin("web")
    copy = dest / "api"
    custom = copy / "rascunho.txt"
    custom.write_bytes(b"local")
    assert call("init", "--client", "loja", "--apply")["reused"] == ["api"]
    assert call("guide")["first_use"]
    assert call("prepare")["required"] == ["quick", "test"]
    assert "trust" in call("prepare", "--apply", code=2)["message"]
    assert not (copy / ".quality-kit.json").exists()
    try:
        ready = call(
            "prepare",
            "--trust",
            *([] if index else ["--no-index"]),
            "--apply",
        )
        if index:
            assert all((dest / k / ".codegraph").is_dir() for k in ("api", "web"))
        assert ready["ready"] and set(ready["validations"]) == {"quick", "test"}
        assert call("metrics", "draft", *session)["observed"]["first_test_s"] >= 0
        call("finish", "--apply")
        assert call("start", "--validate", "--apply")["ready"]
        (copy / "broken").touch()
        failed = call("start", "--validate", "--apply", code=1)
        expect_test_failure(failed)
        (copy / "broken").unlink()
        assert call("test", "--apply")["ok"]
        meta = copy / "kit.toml"
        previous = meta.read_bytes()
        meta.write_bytes(previous + b"\n# change\n")
        assert "trust" in call("start", "--validate", "--apply", code=2)["message"]
        meta.write_bytes(previous)
    finally:
        call("finish", "--apply")
    assert custom.read_bytes() == b"local"
    data = root / "numeros.json"
    data.write_text(
        json.dumps(
            [{"pr": i, "day": datetime.now(UTC).date().isoformat()} for i in (1, 2)]
        )
    )
    pilot = ["pilot", "--project", "api"]
    call(*pilot, "sync", "--input", str(data), "--apply")
    call(
        *pilot, "add", "--pr", "2", "--outcome", "silent", "--omissions", "0", "--apply"
    )
    assert call(*pilot, "sync", "--input", str(data), "--apply")["coverage"] == 0.5
    assert call("pilot", "report", "--project", "web")["coverage"] is None
    call("metrics", "cancel", *session, "--apply")
    assert call("metrics")["sessions"] == []
    call(
        "init",
        "--client",
        "loja",
        "--repo",
        "api=" + str(root / "web"),
        "--local",
        "--apply",
        code=2,
    )
    assert custom.read_bytes() == b"local"
    return {
        "commands": len(steps),
        "expected_blocks": sum(s == "bloqueado" for _, s in steps),
        "repos": 2,
        "result": "passed",
    }


if __name__ == "__main__":
    with TemporaryDirectory(prefix="Jornada João ") as tmp:
        try:
            print(json.dumps(journey(Path(tmp).resolve(), index="--index" in sys.argv)))
        except JourneyFailure as exc:
            print(json.dumps({"result": "blocked", "reason": str(exc)}))
            raise SystemExit(1) from None
