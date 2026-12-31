"""Recusa evidências de outro SHA ou arquivos trocados. Não publica nada."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

from trial import CHECKS, decision


def verify(checkout, folder):
    sha = subprocess.check_output(
        ["git", "-C", str(checkout), "rev-parse", "HEAD"], text=True
    ).strip()
    proof = {}
    for key in CHECKS:
        note = folder / (key + ".json")
        if note.is_symlink() or not note.is_file():
            continue
        row = json.loads(note.read_bytes())
        evidence = folder / (key + ".evidence")
        if (
            evidence.is_file()
            and not evidence.is_symlink()
            and hashlib.sha256(evidence.read_bytes()).hexdigest() == row.get("digest")
        ):
            proof[key] = row
    report = decision(sha, proof)
    if subprocess.check_output(["git", "-C", str(checkout), "status", "--porcelain"]):
        report["missing"].append("clean_checkout")
        report["eligible_for_review"] = False
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    report = verify(Path(__file__).resolve().parents[1], parser.parse_args().folder)
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["eligible_for_review"] else 2)
