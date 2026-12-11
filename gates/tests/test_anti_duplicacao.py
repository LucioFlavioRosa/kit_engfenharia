"""Cenarios do comando `anti-duplicacao`, que prepara um projeto para evitar duplicacao
antes de o codigo ser escrito (.mcp.json, AGENTS.md e indice do CodeGraph).

O indice do CodeGraph e o npx sao trocados por um npx de mentira que so registra como foi
chamado: a suite nao baixa nada da internet.
"""
from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest
from helpers import GATES_DIR, git, write
from quality_gates import anti_duplicacao
from quality_gates.core import JSCPD

POSIX_ONLY = pytest.mark.skipif(os.name == "nt", reason="o npx de mentira e um script de shell")

FAKE_NPX = """#!/bin/sh
echo "$@" >> "$FAKE_NPX_LOG"
echo "telemetry=$CODEGRAPH_TELEMETRY" >> "$FAKE_NPX_LOG"
if [ "$FAKE_NPX_FAIL" = "1" ]; then echo "boom" >&2; exit 1; fi
if [ "$FAKE_NPX_BYTES" = "1" ]; then printf '\\377\\376 \\342\\224\\202\\n'; fi
mkdir -p .codegraph
echo "288 arquivos, 8584 nos, 27218 arestas"
"""


# O que a versao 0.7.0 escrevia no AGENTS.md, copiado como estava (sem marcador de fim).
BLOCO_0_7_0 = '''<!-- anti-duplicacao: kit_engfenharia -->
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
   `npx @colbymchenry/codegraph@1.6.7 query <nome>`.
3. Rode os testes que
   `npx @colbymchenry/codegraph@1.6.7 affected <arquivos alterados>` listar.
'''


def python_project(tmp_path: Path) -> Path:
    project = tmp_path / "meu-projeto"
    for name in ("orders", "customers", "billing"):
        write(project, f"app/{name}.py", f"def {name}():\n    return 1\n")
    write(project, "tests/test_orders.py", "def test_a():\n    assert True\n")
    write(project, "tests/test_customers.py", "def test_b():\n    assert True\n")
    write(project, "tests/test_billing.py", "def test_c():\n    assert True\n")
    return project


def run(project: Path, *args: str, env: dict | None = None) -> tuple[int, str]:
    full_env = {**os.environ, "PYTHONPATH": str(GATES_DIR), **(env or {})}
    proc = subprocess.run([sys.executable, "-m", "quality_gates.anti_duplicacao", *args],
                          cwd=project, text=True, capture_output=True, env=full_env, check=False)
    return proc.returncode, proc.stdout + proc.stderr


def mcp(project: Path) -> dict:
    return json.loads((project / ".mcp.json").read_text(encoding="utf-8"))


def jscpd_args(project: Path) -> list[str]:
    return mcp(project)["mcpServers"]["jscpd"]["args"]


def fake_npx(tmp_path: Path) -> dict:
    """Ambiente com um npx de mentira na frente do PATH."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    script = bin_dir / "npx"
    script.write_text(FAKE_NPX)
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    return {"PATH": str(bin_dir) + os.pathsep + os.environ["PATH"],
            "FAKE_NPX_LOG": str(tmp_path / "npx.log")}


# --- descoberta da pasta e da linguagem -------------------------------------------------

def test_python_project_uses_the_production_folder_and_ignores_tests(tmp_path):
    project = python_project(tmp_path)
    code, output = run(project, "--sem-indice")
    assert code == 0, output
    args = jscpd_args(project)
    assert args[args.index("--mcp") + 1] == "app"
    assert args[args.index("--format") + 1] == "python"


def test_typescript_project_ignores_node_modules(tmp_path):
    project = tmp_path / "front"
    for name in ("a", "b"):
        write(project, f"src/{name}.ts", f"export const {name} = 1;\n")
    write(project, "src/view.tsx", "export const view = () => null;\n")
    for number in range(20):  # muito mais arquivos do que o codigo do projeto
        write(project, f"node_modules/pkg/f{number}.js", "module.exports = 1;\n")
    code, output = run(project, "--sem-indice")
    assert code == 0, output
    args = jscpd_args(project)
    assert args[args.index("--mcp") + 1] == "src"
    assert args[args.index("--format") + 1] == "typescript,tsx,javascript,jsx"


def test_declared_quality_gates_config_wins_over_file_counts(tmp_path):
    project = python_project(tmp_path)
    write(project, "backend/main.py", "def main():\n    return 1\n")
    write(project, "quality-gates.toml", 'profile = "python"\nsource = "backend"\n')
    code, output = run(project, "--sem-indice")
    assert code == 0, output
    assert jscpd_args(project)[jscpd_args(project).index("--mcp") + 1] == "backend"


def test_explicit_source_and_format_win_over_everything(tmp_path):
    project = python_project(tmp_path)
    write(project, "servicos/x.py", "def x():\n    return 1\n")
    code, output = run(project, "--sem-indice", "--source", "servicos", "--format", "python")
    assert code == 0, output
    assert jscpd_args(project)[jscpd_args(project).index("--mcp") + 1] == "servicos"


def test_mixed_languages_pick_the_larger_and_say_so(tmp_path):
    project = python_project(tmp_path)
    for number in range(6):
        write(project, f"web/c{number}.ts", "export const c = 1;\n")
    code, output = run(project, "--sem-indice")
    assert code == 0, output
    assert "ha tambem 6 arquivos de typescript" in output


def test_unknown_language_stops_without_creating_anything(tmp_path):
    project = tmp_path / "java"
    write(project, "src/Main.java", "class Main {}\n")
    code, output = run(project, "--sem-indice")
    assert code == 2
    assert "Informe --source e --format" in output
    assert not (project / ".mcp.json").exists() and not (project / "AGENTS.md").exists()


def test_missing_source_folder_is_refused(tmp_path):
    project = python_project(tmp_path)
    code, output = run(project, "--sem-indice", "--source", "nao-existe", "--format", "python")
    assert code == 2 and "nao existe" in output
    assert not (project / ".mcp.json").exists()


# --- o que e escrito, sem sobrescrever ---------------------------------------------------

def test_versions_come_from_the_kit_and_agents_names_the_tools(tmp_path):
    project = python_project(tmp_path)
    run(project, "--sem-indice")
    servers = mcp(project)["mcpServers"]
    assert servers["jscpd"]["args"][2] == JSCPD  # a mesma versao do gate de duplicacao
    assert servers["codegraph"]["args"][1] == anti_duplicacao.CODEGRAPH
    assert servers["codegraph"]["env"]["CODEGRAPH_TELEMETRY"] == "0"
    agents = (project / "AGENTS.md").read_text(encoding="utf-8")
    assert anti_duplicacao.MARKER in agents
    for expected in ("codegraph_explore", "check_duplication", "quality-gates"):
        assert expected in agents
    assert anti_duplicacao.CODEGRAPH in agents


def test_second_run_changes_nothing(tmp_path):
    project = python_project(tmp_path)
    run(project, "--sem-indice")
    before = {name: (project / name).read_bytes() for name in (".mcp.json", "AGENTS.md")}
    code, output = run(project, "--sem-indice")
    assert code == 0, output
    assert {name: (project / name).read_bytes() for name in before} == before
    assert "ja tem os servidores" in output and "ja tem o bloco" in output


def test_existing_mcp_json_is_never_touched(tmp_path):
    project = python_project(tmp_path)
    original = '{"mcpServers": {"outro": {"command": "x"}}}\n'
    write(project, ".mcp.json", original)
    code, output = run(project, "--sem-indice")
    assert code == 0, output
    assert (project / ".mcp.json").read_text() == original
    assert '"jscpd"' in output and "Acrescente" in output  # mostra o bloco para colar


def test_existing_agents_md_gets_the_block_appended_once(tmp_path):
    project = python_project(tmp_path)
    original = "# Regras do projeto\n\nSempre responda em portugues.\n"
    write(project, "AGENTS.md", original)
    run(project, "--sem-indice")
    appended = (project / "AGENTS.md").read_text(encoding="utf-8")
    assert appended.startswith(original)
    assert appended.count(anti_duplicacao.MARKER) == 1
    run(project, "--sem-indice")
    assert (project / "AGENTS.md").read_text(encoding="utf-8") == appended


def test_claude_md_without_import_gets_a_warning_and_is_not_edited(tmp_path):
    project = python_project(tmp_path)
    write(project, "CLAUDE.md", "# Meu projeto\n")
    code, output = run(project, "--sem-indice")
    assert code == 0, output
    assert "@AGENTS.md" in output
    assert (project / "CLAUDE.md").read_text() == "# Meu projeto\n"


def test_claude_md_that_imports_agents_md_gets_no_warning(tmp_path):
    project = python_project(tmp_path)
    write(project, "CLAUDE.md", "@AGENTS.md\n")
    code, output = run(project, "--sem-indice")
    assert code == 0 and "ATENCAO" not in output


def test_dry_run_writes_nothing(tmp_path):
    project = python_project(tmp_path)
    code, output = run(project, "--dry-run")
    assert code == 0, output
    assert not (project / ".mcp.json").exists() and not (project / "AGENTS.md").exists()


# --- indice do CodeGraph -----------------------------------------------------------------

@POSIX_ONLY
def test_index_runs_local_only_without_telemetry_and_keeps_it_out_of_git(tmp_path):
    project = python_project(tmp_path)
    git(project, "init", "-q")
    env = fake_npx(tmp_path)
    code, output = run(project, env=env)
    assert code == 0, output
    log = Path(env["FAKE_NPX_LOG"]).read_text()
    assert f"--yes {anti_duplicacao.CODEGRAPH} init -y --local-only" in log
    assert "telemetry=0" in log
    assert (project / ".codegraph").is_dir()
    assert ".codegraph/" in (project / ".gitignore").read_text()
    assert "288 arquivos" in output
    status = subprocess.run(["git", "status", "--porcelain"], cwd=project, text=True,
                            capture_output=True, check=False).stdout
    assert ".codegraph" not in status


@POSIX_ONLY
def test_gitignore_is_left_alone_when_codegraph_is_already_ignored(tmp_path):
    project = python_project(tmp_path)
    git(project, "init", "-q")
    write(project, ".gitignore", "node_modules/\n.codegraph/\n")
    run(project, env=fake_npx(tmp_path))
    assert (project / ".gitignore").read_text() == "node_modules/\n.codegraph/\n"


@POSIX_ONLY
@POSIX_ONLY
def test_index_output_that_is_not_valid_in_the_default_encoding_does_not_break_the_command(tmp_path):
    # No Windows o CodeGraph escreve UTF-8 e o Python leria com cp1252; aqui, bytes invalidos
    # fazem o mesmo papel. Antes da correcao o comando morria depois de criar o indice.
    project = python_project(tmp_path)
    env = {**fake_npx(tmp_path), "FAKE_NPX_BYTES": "1"}
    code, output = run(project, env=env)
    assert code == 0, output
    assert "Traceback" not in output
    assert "indice do CodeGraph criado." in output


def test_skipping_the_index_does_not_call_npx(tmp_path):
    project = python_project(tmp_path)
    env = fake_npx(tmp_path)
    run(project, "--sem-indice", env=env)
    assert not Path(env["FAKE_NPX_LOG"]).exists()


@POSIX_ONLY
def test_index_failure_is_a_warning_and_the_files_are_still_created(tmp_path):
    project = python_project(tmp_path)
    env = {**fake_npx(tmp_path), "FAKE_NPX_FAIL": "1"}
    code, output = run(project, env=env)
    assert code == 0, output
    assert "AVISO: o indice do CodeGraph nao foi criado" in output
    assert "init -y --local-only" in output  # diz o comando para rodar depois
    assert (project / ".mcp.json").exists() and (project / "AGENTS.md").exists()


# --- bloco do AGENTS.md e --atualizar ----------------------------------------------------

def test_agents_block_tells_the_agent_to_document_and_to_search_by_stem(tmp_path):
    project = python_project(tmp_path)
    run(project, "--sem-indice")
    agents = (project / "AGENTS.md").read_text(encoding="utf-8")
    assert "sem radical nem sinônimo" in agents and "`valid`" in agents
    assert "`codegraph_search`, pondo **3 palavras**" in " ".join(agents.split())
    first = " ".join(agents.split()).split("2. Achou um molde")[0]
    assert first.index("`codegraph_search`") < first.index("`codegraph_explore`")  # procura primeiro, le depois
    assert agents.rstrip().endswith(anti_duplicacao.MARKER_END)


def test_agents_block_carries_the_short_docstring_standard(tmp_path):
    project = python_project(tmp_path)
    run(project, "--sem-indice")
    # as frases podem quebrar de linha: compara com os espacos normalizados
    agents = " ".join((project / "AGENTS.md").read_text(encoding="utf-8").split())
    for rule in ("Primeira linha: o que faz", "verbo no presente", "até uns 100 caracteres",
                 "de 3 a 5 sinônimos entre parênteses", "Linha que só repete o nome ou o tipo não entra",
                 "imediatamente acima da declaração", "não é indexado"):
        assert rule in agents, rule
    # o item de revisao pede conferir os docstrings novos
    assert "Confira os docstrings novos" in agents.split("## Ao revisar um PR")[1]


def test_agents_block_has_the_args_returns_raises_model(tmp_path):
    project = python_project(tmp_path)
    run(project, "--sem-indice")
    agents = (project / "AGENTS.md").read_text(encoding="utf-8")
    writing = agents.split("## Ao revisar um PR")[0]
    # o modelo mostra as tres secoes, e a regra diz o que cada uma leva
    for section in ("Args:", "Returns:", "Raises:"):
        assert section in writing, section
    flat = " ".join(writing.split())
    assert "`Args`: uma linha por parâmetro" in flat and "`Raises`: só o que quem chama" in flat


def test_agents_block_forbids_history_in_docstrings_and_points_to_the_history_file(tmp_path):
    project = python_project(tmp_path)
    run(project, "--sem-indice")
    agents = (project / "AGENTS.md").read_text(encoding="utf-8")
    writing, review = agents.split("## Ao revisar um PR")
    flat = " ".join(writing.split())
    assert "Nunca registre histórico nem decisão no docstring" in flat
    assert "vão para `docs/historico.md`" in flat
    assert "AAAA-MM-DD | área | o que mudou | por quê | PR ou commit" in flat
    assert "`CHANGELOG`" in flat  # usa o do projeto, se houver
    # quem revisa tambem confere
    assert "nenhum histórico ou decisão" in " ".join(review.split())


def test_agents_block_puts_the_kit_flow_ahead_of_any_other_flow(tmp_path):
    project = python_project(tmp_path)
    run(project, "--sem-indice")
    agents = (project / "AGENTS.md").read_text(encoding="utf-8")
    rule = agents.split("## Ao escrever código")[0]
    flat = " ".join(rule.split())
    # vem antes das regras de escrita: a escolha do fluxo acontece antes de escrever
    assert "## Fluxo do kit" in rule
    # condicional: o bloco vai para projetos que nao instalaram as skills do kit
    assert "Se o projeto tiver a skill `entrega`, o kit orquestra todo pedido que altera código" in flat
    assert "`rodada`" in flat and "chama cada skill no passo em que ela serve" in flat
    # skill ou plugin de fora so roda chamada pelo kit ou pedida pelo nome
    assert ("Outra skill ou plugin (como o `brainstorming` do superpowers) só roda quando um passo "
            "do kit a chama ou quando a pessoa pede essa skill pelo nome") in flat
    # e a pessoa pode dispensar o kit, pedindo com todas as letras
    assert "pedir, com todas as letras, para não usar o kit" in flat


def test_the_history_template_follows_the_format_the_block_asks_for():
    template = (Path(__file__).resolve().parents[2] / "examples" / "historico.md").read_text(encoding="utf-8")
    assert "AAAA-MM-DD | área | o que mudou | por quê | PR ou commit" in template
    assert template.count("\n| 20") >= 2  # entradas de exemplo


def test_docstring_hint_points_to_the_standard_and_to_the_history_file(tmp_path):
    from quality_gates.profiles import python
    hint = python.HINTS["docstring"]
    for text in ("primeira linha", "docs/docstring.md", "sinonimos", "Args", "Returns", "docs/historico.md"):
        assert text in hint, text


def test_block_from_0_7_0_is_reported_but_not_changed_without_the_flag(tmp_path):
    project = python_project(tmp_path)
    write(project, "AGENTS.md", BLOCO_0_7_0)
    code, output = run(project, "--sem-indice")
    assert code == 0, output
    assert (project / "AGENTS.md").read_text(encoding="utf-8") == BLOCO_0_7_0
    assert "versao anterior" in output and "--atualizar" in output


def test_update_replaces_the_0_7_0_block_and_keeps_the_rest_of_the_file(tmp_path):
    project = python_project(tmp_path)
    antes = "# Regras do projeto\n\nSempre responda em portugues.\n\n"
    write(project, "AGENTS.md", antes + BLOCO_0_7_0)
    code, output = run(project, "--sem-indice", "--atualizar")
    assert code == 0, output
    updated = (project / "AGENTS.md").read_text(encoding="utf-8")
    assert updated == antes + anti_duplicacao.AGENTS_BLOCK
    assert "atualizado" in output
    run(project, "--sem-indice", "--atualizar")  # de novo: nada muda
    assert (project / "AGENTS.md").read_text(encoding="utf-8") == updated


def test_update_replaces_only_what_is_between_the_markers_when_the_block_has_an_end(tmp_path):
    project = python_project(tmp_path)
    velho = anti_duplicacao.MARKER + "\n## Ao escrever código\n\nversao intermediaria\n" + anti_duplicacao.MARKER_END
    write(project, "AGENTS.md", "# Antes\n\n" + velho + "\n\n# Depois\n\nregra minha\n")
    code, output = run(project, "--sem-indice", "--atualizar")
    assert code == 0, output
    updated = (project / "AGENTS.md").read_text(encoding="utf-8")
    assert updated.startswith("# Antes\n\n") and updated.endswith("\n\n# Depois\n\nregra minha\n")
    assert "versao intermediaria" not in updated and "docstring" in updated


def test_update_does_not_touch_a_block_it_cannot_recognise(tmp_path):
    project = python_project(tmp_path)
    editado = BLOCO_0_7_0.replace("duas ou três formulações", "uma formulação") + "\nRegra que a equipe acrescentou.\n"
    write(project, "AGENTS.md", editado)
    code, output = run(project, "--sem-indice", "--atualizar")
    assert code == 0, output
    assert (project / "AGENTS.md").read_text(encoding="utf-8") == editado
    assert "nao alterei" in output and "Apague o bloco antigo" in output


def test_update_creates_agents_md_when_there_is_none(tmp_path):
    project = python_project(tmp_path)
    code, output = run(project, "--sem-indice", "--atualizar")
    assert code == 0, output
    assert (project / "AGENTS.md").read_text(encoding="utf-8") == anti_duplicacao.AGENTS_BLOCK


def test_update_with_dry_run_writes_nothing(tmp_path):
    project = python_project(tmp_path)
    write(project, "AGENTS.md", BLOCO_0_7_0)
    code, output = run(project, "--atualizar", "--dry-run")
    assert code == 0, output
    assert (project / "AGENTS.md").read_text(encoding="utf-8") == BLOCO_0_7_0


def test_update_message_does_not_ask_to_reopen_claude_code(tmp_path):
    project = python_project(tmp_path)
    write(project, "AGENTS.md", BLOCO_0_7_0)
    code, output = run(project, "--sem-indice", "--atualizar")
    assert code == 0, output
    assert "nao precisa reabrir" in output and "aprove os dois servidores" not in output
