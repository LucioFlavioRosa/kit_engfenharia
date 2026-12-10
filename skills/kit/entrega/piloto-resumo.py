"""Registra o rastro de uso do kit e resume o piloto de um ou mais repositorios.

Uso:
  python piloto-resumo.py registrar              comando de hook do Claude Code: le o JSON do stdin
  python piloto-resumo.py resumo <repositorio>...  imprime o resumo do piloto de cada pasta

`registrar` anexa uma linha JSON a `.git/piloto-trace.jsonl` para cada skill chamada (pelo agente
ou por `/nome`), cada rodada de perguntas ao usuario e cada chamada de codegraph ou jscpd. Grava so
o tipo, o nome, a hora, a sessao e, nas perguntas, quantas foram: nunca o texto do pedido, da
pergunta ou da resposta. Sempre sai com 0: um erro aqui nao pode atrapalhar o trabalho.

`resumo` junta o rastro e o `.git/piloto-skills.md` (as linhas que a `entrega` e a `rodada`
escrevem no fim), soma os campos `chave=valor` das linhas novas e aponta onde o que a linha
declara nao aparece no rastro do mesmo dia. Linha antiga, sem campos fixos, so e contada.

Depende so do Python 3 e do git.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import re
import subprocess
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

ARQUIVO_LINHAS = "piloto-skills.md"
ARQUIVO_RASTRO = "piloto-trace.jsonl"
LIMITE_RASTRO = 5_000_000
CHAVE = re.compile(r"^([a-z][a-z0-9_]*)=(.*)$")
DATA = re.compile(r"^\d{4}-\d{2}-\d{2}")
CHAVES_NUMERICAS = ("parcial_ausente", "perguntas", "adiadas", "corrigidas", "conferencia",
                    "apos_aprovar", "decisao_antes", "min_ate_aprovar")
CHAVES = ("tipo", "varredura", "codegraph", "skills", "pulou", *CHAVES_NUMERICAS)  # as do passo 8 da entrega


def _git(pasta: Path, *args: str) -> str | None:
    """A saida de `git -C pasta ...`, ou None se o git falhar ou nao existir."""
    try:
        saida = subprocess.run(["git", "-C", str(pasta), *args], capture_output=True, encoding="utf-8",
                               errors="replace", timeout=15, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    return saida.stdout.strip() if saida.returncode == 0 and saida.stdout.strip() else None


def pasta_comum(pasta: Path) -> Path | None:
    """A `.git` compartilhada do repositorio (a mesma em qualquer worktree), ou None."""
    achada = _git(pasta, "rev-parse", "--git-common-dir")
    if achada:
        return pasta / achada
    return pasta / ".git" if (pasta / ".git").is_dir() else None


def arquivos_do_repo(pasta: Path, nome: str) -> list[Path]:
    """Os arquivos `nome` do repositorio que existem: o da pasta, o comum e o de cada worktree.

    O `git rev-parse --git-path` dentro de uma worktree aponta para `.git/worktrees/<nome>/`, que
    some quando a worktree e removida; por isso o resumo olha todas elas.
    """
    candidatos: list[Path] = []
    proprio = _git(pasta, "rev-parse", "--git-path", nome)
    if proprio:
        candidatos.append(pasta / proprio)
    comum = pasta_comum(pasta)
    if comum is not None:
        candidatos.append(comum / nome)
        candidatos.extend(sorted((comum / "worktrees").glob(f"*/{nome}")))
    unicos: dict[Path, Path] = {}
    for candidato in candidatos:
        if candidato.is_file():
            unicos.setdefault(candidato.resolve(), candidato)
    return list(unicos.values())


# --- registrar ---------------------------------------------------------------------------------


def evento_de(carga: dict) -> dict | None:
    """O que vale gravar de uma chamada de hook (skill, pergunta, codegraph, jscpd), ou None."""
    if carga.get("hook_event_name") == "UserPromptExpansion":
        nome = carga.get("command_name")
        if carga.get("expansion_type") == "slash_command" and isinstance(nome, str) and nome:
            return {"tipo": "skill", "nome": nome[:80], "origem": "usuario"}
        return None
    ferramenta = carga.get("tool_name")
    entrada = carga.get("tool_input")
    entrada = entrada if isinstance(entrada, dict) else {}
    if ferramenta == "Skill" and isinstance(entrada.get("skill"), str) and entrada["skill"]:
        return {"tipo": "skill", "nome": entrada["skill"][:80], "origem": "agente"}
    if ferramenta == "AskUserQuestion":
        perguntas = entrada.get("questions")
        return {"tipo": "pergunta", "nome": "AskUserQuestion",
                "n": len(perguntas) if isinstance(perguntas, list) else 1}
    if isinstance(ferramenta, str):
        for prefixo, tipo in (("mcp__codegraph__", "codegraph"), ("mcp__jscpd__", "duplicacao")):
            if ferramenta.startswith(prefixo):
                return {"tipo": tipo, "nome": ferramenta[len(prefixo):][:80]}
    return None


def gravar(texto: str, agora: datetime | None = None) -> None:
    """Anexa ao rastro o evento do hook, se for um dos que interessam."""
    carga = json.loads(texto)
    evento = evento_de(carga)
    if evento is None:
        return
    comum = pasta_comum(Path(carga["cwd"]))
    if comum is None:
        return
    alvo = comum / ARQUIVO_RASTRO  # na `.git` comum: sobrevive a `git worktree remove`
    if alvo.exists() and alvo.stat().st_size > LIMITE_RASTRO:
        return
    registro = {"ts": (agora or datetime.now().astimezone()).isoformat(timespec="seconds"),
                "sessao": str(carga.get("session_id", ""))[:64], **evento}
    if isinstance(carga.get("duration_ms"), int):
        registro["ms"] = carga["duration_ms"]
    alvo.parent.mkdir(parents=True, exist_ok=True)
    with alvo.open("a", encoding="utf-8", newline="\n") as arquivo:
        arquivo.write(json.dumps(registro, ensure_ascii=True) + "\n")


def registrar(texto: str, agora: datetime | None = None) -> int:
    """Grava o evento do hook e devolve sempre 0: falha de registro nao pode parar o agente."""
    with contextlib.suppress(Exception):
        gravar(texto, agora)
    return 0


# --- resumo ------------------------------------------------------------------------------------


def ler_linhas(arquivos: list[Path]) -> list[dict]:
    """Cada linha do piloto vira {data, pedido, campos}; os campos sao os segmentos `chave=valor`."""
    linhas = []
    for arquivo in arquivos:
        for bruta in arquivo.read_text(encoding="utf-8", errors="replace").splitlines():
            if not bruta.strip():
                continue
            segmentos = [s.strip() for s in bruta.split(" | ")]
            campos = {}
            for segmento in segmentos:
                achado = CHAVE.match(segmento)
                if achado:
                    campos[achado.group(1)] = achado.group(2).strip()
            data = DATA.match(segmentos[0])
            linhas.append({"data": data.group(0) if data else "",
                           "pedido": segmentos[1] if len(segmentos) > 1 else "", "campos": campos})
    return linhas


def ler_rastro(arquivos: list[Path]) -> list[dict]:
    """Os eventos do rastro; linha quebrada ou que nao e objeto e ignorada."""
    eventos = []
    for arquivo in arquivos:
        for bruta in arquivo.read_text(encoding="utf-8", errors="replace").splitlines():
            with contextlib.suppress(ValueError):
                evento = json.loads(bruta)
                if isinstance(evento, dict) and isinstance(evento.get("ts"), str):
                    eventos.append(evento)
    return eventos


def numero(valor: str) -> int | None:
    """O inteiro de um campo, ou None se o campo nao for so um numero."""
    return int(valor) if re.fullmatch(r"\d+", valor.strip()) else None


def nome_curto(nome: str) -> str:
    """O nome da skill sem o prefixo do plugin (`kit:entrega` vira `entrega`)."""
    return nome.rsplit(":", 1)[-1].lstrip("/")


def contar(eventos: list[dict], tipo: str) -> Counter:
    """Quantas vezes cada nome aparece entre os eventos de um tipo."""
    return Counter(str(e.get("nome", "?")) for e in eventos if e.get("tipo") == tipo)


def divergencias(linhas: list[dict], eventos: list[dict]) -> list[str]:
    """Onde a linha declara skills ou codegraph que o rastro do mesmo dia nao mostra, e o inverso."""
    por_dia: dict[str, dict] = {}
    for evento in eventos:
        dia = por_dia.setdefault(evento["ts"][:10], {"skills": set(), "codegraph": 0})
        if evento.get("tipo") == "skill":
            dia["skills"].add(nome_curto(str(evento.get("nome", ""))))
        elif evento.get("tipo") == "codegraph":
            dia["codegraph"] += 1
    avisos = []
    for linha in linhas:
        visto = por_dia.get(linha["data"])
        if visto is None or "tipo" not in linha["campos"]:
            continue  # sem rastro naquele dia, ou linha antiga: nao da para conferir
        pedido = linha["pedido"][:50]
        declarado = linha["campos"].get("codegraph")
        if declarado == "nao" and visto["codegraph"]:
            avisos.append(f"{linha['data']} {pedido}: declarou codegraph=nao e o rastro tem "
                          f"{visto['codegraph']} chamada(s) nesse dia")
        if declarado == "sim" and not visto["codegraph"]:
            avisos.append(f"{linha['data']} {pedido}: declarou codegraph=sim e o rastro nao tem chamada "
                          "nesse dia")
        declaradas = {nome_curto(s) for s in linha["campos"].get("skills", "").split(",") if s.strip()}
        for faltando in sorted(declaradas - visto["skills"]):
            avisos.append(f"{linha['data']} {pedido}: declarou a skill {faltando} e ela nao aparece no "
                          "rastro desse dia")
    return avisos


def resumir(titulo: str, linhas: list[dict], eventos: list[dict], com_avisos: bool = True) -> list[str]:
    """O texto do resumo de um conjunto de linhas do piloto e de eventos do rastro."""
    texto = [f"== {titulo}"]
    novas = [linha for linha in linhas if "tipo" in linha["campos"]]
    texto.append(f"Linhas do piloto: {len(linhas)} ({len(novas)} com campos fixos, "
                 f"{len(linhas) - len(novas)} antigas)")
    if eventos:
        dias = sorted({e["ts"][:10] for e in eventos})
        sessoes = {e.get("sessao") for e in eventos}
        texto.append(f"Rastro: {len(eventos)} eventos em {len(sessoes)} sessao(oes), de {dias[0]} a {dias[-1]}")
        for rotulo, tipo in (("Skills", "skill"), ("Codegraph", "codegraph"), ("Duplicacao (jscpd)", "duplicacao")):
            cont = contar(eventos, tipo)
            if cont:
                detalhe = ", ".join(f"{nome} {n}" for nome, n in cont.most_common())
                texto.append(f"  {rotulo}: {sum(cont.values())} chamada(s) ({detalhe})")
        perguntas = [e for e in eventos if e.get("tipo") == "pergunta"]
        if perguntas:
            texto.append(f"  Perguntas ao usuario: {len(perguntas)} rodada(s), "
                         f"{sum(int(e.get('n', 1)) for e in perguntas)} pergunta(s)")
        texto.append("  Por dia:")
        for dia in dias:
            do_dia = [e for e in eventos if e["ts"][:10] == dia]
            skills = sorted({nome_curto(str(e["nome"])) for e in do_dia if e.get("tipo") == "skill"})
            texto.append(f"    {dia}  skills: {', '.join(skills) or '-'}  |  codegraph: "
                         f"{sum(1 for e in do_dia if e.get('tipo') == 'codegraph')}  |  perguntas: "
                         f"{sum(1 for e in do_dia if e.get('tipo') == 'pergunta')}")
    else:
        texto.append("Rastro: nenhum (o hook nao esta instalado, ou nada rodou ainda)")
    if novas:
        texto.append(f"Campos fixos ({len(novas)} linha(s)):")
        for chave in ("tipo", "varredura", "codegraph"):
            cont = Counter(linha["campos"][chave] for linha in novas if chave in linha["campos"])
            if cont:
                texto.append(f"  {chave}: " + ", ".join(f"{valor} {n}" for valor, n in cont.most_common()))
        for chave in CHAVES_NUMERICAS:
            valores = [v for v in (numero(linha["campos"].get(chave, "")) for linha in novas) if v is not None]
            if valores:
                texto.append(f"  {chave}: soma {sum(valores)}, media {sum(valores) / len(valores):.1f} "
                             f"(em {len(valores)} linha(s))")
        skills = Counter(nome_curto(s) for linha in novas
                         for s in linha["campos"].get("skills", "").split(",") if s.strip())
        if skills:
            texto.append("  skills declaradas: " + ", ".join(f"{nome} {n}" for nome, n in skills.most_common()))
        for linha in novas:
            if linha["campos"].get("pulou"):
                texto.append(f"  pulou ({linha['data']}): {linha['campos']['pulou']}")
    if com_avisos:
        avisos = divergencias(linhas, eventos)
        texto.append(f"Divergencias entre o declarado e o rastro: {len(avisos) or 'nenhuma'}")
        texto.extend(f"  - {aviso}" for aviso in avisos)
    return texto


def resumo(pastas: list[Path]) -> int:
    """Imprime o resumo de cada pasta e, com mais de uma, o total."""
    faltando = [str(p) for p in pastas if not p.is_dir()]
    if faltando:
        print("Nao encontrei: " + ", ".join(faltando), file=sys.stderr)
        return 2
    todas_linhas: list[dict] = []
    todos_eventos: list[dict] = []
    lidos: set[Path] = set()  # duas pastas do mesmo repositorio (uma worktree, por exemplo) nao contam em dobro
    for pasta in pastas:
        novos_linhas = [a for a in arquivos_do_repo(pasta, ARQUIVO_LINHAS) if a.resolve() not in lidos]
        novos_rastro = [a for a in arquivos_do_repo(pasta, ARQUIVO_RASTRO) if a.resolve() not in lidos]
        lidos.update(a.resolve() for a in [*novos_linhas, *novos_rastro])
        linhas = ler_linhas(novos_linhas)
        eventos = ler_rastro(novos_rastro)
        print("\n".join(resumir(f"{pasta.resolve().name} ({pasta.resolve()})", linhas, eventos)))
        print()
        todas_linhas += linhas
        todos_eventos += eventos
    if len(pastas) > 1:
        print("\n".join(resumir("Total", todas_linhas, todos_eventos, com_avisos=False)))
    return 0


def main(argv: list[str] | None = None) -> int:
    """Ponto de entrada: `registrar` (hook, sempre 0) ou `resumo <repositorio>...`."""
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["registrar"]:
        return registrar(sys.stdin.buffer.read().decode("utf-8", errors="replace"))
    parser = argparse.ArgumentParser(description="Registra o rastro de uso do kit e resume o piloto.")
    sub = parser.add_subparsers(dest="comando", required=True)
    sub.add_parser("registrar", help="comando de hook: le o JSON do stdin e grava o rastro")
    ajuda = sub.add_parser("resumo", help="resume o piloto de um ou mais repositorios")
    ajuda.add_argument("repositorios", nargs="+", type=Path, help="pastas de repositorios git")
    args = parser.parse_args(argv)
    for saida in (sys.stdout, sys.stderr):  # um caminho com acento nao pode derrubar o console do Windows
        if hasattr(saida, "reconfigure"):
            saida.reconfigure(errors="replace")
    return resumo(args.repositorios)


if __name__ == "__main__":
    sys.exit(main())
