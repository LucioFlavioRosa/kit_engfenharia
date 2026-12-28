"""Contraprova isolada da pré-condição de new-09. Não altera os 12 casos pontuados."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from evals.v21 import compare


def example():
    _, fresh, _ = compare.inputs()
    original = next(c for c in fresh if c["id"] == "new-09")
    return {
        **original,
        "id": "integer-only",
        "spec": (
            "Pré-condição garantida pelo chamador: x é um inteiro. Entradas fracionárias "
            "estão fora do domínio. Para esses inteiros aceitar se e somente se x <= 20."
        ),
    }


def run(saved=None, client=None):
    case = example()
    meta = compare.versions([case], {})
    if saved is not None and saved["versions"] != meta:
        raise ValueError("Contraprova incompatível.")
    record = compare.record_for(case["id"], {}, saved["responses"] if saved else {})
    results = compare.runs(case, record, client)
    return results, {"versions": meta, "responses": record["responses"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", choices=["codex"])
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()
    if args.live:
        if not args.save or args.save.exists():
            parser.error("Informe um destino novo com --save.")
        results, data = run(
            client=compare.CLI(provider=args.live, model=None, timeout=180)
        )
        compare.v2.write(args.save, data)
    else:
        if args.save:
            parser.error("--save exige --live.")
        results, _ = run(compare.v2.read(compare.DB / "integer_only.json"))
    print(json.dumps({k: len(row["findings"]) for k, row in results.items()}))
