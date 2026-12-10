"""O `piloto-resumo.py` da skill `entrega`: o rastro do hook e o resumo do piloto.

Dois comportamentos pedem cenario: `registrar`, que roda como hook de uma sessao e nunca pode
falhar nem gravar o texto do usuario, e `resumo`, que soma as linhas do piloto e aponta onde o que a
linha declara nao aparece no rastro. O formato do JSON do hook segue a documentacao do Claude Code;
nao foi exercitado dentro de uma sessao real.
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "skills" / "kit" / "entrega" / "piloto-resumo.py"
spec = importlib.util.spec_from_file_location("entrega_piloto_resumo", SCRIPT)
piloto = importlib.util.module_from_spec(spec)
spec.loader.exec_module(piloto)

AGORA = datetime(2026, 12, 10, 9, 30, tzinfo=UTC)
LINHA_NOVA = ("2026-12-10 | investigar rota | interacoes: 1 | tipo=entrega | varredura=rodou | parcial_ausente=3 "
              "| perguntas=1 | adiadas=0 | corrigidas=0 | conferencia=1 | apos_aprovar=0 | min_ate_aprovar=12 "
              "| skills=entrega,tdd | codegraph=nao | pulou=cruzada: Codex fora")
LINHA_ANTIGA = "2026-12-09 | F9 IA-9 front | interações: 0 (rodada noturna) | revisão pegou: x=y | só a cruzada: nada"


def git(pasta: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=pasta, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    pasta = tmp_path / "Lúcio repo"  # com acento e espaco, como o caminho do Windows
    pasta.mkdir()
    git(pasta, "init", "-q", ".")
    return pasta


def hook(pasta: Path, **resto) -> str:
    return json.dumps({"cwd": str(pasta), "session_id": "s1", **resto}, ensure_ascii=False)


def rastro(pasta: Path) -> list[dict]:
    arquivo = pasta / ".git" / "piloto-trace.jsonl"
    if not arquivo.exists():
        return []
    return [json.loads(linha) for linha in arquivo.read_text(encoding="utf-8").splitlines()]


def evento(ts: str, tipo: str, nome: str, **resto) -> dict:
    return {"ts": ts, "sessao": "s1", "tipo": tipo, "nome": nome, **resto}


# --- registrar ---------------------------------------------------------------------------------


def test_a_skill_the_agent_calls_is_recorded(repo):
    carga = hook(repo, hook_event_name="PostToolUse", tool_name="Skill",
                 tool_input={"skill": "entrega", "args": "x"}, duration_ms=7)
    assert piloto.registrar(carga, AGORA) == 0
    assert rastro(repo) == [{"ts": "2026-12-10T09:30:00+00:00", "sessao": "s1", "tipo": "skill",
                             "nome": "entrega", "origem": "agente", "ms": 7}]


def test_a_skill_typed_as_a_slash_command_is_recorded_with_the_user_as_origin(repo):
    carga = hook(repo, hook_event_name="UserPromptExpansion", expansion_type="slash_command",
                 command_name="kit:entrega", command_args="a b", prompt="/kit:entrega a b")
    piloto.registrar(carga, AGORA)
    assert rastro(repo)[0] | {"ts": ""} == {"ts": "", "sessao": "s1", "tipo": "skill", "nome": "kit:entrega",
                                            "origem": "usuario"}


def test_a_round_of_questions_records_how_many_were_asked(repo):
    perguntas = [{"question": "a?"}, {"question": "b?"}, {"question": "c?"}]
    piloto.registrar(hook(repo, hook_event_name="PostToolUse", tool_name="AskUserQuestion",
                          tool_input={"questions": perguntas}), AGORA)
    piloto.registrar(hook(repo, hook_event_name="PostToolUse", tool_name="AskUserQuestion", tool_input={}), AGORA)
    assert [(e["tipo"], e["n"]) for e in rastro(repo)] == [("pergunta", 3), ("pergunta", 1)]


def test_codegraph_and_jscpd_calls_record_the_tool_name(repo):
    for ferramenta in ("mcp__codegraph__codegraph_search", "mcp__jscpd__check_duplication"):
        piloto.registrar(hook(repo, hook_event_name="PostToolUse", tool_name=ferramenta, tool_input={}), AGORA)
    assert [(e["tipo"], e["nome"]) for e in rastro(repo)] == [("codegraph", "codegraph_search"),
                                                              ("duplicacao", "check_duplication")]


@pytest.mark.parametrize("carga", [
    {"hook_event_name": "PostToolUse", "tool_name": "Bash", "tool_input": {"command": "ls"}},
    {"hook_event_name": "PostToolUse", "tool_name": "mcp__outro__ferramenta", "tool_input": {}},
    {"hook_event_name": "PostToolUse", "tool_name": "Skill", "tool_input": {}},
    {"hook_event_name": "UserPromptExpansion", "expansion_type": "mcp_prompt", "command_name": "x"},
    {"hook_event_name": "UserPromptExpansion", "expansion_type": "slash_command"},
])
def test_events_that_do_not_matter_are_not_recorded(repo, carga):
    piloto.registrar(hook(repo, **carga), AGORA)
    assert rastro(repo) == []


def test_the_user_text_is_never_recorded(repo):
    segredo = "SEGREDO-123"
    cargas = [
        {"hook_event_name": "PostToolUse", "tool_name": "Skill",
         "tool_input": {"skill": "entrega", "args": segredo}, "tool_response": {"texto": segredo}},
        {"hook_event_name": "UserPromptExpansion", "expansion_type": "slash_command", "command_name": "entrega",
         "command_args": segredo, "prompt": f"/entrega {segredo}"},
        {"hook_event_name": "PostToolUse", "tool_name": "AskUserQuestion",
         "tool_input": {"questions": [{"question": segredo, "options": [{"label": segredo}]}]},
         "tool_response": {"answers": {segredo: segredo}}},
        {"hook_event_name": "PostToolUse", "tool_name": "mcp__codegraph__codegraph_search",
         "tool_input": {"query": segredo}, "tool_response": segredo},
    ]
    for carga in cargas:
        piloto.registrar(hook(repo, **carga), AGORA)
    texto = (repo / ".git" / "piloto-trace.jsonl").read_text(encoding="utf-8")
    assert len(texto.splitlines()) == 4
    assert segredo not in texto


@pytest.mark.parametrize("texto", ["", "nao e json", "[]", "{}", '{"cwd": 3}', '{"tool_name": "Skill"}'])
def test_a_broken_input_does_not_fail(texto):
    assert piloto.registrar(texto, AGORA) == 0


def test_a_folder_outside_a_repository_records_nothing(tmp_path):
    fora = tmp_path / "fora"
    fora.mkdir()
    carga = hook(fora, hook_event_name="PostToolUse", tool_name="Skill", tool_input={"skill": "entrega"})
    assert piloto.registrar(carga, AGORA) == 0
    assert not list(fora.rglob("*.jsonl"))


def test_the_trace_stops_growing_at_the_limit(repo, monkeypatch):
    monkeypatch.setattr(piloto, "LIMITE_RASTRO", 10)
    carga = hook(repo, hook_event_name="PostToolUse", tool_name="Skill", tool_input={"skill": "entrega"})
    piloto.registrar(carga, AGORA)
    piloto.registrar(carga, AGORA)
    assert len(rastro(repo)) == 1


def test_the_hook_reads_stdin_as_utf8_even_with_a_cp1252_console(repo):
    """No Windows o stdin de texto seria cp1252: o caminho com acento viraria lixo e nada seria gravado."""
    carga = hook(repo, hook_event_name="PostToolUse", tool_name="Skill", tool_input={"skill": "tdd"})
    ambiente = {**os.environ, "LC_ALL": "C", "PYTHONIOENCODING": "cp1252"}
    feito = subprocess.run([sys.executable, str(SCRIPT), "registrar"], input=carga.encode("utf-8"),
                           capture_output=True, env=ambiente, check=False)
    assert (feito.returncode, feito.stdout, feito.stderr) == (0, b"", b"")
    assert [e["nome"] for e in rastro(repo)] == ["tdd"]


def test_garbage_on_stdin_exits_zero_and_silent():
    feito = subprocess.run([sys.executable, str(SCRIPT), "registrar"], input=b"\xff\xfe nao e json",
                           capture_output=True, check=False)
    assert (feito.returncode, feito.stdout, feito.stderr) == (0, b"", b"")


def test_a_worktree_records_in_the_common_git_dir_and_survives_removal(repo, tmp_path):
    git(repo, "-c", "user.email=a@b", "-c", "user.name=n", "commit", "-q", "--allow-empty", "-m", "x")
    arvore = tmp_path / "arvore"
    git(repo, "worktree", "add", "-q", str(arvore), "-b", "ramo")
    carga = hook(arvore, hook_event_name="PostToolUse", tool_name="Skill", tool_input={"skill": "entrega"})
    piloto.registrar(carga, AGORA)
    assert len(rastro(repo)) == 1
    git(repo, "worktree", "remove", "--force", str(arvore))
    assert len(rastro(repo)) == 1


# --- ler o piloto ------------------------------------------------------------------------------


def test_a_new_line_becomes_fields(tmp_path):
    arquivo = tmp_path / "p.md"
    arquivo.write_text(LINHA_NOVA + "\n\n" + LINHA_ANTIGA + "\n", encoding="utf-8")
    nova, antiga = piloto.ler_linhas([arquivo])
    assert (nova["data"], nova["pedido"]) == ("2026-12-10", "investigar rota")
    assert nova["campos"]["parcial_ausente"] == "3"
    assert nova["campos"]["pulou"] == "cruzada: Codex fora"
    assert antiga["campos"] == {}  # o `x=y` dentro de um segmento de texto livre nao e campo


def test_a_field_needs_a_lowercase_key_and_may_hold_an_equals_sign(tmp_path):
    arquivo = tmp_path / "p.md"
    arquivo.write_text("2026-12-10 | pedido | Chave=x | pulou=a=b | 3x=y\n", encoding="utf-8")
    assert piloto.ler_linhas([arquivo])[0]["campos"] == {"pulou": "a=b"}


def test_a_broken_trace_is_ignored(tmp_path):
    arquivo = tmp_path / "t.jsonl"
    bom = json.dumps(evento("2026-12-10T09:00:00-03:00", "skill", "entrega"))
    arquivo.write_text(f"{bom}\nlixo\n[1]\n{{\"sem\": \"ts\"}}\n\n{bom}\n", encoding="utf-8")
    assert len(piloto.ler_rastro([arquivo])) == 2


# --- resumir -----------------------------------------------------------------------------------


def linhas_de(*textos: str, tmp_path: Path) -> list[dict]:
    arquivo = tmp_path / "linhas.md"
    arquivo.write_text("\n".join(textos) + "\n", encoding="utf-8")
    return piloto.ler_linhas([arquivo])


def test_the_summary_sums_the_fields_and_counts_the_old_lines(tmp_path):
    outra = LINHA_NOVA.replace("parcial_ausente=3", "parcial_ausente=1").replace("tipo=entrega", "tipo=rodada")
    linhas = linhas_de(LINHA_NOVA, outra, LINHA_ANTIGA, tmp_path=tmp_path)
    texto = "\n".join(piloto.resumir("x", linhas, []))
    assert "Linhas do piloto: 3 (2 com campos fixos, 1 antigas)" in texto
    assert "tipo: entrega 1, rodada 1" in texto
    assert "parcial_ausente: soma 4, media 2.0 (em 2 linha(s))" in texto
    assert "min_ate_aprovar: soma 24, media 12.0 (em 2 linha(s))" in texto
    assert "skills declaradas: entrega 2, tdd 2" in texto
    assert "pulou (2026-12-10): cruzada: Codex fora" in texto
    assert "Rastro: nenhum" in texto


def test_a_numeric_field_with_text_is_ignored(tmp_path):
    linhas = linhas_de(LINHA_NOVA.replace("perguntas=1", "perguntas=muitas"), tmp_path=tmp_path)
    texto = "\n".join(piloto.resumir("x", linhas, []))
    assert "perguntas:" not in texto
    assert "adiadas: soma 0" in texto


def test_the_trace_summary_counts_skills_codegraph_and_questions():
    eventos = [
        evento("2026-12-10T09:00:00-03:00", "skill", "entrega"),
        evento("2026-12-10T09:01:00-03:00", "skill", "kit:entrega"),
        evento("2026-12-10T09:02:00-03:00", "codegraph", "codegraph_search"),
        evento("2026-12-10T09:03:00-03:00", "codegraph", "codegraph_search"),
        evento("2026-12-10T09:04:00-03:00", "duplicacao", "check_duplication"),
        evento("2026-12-10T09:05:00-03:00", "pergunta", "AskUserQuestion", n=3),
        evento("2026-12-11T09:05:00-03:00", "skill", "tdd"),
    ]
    texto = "\n".join(piloto.resumir("x", [], eventos))
    assert "Rastro: 7 eventos em 1 sessao(oes), de 2026-12-10 a 2026-12-11" in texto
    assert "Skills: 3 chamada(s) (entrega 1, kit:entrega 1, tdd 1)" in texto
    assert "Codegraph: 2 chamada(s) (codegraph_search 2)" in texto
    assert "Duplicacao (jscpd): 1 chamada(s)" in texto
    assert "Perguntas ao usuario: 1 rodada(s), 3 pergunta(s)" in texto
    assert "2026-12-10  skills: entrega  |  codegraph: 2  |  perguntas: 1" in texto
    assert "2026-12-11  skills: tdd  |  codegraph: 0  |  perguntas: 0" in texto


# --- divergencias ------------------------------------------------------------------------------


def test_codegraph_declared_unused_but_present_in_the_trace_is_flagged(tmp_path):
    linhas = linhas_de(LINHA_NOVA, tmp_path=tmp_path)
    eventos = [evento("2026-12-10T09:00:00-03:00", "codegraph", "codegraph_search"),
               evento("2026-12-10T09:00:00-03:00", "skill", "entrega"),
               evento("2026-12-10T09:00:00-03:00", "skill", "tdd")]
    avisos = piloto.divergencias(linhas, eventos)
    assert len(avisos) == 1
    assert "declarou codegraph=nao e o rastro tem 1 chamada(s)" in avisos[0]


def test_declared_codegraph_and_skill_missing_from_the_trace_are_flagged(tmp_path):
    linhas = linhas_de(LINHA_NOVA.replace("codegraph=nao", "codegraph=sim"), tmp_path=tmp_path)
    eventos = [evento("2026-12-10T09:00:00-03:00", "skill", "kit:entrega")]  # o prefixo do plugin nao conta
    avisos = piloto.divergencias(linhas, eventos)
    assert any("declarou codegraph=sim e o rastro nao tem chamada" in a for a in avisos)
    assert any("declarou a skill tdd" in a for a in avisos)
    assert not any("skill entrega" in a for a in avisos)


def test_no_trace_that_day_or_an_old_line_is_not_checked(tmp_path):
    linhas = linhas_de(LINHA_NOVA, LINHA_ANTIGA, tmp_path=tmp_path)
    outro_dia = [evento("2026-12-11T09:00:00-03:00", "codegraph", "codegraph_search")]
    assert piloto.divergencias(linhas, outro_dia) == []
    no_dia = [evento("2026-12-09T09:00:00-03:00", "codegraph", "codegraph_search")]
    assert piloto.divergencias(linhas, no_dia) == []  # a linha antiga nao declara nada


# --- resumo de repositorios --------------------------------------------------------------------


def escrever(pasta: Path, nome: str, texto: str) -> None:
    (pasta / ".git" / nome).write_text(texto, encoding="utf-8")


def test_summary_of_one_repository(repo, capsys):
    escrever(repo, "piloto-skills.md", LINHA_NOVA + "\n" + LINHA_ANTIGA + "\n")
    piloto.registrar(hook(repo, hook_event_name="PostToolUse", tool_name="mcp__codegraph__codegraph_search",
                          tool_input={}), AGORA)
    assert piloto.resumo([repo]) == 0
    saida = capsys.readouterr().out
    assert "== Lúcio repo" in saida
    assert "Linhas do piloto: 2 (1 com campos fixos, 1 antigas)" in saida
    assert "Codegraph: 1 chamada(s)" in saida
    # a linha de 12-10 declara codegraph=nao e as skills entrega e tdd; o rastro do dia so tem o codegraph
    assert "Divergencias entre o declarado e o rastro: 3" in saida
    assert "== Total" not in saida


def test_summary_of_two_repositories_adds_a_total(repo, tmp_path, capsys):
    outro = tmp_path / "outro"
    outro.mkdir()
    git(outro, "init", "-q", ".")
    escrever(repo, "piloto-skills.md", LINHA_NOVA + "\n")
    escrever(outro, "piloto-skills.md", LINHA_ANTIGA + "\n" + LINHA_ANTIGA + "\n")
    assert piloto.resumo([repo, outro]) == 0
    saida = capsys.readouterr().out
    assert "== Total\nLinhas do piloto: 3 (1 com campos fixos, 2 antigas)" in saida
    assert saida.split("== Total")[1].count("Divergencias") == 0


def test_the_summary_reads_the_pilot_left_in_a_worktree_without_double_counting(repo, tmp_path, capsys):
    git(repo, "-c", "user.email=a@b", "-c", "user.name=n", "commit", "-q", "--allow-empty", "-m", "x")
    arvore = tmp_path / "arvore"
    git(repo, "worktree", "add", "-q", str(arvore), "-b", "ramo")
    escrever(repo, "piloto-skills.md", LINHA_NOVA + "\n")
    (repo / ".git" / "worktrees" / "arvore" / "piloto-skills.md").write_text(LINHA_ANTIGA + "\n", encoding="utf-8")
    assert piloto.resumo([repo, arvore]) == 0
    saida = capsys.readouterr().out
    assert saida.count("Linhas do piloto: 2 (1 com campos fixos, 1 antigas)") == 2  # a pasta e o total
    assert "Linhas do piloto: 0" in saida  # a segunda pasta e o mesmo repositorio: ja contado


def test_a_missing_folder_is_an_error(tmp_path, capsys):
    assert piloto.resumo([tmp_path / "nao-existe"]) == 2
    assert "Nao encontrei" in capsys.readouterr().err


def test_a_folder_without_git_has_nothing_to_summarize(tmp_path, capsys):
    assert piloto.resumo([tmp_path]) == 0
    assert "Linhas do piloto: 0 (0 com campos fixos, 0 antigas)" in capsys.readouterr().out


def test_the_command_line(repo, capsys):
    escrever(repo, "piloto-skills.md", LINHA_NOVA + "\n")
    assert piloto.main(["resumo", str(repo)]) == 0
    assert "Linhas do piloto: 1" in capsys.readouterr().out
    with pytest.raises(SystemExit) as saiu:
        piloto.main([])
    assert saiu.value.code == 2


def test_accents_with_ascii_output_do_not_break_the_summary(repo):
    escrever(repo, "piloto-skills.md", LINHA_NOVA.replace("investigar rota", "investigar a página inicial") + "\n")
    ambiente = {**os.environ, "LC_ALL": "C", "PYTHONIOENCODING": "ascii"}
    feito = subprocess.run([sys.executable, str(SCRIPT), "resumo", str(repo)], capture_output=True,
                           env=ambiente, check=False)
    assert feito.returncode == 0
    assert b"Linhas do piloto: 1" in feito.stdout


def test_from_the_record_to_the_summary(repo):
    """O caminho inteiro: o hook grava, o agente declara outra coisa, o resumo aponta a diferenca."""
    hoje = datetime.now().astimezone()
    piloto.registrar(hook(repo, hook_event_name="PostToolUse", tool_name="mcp__codegraph__codegraph_explore",
                          tool_input={}), hoje)
    linha = LINHA_NOVA.replace("2026-12-10", hoje.strftime("%Y-%m-%d"))
    escrever(repo, "piloto-skills.md", linha + "\n")
    feito = subprocess.run([sys.executable, str(SCRIPT), "resumo", str(repo)], capture_output=True,
                           encoding="utf-8", check=False)
    assert feito.returncode == 0
    assert "declarou codegraph=nao e o rastro tem 1 chamada(s)" in feito.stdout
