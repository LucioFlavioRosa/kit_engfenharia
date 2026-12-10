"""Lista os criterios de aceite numerados da especificacao que nenhum teste cita.

Uso:  python criterios.py <especificacao>... --testes <pasta ou arquivo>... [--padrao REGEX]

Um criterio e o que o --padrao acha na especificacao (padrao: CA-1, CA-12...). Conta como citado
quando o mesmo texto aparece em algum arquivo de texto sob --testes. Busca so a string: um teste
que cobre o criterio sem citar o numero nao aparece, e citar nao prova que o teste o confere. O
resultado serve para o plano dizer, criterio a criterio, onde cada um e verificado.

Sai com 0 depois de listar, e com 2 se nao deu para ler ou se a especificacao nao tem nenhum
criterio pelo padrao (um padrao errado nao pode parecer "tudo citado"). Depende so do Python 3.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

PADRAO = r"\bCA-\d+\b"
PASTAS_IGNORADAS = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build",
                    ".mypy_cache", ".ruff_cache", ".pytest_cache"}
LIMITE_BYTES = 2_000_000


def ordem_natural(texto: str) -> list:
    """Ordena CA-2 antes de CA-10 (ordem natural dos numeros, ordenar ids)."""
    return [int(parte) if parte.isdigit() else parte for parte in re.split(r"(\d+)", texto)]


def ler_texto(caminho: Path) -> str:
    """Le um arquivo como texto; devolve vazio se for grande demais, binario ou ilegivel."""
    try:
        if caminho.stat().st_size > LIMITE_BYTES:
            return ""
        dados = caminho.read_bytes()
    except OSError:
        return ""
    if b"\0" in dados:
        return ""
    return dados.decode("utf-8", errors="replace")


def arquivos_de(raiz: Path) -> list[Path]:
    """Lista os arquivos de uma pasta (ou o proprio arquivo), sem entrar em dependencias nem cache."""
    if raiz.is_file():
        return [raiz]
    achados: list[Path] = []
    for pasta, subpastas, nomes in os.walk(raiz):
        subpastas[:] = sorted(p for p in subpastas if p not in PASTAS_IGNORADAS)
        achados.extend(Path(pasta) / nome for nome in sorted(nomes))
    return achados


def achar(caminhos: list[Path], padrao: re.Pattern[str]) -> set[str]:
    """Junta tudo o que o padrao acha nos arquivos dos caminhos (criterios citados)."""
    achados: set[str] = set()
    for raiz in caminhos:
        for arquivo in arquivos_de(raiz):
            achados.update(padrao.findall(ler_texto(arquivo)))
    return achados


def main(argv: list[str] | None = None) -> int:
    """Lista os criterios da especificacao sem citacao nos testes (cobertura de criterios)."""
    parser = argparse.ArgumentParser(description="Lista os criterios da especificacao que nenhum teste cita.")
    parser.add_argument("especificacoes", nargs="+", type=Path, help="arquivos da especificacao")
    parser.add_argument("--testes", nargs="+", required=True, type=Path, metavar="CAMINHO",
                        help="pastas ou arquivos onde procurar a citacao")
    parser.add_argument("--padrao", default=PADRAO, help=f"expressao regular de um criterio (padrao: {PADRAO})")
    args = parser.parse_args(argv)
    for saida in (sys.stdout, sys.stderr):  # um caminho com acento nao pode derrubar o console do Windows
        if hasattr(saida, "reconfigure"):
            saida.reconfigure(errors="replace")
    try:
        padrao = re.compile(args.padrao)
    except re.error as erro:
        print(f"--padrao invalido: {erro}", file=sys.stderr)
        return 2
    faltando = [str(c) for c in [*args.especificacoes, *args.testes] if not c.exists()]
    if faltando:
        print("Nao encontrei: " + ", ".join(faltando), file=sys.stderr)
        return 2

    criterios = achar(args.especificacoes, padrao)
    if not criterios:
        print(f"Nenhum criterio na especificacao pelo padrao {args.padrao}. Confira o --padrao.", file=sys.stderr)
        return 2
    citados = achar(args.testes, padrao) & criterios
    sem_citacao = sorted(criterios - citados, key=ordem_natural)

    print(f"Criterios na especificacao: {len(criterios)}")
    print(f"Citados nos testes: {len(citados)}")
    if sem_citacao:
        print(f"Sem citacao ({len(sem_citacao)}): {', '.join(sem_citacao)}")
        print("Sem citacao nao quer dizer sem verificacao: "
              "no plano, marque cada um como teste, CI ou verificacao manual.")
    else:
        print("Todos citados.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
