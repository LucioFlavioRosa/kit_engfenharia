"""Monta uma distribuição com dois Pythons e instala em ambientes controlados."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WINDOWS = os.name == "nt"


def run(*args, env=None):
    subprocess.run(
        list(map(str, args)),
        cwd=ROOT,
        env=env,
        check=True,
        stdin=subprocess.DEVNULL,
        timeout=600,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("python311", type=Path)
    parser.add_argument("python312", type=Path)
    sources = parser.add_mutually_exclusive_group()
    sources.add_argument("--components", nargs=2, type=Path)
    sources.add_argument(
        "--bundle",
        type=Path,
        help="Conferir um ZIP já distribuído sem recriar as wheels.",
    )
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    target = "windows-x64" if WINDOWS else "darwin-arm64"
    with tempfile.TemporaryDirectory(prefix="dev-universal-") as tmp:
        root = Path(tmp).resolve()
        versions = {"3.11": args.python311, "3.12": args.python312}
        if args.bundle:
            archive = args.bundle.resolve()
        else:
            if args.components:
                components = [p.resolve() for p in args.components]
            else:
                run(
                    sys.executable,
                    "-m",
                    "pip",
                    "wheel",
                    "--no-deps",
                    "-w",
                    root,
                    ROOT / "gates",
                    ROOT / "workstation",
                )
                components = [
                    next(root.glob(name + "-*-py3-none-any.whl"))
                    for name in ("quality_gates", "kit_consultoria")
                ]
            packages = []
            for version, python in versions.items():
                package = root / f"{version}.zip"
                run(
                    python,
                    "workstation/bundle.py",
                    package,
                    "--components",
                    *components,
                )
                packages.extend(["--package", target, package])
            archive = root / "universal.zip"
            run(sys.executable, "workstation/bundle_agents.py", archive, *packages)
        reports = {}
        for version, python in versions.items():
            # Isole a descoberta sem mudar o PATH do usuário ou instalar runtimes.
            paths = [python.parent]
            if WINDOWS:
                paths.extend(
                    [
                        Path(shutil.which("pwsh")).parent,
                        Path(shutil.which("git")).parent,
                        Path(os.environ["SYSTEMROOT"]) / "System32",
                    ]
                )
            else:
                paths.extend([Path("/bin"), Path("/usr/bin")])
            env = dict(os.environ, PATH=os.pathsep.join(map(str, paths)))
            report = root / f"{version}.json"
            run(
                python,
                "workstation/tests/ci_bundle.py",
                archive,
                "--report",
                report,
                env=env,
            )
            data = json.loads(report.read_bytes())
            if data["stage"] != "complete" or not data["installed_python"].startswith(
                version + "."
            ):
                raise RuntimeError(f"Seleção incorreta para {version}: {data}")
            reports[version] = data
            print("Instalação universal aprovada", target, version)
        if args.report:
            with args.report.open("x", encoding="utf-8") as fp:
                json.dump(
                    {
                        "target": target,
                        "sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
                        "installations": reports,
                    },
                    fp,
                    indent=2,
                )


if __name__ == "__main__":
    main()
