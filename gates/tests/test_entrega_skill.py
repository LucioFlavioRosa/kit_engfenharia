"""A skill `entrega`: o esclarecimento do plano, a conferencia e o `criterios.py`.

O `criterios.py` e codigo e tem cenarios de comportamento. O resto e texto da skill, testado como
texto: cada regra que o piloto pediu esta escrita no passo certo, e os arquivos que a skill cita
existem. Teste de texto nao prova que o agente segue a skill; prova que ela diz o que deve dizer.
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

KIT = Path(__file__).resolve().parents[2] / "skills" / "kit"
ENTREGA = KIT / "entrega"
RODADA = KIT / "rodada"
spec = importlib.util.spec_from_file_location("entrega_criterios", ENTREGA / "criterios.py")
criterios = importlib.util.module_from_spec(spec)
spec.loader.exec_module(criterios)
spec_piloto = importlib.util.spec_from_file_location("entrega_piloto_resumo", ENTREGA / "piloto-resumo.py")
piloto = importlib.util.module_from_spec(spec_piloto)
spec_piloto.loader.exec_module(piloto)


def ler(caminho: Path) -> str:
    return caminho.read_text(encoding="utf-8")


def lido(caminho: Path) -> str:
    """O arquivo com as quebras de linha viradas em espaco: as frases do texto cabem em varias linhas."""
    return re.sub(r"\s+", " ", ler(caminho))


def passo(texto: str, numero: int) -> str:
    """O texto de um passo numerado (`## 3. ...`) ate o proximo titulo de nivel 2."""
    partes = re.split(rf"^## {numero}\. ", texto, maxsplit=1, flags=re.MULTILINE)
    assert len(partes) == 2, f"passo {numero} nao encontrado"
    return partes[1].split("\n## ")[0]


# --- o criterios.py ----------------------------------------------------------------------------


def montar(tmp_path: Path, espec: str, testes: dict[str, str | bytes]) -> tuple[Path, Path]:
    arquivo = tmp_path / "docs" / "aceite.md"
    arquivo.parent.mkdir(parents=True)
    arquivo.write_text(espec, encoding="utf-8")
    pasta = tmp_path / "tests"
    pasta.mkdir()
    for nome, conteudo in testes.items():
        alvo = pasta / nome
        alvo.parent.mkdir(parents=True, exist_ok=True)
        alvo.write_bytes(conteudo if isinstance(conteudo, bytes) else conteudo.encode("utf-8"))
    return arquivo, pasta


def listar(capsys, *args: str | Path) -> tuple[int, str, str]:
    codigo = criterios.main([str(a) for a in args])
    saida = capsys.readouterr()
    return codigo, saida.out, saida.err


def test_it_lists_the_criteria_no_test_cites_in_natural_order(tmp_path, capsys):
    espec, testes = montar(tmp_path, "| CA-1 | a |\n| CA-2 | b |\n| CA-10 | c |\n",
                           {"test_a.py": "def test_x():\n    # CA-1\n    assert True\n"})
    codigo, saida, _ = listar(capsys, espec, "--testes", testes)
    assert codigo == 0
    assert "Criterios na especificacao: 3" in saida
    assert "Citados nos testes: 1" in saida
    assert "Sem citacao (2): CA-2, CA-10" in saida


def test_a_citation_in_a_nested_file_or_a_comment_counts(tmp_path, capsys):
    espec, testes = montar(tmp_path, "CA-3 e CA-4",
                           {"unit/deep/x.test.ts": "it('CA-3: filtra', () => {})", "y.py": "# cobre o CA-4\n"})
    _, saida, _ = listar(capsys, espec, "--testes", testes)
    assert "Todos citados." in saida


def test_a_longer_id_is_not_a_citation_of_a_shorter_one(tmp_path, capsys):
    espec, testes = montar(tmp_path, "CA-1 CA-12", {"t.py": "# CA-12 e CA-123\n"})
    _, saida, _ = listar(capsys, espec, "--testes", testes)
    assert "Sem citacao (1): CA-1" in saida
    assert "CA-12," not in saida


def test_an_id_glued_to_other_letters_is_not_a_citation(tmp_path, capsys):
    espec, testes = montar(tmp_path, "CA-5", {"t.py": "# XCA-5 e CA-5x\n"})
    _, saida, _ = listar(capsys, espec, "--testes", testes)
    assert "Sem citacao (1): CA-5" in saida


def test_an_id_only_the_tests_cite_is_ignored(tmp_path, capsys):
    espec, testes = montar(tmp_path, "CA-1", {"t.py": "# CA-99\n"})
    _, saida, _ = listar(capsys, espec, "--testes", testes)
    assert "Citados nos testes: 0" in saida and "Sem citacao (1): CA-1" in saida


def test_the_plan_inside_dot_git_works_as_the_specification(tmp_path, capsys):
    plano = tmp_path / ".git" / "entrega-plano.md"
    plano.parent.mkdir()
    plano.write_text("CA-1 filtra\nCA-2 pagina\n", encoding="utf-8")
    testes = tmp_path / "tests"
    testes.mkdir()
    (testes / "test_a.py").write_text("def test_ca_1():\n    # CA-1\n", encoding="utf-8")
    _, saida, _ = listar(capsys, plano, "--testes", testes)
    assert "Criterios na especificacao: 2" in saida and "Sem citacao (1): CA-2" in saida


def test_several_spec_files_count_each_criterion_once(tmp_path, capsys):
    espec, testes = montar(tmp_path, "CA-1 CA-2", {"t.py": "# CA-1\n"})
    outra = tmp_path / "docs" / "mais.md"
    outra.write_text("CA-2 CA-3 CA-2", encoding="utf-8")
    _, saida, _ = listar(capsys, espec, outra, "--testes", testes)
    assert "Criterios na especificacao: 3" in saida
    assert "Sem citacao (2): CA-2, CA-3" in saida


def test_tests_in_two_folders_are_both_searched(tmp_path, capsys):
    espec, testes = montar(tmp_path, "CA-1 CA-2", {"t.py": "# CA-1\n"})
    front = tmp_path / "frontend" / "src"
    front.mkdir(parents=True)
    (front / "a.test.ts").write_text("// CA-2", encoding="utf-8")
    _, saida, _ = listar(capsys, espec, "--testes", testes, front)
    assert "Todos citados." in saida


def test_a_custom_pattern_finds_other_numbering(tmp_path, capsys):
    espec, testes = montar(tmp_path, "RF-1 RF-2 CA-7", {"t.py": "# RF-2\n"})
    _, saida, _ = listar(capsys, espec, "--testes", testes, "--padrao", r"\bRF-\d+\b")
    assert "Criterios na especificacao: 2" in saida
    assert "Sem citacao (1): RF-1" in saida


def test_a_spec_without_criteria_is_an_error_not_a_clean_bill(tmp_path, capsys):
    espec, testes = montar(tmp_path, "nada numerado aqui", {"t.py": "# CA-1\n"})
    codigo, saida, erro = listar(capsys, espec, "--testes", testes)
    assert codigo == 2 and saida == ""
    assert "--padrao" in erro


def test_a_missing_path_is_an_error(tmp_path, capsys):
    espec, _ = montar(tmp_path, "CA-1", {})
    codigo, _, erro = listar(capsys, espec, "--testes", tmp_path / "nao-existe")
    assert codigo == 2 and "nao-existe" in erro


def test_an_invalid_pattern_is_an_error(tmp_path, capsys):
    espec, testes = montar(tmp_path, "CA-1", {})
    codigo, _, erro = listar(capsys, espec, "--testes", testes, "--padrao", "(")
    assert codigo == 2 and "--padrao invalido" in erro


def test_the_listing_does_not_fail_the_run_when_criteria_are_missing(tmp_path, capsys):
    espec, testes = montar(tmp_path, "CA-1", {})
    codigo, saida, _ = listar(capsys, espec, "--testes", testes)
    assert codigo == 0 and "Sem citacao (1): CA-1" in saida


@pytest.mark.parametrize("pasta", ["node_modules", ".git", "__pycache__", "dist"])
def test_dependency_and_cache_folders_do_not_count(tmp_path, capsys, pasta):
    espec, testes = montar(tmp_path, "CA-1", {f"{pasta}/x.js": "// CA-1\n"})
    _, saida, _ = listar(capsys, espec, "--testes", testes)
    assert "Sem citacao (1): CA-1" in saida


def test_binary_and_oversized_files_are_skipped(tmp_path, capsys, monkeypatch):
    espec, testes = montar(tmp_path, "CA-1 CA-2", {"blob.bin": b"CA-1\0\1\2", "grande.txt": "CA-2 " + "x" * 50})
    monkeypatch.setattr(criterios, "LIMITE_BYTES", 20)
    _, saida, _ = listar(capsys, espec, "--testes", testes)
    assert "Sem citacao (2): CA-1, CA-2" in saida


def test_a_file_that_is_not_utf8_does_not_stop_the_search(tmp_path, capsys):
    espec, testes = montar(tmp_path, "CA-1", {"latin.py": b"# CA-1 \xe9\xe7\n"})
    _, saida, _ = listar(capsys, espec, "--testes", testes)
    assert "Todos citados." in saida


def test_the_command_line_runs_with_the_c_locale_and_accents_in_the_paths(tmp_path):
    espec, testes = montar(tmp_path, "CA-1 CA-2", {"t.py": "# CA-1\n"})
    pasta = tmp_path / "critérios"
    pasta.mkdir()
    (pasta / "t.py").write_text("# CA-2\n", encoding="utf-8")
    ambiente = {**os.environ, "PYTHONUTF8": "0", "PYTHONCOERCECLOCALE": "0", "LC_ALL": "C", "LANG": "C",
                "PYTHONIOENCODING": "ascii"}
    feito = subprocess.run([sys.executable, str(ENTREGA / "criterios.py"), str(espec), "--testes", str(testes),
                            str(pasta)], capture_output=True, text=True, encoding="utf-8", env=ambiente, check=False)
    assert feito.returncode == 0, feito.stderr
    assert "Todos citados." in feito.stdout


# --- o texto: varredura e escolha das perguntas ------------------------------------------------


def test_step_2_sends_the_agent_to_the_scan_before_classifying_the_doubts():
    texto = passo(ler(ENTREGA / "SKILL.md"), 2)
    assert "[esclarecimento.md](esclarecimento.md)" in texto
    assert "\n\nAntes de classificar, faça a **varredura**" in texto
    assert texto.index("varredura") < texto.index("Classifique cada dúvida")
    assert "Claro, Parcial ou Ausente" in texto
    assert "Pule a varredura quando a mudança não toca contrato, dado nem tela" in texto


def test_the_scan_has_eight_categories_and_the_skill_says_how_many():
    categorias = re.findall(r"^\d\. \*\*(.+?)\.\*\*", ler(ENTREGA / "esclarecimento.md"), flags=re.MULTILINE)
    assert categorias == ["Escopo", "Dados", "Telas e fluxos", "Não funcionais", "Integrações", "Bordas", "Termos",
                          "Critérios de aceite"]
    assert "as oito categorias" in passo(ler(ENTREGA / "SKILL.md"), 2)


def test_a_clear_in_the_risky_categories_needs_the_file_or_passage_that_backs_it():
    texto = lido(ENTREGA / "esclarecimento.md")
    assert "só vale Claro com o arquivo ou o trecho da especificação" in texto
    assert "sem isso, é Parcial" in texto


def test_the_question_limit_is_three_everywhere_it_is_stated():
    assert "até três" in passo(ler(ENTREGA / "SKILL.md"), 2)
    assert "no máximo três" in lido(ENTREGA / "esclarecimento.md")
    assert "até três perguntas" in passo(ler(RODADA / "SKILL.md"), 3)


def test_the_conversation_rules_are_one_file_that_every_person_facing_step_points_to():
    conversa = lido(ENTREGA / "conversa.md")
    for fase in ("Entendi assim", "Perguntas", "Plano", "Andamento", "Relatório final"):
        assert fase in conversa
    assert "linguagem de negócio" in conversa.lower()
    assert "até cinco linhas" in conversa.lower()
    assert "(conversa.md)" in ler(ENTREGA / "SKILL.md")
    assert "conversa.md" in passo(ler(ENTREGA / "SKILL.md"), 2)
    assert "conversa.md" in passo(ler(ENTREGA / "SKILL.md"), 3)
    assert "conversa.md" in passo(ler(ENTREGA / "SKILL.md"), 8)
    assert "conversa.md" in lido(ENTREGA / "esclarecimento.md")
    assert "conversa.md" in lido(RODADA / "SKILL.md")


def test_the_person_sees_a_three_block_summary_and_the_detail_stays_in_the_plan_file():
    passo_3 = passo(ler(ENTREGA / "SKILL.md"), 3)
    for bloco in ("O que muda para quem usa", "Etapas", "O que preciso de você"):
        assert bloco in passo_3
    assert "entrega-plano.md" in passo_3 and "se ela pedir" in passo_3


def test_the_review_depth_follows_the_risk_level_and_only_grave_findings_block():
    passo_5 = passo(ler(ENTREGA / "SKILL.md"), 5)
    for nivel in ("**Leve:**", "**Normal:**", "**Crítico:**"):
        assert nivel in passo_5
    assert "nivel-de-risco.md" in passo_5
    assert "Só o achado **grave** bloqueia" in passo_5
    assert "não abra nova rodada de revisão" in passo_5
    assert "uma vez por entrega" in passo_5
    assert "Revisão cruzada só se a passada achar algo grave" in passo_5
    risco = lido(ENTREGA / "nivel-de-risco.md")
    for palavra in ("Leve", "Normal", "Crítico", "Grave", "Médio", "Baixo", "Na dúvida entre dois níveis"):
        assert palavra in risco
    assert "Os gates rodam sempre" in risco


def test_the_cross_review_runs_once_and_asks_only_for_grave_or_medium_findings():
    cruzada = lido(ENTREGA / "revisao-cruzada.md")
    assert "uma vez por entrega" in cruzada
    assert "grave, médio, baixo" in cruzada
    assert "Não rode uma segunda rodada cruzada" in cruzada
    assert "revisão cruzada única" in lido(RODADA / "SKILL.md").lower() or "Revisão cruzada única" in lido(RODADA / "SKILL.md")


def test_the_extra_doubts_become_deferred_items_with_the_default_and_the_reason():
    passo_2 = passo(ler(ENTREGA / "SKILL.md"), 2)
    assert "impacto × incerteza" in passo_2 and "*Adiadas*" in passo_2
    assert "padrão adotado e o motivo" in passo_2
    texto = lido(ENTREGA / "esclarecimento.md")
    assert "impacto × incerteza" in texto
    assert "Adiada" in texto and "o motivo de não ter perguntado" in texto


def test_a_question_is_self_contained_says_why_it_matters_and_leads_with_the_recommendation():
    texto = lido(ENTREGA / "esclarecimento.md").split("## Forma da pergunta")[1].split("## Registrar")[0]
    assert "Entende-se sozinha" in texto
    assert "por que importa" in texto
    assert "recomendada primeiro" in texto and "razão" in texto


def test_the_scan_writes_a_one_line_summary_into_the_plan():
    assert "linha de resumo" in lido(ENTREGA / "esclarecimento.md")
    assert "linha de resumo da varredura" in passo(ler(ENTREGA / "SKILL.md"), 2)


def test_a_vague_adjective_counts_as_a_gap_in_the_acceptance_criteria():
    texto = lido(ENTREGA / "esclarecimento.md")
    assert 'sem adjetivo solto ("rápido", "simples", "intuitivo")' in texto
    assert "no lugar de um número ou de um comportamento" in texto


def test_a_request_without_criteria_gets_three_to_five_numbered_ones_in_the_plan():
    texto = lido(ENTREGA / "esclarecimento.md").split("## Pedido sem critérios de aceite")[1].split("## Escolher")[0]
    assert "de três a cinco" in texto and "`CA-1`" in texto
    assert "A pessoa os aprova junto com o plano" in texto
    assert "terceiro grupo do passo 2" in texto
    skill = ler(ENTREGA / "SKILL.md")
    assert "de três a cinco que você escreve, numerados `CA-1`" in passo(skill, 3)
    assert "Cite o id do critério (`CA-1`)" in passo(skill, 4)


# --- o texto: registro, conferencia e relatorio ------------------------------------------------


def test_the_plan_screen_carries_the_clarifications_and_the_check_before_the_approval():
    texto = passo(ler(ENTREGA / "SKILL.md"), 3)
    assert "[conferencia.md](conferencia.md)" in texto
    assert texto.index("conferência") < texto.index('Peça um único "Aprovar"')
    for secao in ("*Critérios de aceite*", "*Assunções*", "*Esclarecimentos*", "*Adiadas*", "*Conferência*"):
        assert secao in texto, secao
    assert "bloqueia o \"Aprovar\"" in texto


def test_the_pr_body_and_the_report_carry_the_new_sections():
    skill = ler(ENTREGA / "SKILL.md")
    corpo = passo(skill, 7).split("O corpo em português")[1]
    for secao in ("*Assunções*", "*Esclarecimentos*", "*Adiadas*"):
        assert secao in corpo, secao
    assert "Depois da última revisão" in passo(skill, 7)


def test_the_deferred_items_go_to_the_project_pendency_file_when_there_is_one():
    texto = lido(ENTREGA / "esclarecimento.md").split("## Registrar")[1].split("## Na rodada")[0]
    assert "arquivo de pendências" in texto and "*Pendências*" in texto
    assert "corpo do PR" in texto


def test_the_check_has_four_items_a_blocking_rule_and_a_warning_rule():
    texto = lido(ENTREGA / "conferencia.md")
    for item in ("(a) Critérios", "(b) Decisões", "(c) Convenções", "(d) Termos"):
        assert f"**{item}.**" in texto, item
    assert "**bloqueia** o \"Aprovar\"" in texto and "**aviso**" in texto
    assert "regra obrigatória" in texto and "decisão tomada" in texto
    assert "não se aplica" in texto


def test_the_after_review_check_names_the_three_outcomes_and_the_rodada_equivalent():
    texto = lido(ENTREGA / "conferencia.md").split("## Depois da última revisão")[1]
    for resultado in ("**feito**", "**feito diferente**", "**não feito**"):
        assert resultado in texto, resultado
    assert "Convergência" in texto


def test_the_criteria_check_always_applies_because_the_plan_writes_the_missing_criteria():
    texto = lido(ENTREGA / "conferencia.md")
    assert "ou, quando ela não os traz, os que o próprio plano escreveu" in texto
    assert "O item (a) vale sempre" in texto
    assert 'escreva "não se aplica" em (b)' in texto
    assert "em (a) e (b)" not in texto


def test_after_the_review_the_script_runs_against_the_plan_when_the_criteria_are_the_plans():
    texto = lido(ENTREGA / "conferencia.md").split("## Depois da última revisão")[1]
    assert "criterios.py" in texto and "entrega-plano.md" in texto and "--testes" in texto


def test_the_options_the_check_documents_are_the_ones_the_script_accepts():
    texto = lido(ENTREGA / "conferencia.md")
    ajuda = subprocess.run([sys.executable, str(ENTREGA / "criterios.py"), "--help"], capture_output=True,
                           text=True, encoding="utf-8", check=False).stdout
    for opcao in ("--testes", "--padrao"):
        assert opcao in texto and opcao in ajuda, opcao
    assert "criterios.py" in texto


def test_the_pilot_lines_carry_the_numbers_the_study_asked_for():
    entrega = passo(ler(ENTREGA / "SKILL.md"), 8)
    for trecho in ("Parcial ou Ausente", "`perguntas=N`", "`adiadas=N`", "assunções que a pessoa corrigiu",
                   "*Conferência*", "depois do \"Aprovar\"", "minutos entre o pedido e o \"Aprovar\""):
        assert trecho in entrega, trecho
    rodada = passo(ler(RODADA / "SKILL.md"), 8)
    assert "antes da primeira tarefa" in rodada and "perguntas foram feitas no passo 3" in rodada


# --- o texto: a rodada -------------------------------------------------------------------------


def test_the_round_scans_the_whole_spec_and_asks_before_the_approval_when_the_person_is_present():
    texto = passo(ler(RODADA / "SKILL.md"), 3)
    presente, ausente = texto.split("**Pessoa ausente**")
    assert "[esclarecimento.md](../entrega/esclarecimento.md)" in presente
    assert "especificação inteira, não tarefa a tarefa" in presente
    assert presente.index("pergunte") < presente.index('peça um único "Aprovar"')
    assert "pendência `decisao`" in presente
    assert "varredura" in ausente and "antes da primeira tarefa" in ausente


def test_the_round_checks_that_every_numbered_criterion_lands_in_a_task():
    texto = passo(ler(RODADA / "SKILL.md"), 1)
    assert "[conferencia.md](../entrega/conferencia.md)" in texto
    assert "cada um cai em alguma tarefa" in texto


# --- o texto: os arquivos e os links -----------------------------------------------------------


@pytest.mark.parametrize("arquivo", [ENTREGA / "SKILL.md", ENTREGA / "esclarecimento.md",
                                     ENTREGA / "conferencia.md", RODADA / "SKILL.md", KIT / "README.md"])
def test_every_relative_link_resolves(arquivo):
    links = re.findall(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", ler(arquivo))
    assert links or arquivo.name not in ("SKILL.md", "README.md")
    for alvo in links:
        if not alvo.startswith("http"):
            assert (arquivo.parent / alvo).resolve().exists(), f"{arquivo.name}: {alvo}"


def test_the_readme_lists_the_new_files_and_credits_the_source_of_the_ideas():
    texto = ler(KIT / "README.md")
    for arquivo in ("esclarecimento.md", "conferencia.md", "criterios.py", "piloto-resumo.py"):
        assert f"entrega/{arquivo}" in texto, arquivo
        assert (ENTREGA / arquivo).is_file()
    assert "https://github.com/github/spec-kit" in texto
    assert "Ainda não rodou numa entrega real" in texto


# --- o rastro e a linha do piloto ---------------------------------------------------------------


def chaves_do_texto(texto: str) -> set[str]:
    """As chaves `chave=` que o texto da skill manda escrever na linha do piloto."""
    return set(re.findall(r"`([a-z][a-z0-9_]*)=", texto)) - {"chave"}  # `chave=valor` e o modelo, nao um campo


def test_step_8_of_the_delivery_asks_for_exactly_the_fields_the_summary_knows():
    texto = passo(ler(ENTREGA / "SKILL.md"), 8)
    assert chaves_do_texto(texto) == set(piloto.CHAVES) - {"decisao_antes"}
    assert "tipo=entrega" in texto and "piloto-resumo.py" in texto and "piloto-trace.jsonl" in texto
    assert "sem `|` no valor" in lido(ENTREGA / "SKILL.md")


def test_step_8_of_the_round_names_its_fields_and_points_to_the_delivery_for_the_rest():
    texto = passo(ler(RODADA / "SKILL.md"), 8)
    assert {"tipo", "perguntas", "decisao_antes", "skills", "codegraph", "pulou"} <= chaves_do_texto(texto)
    assert chaves_do_texto(texto) <= set(piloto.CHAVES)
    assert "tipo=rodada" in texto
    assert (RODADA / "../entrega/SKILL.md").resolve().is_file()


def test_the_readme_hook_is_valid_json_and_matches_what_the_script_records():
    secao = ler(KIT / "README.md").split("## Rastro do piloto")[1]
    bloco = re.search(r"```json\n(.*?)```", secao, re.DOTALL)
    assert bloco, "o README precisa trazer o trecho do hook"
    hooks = json.loads(bloco.group(1))["hooks"]
    assert set(hooks) == {"UserPromptExpansion", "PostToolUse"}
    comandos = [h["command"] for grupos in hooks.values() for grupo in grupos for h in grupo["hooks"]]
    assert len(comandos) == 2
    for comando in comandos:
        assert '/.claude/skills/entrega/piloto-resumo.py" registrar || true' in comando
    matcher = hooks["PostToolUse"][0]["matcher"]
    for nome, entrada in (("Skill", {"skill": "tdd"}), ("AskUserQuestion", {}),
                          ("mcp__codegraph__codegraph_search", {}), ("mcp__jscpd__check_duplication", {})):
        assert re.search(matcher, nome), nome
        assert piloto.evento_de({"tool_name": nome, "tool_input": entrada}), nome
    for nome in ("Bash", "Skills", "XAskUserQuestion", "mcp__outro__ferramenta"):
        assert not re.search(matcher, nome), nome
        assert piloto.evento_de({"tool_name": nome, "tool_input": {"skill": "x"}}) is None, nome


def test_the_readme_says_what_the_trace_records_what_it_does_not_and_what_was_not_verified():
    secao = " ".join(ler(KIT / "README.md").split("## Rastro do piloto")[1].split())
    for frase in ("Nunca grava o texto do pedido", "settings.local.json", "UserPromptExpansion",
                  "para de crescer em 5 MB", "worktree", "não dentro de uma sessão real do Claude Code",
                  "Codex não tem esse hook"):
        assert frase in secao, frase


def test_the_ci_evidence_names_the_report_the_way_each_pipeline_publishes_it():
    """O relatório do GitHub e o do Azure têm nomes diferentes: o texto da skill acompanha os pipelines."""
    texto = lido(ENTREGA / "evidencia-ci.md")
    gates = Path(__file__).resolve().parents[1]
    assert 'report="$directory/quality-gates.json"' in ler(gates / "action.yml")
    assert "`quality-gates.json`" in texto
    assert "ArtifactName: quality-gates-$(System.JobId)" in ler(gates / "azure-steps.yml")
    assert "quality-gates-$(System.JobId).json" in ler(gates / "azure-steps.yml")
    assert "`quality-gates-<JobId>`" in texto
    assert "`quality-gates-<JobId>.json`" in texto
    for outro in (ENTREGA / "SKILL.md", RODADA / "SKILL.md", KIT / "README.md"):
        assert "`quality-gates.json`" not in lido(outro), outro.name


def test_the_delivery_does_not_depend_on_files_the_installed_project_lacks():
    """Só `entrega/` vai para o projeto: a skill não manda ver o README do kit e trata a `rodada` como opcional."""
    texto = lido(ENTREGA / "SKILL.md")
    assert "ver o README" not in texto
    assert "se estiver instalada" in texto
    assert "tratando cada fase como uma fatia do plano" in texto
    assert "contam como confirmadas" in passo(ler(ENTREGA / "SKILL.md"), 4)
