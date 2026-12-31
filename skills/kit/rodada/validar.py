"""Confere a estrutura do `rodada.toml` da skill `rodada`.

Uso:  python validar.py <rodada.toml> [--final] [--relatorio <RELATORIO.md>]

So a estrutura: campos, estados, dependencias e as evidencias que cada estado exige. Nao
sabe se o PR existe nem se o CI esta verde de verdade: quem preenche confere isso no
provedor antes de gravar. Depende so do Python 3.11 ou mais novo (tomllib).

Sai com 0 se o arquivo esta coerente, 1 se ha problema, 2 se nao deu para ler.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ESTADOS = ("pendente", "em-andamento", "pr-rascunho", "empilhada", "concluida", "parada")
ENTREGUES = ("pr-rascunho", "empilhada", "concluida")
CI = ("", "pendente", "verde", "vermelho")
TIPOS = ("decisao", "divergencia", "friccao-kit")
ESTADOS_PENDENCIA = ("aberta", "resolvida")
SEM_DIVERGENCIA = "sem-divergencia"

CAMPOS_RODADA = {"nome", "objetivo", "base", "regra_de_decisao", "limites", "referencias", "conferencias"}
CAMPOS_TAREFA = {"id", "titulo", "entrega", "depende", "estado", "branch", "empilhada_sobre", "pr", "ci",
                 "verificado_em", "convergencia", "parada_por", "referencias", "conferencias"}
CAMPOS_PENDENCIA = {"id", "tipo", "tarefa", "descricao", "adotado", "pergunta", "estado", "resolucao"}

ID_TAREFA = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*$")
ID_PENDENCIA = re.compile(r"^P[0-9]+$")
SHA = re.compile(r"^[0-9a-f]{7,40}$")


def texto(tabela: dict, chave: str) -> str:
    valor = tabela.get(chave, "")
    return valor.strip() if isinstance(valor, str) else ""


def lista_de_textos(tabela: dict, chave: str) -> list[str] | None:
    """A lista de textos do campo, ou None quando o campo nao e uma lista de textos."""
    valor = tabela.get(chave, [])
    if isinstance(valor, list) and all(isinstance(item, str) for item in valor):
        return valor
    return None


def marcadores(valor: object, caminho: str) -> list[str]:
    """Campos que ainda tem o `<marcador>` do modelo, escrito para ser trocado."""
    if isinstance(valor, str):
        texto_do_campo = valor.strip()
        if texto_do_campo.startswith("<") and texto_do_campo.endswith(">"):
            return [f"{caminho}: ainda e o marcador {texto_do_campo}; troque pelo conteudo"]
    elif isinstance(valor, list):
        return [p for i, item in enumerate(valor) for p in marcadores(item, f"{caminho}[{i}]")]
    elif isinstance(valor, dict):
        return [p for chave, item in valor.items() for p in marcadores(item, f"{caminho}.{chave}" if caminho else chave)]
    return []


def ciclo(tarefas: dict[str, list[str]]) -> list[str] | None:
    """Um caminho de dependencias que volta ao ponto de partida, se houver."""
    estado: dict[str, int] = {}  # 1 visitando, 2 visitada
    pilha: list[str] = []

    def visita(id_: str) -> list[str] | None:
        estado[id_] = 1
        pilha.append(id_)
        for dep in tarefas.get(id_, []):
            if dep not in tarefas:
                continue
            if estado.get(dep) == 1:
                return pilha[pilha.index(dep):] + [dep]
            if dep not in estado and (achado := visita(dep)):
                return achado
        pilha.pop()
        estado[id_] = 2
        return None

    for id_ in tarefas:
        if id_ not in estado and (achado := visita(id_)):
            return achado
    return None


def cadeia(base: str, tarefas: dict[str, dict]) -> set[str]:
    """A branch de `base` e as de que ela parte (via empilhada_sobre): o que ela ja contem."""
    achadas: set[str] = set()
    while base in tarefas and base not in achadas:
        achadas.add(base)
        base = texto(tarefas[base], "empilhada_sobre")
    return achadas


def checar_rodada(rodada: object) -> list[str]:
    if not isinstance(rodada, dict):
        return ["falta a tabela [rodada]"]
    problemas = [f"rodada: campo desconhecido '{c}'" for c in sorted(set(rodada) - CAMPOS_RODADA)]
    for campo in ("nome", "objetivo", "base", "regra_de_decisao"):
        if not texto(rodada, campo):
            problemas.append(f"rodada: falta '{campo}'")
    for campo in ("limites", "referencias", "conferencias"):
        if lista_de_textos(rodada, campo) is None:
            problemas.append(f"rodada: '{campo}' deve ser uma lista de textos")
    return problemas


def checar_convergencia(id_: str, tarefa: dict, divergencias: dict[str, str]) -> list[str]:
    valor = texto(tarefa, "convergencia")
    if not valor:
        return [(f"tarefa {id_}: '{tarefa.get('estado')}' exige 'convergencia' ('{SEM_DIVERGENCIA}' ou os ids "
                 "das pendencias de divergencia)")]
    citadas = [] if valor == SEM_DIVERGENCIA else [t for t in re.split(r"[,\s]+", valor) if t]
    problemas = [f"tarefa {id_}: convergencia cita '{c}', que nao e uma pendencia do tipo divergencia"
                 for c in citadas if divergencias.get(c) is None]
    if not citadas:
        problemas += [f"tarefa {id_}: diz '{SEM_DIVERGENCIA}', mas {p} (divergencia) e dela"
                      for p, dona in divergencias.items() if dona == id_]
    return problemas


def checar_tarefa(tarefa: dict, estados: dict[str, str], divergencias: dict[str, str],
                  tarefas: dict[str, dict]) -> list[str]:
    id_ = texto(tarefa, "id")
    estado = tarefa.get("estado")
    problemas = [f"tarefa {id_}: campo desconhecido '{c}'" for c in sorted(set(tarefa) - CAMPOS_TAREFA)]
    if not texto(tarefa, "titulo"):
        problemas.append(f"tarefa {id_}: falta 'titulo'")
    if estado not in ESTADOS:
        return problemas + [f"tarefa {id_}: estado '{estado}' invalido (use: {', '.join(ESTADOS)})"]
    if tarefa.get("ci", "") not in CI:
        problemas.append(f"tarefa {id_}: ci '{tarefa.get('ci')}' invalido (use: verde, vermelho ou pendente)")
    pr = tarefa.get("pr", 0)
    if isinstance(pr, bool) or not isinstance(pr, int) or pr < 0:
        problemas.append(f"tarefa {id_}: 'pr' deve ser o numero do PR (inteiro) ou 0")
        pr = 0
    sha = texto(tarefa, "verificado_em")
    if sha and not SHA.match(sha):
        problemas.append(f"tarefa {id_}: 'verificado_em' deve ser um SHA do git (7 a 40 hexadecimais minusculos)")
    deps = lista_de_textos(tarefa, "depende")
    if deps is None:
        return problemas + [f"tarefa {id_}: 'depende' deve ser uma lista de ids"]
    for dep in deps:
        if dep == id_:
            problemas.append(f"tarefa {id_}: depende dela mesma")
        elif dep not in estados:
            problemas.append(f"tarefa {id_}: depende de '{dep}', que nao existe")
        elif estado in ("em-andamento", *ENTREGUES) and estados[dep] not in ENTREGUES:
            problemas.append(f"tarefa {id_}: '{estado}', mas depende de {dep}, que esta '{estados[dep]}'")

    if estado == "pendente" and (pr or sha):
        problemas.append(f"tarefa {id_}: 'pendente', mas ja tem PR ou verificado_em: o estado nao foi atualizado")
    if estado in ("em-andamento", *ENTREGUES) and not texto(tarefa, "branch"):
        problemas.append(f"tarefa {id_}: '{estado}' exige 'branch'")
    if estado == "parada" and not texto(tarefa, "parada_por"):
        problemas.append(f"tarefa {id_}: 'parada' exige 'parada_por' (o motivo e o que falta para seguir)")
    if estado == "pr-rascunho":
        problemas += [f"tarefa {id_}: 'pr-rascunho' (PR contra a principal), mas depende de {dep}, que ainda nao foi "
                      "mesclada: use 'empilhada'" for dep in deps if dep in estados and estados[dep] != "concluida"]
    if estado in ("pr-rascunho", "concluida"):
        if not pr:
            problemas.append(f"tarefa {id_}: '{estado}' exige 'pr'")
        if tarefa.get("ci") != "verde":
            problemas.append(f"tarefa {id_}: '{estado}' exige ci = \"verde\" (confira no provedor, no SHA verificado)")
    if estado == "empilhada":
        base = texto(tarefa, "empilhada_sobre")
        if not base:
            problemas.append(f"tarefa {id_}: 'empilhada' exige 'empilhada_sobre' (a tarefa em que a branch se apoia)")
        elif base not in estados:
            problemas.append(f"tarefa {id_}: empilhada_sobre '{base}' nao existe")
        elif estados[base] not in ENTREGUES:
            problemas.append(f"tarefa {id_}: empilhada sobre {base}, que esta '{estados[base]}'")
        else:
            contidas = cadeia(base, tarefas)
            problemas += [f"tarefa {id_}: depende de {dep}, que ainda nao foi mesclada e que a branch de {base} nao "
                          f"contem (a cadeia dela: {', '.join(sorted(contidas))})"
                          for dep in deps if dep in estados and estados[dep] != "concluida" and dep not in contidas]
    if estado in ("pr-rascunho", "empilhada", "concluida"):
        if not sha:
            problemas.append(f"tarefa {id_}: '{estado}' exige 'verificado_em' (o SHA em que os gates passaram)")
        problemas += checar_convergencia(id_, tarefa, divergencias)
    return problemas


def checar_pendencia(pendencia: dict, tarefas: set[str], final: bool) -> list[str]:
    id_ = texto(pendencia, "id")
    problemas = [f"pendencia {id_}: campo desconhecido '{c}'" for c in sorted(set(pendencia) - CAMPOS_PENDENCIA)]
    if pendencia.get("tipo") not in TIPOS:
        problemas.append(f"pendencia {id_}: tipo '{pendencia.get('tipo')}' invalido (use: {', '.join(TIPOS)})")
    for campo in ("descricao", "adotado"):
        if not texto(pendencia, campo):
            problemas.append(f"pendencia {id_}: falta '{campo}'"
                             + (" (o que foi feito no lugar da decisao)" if campo == "adotado" else ""))
    estado = pendencia.get("estado")
    if estado not in ESTADOS_PENDENCIA:
        problemas.append(f"pendencia {id_}: estado '{estado}' invalido (use: aberta ou resolvida)")
    if estado == "resolvida" and not texto(pendencia, "resolucao"):
        problemas.append(f"pendencia {id_}: 'resolvida' exige 'resolucao'")
    if texto(pendencia, "tarefa") and texto(pendencia, "tarefa") not in tarefas:
        problemas.append(f"pendencia {id_}: tarefa '{texto(pendencia, 'tarefa')}' nao existe")
    if final and estado == "aberta" and pendencia.get("tipo") == "decisao" and not texto(pendencia, "pergunta"):
        problemas.append(f"pendencia {id_}: decisao aberta sem 'pergunta' (o que a pessoa precisa responder)")
    return problemas


def validar(dados: dict, relatorio: str | None = None, final: bool = False) -> list[str]:
    """Os problemas do estado da rodada, um texto por problema; lista vazia: coerente."""
    problemas = checar_rodada(dados.get("rodada"))
    tarefas = dados.get("tarefa")
    pendencias = dados.get("pendencia", [])
    if not isinstance(tarefas, list) or not tarefas or not all(isinstance(t, dict) for t in tarefas):
        return problemas + ["falta ao menos uma [[tarefa]]"]
    if not isinstance(pendencias, list) or not all(isinstance(p, dict) for p in pendencias):
        return problemas + ["[[pendencia]] deve ser uma lista de tabelas"]

    estados: dict[str, str] = {}
    for tarefa in tarefas:
        id_ = texto(tarefa, "id")
        if not ID_TAREFA.match(id_):
            problemas.append(f"tarefa '{id_}': id invalido (letra, depois letras, numeros, - ou _)")
        elif id_ in estados:
            problemas.append(f"tarefa {id_}: id repetido")
        else:
            estados[id_] = str(tarefa.get("estado"))

    divergencias: dict[str, str] = {}
    ids_pendencia: set[str] = set()
    for pendencia in pendencias:
        id_ = texto(pendencia, "id")
        if not ID_PENDENCIA.match(id_):
            problemas.append(f"pendencia '{id_}': id invalido (use P1, P2, ...)")
        elif id_ in ids_pendencia:
            problemas.append(f"pendencia {id_}: id repetido")
        else:
            ids_pendencia.add(id_)
            if pendencia.get("tipo") == "divergencia":
                divergencias[id_] = texto(pendencia, "tarefa")

    por_id = {texto(t, "id"): t for t in tarefas if texto(t, "id") in estados}
    for tarefa in tarefas:
        if texto(tarefa, "id") in estados:
            problemas += checar_tarefa(tarefa, estados, divergencias, por_id)
    for pendencia in pendencias:
        problemas += checar_pendencia(pendencia, set(estados), final)

    achado = ciclo({texto(t, "id"): lista_de_textos(t, "depende") or [] for t in tarefas if texto(t, "id") in estados})
    if achado:
        problemas.append("dependencias em ciclo: " + " -> ".join(achado))
    problemas += marcadores(dados, "")
    if final:
        problemas += checar_final(estados, ids_pendencia, relatorio)
    return problemas


def checar_final(estados: dict[str, str], pendencias: set[str], relatorio: str | None) -> list[str]:
    problemas = [f"tarefa {id_}: ainda '{estado}'. Termine, ou marque 'parada' com o motivo "
                 "(tarefa que espera uma parada tambem fica 'parada', por bloqueio)"
                 for id_, estado in estados.items() if estado in ("pendente", "em-andamento")]
    if relatorio is None:
        return problemas + ["relatorio: nao foi lido"]
    for id_ in [*estados, *sorted(pendencias)]:
        if not re.search(rf"(?<![A-Za-z0-9_-]){re.escape(id_)}(?![A-Za-z0-9_-])", relatorio):
            problemas.append(f"relatorio: nao menciona {id_}")
    return problemas


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Confere a estrutura do rodada.toml.")
    parser.add_argument("arquivo", type=Path, help="o rodada.toml")
    parser.add_argument("--final", action="store_true",
                        help="exige a rodada encerrada: sem tarefa pendente ou em andamento e com o relatorio completo")
    parser.add_argument("--relatorio", type=Path, metavar="ARQUIVO",
                        help="o relatorio (padrao com --final: RELATORIO.md ao lado do rodada.toml)")
    args = parser.parse_args(argv)
    for saida in (sys.stdout, sys.stderr):  # um valor com acento nao pode derrubar o console do Windows
        if hasattr(saida, "reconfigure"):
            saida.reconfigure(encoding="utf-8", errors="replace")
    if sys.version_info < (3, 11):  # noqa: UP036 (o arquivo e copiado para projetos com outros Pythons)
        print("validar.py precisa do Python 3.11 ou mais novo (tomllib).", file=sys.stderr)
        return 2
    import tomllib

    try:
        with open(args.arquivo, "rb") as handle:
            dados = tomllib.load(handle)
        caminho_relatorio = args.relatorio or (args.arquivo.parent / "RELATORIO.md" if args.final else None)
        relatorio = caminho_relatorio.read_text(encoding="utf-8") if caminho_relatorio else None
    except (OSError, tomllib.TOMLDecodeError, UnicodeDecodeError) as erro:
        print(f"Nao consegui ler: {erro}", file=sys.stderr)
        return 2

    problemas = validar(dados, relatorio, args.final)
    if problemas:
        print("\n".join(f"- {p}" for p in problemas))
        print(f"\n{args.arquivo.name} invalido: {len(problemas)} problema(s).")
        return 1
    print(f"{args.arquivo.name} ok: {len(dados['tarefa'])} tarefa(s), {len(dados.get('pendencia', []))} pendencia(s)"
          + (" (encerrada)" if args.final else "") + ".")
    return 0


if __name__ == "__main__":
    sys.exit(main())
