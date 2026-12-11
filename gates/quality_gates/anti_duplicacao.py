"""Prepara um projeto para evitar duplicacao ANTES de o codigo ser escrito.

Uso, na raiz do projeto:  anti-duplicacao [--source PASTA] [--format FORMATO] [--sem-indice]
                                          [--atualizar] [--dry-run]

O que faz:
  1. Descobre a pasta do codigo e a linguagem principal (ou usa o que o quality-gates.toml
     do projeto ja declara).
  2. Cria o .mcp.json com dois servidores MCP: jscpd (procura clones de um trecho) e
     CodeGraph (procura o que ja existe no codigo).
  3. Cria o AGENTS.md com as regras de "ao escrever codigo" e "ao revisar um PR", ou
     acrescenta o bloco ao que ja existe.
  4. Indexa o projeto no CodeGraph e garante que .codegraph/ fica fora do git.

Nunca sobrescreve: arquivo existente e preservado. Rodar de novo nao muda nada.
Sai com 0 se terminou, 2 se nao foi possivel decidir pasta ou linguagem.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

import tomllib

from . import VERSION
from .common import CONFIG_FILE, SetupError
from .core import JSCPD

CODEGRAPH = "@colbymchenry/codegraph@1.6.7"
CODEGRAPH_TOOLS = "explore,search,callers,impact"
MARKER = "<!-- anti-duplicacao: kit_engfenharia -->"

# formato do jscpd e extensoes de cada linguagem que o kit sabe configurar
LANGUAGES = {
    "python": ("python", {".py"}),
    "typescript": ("typescript,tsx,javascript,jsx", {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"}),
}
PROFILE_LANGUAGE = {"python": "python", "datascience": "python", "typescript": "typescript"}

# pastas que nunca contam como codigo do projeto
SKIP_DIRS = {"node_modules", "venv", "env", "__pycache__", "dist", "build", "coverage",
             "site-packages", "htmlcov"}
# pastas que existem em muito projeto mas nao sao o codigo de producao
NOT_PRODUCTION = {"tests", "test", "__tests__", "docs", "doc", "scripts", "examples",
                  "migrations", "alembic", "e2e", "cypress"}

MARKER_END = "<!-- /anti-duplicacao -->"

AGENTS_BLOCK = f"""{MARKER}
## Fluxo do kit

Se o projeto tiver a skill `entrega`, o kit orquestra todo pedido que altera código: a
`entrega`, ou a `rodada` quando o pedido tem várias fases, conduz o passo a passo e chama cada
skill no passo em que ela serve (`tdd`, `code-review`). Outra skill ou plugin (como o
`brainstorming` do superpowers) só roda quando um passo do kit a chama ou quando a pessoa pede
essa skill pelo nome; a pessoa também pode pedir, com todas as letras, para não usar o kit
naquele pedido. Pergunta, explicação e leitura não abrem fluxo.

## Ao escrever código

1. Procure o que já existe com `codegraph_search`, pondo **3 palavras** do negócio na mesma
   consulta: uma palavra só se perde entre nomes parecidos. Leia o que interessa com
   `codegraph_explore`, que devolve muito texto, só depois de achar o candidato. A busca é
   por palavras (nome, docstring e comentário), sem radical nem sinônimo: tente o começo da
   palavra (`valid`, `venc`) e sinônimos, e refaça com outras palavras antes de concluir
   que não existe.
2. Achou um molde? Não copie: estenda ou parametrize a função original.
3. Depois de escrever cada função nova, chame `check_duplication` com o código dela e
   `kinds: ["exact", "renamed", "similar"]`. Se voltar ocorrência, reutilize a função
   apontada.
4. Toda função, método ou classe pública nova leva docstring. É por esse texto que a
   próxima busca vai achar o código. Modelo:

   ```
   Valida o vencimento do boleto (prazo, data limite, expiração).

   Regra que o código não mostra, em poucas linhas (opcional).

   Args:
       hoje: data de referência, horário de Brasília.
   Returns:
       True se já venceu.
   Raises:
       BoletoSemDataError: boleto sem data de vencimento.
   ```

   - Primeira linha: o que faz, com verbo no presente, até uns 100 caracteres, termos do
     negócio e de 3 a 5 sinônimos entre parênteses no fim, os que alguém usaria para buscar.
   - Parágrafo curto só para regra, unidade ou armadilha que o código não mostra.
   - `Args`: uma linha por parâmetro, dizendo o que ele significa (unidade, formato, regra,
     valor especial). `Returns`: o que o valor quer dizer. `Raises`: só o que quem chama
     precisa tratar. Linha que só repete o nome ou o tipo não entra; função trivial fica
     só com a primeira linha.
   - **Nunca registre histórico nem decisão no docstring** ("antes fazia", "foi movida",
     "escolhemos X porque", versão, data, TODO). O docstring descreve o que o código faz
     hoje. Evolução e decisão vão para `docs/historico.md` (regra 5).
   - Em linguagem sem docstring (TypeScript), um comentário `/** */` imediatamente acima
     da declaração, com a mesma estrutura: comentário dentro do corpo ou no fim da linha
     não é indexado.
5. Mudança ou decisão que vale lembrar (por que se escolheu um caminho, o que foi movido,
   o que foi descartado) vai em `docs/historico.md`, não em docstring nem em comentário.
   Crie o arquivo se não existir. Uma entrada nova no topo, objetiva, de 1 a 3 linhas:
   `AAAA-MM-DD | área | o que mudou | por quê | PR ou commit`. Se o projeto já tiver um
   `CHANGELOG`, use-o no lugar.
6. Antes de abrir o PR, se o projeto tiver `quality-gates.toml`, rode `quality-gates` e
   corrija cada falha pela linha "Como corrigir".

## Ao revisar um PR

1. Se o projeto tiver `quality-gates.toml`, rode
   `quality-gates --base origin/main`.
2. Para cada função nova do diff, procure equivalente:
   `npx {CODEGRAPH} query <nome>`.
3. Confira os docstrings novos: primeira linha com sinônimos, `Args`/`Returns` que dizem o
   que o tipo não diz, e nenhum histórico ou decisão (isso vai em `docs/historico.md`).
   Peça para refazer o vazio, o verboso e o que conta a história do código.
4. Rode os testes que
   `npx {CODEGRAPH} affected <arquivos alterados>` listar.
{MARKER_END}
"""

# Bloco que a versao 0.7.0 escrevia, sem marcador de fim. Serve para reconhecer, byte a byte,
# o que o proprio comando escreveu e poder trocar por --atualizar sem tocar no resto do arquivo.
OLD_BLOCK_V0_7_0 = f"""{MARKER}
## Ao escrever código

1. Procure o que já existe com `codegraph_explore` e `codegraph_search`.
   Use as palavras do código (conferir, aplicar, casar, normalizar) e tente
   duas ou três formulações antes de concluir que não existe.
2. Achou um molde? Não copie: estenda ou parametrize a função original.
3. Depois de escrever cada função nova, chame `check_duplication` com o
   código dela e `kinds: ["exact", "renamed", "similar"]`. Se voltar
   ocorrência, reutilize a função apontada.
4. Antes de abrir o PR, se o projeto tiver `quality-gates.toml`, rode
   `quality-gates` e corrija cada falha pela linha "Como corrigir".

## Ao revisar um PR

1. Se o projeto tiver `quality-gates.toml`, rode
   `quality-gates --base origin/main`.
2. Para cada função nova do diff, procure equivalente:
   `npx {CODEGRAPH} query <nome>`.
3. Rode os testes que
   `npx {CODEGRAPH} affected <arquivos alterados>` listar.
"""


@dataclass
class Detection:
    source: str
    language: str
    notes: list[str] = field(default_factory=list)


def scan(root: Path) -> dict[str, dict[str, int]]:
    """Quantos arquivos de cada linguagem ha em cada pasta de primeiro nivel ("." = raiz)."""
    counts: dict[str, dict[str, int]] = {name: {} for name in LANGUAGES}
    for current, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in SKIP_DIRS
                   and not d.endswith(".egg-info")]
        relative = Path(current).relative_to(root)
        top = relative.parts[0] if relative.parts else "."
        for name in files:
            suffix = Path(name).suffix.lower()
            for language, (_, extensions) in LANGUAGES.items():
                if suffix in extensions:
                    counts[language][top] = counts[language].get(top, 0) + 1
    return counts


def declared(root: Path) -> tuple[str | None, str | None]:
    """Pasta e linguagem que o quality-gates.toml do projeto ja declara, se houver."""
    path = root / CONFIG_FILE
    if not path.exists():
        return None, None
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        raise SetupError(f"{CONFIG_FILE} invalido: {exc}") from exc
    source = data.get("source")
    return (source.strip("/") or "." if isinstance(source, str) else None,
            PROFILE_LANGUAGE.get(data.get("profile", "")))


def detect(root: Path, source: str | None, language: str | None) -> Detection:
    """Decide pasta do codigo e linguagem: o que a pessoa informou, depois o que o projeto
    declara, depois o que o proprio codigo mostra."""
    declared_source, declared_language = declared(root)
    counts = scan(root)
    notes: list[str] = []

    language = language or declared_language
    if not language:
        totals = {name: sum(per_dir.values()) for name, per_dir in counts.items()}
        language = max(totals, key=totals.get)
        if totals[language] == 0:
            raise SetupError("nao encontrei codigo Python, TypeScript ou JavaScript neste projeto. "
                             "Informe --source e --format se a linguagem for outra.")
        others = {n: t for n, t in totals.items() if n != language and t >= 5}
        for other, total in others.items():
            notes.append(f"ha tambem {total} arquivos de {other}; o jscpd foi configurado so "
                         f"para {language}. Ajuste o .mcp.json se precisar dos dois.")

    source = source or declared_source
    if not source:
        candidates = {d: n for d, n in counts.get(language, {}).items() if d not in NOT_PRODUCTION}
        if not candidates:
            raise SetupError(f"nao encontrei pasta com codigo {language} fora de testes e docs. "
                             "Informe --source.")
        source = max(candidates, key=lambda d: (candidates[d], d != "."))
        if len(candidates) > 1:
            notes.append(f"escolhi `{source}` entre as pastas com codigo {language}: "
                         + ", ".join(f"{d} ({n})" for d, n in sorted(candidates.items(),
                                                                       key=lambda i: -i[1])))
    source = source.strip("/\\") or "."
    if source != "." and not (root / source).is_dir():
        raise SetupError(f"a pasta `{source}` nao existe em {root}.")
    return Detection(source, language, notes)


def mcp_config(source: str, jscpd_format: str) -> dict:
    jscpd_package = JSCPD
    return {"mcpServers": {
        "jscpd": {"command": "npx",
                  "args": ["--yes", "-p", jscpd_package, "jscpd", "--mcp", source,
                           "--format", jscpd_format]},
        "codegraph": {"command": "npx",
                      "args": ["--yes", CODEGRAPH, "serve", "--mcp"],
                      "env": {"CODEGRAPH_TELEMETRY": "0", "CODEGRAPH_MCP_TOOLS": CODEGRAPH_TOOLS}},
    }}


def write_mcp(root: Path, config: dict, dry_run: bool) -> str:
    path = root / ".mcp.json"
    text = json.dumps(config, indent=2) + "\n"
    if path.exists():
        try:
            servers = json.loads(path.read_text(encoding="utf-8")).get("mcpServers", {})
        except (json.JSONDecodeError, AttributeError):
            servers = {}
        if {"jscpd", "codegraph"} <= set(servers):
            return "`.mcp.json` ja tem os servidores jscpd e codegraph: nao alterei."
        return ("`.mcp.json` ja existe: nao alterei. Acrescente os servidores jscpd e codegraph "
                "deste bloco ao que ja esta la:\n" + text)
    if not dry_run:
        path.write_text(text, encoding="utf-8")
    return "`.mcp.json` criado."


def replace_block(current: str) -> str | None:
    """Troca o bloco do kit pela versao atual. None se nao da para ter certeza do que e dele."""
    begin = current.index(MARKER)
    finish = current.find(MARKER_END, begin)
    if finish != -1:
        finish += len(MARKER_END)
        return current[:begin] + AGENTS_BLOCK.rstrip("\n") + current[finish:]
    # bloco da 0.7.0, sem marcador de fim: so troca se o resto do arquivo for exatamente ele
    if current[begin:].strip() == OLD_BLOCK_V0_7_0.strip():
        return current[:begin] + AGENTS_BLOCK
    return None


def write_agents(root: Path, dry_run: bool, update: bool = False) -> list[str]:
    path = root / "AGENTS.md"
    messages = []
    if path.exists():
        current = path.read_text(encoding="utf-8")
        if MARKER not in current:
            if not dry_run:
                separator = "" if current.endswith("\n\n") or not current else (
                    "\n" if current.endswith("\n") else "\n\n")
                path.write_text(current + separator + AGENTS_BLOCK, encoding="utf-8")
            messages.append("`AGENTS.md` ja existia: acrescentei o bloco no fim, sem mexer no resto.")
        elif AGENTS_BLOCK.strip() in current:
            messages.append("`AGENTS.md` ja tem o bloco: nao alterei.")
        elif not update:
            messages.append("`AGENTS.md` ja tem o bloco de uma versao anterior do kit: nao alterei. "
                            "Rode `anti-duplicacao --atualizar` para trocar pelo atual.")
        else:
            replaced = replace_block(current)
            if replaced is None:
                messages.append("ATENCAO: `AGENTS.md` tem o bloco do kit, mas editado ou sem a marca de "
                                "fim: nao alterei. Apague o bloco antigo (da marca "
                                f"`{MARKER}` ate o fim dele) e rode de novo.")
            else:
                if not dry_run:
                    path.write_text(replaced, encoding="utf-8")
                messages.append("`AGENTS.md`: bloco do kit atualizado, o resto do arquivo ficou como estava.")
    else:
        if not dry_run:
            path.write_text(AGENTS_BLOCK, encoding="utf-8")
        messages.append("`AGENTS.md` criado.")
    claude_md = root / "CLAUDE.md"
    if claude_md.exists() and "@AGENTS.md" not in claude_md.read_text(encoding="utf-8"):
        messages.append("ATENCAO: ha um `CLAUDE.md` que nao importa o `AGENTS.md`. O Claude Code "
                        "so le o `AGENTS.md` quando nao existe `CLAUDE.md`; adicione a linha "
                        "`@AGENTS.md` no `CLAUDE.md` para ele ver essas regras.")
    return messages


def is_git_repo(root: Path) -> bool:
    return subprocess.run(["git", "rev-parse", "--is-inside-work-tree"], cwd=root,
                          capture_output=True, encoding="utf-8", errors="replace", check=False).returncode == 0


def ensure_ignored(root: Path, dry_run: bool) -> str | None:
    """O indice do CodeGraph e local: fica fora do git."""
    if not is_git_repo(root):
        return None
    ignored = subprocess.run(["git", "check-ignore", "-q", ".codegraph/"], cwd=root, check=False).returncode == 0
    if ignored:
        return None
    gitignore = root / ".gitignore"
    current = gitignore.read_text(encoding="utf-8") if gitignore.exists() else ""
    if not dry_run:
        prefix = "" if not current or current.endswith("\n") else "\n"
        gitignore.write_text(current + prefix + ".codegraph/\n", encoding="utf-8")
    return "`.codegraph/` adicionado ao `.gitignore`."


def index_project(root: Path) -> str:
    """Cria o indice local do CodeGraph, sem telemetria e sem enviar nada para fora."""
    executable = shutil.which("npx")  # caminho completo: no Windows o npx e um .cmd
    if not executable:
        return ("AVISO: npx nao encontrado (precisa do Node.js). Instale o Node.js e rode "
                f"depois: npx --yes {CODEGRAPH} init -y --local-only")
    env = {**os.environ, "CODEGRAPH_TELEMETRY": "0"}
    # o CodeGraph escreve em UTF-8; sem isso o Windows le com cp1252 e o comando quebra
    proc = subprocess.run([executable, "--yes", CODEGRAPH, "init", "-y", "--local-only"],
                          cwd=root, env=env, encoding="utf-8", errors="replace", capture_output=True, check=False)
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip().splitlines()[-3:]
        return ("AVISO: o indice do CodeGraph nao foi criado. Rode depois: npx --yes "
                f"{CODEGRAPH} init -y --local-only\n  " + "\n  ".join(detail))
    summary = [line for line in proc.stdout.splitlines() if re.search(r"\d", line)][-3:]
    return "indice do CodeGraph criado." + ("\n  " + "\n  ".join(summary) if summary else "")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--source", help="pasta do codigo de producao (padrao: descobre)")
    parser.add_argument("--format", dest="jscpd_format",
                        help="formato do jscpd, ex.: python ou typescript,tsx,javascript,jsx "
                             "(padrao: descobre)")
    parser.add_argument("--atualizar", action="store_true",
                        help="troca o bloco do kit que ja esta no AGENTS.md pela versao atual")
    parser.add_argument("--sem-indice", action="store_true",
                        help="nao roda o init do CodeGraph")
    parser.add_argument("--dry-run", action="store_true", help="mostra o que faria, sem escrever")
    args = parser.parse_args(argv)

    root = Path.cwd()
    try:
        language = None
        if args.jscpd_format:
            # formato informado: nao ha o que descobrir sobre a linguagem
            found = [n for n, (fmt, _) in LANGUAGES.items() if fmt == args.jscpd_format]
            language = found[0] if found else None
        if args.source and args.jscpd_format:
            detection = Detection(args.source.strip("/\\") or ".", language or "outra")
            if detection.source != "." and not (root / detection.source).is_dir():
                raise SetupError(f"a pasta `{detection.source}` nao existe em {root}.")
        else:
            detection = detect(root, args.source, language)
    except SetupError as exc:
        print(f"anti-duplicacao: {exc}", file=sys.stderr)
        return 2

    jscpd_format = args.jscpd_format or LANGUAGES[detection.language][0]
    print(f"anti-duplicacao (kit {VERSION}) em {root}")
    print(f"  pasta do codigo: {detection.source}")
    print(f"  linguagem/formato do jscpd: {jscpd_format}")
    for note in detection.notes:
        print(f"  nota: {note}")
    print()

    print(write_mcp(root, mcp_config(detection.source, jscpd_format), args.dry_run))
    for message in write_agents(root, args.dry_run, args.atualizar):
        print(message)
    if args.sem_indice or args.dry_run:
        print("indice do CodeGraph: nao executado.")
    else:
        print(index_project(root))
        message = ensure_ignored(root, args.dry_run)
        if message:
            print(message)

    if args.atualizar:
        print("\nProximo passo: confira o diff do AGENTS.md e faca o commit. Os servidores nao mudaram: "
              "nao precisa reabrir o Claude Code nem aprovar de novo.")
    else:
        print("\nProximo passo: feche e abra o Claude Code nesta pasta, aprove os dois servidores, "
              "confira em /mcp e faca o commit de .mcp.json e AGENTS.md (nao do .codegraph/).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
