"""Gates de qualidade: o mesmo comando roda no GitHub Actions, no Azure Pipelines
e na maquina de quem desenvolve (pessoa ou agente).

Uso:  quality-gates [--base origin/main]

Compara o estado atual com o ponto em que a branch saiu da base e aplica os gates do
nucleo (qualquer linguagem) mais os do modulo de linguagem declarado em
quality-gates.toml, se houver.

Sai com 0 se tudo passou, 1 se algum gate falhou, 2 se o ambiente esta incompleto.
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path
from types import ModuleType

import tomllib

from . import VERSION, core, profiles
from .common import (CONFIG_FILE, Context, SetupError, changed_files, git, resolve_base,
                     show_real_paths_in_git)

# Ordem em que os gates aparecem no resultado. Gates fora da lista vao para o fim.
ORDER = ["lint", "docstring", "testes", "arquitetura", "duplicacao", "complexidade", "sem-uso",
         "notebooks", "arquivos", "modelo", "dependencias"]


def load_config(root: Path) -> tuple[dict, ModuleType | None]:
    """Padroes do nucleo < padroes do modulo de linguagem < quality-gates.toml do projeto."""
    path = root / CONFIG_FILE
    if not path.exists():
        raise SetupError(f"{CONFIG_FILE} nao encontrado na raiz do repositorio. "
                         "Modelo em examples/ no kit.")
    try:
        data = tomllib.loads(path.read_text())
    except tomllib.TOMLDecodeError as exc:
        raise SetupError(f"{CONFIG_FILE} invalido: {exc}") from exc
    profile = profiles.load(data["profile"]) if data.get("profile") else None
    config = {**core.DEFAULTS, **(profile.DEFAULTS if profile else {}), **data}
    if not config.get("source"):
        raise SetupError(f"declare `source` em {CONFIG_FILE}: a pasta do codigo de producao.")
    return config, profile


def publish(results: list[tuple[str, str, list[str]]], hints: dict[str, str]) -> None:
    """Resumo na pagina do pipeline e anotacoes de erro (GitHub ou Azure)."""
    rows = ["| Gate | Resultado |", "|---|---|", *[f"| {n} | {s} |" for n, s, _ in results]]
    markdown = "\n".join(["### Gates de qualidade", "", *rows, ""])
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as fh:
            fh.write(markdown + "\n")
    if os.environ.get("TF_BUILD"):
        # fora do diretorio temporario do script: o agente do Azure le o arquivo depois
        summary = Path(os.environ.get("AGENT_TEMPDIRECTORY", tempfile.gettempdir())) / "gates.md"
        summary.write_text(markdown)
        print(f"##vso[task.uploadsummary]{summary}")
    for name, status, _ in results:
        if status == "FALHOU":
            hint = hints.get(name, "veja o detalhe no log")
            if os.environ.get("GITHUB_ACTIONS"):
                print(f"::error title=Gate {name}::{hint}")
            if os.environ.get("TF_BUILD"):
                print(f"##vso[task.logissue type=error]Gate {name}: {hint}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--base", help="ref da branch de destino (padrao: detecta no CI, senao origin/main)")
    args = parser.parse_args()

    show_real_paths_in_git()
    root = Path(git("rev-parse", "--show-toplevel").strip())
    os.chdir(root)
    config, profile = load_config(root)
    merge_base = resolve_base(args.base)
    changed = changed_files(merge_base)

    gates = core.GATES + (profile.GATES if profile else [])
    gates.sort(key=lambda gate: ORDER.index(gate[0]) if gate[0] in ORDER else len(ORDER))
    hints = {**core.HINTS, **(profile.HINTS if profile else {})}
    module = profile.NAME if profile else "nenhum (so o nucleo)"
    print(f"gates {VERSION} | modulo {module} | base {merge_base[:10]} | "
          f"{len(changed)} arquivo(s) alterado(s)\n")

    results = []
    with tempfile.TemporaryDirectory() as tmp_name:
        ctx = Context(root=root, config=config, profile=profile, merge_base=merge_base,
                      changed=changed, tmp=Path(tmp_name))
        for name, gate in gates:
            status, detail = gate(ctx)
            results.append((name, status, detail))
            print(f"[{status}] {name}")
            for line in detail:
                print(f"    {line}")
            if status == "FALHOU" and name in hints:
                print(f"    Como corrigir: {hints[name]}")
    print()
    publish(results, hints)

    failed = [name for name, status, _ in results if status == "FALHOU"]
    print(f"Resultado: {'FALHOU em ' + ', '.join(failed) if failed else 'todos os gates passaram'}")
    return 1 if failed else 0


def cli() -> None:
    try:
        sys.exit(main())
    except SetupError as exc:
        print(f"Ambiente incompleto: {exc}", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    cli()
