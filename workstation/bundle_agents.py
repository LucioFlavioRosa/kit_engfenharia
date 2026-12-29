"""Unifica pacotes offline conferidos, com uma cópia de cada wheel."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from bootstrap import SOURCE, hash_bytes

TARGETS = ("windows-x64", "darwin-arm64")
FILES = (
    "COMECE-AQUI.md",
    "AGENTS.md",
    "CLAUDE.md",
    "install.ps1",
    "install.sh",
    "workstation/bootstrap.py",
    "workstation/kit_local/SKILL.md",
)
SKILL = FILES[-1]


def combine(output, packages):
    contents = {}
    targets = []
    for target, path in packages:
        with ZipFile(path) as z:
            version = z.read("python-version.txt").decode().strip()
            key = f"{target}-{version}"
            if (
                target not in TARGETS
                or version not in ("3.11", "3.12")
                or key in targets
            ):
                raise ValueError("Destino inválido ou repetido.")
            targets.append(key)
            if any(z.read(f) != (SOURCE / f).read_bytes() for f in FILES):
                raise ValueError("Instruções divergentes entre pacotes.")
            hashes = json.loads(z.read("wheels/sha256.json"))
            files = [s for s in z.namelist() if s.endswith(".whl")]
            if sorted(files) != sorted("wheels/" + f for f in hashes):
                raise ValueError("Inventário de wheels inconsistente.")
            for filename, digest in hashes.items():
                if "/" in filename or "\\" in filename or ":" in filename:
                    raise ValueError("Caminho de wheel inválido.")
                data = z.read("wheels/" + filename)
                if (
                    hash_bytes(data) != digest
                    or contents.setdefault(filename, data) != data
                ):
                    raise ValueError("Distribuições conflitantes.")
            for prefix in ("kit_consultoria-", "quality_gates-"):
                if (
                    sum(n.startswith(prefix) for n in hashes) != 1
                    or sum(n.startswith(prefix) for n in contents) != 1
                ):
                    raise ValueError("Versões dos componentes divergentes.")
    if not targets:
        raise ValueError("Informe pelo menos uma distribuição.")
    with ZipFile(output, "x", compression=ZIP_DEFLATED) as z:
        for f in FILES:
            z.write(SOURCE / f, f)
        z.writestr(
            "plataformas.json",
            json.dumps(
                {
                    "targets": sorted(targets),
                    "skill_sha256": hash_bytes((SOURCE / SKILL).read_bytes()),
                },
                sort_keys=True,
            ),
        )
        for filename, data in sorted(contents.items()):
            z.writestr("wheels/" + filename, data)
        z.writestr(
            "wheels/sha256.json",
            json.dumps({k: hash_bytes(v) for k, v in contents.items()}, sort_keys=True),
        )
    return hash_bytes(output.read_bytes())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--package",
        nargs=2,
        metavar=("PLATFORM", "ZIP"),
        action="append",
        required=True,
    )
    args = parser.parse_args()
    print(combine(args.output, args.package))


if __name__ == "__main__":
    main()
