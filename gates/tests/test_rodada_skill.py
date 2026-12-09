"""A skill `rodada`: o validador do rodada.toml, os modelos e a consistencia dos textos.

O validador so confere estrutura; estes testes garantem que cada regra existe (cada uma tem um
cenario que reprova) e que o modelo que a skill entrega nao se afasta do validador.
"""
from __future__ import annotations

import copy
import importlib.util
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

SKILLS = Path(__file__).resolve().parents[2] / "skills"
RODADA = SKILLS / "kit" / "rodada"
spec = importlib.util.spec_from_file_location("rodada_validar", RODADA / "validar.py")
validar_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(validar_mod)
validar = validar_mod.validar

SHA = "a1b2c3d"
# Troca tudo o que o modelo deixa para preencher por um texto de verdade (so os marcadores <...>).
NOT_UTF8 = {"PYTHONUTF8": "0", "PYTHONCOERCECLOCALE": "0", "LC_ALL": "C", "LANG": "C", "PYTHONIOENCODING": "utf-8"}


def preenchido(texto: str) -> str:
    return re.sub(r'"<[^">]*>"', '"preenchido"', texto)


def rodada_valida() -> dict:
    """F0 com PR, F1 empilhada sobre F0, F2 em andamento e F3 pendente; uma divergencia e uma decisao."""
    return {
        "rodada": {"nome": "inventario", "objetivo": "entregar o inventario", "base": "origin/main",
                   "regra_de_decisao": "seguir a plataforma atual", "limites": ["sem merge"],
                   "referencias": ["docs/contrato.yaml"], "conferencias": []},
        "tarefa": [
            {"id": "F0", "titulo": "base", "depende": [], "estado": "pr-rascunho", "branch": "feat/f0", "pr": 12,
             "ci": "verde", "verificado_em": SHA, "convergencia": "P1"},
            {"id": "F1", "titulo": "api", "depende": ["F0"], "estado": "empilhada", "branch": "feat/f1",
             "empilhada_sobre": "F0", "ci": "pendente", "verificado_em": SHA, "convergencia": "sem-divergencia"},
            {"id": "F2", "titulo": "tela", "depende": ["F1"], "estado": "em-andamento", "branch": "feat/f2"},
            {"id": "F3", "titulo": "relatorios", "depende": ["F2"], "estado": "pendente"},
        ],
        "pendencia": [
            {"id": "P1", "tipo": "divergencia", "tarefa": "F0", "descricao": "campo com nome diferente",
             "adotado": "nome do contrato", "estado": "aberta"},
            {"id": "P2", "tipo": "decisao", "tarefa": "F1", "descricao": "paginacao", "adotado": "limite padrao",
             "pergunta": "qual o limite?", "estado": "aberta"},
        ],
    }


def com(**mudancas) -> dict:
    """A rodada valida com a tarefa F2 (ou a chave de topo) trocada: com(F2={...}) mescla na tarefa."""
    dados = copy.deepcopy(rodada_valida())
    for id_, campos in mudancas.items():
        alvo = next(t for t in dados["tarefa"] if t["id"] == id_)
        alvo.update(campos)
    return dados


def acusa(problemas: list[str], trecho: str) -> bool:
    return any(trecho in p for p in problemas)


def test_a_coherent_round_has_no_problems():
    assert validar(rodada_valida()) == []


# --- o modelo que a skill entrega -------------------------------------------------------------------


def test_the_template_asks_to_be_filled_and_only_complains_about_its_markers():
    modelo = tomllib.loads((RODADA / "rodada.modelo.toml").read_text(encoding="utf-8"))
    problemas = validar(modelo)
    assert problemas and all("marcador" in p for p in problemas), problemas


def test_the_template_with_its_markers_replaced_is_a_valid_round():
    modelo = tomllib.loads(preenchido((RODADA / "rodada.modelo.toml").read_text(encoding="utf-8")))
    assert validar(modelo) == []


def test_the_commented_pendency_example_of_the_template_is_valid_once_uncommented():
    texto = (RODADA / "rodada.modelo.toml").read_text(encoding="utf-8")
    exemplo = "\n".join(re.sub(r"^# ?", "", linha) for linha in texto.split("# Cada decisao")[1].splitlines()[3:])
    dados = tomllib.loads(preenchido(texto).split("# Cada decisao")[0] + exemplo)
    assert [p["id"] for p in dados["pendencia"]] == ["P1"]
    assert validar(dados) == []


# --- estrutura --------------------------------------------------------------------------------------


@pytest.mark.parametrize("campo", ["nome", "objetivo", "base", "regra_de_decisao"])
def test_the_round_needs_its_four_text_fields(campo):
    dados = rodada_valida()
    dados["rodada"][campo] = " "
    assert acusa(validar(dados), f"falta '{campo}'")


def test_a_misspelled_field_is_reported_instead_of_ignored():
    dados = com(F2={"estdo": "parada"})
    assert acusa(validar(dados), "campo desconhecido 'estdo'")


def test_a_round_without_tasks_is_invalid():
    dados = rodada_valida()
    dados["tarefa"] = []
    assert acusa(validar(dados), "ao menos uma [[tarefa]]")


def test_repeated_and_malformed_ids_are_reported():
    dados = rodada_valida()
    dados["tarefa"][1]["id"] = "F0"
    dados["tarefa"][2]["id"] = "2F"
    problemas = validar(dados)
    assert acusa(problemas, "tarefa F0: id repetido") and acusa(problemas, "tarefa '2F': id invalido")


def test_an_unknown_state_is_reported_with_the_valid_ones():
    problemas = validar(com(F3={"estado": "feita"}))
    assert acusa(problemas, "estado 'feita' invalido") and acusa(problemas, "pr-rascunho")


# --- dependencias -----------------------------------------------------------------------------------


def test_a_dependency_that_does_not_exist_or_points_to_itself_is_reported():
    problemas = validar(com(F3={"depende": ["F9", "F3"]}))
    assert acusa(problemas, "depende de 'F9', que nao existe") and acusa(problemas, "depende dela mesma")


def test_a_cycle_between_tasks_is_reported():
    dados = com(F0={"depende": ["F3"]})
    assert acusa(validar(dados), "dependencias em ciclo")


def test_a_task_cannot_be_in_progress_before_its_dependencies_are_delivered():
    problemas = validar(com(F3={"estado": "em-andamento", "branch": "feat/f3"}))
    assert acusa(problemas, "tarefa F3: 'em-andamento', mas depende de F2, que esta 'em-andamento'")


def test_a_stopped_dependency_blocks_the_ones_that_wait_for_it():
    dados = com(F1={"estado": "parada", "parada_por": "falta acesso", "empilhada_sobre": ""},)
    dados["tarefa"][2]["estado"] = "pendente"
    dados["tarefa"][2].pop("branch")
    assert validar(dados) == []  # esperar por uma parada e permitido enquanto continua pendente
    dados["tarefa"][2]["estado"] = "em-andamento"
    dados["tarefa"][2]["branch"] = "feat/f2"
    assert acusa(validar(dados), "depende de F1, que esta 'parada'")


# --- o que cada estado exige ------------------------------------------------------------------------


@pytest.mark.parametrize("campo, trecho", [
    ("branch", "'pr-rascunho' exige 'branch'"),
    ("pr", "'pr-rascunho' exige 'pr'"),
    ("verificado_em", "exige 'verificado_em'"),
    ("convergencia", "exige 'convergencia'"),
])
def test_a_draft_pr_needs_its_evidence(campo, trecho):
    dados = rodada_valida()
    dados["tarefa"][0].pop(campo)
    assert acusa(validar(dados), trecho)


@pytest.mark.parametrize("ci", ["", "pendente", "vermelho"])
def test_a_draft_pr_needs_a_green_ci(ci):
    assert acusa(validar(com(F0={"ci": ci})), 'exige ci = "verde"')


def test_an_unknown_ci_value_is_reported():
    assert acusa(validar(com(F0={"ci": "ok"})), "ci 'ok' invalido")


def test_the_verified_commit_must_look_like_a_git_sha():
    assert acusa(validar(com(F0={"verificado_em": "HEAD"})), "'verificado_em' deve ser um SHA")


def test_a_stacked_task_needs_to_say_what_it_is_stacked_on():
    assert acusa(validar(com(F1={"empilhada_sobre": ""})), "exige 'empilhada_sobre'")
    assert acusa(validar(com(F1={"empilhada_sobre": "F9"})), "empilhada_sobre 'F9' nao existe")


def test_a_draft_pr_against_the_main_branch_cannot_depend_on_work_that_was_not_merged():
    dados = com(F1={"estado": "pr-rascunho", "pr": 13, "ci": "verde", "empilhada_sobre": ""})
    assert acusa(validar(dados), "tarefa F1: 'pr-rascunho' (PR contra a principal), mas depende de F0")
    dados["tarefa"][0].update({"estado": "concluida"})  # a pessoa mesclou a F0
    assert validar(dados) == []


def test_a_stacked_task_has_to_sit_on_a_branch_that_already_contains_its_unmerged_dependencies():
    dados = rodada_valida()
    dados["tarefa"][2].update({"estado": "empilhada", "depende": ["F0", "F1"], "empilhada_sobre": "F0",
                               "ci": "pendente", "verificado_em": SHA, "convergencia": "sem-divergencia"})
    assert acusa(validar(dados), "depende de F1, que ainda nao foi mesclada e que a branch de F0 nao contem")
    dados["tarefa"][2]["empilhada_sobre"] = "F1"  # a branch da F1 parte da F0: contem as duas
    assert validar(dados) == []


def test_stacking_cycles_do_not_hang_the_validator():
    dados = rodada_valida()
    dados["tarefa"][0].update({"estado": "empilhada", "empilhada_sobre": "F1", "ci": "", "pr": 0})
    problemas = validar(dados)
    assert isinstance(problemas, list)


# O plano de entrega do portal (docs/handoff/PLANO-DE-ENTREGA.md, "Inventario de Agentes de IA"):
# ids IA-0 a IA-9 e a coluna "Depende de", de uma rodada em andamento, empilhada porque ninguem merge.
PLANO_DO_PORTAL = {"IA-0": [], "IA-1": ["IA-0"], "IA-2": ["IA-0"], "IA-3": ["IA-1", "IA-2"], "IA-4": ["IA-1"],
                   "IA-5": ["IA-4"], "IA-6": ["IA-5"], "IA-7": ["IA-6"], "IA-8": ["IA-7"], "IA-9": ["IA-7"]}


def rodada_do_portal(estados: dict[str, tuple[str, str]]) -> dict:
    """`estados`: id -> (estado, empilhada_sobre); as entregas ganham as evidencias que o estado exige."""
    tarefas = []
    for id_, deps in PLANO_DO_PORTAL.items():
        estado, base = estados.get(id_, ("pendente", ""))
        tarefa = {"id": id_, "titulo": id_, "depende": deps, "estado": estado}
        if estado != "pendente":
            tarefa["branch"] = f"feat/{id_.lower()}"
        if estado in ("pr-rascunho", "concluida", "empilhada"):
            tarefa.update({"verificado_em": SHA, "convergencia": "sem-divergencia", "empilhada_sobre": base})
        if estado in ("pr-rascunho", "concluida"):
            tarefa.update({"pr": 70 + int(id_[-1]), "ci": "verde"})
        tarefas.append(tarefa)
    base = rodada_valida()["rodada"]
    return {"rodada": base, "tarefa": tarefas}


def test_the_schema_fits_the_real_plan_of_the_portal_in_a_stacked_chain():
    dados = rodada_do_portal({"IA-0": ("concluida", ""), "IA-1": ("pr-rascunho", ""), "IA-2": ("empilhada", "IA-1"),
                              "IA-3": ("empilhada", "IA-2"), "IA-4": ("empilhada", "IA-3"),
                              "IA-5": ("em-andamento", "")})
    assert validar(dados) == []


def test_the_task_with_two_unmerged_dependencies_of_the_real_plan_cannot_skip_one_of_them():
    dados = rodada_do_portal({"IA-0": ("concluida", ""), "IA-1": ("pr-rascunho", ""), "IA-2": ("pr-rascunho", ""),
                              "IA-3": ("empilhada", "IA-1")})
    problemas = validar(dados)
    assert acusa(problemas, "tarefa IA-2: 'pr-rascunho' (PR contra a principal), mas depende de IA-0") is False
    assert acusa(problemas, "tarefa IA-3: depende de IA-2, que ainda nao foi mesclada e que a branch de IA-1 nao contem")


def test_a_task_cannot_be_stacked_on_one_that_was_not_delivered():
    dados = com(F2={"estado": "empilhada", "empilhada_sobre": "F3", "depende": ["F3"], "verificado_em": SHA,
                    "convergencia": "sem-divergencia"})
    dados["tarefa"][3]["depende"] = []
    assert acusa(validar(dados), "empilhada sobre F3, que esta 'pendente'")


def test_a_stopped_task_needs_the_reason():
    assert acusa(validar(com(F2={"estado": "parada"})), "'parada' exige 'parada_por'")


def test_a_pending_task_that_already_has_a_pr_means_the_state_was_not_updated():
    assert acusa(validar(com(F3={"pr": 7})), "'pendente', mas ja tem PR")


def test_in_progress_needs_the_branch():
    assert acusa(validar(com(F2={"branch": ""})), "'em-andamento' exige 'branch'")


# --- convergencia -----------------------------------------------------------------------------------


def test_convergence_can_only_cite_divergence_pendencies_that_exist():
    assert acusa(validar(com(F0={"convergencia": "P9"})), "cita 'P9', que nao e uma pendencia do tipo divergencia")
    assert acusa(validar(com(F0={"convergencia": "P2"})), "cita 'P2', que nao e uma pendencia do tipo divergencia")


def test_saying_no_divergence_while_a_divergence_pendency_belongs_to_the_task_is_a_contradiction():
    assert acusa(validar(com(F0={"convergencia": "sem-divergencia"})), "diz 'sem-divergencia', mas P1")


# --- pendencias -------------------------------------------------------------------------------------


@pytest.mark.parametrize("mudanca, trecho", [
    ({"tipo": "bug"}, "tipo 'bug' invalido"),
    ({"adotado": ""}, "falta 'adotado'"),
    ({"descricao": ""}, "falta 'descricao'"),
    ({"estado": "fechada"}, "estado 'fechada' invalido"),
    ({"estado": "resolvida"}, "'resolvida' exige 'resolucao'"),
    ({"tarefa": "F9"}, "tarefa 'F9' nao existe"),
    ({"id": "X1"}, "id invalido"),
])
def test_each_pendency_field_is_checked(mudanca, trecho):
    dados = rodada_valida()
    dados["pendencia"][1].update(mudanca)
    assert acusa(validar(dados), trecho)


def test_repeated_pendency_ids_are_reported():
    dados = rodada_valida()
    dados["pendencia"][1]["id"] = "P1"
    assert acusa(validar(dados), "pendencia P1: id repetido")


# --- placeholders -----------------------------------------------------------------------------------


def test_a_leftover_marker_from_the_template_is_reported_with_where_it_is():
    dados = com(F3={"titulo": "<terceira fase>"})
    assert acusa(validar(dados), "tarefa[3].titulo: ainda e o marcador <terceira fase>")


# --- --final ----------------------------------------------------------------------------------------


def encerrada() -> dict:
    dados = rodada_valida()
    dados["tarefa"][2].update({"estado": "parada", "parada_por": "espera a decisao P2"})
    dados["tarefa"][3].update({"estado": "parada", "parada_por": "bloqueada por F2"})
    return dados


RELATORIO = "F0 F1 F2 F3, e as pendencias P1 e P2.\n"


def test_a_finished_round_with_a_complete_report_passes():
    assert validar(encerrada(), RELATORIO, final=True) == []


def test_a_round_cannot_end_with_a_task_pending_or_in_progress():
    problemas = validar(rodada_valida(), RELATORIO, final=True)
    assert acusa(problemas, "tarefa F2: ainda 'em-andamento'") and acusa(problemas, "tarefa F3: ainda 'pendente'")


def test_an_open_decision_without_the_question_cannot_reach_the_final_report():
    dados = encerrada()
    dados["pendencia"][1]["pergunta"] = ""
    assert validar(dados) == []  # no meio da rodada ainda pode faltar
    assert acusa(validar(dados, RELATORIO, final=True), "decisao aberta sem 'pergunta'")


@pytest.mark.parametrize("esquecido", ["F2", "P1", "P2"])
def test_the_final_report_has_to_mention_every_task_and_pendency(esquecido):
    relatorio = RELATORIO.replace(esquecido, "")
    assert acusa(validar(encerrada(), relatorio, final=True), f"relatorio: nao menciona {esquecido}")


def test_an_id_only_counts_when_it_is_the_whole_word():
    dados = encerrada()
    assert acusa(validar(dados, "F0 F1 F2 F3 P1-b P2", final=True), "nao menciona P1")
    assert acusa(validar(dados, "F0 F1 F2 F3 P10 P2", final=True), "nao menciona P1")


# --- a linha de comando -----------------------------------------------------------------------------


def rodar(*args: str, env: dict | None = None) -> subprocess.CompletedProcess:
    ambiente = {**os.environ, **(env or {})}
    # `-I` ignora as variaveis PYTHON*: com o ambiente que simula o Windows (env) ele nao pode ser usado,
    # e sem ele o teste da codificacao nao testaria nada.
    isolado = [] if env else ["-I"]
    return subprocess.run([sys.executable, *isolado, str(RODADA / "validar.py"), *args], capture_output=True,
                          text=True, encoding="utf-8", env=ambiente, check=False)


def gravar(pasta: Path, dados_toml: str, relatorio: str | None = None) -> Path:
    arquivo = pasta / "rodada.toml"
    arquivo.write_bytes(dados_toml.encode("utf-8"))
    if relatorio is not None:
        (pasta / "RELATORIO.md").write_bytes(relatorio.encode("utf-8"))
    return arquivo


TOML_VALIDO = '''[rodada]
nome = "inventário"
objetivo = "entregar o inventário de agentes"
base = "origin/main"
regra_de_decisao = "seguir a plataforma atual"

[[tarefa]]
id = "F0"
titulo = "base"
depende = []
estado = "parada"
parada_por = "falta decisão da pessoa"

[[pendencia]]
id = "P1"
tipo = "decisao"
descricao = "paginação"
adotado = "limite padrão"
pergunta = "qual o limite?"
estado = "aberta"
'''


def test_cli_ok_exit_code_and_message(tmp_path):
    feito = rodar(str(gravar(tmp_path, TOML_VALIDO)))
    assert feito.returncode == 0, feito.stdout + feito.stderr
    assert "ok: 1 tarefa(s), 1 pendencia(s)" in feito.stdout


def test_cli_invalid_file_lists_the_problems_and_exits_1(tmp_path):
    arquivo = gravar(tmp_path, TOML_VALIDO.replace('parada_por = "falta decisão da pessoa"', ""))
    feito = rodar(str(arquivo))
    assert feito.returncode == 1
    assert "- tarefa F0: 'parada' exige 'parada_por'" in feito.stdout
    assert "invalido: 1 problema(s)" in feito.stdout


@pytest.mark.parametrize("conteudo", [None, "[rodada\nnome = "])
def test_cli_cannot_read_exits_2_not_1(tmp_path, conteudo):
    arquivo = tmp_path / "rodada.toml"
    if conteudo is not None:
        arquivo.write_text(conteudo, encoding="utf-8")
    feito = rodar(str(arquivo))
    assert feito.returncode == 2 and "Nao consegui ler" in feito.stderr


def test_cli_final_reads_the_report_beside_the_file_as_utf8_whatever_the_machine_locale(tmp_path):
    arquivo = gravar(tmp_path, TOML_VALIDO, "# Relatório\n\nF0 ficou parada: decisão em aberto. Pendência P1.\n")
    feito = rodar(str(arquivo), "--final", env=NOT_UTF8)
    assert feito.returncode == 0, feito.stdout + feito.stderr
    assert "(encerrada)" in feito.stdout


def test_cli_does_not_crash_when_the_console_cannot_print_an_accent_from_the_file(tmp_path):
    arquivo = gravar(tmp_path, TOML_VALIDO.replace('estado = "parada"', 'estado = "concluída"'))
    feito = rodar(str(arquivo), env={**NOT_UTF8, "PYTHONIOENCODING": "ascii"})
    assert feito.returncode == 1, feito.stdout + feito.stderr
    assert "Traceback" not in feito.stderr and "estado 'conclu?da' invalido" in feito.stdout


def test_cli_final_without_the_report_file_cannot_read_it(tmp_path):
    feito = rodar(str(gravar(tmp_path, TOML_VALIDO)), "--final")
    assert feito.returncode == 2 and "RELATORIO.md" in feito.stderr


def test_cli_final_with_an_incomplete_report_exits_1(tmp_path):
    arquivo = gravar(tmp_path, TOML_VALIDO, "Rodada encerrada. F0 parada.\n")
    feito = rodar(str(arquivo), "--final")
    assert feito.returncode == 1 and "relatorio: nao menciona P1" in feito.stdout


def test_cli_accepts_a_report_in_another_place(tmp_path):
    arquivo = gravar(tmp_path, TOML_VALIDO)
    outro = tmp_path / "saida.md"
    outro.write_text("F0 e P1\n", encoding="utf-8")
    assert rodar(str(arquivo), "--final", "--relatorio", str(outro)).returncode == 0


# --- os textos da skill -----------------------------------------------------------------------------


def skill_md() -> str:
    return (RODADA / "SKILL.md").read_text(encoding="utf-8")


def test_the_skill_has_the_frontmatter_the_agents_read():
    texto = skill_md()
    assert texto.startswith("---\nname: rodada\ndescription: ")
    descricao = re.search(r'^description: "(.+)"$', texto, re.MULTILINE)[1]
    assert "entrega" in descricao  # diz quando usar a outra skill, para as duas nao disputarem o pedido


def test_every_link_of_the_skill_points_to_a_file_that_exists():
    links = re.findall(r"\]\(([^)#]+?)(?:#[^)]*)?\)", skill_md())
    assert links
    for alvo in links:
        if not alvo.startswith("http"):
            assert (RODADA / alvo).resolve().exists(), alvo


def test_the_commands_the_skill_names_exist_in_the_folder():
    texto = skill_md()
    for arquivo in ("validar.py", "rodada.modelo.toml", "relatorio.modelo.md"):
        assert arquivo in texto and (RODADA / arquivo).is_file()


def test_the_limits_of_the_round_stay_in_the_skill():
    limites = skill_md().split("## Limites")[1].split("## Retomar")[0]
    for proibido in ("mescle", "tag", "--force", "--no-verify", "afrouxe"):
        assert proibido in limites, proibido


def test_the_template_carries_the_same_limits_as_the_skill():
    modelo = tomllib.loads(preenchido((RODADA / "rodada.modelo.toml").read_text(encoding="utf-8")))
    assert "sem --no-verify" in modelo["rodada"]["limites"]


def test_every_state_and_pendency_type_the_skill_names_is_one_the_validator_accepts():
    texto = skill_md()
    for estado in validar_mod.ESTADOS:
        assert f"`{estado}`" in texto, estado
    for tipo in validar_mod.TIPOS:
        assert f"`{tipo}`" in texto, tipo


def test_the_readmes_list_every_skill_of_the_kit_folder():
    kit = SKILLS / "kit"
    for pasta in sorted(p for p in kit.iterdir() if (p / "SKILL.md").is_file()):
        assert f"({pasta.name}/SKILL.md)" in (kit / "README.md").read_text(encoding="utf-8"), pasta.name
        assert f"`{pasta.name}`" in (SKILLS / "README.md").read_text(encoding="utf-8"), pasta.name


def test_the_entrega_skill_points_to_the_rodada_for_multi_phase_requests():
    entrega = (SKILLS / "kit" / "entrega" / "SKILL.md").read_text(encoding="utf-8")
    assert "`rodada`" in entrega.split("## Caminho curto")[0]


def test_the_skill_and_the_report_template_say_how_to_update_a_stack_after_a_squash_merge():
    for texto in (skill_md(), (RODADA / "relatorio.modelo.md").read_text(encoding="utf-8")):
        assert "git merge origin/<principal>" in texto
    assert "sem force-push" in skill_md().split("git merge origin/<principal>")[1][:80]
