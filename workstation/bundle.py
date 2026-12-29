"""Monta um ZIP instalável para o SO, arquitetura e Python do construtor."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from bootstrap import SOURCE, hash_bytes, manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        subprocess.run(
            [
                sys.executable,
                "-m",
                "pip",
                "wheel",
                str(SOURCE / "gates"),
                str(SOURCE / "workstation"),
                "-w",
                str(root),
            ],
            check=True,
        )
        with ZipFile(args.output, "x", compression=ZIP_DEFLATED) as bundle:
            bundle.writestr(
                "python-version.txt",
                f"{sys.version_info.major}.{sys.version_info.minor}\n",
            )
            for source in (
                "COMECE-AQUI.md",
                "AGENTS.md",
                "CLAUDE.md",
                "install.ps1",
                "install.sh",
                "workstation/bootstrap.py",
                "workstation/kit_local/SKILL.md",
            ):
                bundle.write(SOURCE / source, source)
            for filename in manifest(root):
                bundle.write(root / filename, "wheels/" + filename)
            bundle.writestr(
                "wheels/sha256.json", json.dumps(manifest(root), sort_keys=True)
            )
    print("SHA-256", hash_bytes(args.output.read_bytes()))


if __name__ == "__main__":
    main()
