"""Regressão F1. Executa os instaladores com candidatos isolados em POSIX."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LAUNCHER = r"""
import json, os, sys, time
from pathlib import Path
args = sys.argv[1:]
name = Path(sys.argv[0]).name
with open(os.environ["TRACE"], "a") as log:
    print(json.dumps([name, args]), file=log)
if name == "python3.12":
    version = "3.12"
elif name == "py":
    if args[0] not in ("-3.12", "-3.11", "-3"):
        sys.exit(85)
    version = args.pop(0)[1:]
else:
    version = os.environ.get("DEFAULT_VERSION", "3.14")
if "--check-runtime" in args:
    if sys.stdin.read(1):
        sys.exit(86)
    if version == "3.12" and os.environ["SCENARIO"] == "hang":
        print("sensitive-output", file=sys.stderr, flush=True)
        time.sleep(60)
    if version == "3.12" and os.environ["SCENARIO"] == "missing":
        sys.exit(103)
    if version == "3.12" and os.environ["SCENARIO"] == "corrupt":
        sys.exit(11)
    if version != "3" and args[-1] not in ("any",version):
        sys.exit(10)
    print("kit-runtime-ok")
    sys.exit(0)
if "--dry-run" not in args:
    sys.exit(87)
print(json.dumps({"preview": True, "version": version}))
"""


def test_selection(folder):
    pwsh = shutil.which("pwsh")
    assert pwsh, "É necessário PowerShell 7 para testar o lançador."
    for filename in ("install.ps1", "install.sh"):
        shutil.copyfile(ROOT / filename, folder / filename)
    (folder / "workstation").mkdir()
    (folder / "workstation/bootstrap.py").touch()
    matrix = folder / "plataformas.json"
    matrix.write_text('{"targets":["windows-x64-3.11","windows-x64-3.12"]}')
    tools = folder / "bin"
    tools.mkdir()
    trace = folder / "trace"
    for name in ("py", "python"):
        shim = tools / name
        shim.write_text("#!" + sys.executable + "\n" + LAUNCHER)
        shim.chmod(0o700)

    def run(case, expected, *, default="3.14", success=True):
        trace.write_text("")
        result = subprocess.run(
            [
                pwsh,
                "-NoProfile",
                "-NonInteractive",
                "-File",
                "install.ps1",
                "-DryRun",
                "-Prefix",
                str(folder / "João Lima"),
            ],
            env=dict(
                os.environ,
                PATH=str(tools),
                TRACE=str(trace),
                SCENARIO=case,
                DEFAULT_VERSION=default,
            ),
            cwd=folder,
            input=b"x",
            capture_output=True,
            timeout=22,
            check=False,
        )
        calls = [json.loads(line) for line in trace.read_text().splitlines()]
        opts = [args[: args.index("-I")] for name, args in calls if name == "py"]
        assert opts == [[opt] for opt in expected], opts
        assert b"sensitive-output" not in result.stderr
        if success:
            assert result.returncode == 0, result.stderr
            assert json.loads(result.stdout)["preview"]
            assert calls[-1][1][-1] == str(folder / "João Lima")
        else:
            assert result.returncode != 0
            assert all("--dry-run" not in args for _, args in calls)
        return result.stderr

    run("ready", ["-3.12", "-3.12"])
    run("missing", ["-3.12", "-3.11", "-3.11"])
    run("ready", [], default="3.12")
    run("missing", ["-3.12"], default="3.11")
    assert b"KIT_RUNTIME_TIMEOUT" in run("hang", ["-3.12", "-3.11", "-3.11"])
    assert b"KIT_PACKAGE_INVALID" in run("corrupt", ["-3.12"], success=False)
    # O mesmo bloqueio em uma sondagem pelo instalador do macOS.
    for name in ("python3.12", "python3"):
        shutil.copy(tools / "python", tools / name)
    (tools / "sleep").symlink_to(shutil.which("sleep"))
    (tools / "dirname").symlink_to(shutil.which("dirname"))
    shell = subprocess.run(
        ["/bin/sh", "install.sh", "--dry-run"],
        cwd=folder,
        env=dict(
            os.environ,
            PATH=str(tools),
            TRACE=str(trace),
            SCENARIO="hang",
            DEFAULT_VERSION="3.11",
        ),
        capture_output=True,
        input=b"x",
        check=True,
        timeout=17,
    )
    assert json.loads(shell.stdout)["version"] == "3.11"
    assert b"KIT_RUNTIME_TIMEOUT" in shell.stderr
    for name in ("python3.12", "python3"):
        (tools / name).unlink()
    matrix.unlink()
    (tools / "python").unlink()
    run("any", ["-3.12", "-3.12"])
    run("missing", ["-3.12", "-3.11", "-3.11"])
    (tools / "py").unlink()
    assert b"KIT_RUNTIME_MISSING" in run("none", [], success=False)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="kit-runtime-") as tmp:
        test_selection(Path(tmp))
    print(
        "Seleção do Python, entrada fechada, limite de tempo e recuperação aprovados."
    )
