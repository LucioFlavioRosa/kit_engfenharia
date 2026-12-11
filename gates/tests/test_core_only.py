"""Cenarios do nucleo sem modulo de linguagem, em um projeto JavaScript.

Prova que os quatro gates do nucleo funcionam em uma linguagem para a qual o kit nao
tem modulo: basta o projeto declarar a pasta do codigo e o comando de teste.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest
from helpers import append, failed, git, make_repo, run_gates, write

CORE_GATES = {"testes", "duplicacao", "complexidade", "dependencias"}

CUSTOMERS = '''function displayName(first, last) {
  return `${first.trim()} ${last.trim()}`.trim();
}
'''

PACKAGE = '''{
  "name": "sample",
  "version": "1.0.0",
  "private": true,
  "dependencies": {%s
  }
}
'''

PROJECT = {
    "quality-gates.toml": '''source = "src"
test_command = "node --test --experimental-test-coverage --test-reporter=lcov --test-reporter-destination=lcov.info"
coverage_report = "lcov.info"
''',
    ".gitignore": "lcov.info\nnode_modules/\n",
    "package.json": PACKAGE % "",
    "src/orders.js": '''function orderTotal(items) {
  let total = 0;
  for (const item of items) {
    if (item.quantity <= 0) {
      continue;
    }
    let price = item.price * item.quantity;
    if (item.discount) {
      price = price * (1 - item.discount);
    }
    total += price;
  }
  return Math.round(total * 100) / 100;
}

module.exports = { orderTotal };
''',
    "src/customers.js": CUSTOMERS + "\nmodule.exports = { displayName };\n",
    "test/app.test.js": '''const test = require("node:test");
const assert = require("node:assert");
const { orderTotal } = require("../src/orders.js");
const { displayName } = require("../src/customers.js");

test("orderTotal", () => {
  const items = [{ price: 10, quantity: 2, discount: 0.5 }, { price: 1, quantity: 0 }];
  assert.strictEqual(orderTotal(items), 10);
});

test("displayName", () => {
  assert.strictEqual(displayName(" Ana ", "Lima"), "Ana Lima");
});
''',
}

INITIALS = '''
function initials(first, last) {
  return `${first.trim().slice(0, 1)}${last.trim().slice(0, 1)}`.toUpperCase();
}
'''


def add_function(repo: Path, source: str, name: str, test_body: str | None) -> None:
    """Acrescenta uma funcao exportada em customers.js e, se pedido, o teste dela."""
    write(repo, "src/customers.js", CUSTOMERS + source + f"\nmodule.exports = {{ displayName, {name} }};\n")
    if test_body:
        write(repo, f"test/{name}.test.js", f'''const test = require("node:test");
const assert = require("node:assert");
const {{ {name} }} = require("../src/customers.js");

test("{name}", () => {{
{test_body}
}});
''')


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return make_repo(tmp_path, PROJECT)


def test_clean_change_passes_the_four_core_gates(repo):
    add_function(repo, INITIALS, "initials", '  assert.strictEqual(initials("ana", "lima"), "AL");')
    code, statuses, output = run_gates(repo)
    assert code == 0, output
    assert set(statuses) == CORE_GATES, output
    assert set(statuses.values()) == {"PASSOU"}, output
    assert "modulo nenhum" in output


def test_untested_change_fails_only_the_tests_gate(repo):
    add_function(repo, INITIALS, "initials", None)
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"testes"}, output
    assert "cobertura das linhas alteradas abaixo de 70%" in output


def test_test_output_that_is_not_valid_in_the_default_encoding_is_still_reported(tmp_path):
    # No Windows a saida dos testes pode vir em UTF-8 e ser lida como cp1252; aqui, bytes
    # invalidos fazem o mesmo papel. Antes da correcao o gate quebrava em vez de falhar.
    command = "import sys; sys.stdout.buffer.write(bytes([255, 254])); sys.exit(1)"
    config = f'source = "src"\ntest_command = "{{python}} -c \\"{command}\\""\ncoverage_report = "lcov.info"\n'
    repo = make_repo(tmp_path, {**PROJECT, "quality-gates.toml": config})
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert "Traceback" not in output
    assert failed(statuses) == {"testes"}, output
    assert "testes falharam" in output


def test_test_output_is_reported_on_a_console_that_cannot_print_every_character(tmp_path):
    # O console do Windows escreve em cp1252, que nao tem o caractere de substituicao que a
    # leitura dos bytes invalidos produz: o print quebrava e escondia o resultado dos gates.
    command = "import sys; sys.stdout.buffer.write(bytes([255, 254])); sys.exit(1)"
    config = f'source = "src"\ntest_command = "{{python}} -c \\"{command}\\""\ncoverage_report = "lcov.info"\n'
    repo = make_repo(tmp_path, {**PROJECT, "quality-gates.toml": config})
    code, statuses, output = run_gates(repo, env={"PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"})
    assert "Traceback" not in output
    assert code == 1
    assert failed(statuses) == {"testes"}, output
    assert "testes falharam" in output


def test_manifest_paths_use_forward_slashes_like_git_does():
    # No Windows o glob devolve frontend\\package.json; `git show ref:frontend\\package.json`
    # nao acha o arquivo, e o gate de dependencias tratava a base como vazia.
    from pathlib import PureWindowsPath

    from quality_gates.common import repo_path
    path = PureWindowsPath("C:/proj/frontend/package.json")
    assert repo_path(path, PureWindowsPath("C:/proj")) == "frontend/package.json"
    assert str(path.relative_to(PureWindowsPath("C:/proj"))) == "frontend\\package.json"  # o defeito


def test_clone_paths_from_jscpd_on_windows_use_forward_slashes(tmp_path):
    # No Windows o relatorio do jscpd traz src(barra invertida)novo.js; com a barra invertida o git nao acha
    # linha nova no arquivo, e uma copia de verdade sairia da lista.
    import json
    from types import SimpleNamespace

    from quality_gates.core import new_clones
    (tmp_path / "src").mkdir()
    for name in ("novo.js", "velho.js"):
        (tmp_path / "src" / name).write_text("x\n", encoding="utf-8")
    barra_invertida = chr(92)
    report = tmp_path / "jscpd-report.json"
    report.write_text(json.dumps({"duplicates": [{
        "isNew": True, "lines": 6,
        "firstFile": {"name": f"src{barra_invertida}novo.js", "start": 1, "end": 6},
        "secondFile": {"name": f"src{barra_invertida}velho.js", "start": 1, "end": 6},
    }]}), encoding="utf-8")
    ctx = SimpleNamespace(config={"source": "."}, root=tmp_path,
                          is_new_line=lambda path, line: path == "src/novo.js")
    assert new_clones(ctx, report) == (["src/novo.js:1-6 repete src/velho.js:1-6 (6 linhas, 6 da branch)"], 0, 0, 0)
    assert new_clones(ctx, tmp_path / "falta.json") is None


def test_new_clones_with_a_minimum_share_leaves_out_blocks_the_branch_barely_wrote(tmp_path):
    import json
    from types import SimpleNamespace

    from quality_gates.core import new_clones
    (tmp_path / "src").mkdir()
    for name in ("novo.py", "velho.py"):
        (tmp_path / "src" / name).write_text("x\n", encoding="utf-8")
    report = tmp_path / "jscpd-report.json"
    report.write_text(json.dumps({"duplicates": [{
        "isNew": True, "lines": 10,
        "firstFile": {"name": "src/novo.py", "start": 1, "end": 10},
        "secondFile": {"name": "src/velho.py", "start": 1, "end": 10},
    }]}), encoding="utf-8")
    # a branch escreveu 3 das 10 linhas do lado novo
    ctx = SimpleNamespace(config={"source": "."}, root=tmp_path,
                          is_new_line=lambda path, line: path == "src/novo.py" and line <= 3)
    found = ["src/novo.py:1-10 repete src/velho.py:1-10 (10 linhas, 3 da branch)"]
    assert new_clones(ctx, report) == (found, 0, 0, 0)                  # padrao: qualquer linha basta
    assert new_clones(ctx, report, 0.3) == (found, 0, 0, 0)             # 3 de 10 alcanca 30%
    assert new_clones(ctx, report, 0.5) == ([], 0, 0, 1)                # nao alcanca 50%


def test_new_clones_without_any_line_from_the_branch_never_counts_as_below_the_share(tmp_path):
    import json
    from types import SimpleNamespace

    from quality_gates.core import new_clones
    (tmp_path / "src").mkdir()
    for name in ("novo.py", "velho.py"):
        (tmp_path / "src" / name).write_text("x\n", encoding="utf-8")
    report = tmp_path / "jscpd-report.json"
    report.write_text(json.dumps({"duplicates": [{
        "isNew": True, "lines": 6,
        "firstFile": {"name": "src/novo.py", "start": 1, "end": 6},
        "secondFile": {"name": "src/velho.py", "start": 1, "end": 6},
    }]}), encoding="utf-8")
    ctx = SimpleNamespace(config={"source": "."}, root=tmp_path, is_new_line=lambda path, line: False)
    assert new_clones(ctx, report, 0.5) == ([], 1, 0, 0)  # encolheu: continua contando como antes


IMPORTS_PY = "from app.a import b\nfrom app.c import d\nimport os\n"
IMPORTS_PY_PARENTHESES = ("from app.dominio.completude import (\n    CAMPOS,\n    Paisagem,\n"
                          "    campos_em_falta,\n)\nfrom app.x import y\n")
IMPORTS_PY_MIDDLE = ("    consultar_catalogo,\n    consultar_uso,\n)\n"
                     "from app.casos import dependencias_do_ativo\nfrom app.dominio.x import (\n    A,\n    B,\n")
IMPORTS_JS = "import {\n  a,\n  type B,\n  c as d,\n} from './x';\nexport * from './y';\nimport z from 'z';\n"
BIG_CODE = "\n".join(f"    total = total + item_{i} * quantity_{i} - discount_{i}" for i in range(8)) + "\n"


@pytest.mark.parametrize("fragment, carried", [
    (IMPORTS_PY, True),
    (IMPORTS_PY_PARENTHESES, True),
    (IMPORTS_PY_MIDDLE, True),                      # comeca no meio de um import entre parenteses
    ("from a import (\n    A,\n    B,\n", True),   # termina no meio
    (IMPORTS_JS, True),
    ("from a import b\n\ndef f(x):\n    return x * 2\n", True),   # funcao pequena colada ao import
    ("from a import b\n" + BIG_CODE, False),         # o resto sozinho alcanca o minimo do jscpd
    ("x = 1\ny = 2\n", False),
    ("  a,\n  b,\n  c,\n", False),                  # nomes soltos, sem abertura nem fecho de import
    ("# so um comentario\n", False),
    ("", False),
])
def test_block_carried_by_imports(fragment, carried):
    from quality_gates.core import carried_by_imports
    assert carried_by_imports(fragment) is carried


def test_new_clones_leaves_out_blocks_that_exist_only_because_of_imports(tmp_path):
    import json
    from types import SimpleNamespace

    from quality_gates.core import new_clones
    (tmp_path / "src").mkdir()
    for name in ("a.py", "b.py", "c.py"):
        (tmp_path / "src" / name).write_text("x\n", encoding="utf-8")

    def clone(first, second, fragment):
        return {"isNew": True, "lines": 7, "fragment": fragment,
                "firstFile": {"name": first, "start": 1, "end": 7},
                "secondFile": {"name": second, "start": 1, "end": 7}}
    report = tmp_path / "jscpd-report.json"
    report.write_text(json.dumps({"duplicates": [
        clone("src/a.py", "src/b.py", IMPORTS_PY_PARENTHESES),
        clone("src/a.py", "src/c.py", "from a import b\n" + BIG_CODE),
    ]}), encoding="utf-8")
    ctx = SimpleNamespace(config={"source": "."}, root=tmp_path, is_new_line=lambda path, line: True)
    assert new_clones(ctx, report) == (["src/a.py:1-7 repete src/c.py:1-7 (7 linhas, 7 da branch)"], 0, 1, 0)


def test_gate_passes_when_the_only_new_blocks_are_imports(tmp_path, monkeypatch):
    import json
    import subprocess
    from types import SimpleNamespace

    from quality_gates import core
    (tmp_path / "src").mkdir()
    for name in ("a.py", "b.py"):
        (tmp_path / "src" / name).write_text("x\n", encoding="utf-8")
    (tmp_path / "jscpd").mkdir()
    (tmp_path / "jscpd" / "jscpd-report.json").write_text(json.dumps({"duplicates": [{
        "isNew": True, "lines": 6, "fragment": IMPORTS_PY_PARENTHESES,
        "firstFile": {"name": "src/a.py", "start": 1, "end": 6},
        "secondFile": {"name": "src/b.py", "start": 1, "end": 6}}]}), encoding="utf-8")
    monkeypatch.setattr(core, "run", lambda cmd: subprocess.CompletedProcess(cmd, 1, "", ""))
    ctx = SimpleNamespace(config={"source": "."}, root=tmp_path, tmp=tmp_path, merge_base="abc",
                          is_new_line=lambda path, line: True)
    assert core.gate_duplication(ctx) == ("PASSOU", ["blocos so de import, que nao se reaproveitam (1)"])


def test_jscpd_failure_without_new_blocks_is_a_tool_error(tmp_path, monkeypatch):
    # O jscpd saiu com erro e o relatorio nao traz bloco novo: nao e um bloco que encolheu.
    import subprocess
    from types import SimpleNamespace

    from quality_gates import core
    (tmp_path / "jscpd").mkdir()
    (tmp_path / "jscpd" / "jscpd-report.json").write_text('{"duplicates": []}', encoding="utf-8")
    monkeypatch.setattr(core, "run", lambda cmd: subprocess.CompletedProcess(cmd, 1, "", "erro do jscpd"))
    ctx = SimpleNamespace(config={"source": "."}, root=tmp_path, tmp=tmp_path, merge_base="abc",
                          is_new_line=lambda path, line: False)
    with pytest.raises(core.SetupError, match="erro do jscpd"):
        core.gate_duplication(ctx)


def test_broken_test_fails_the_tests_gate(repo):
    broken = CUSTOMERS.replace("first.trim()", "first")
    write(repo, "src/customers.js", broken + "\nmodule.exports = { displayName };\n")
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"testes"}, output
    assert "testes falharam" in output


def test_copied_block_fails_duplication(repo):
    add_function(repo, '''
function lifetimeValue(items) {
  let total = 0;
  for (const item of items) {
    if (item.quantity <= 0) {
      continue;
    }
    let price = item.price * item.quantity;
    if (item.discount) {
      price = price * (1 - item.discount);
    }
    total += price;
  }
  return total;
}
''', "lifetimeValue", '''  const items = [{ price: 10, quantity: 1, discount: 0.5 }, { price: 1, quantity: 0 }];
  assert.strictEqual(lifetimeValue(items), 5);''')
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"duplicacao"}, output
    # o detalhe diz onde esta a copia: o lado novo na frente, a partir da raiz do repositorio
    assert re.search(r"src/customers\.js:\d+-\d+ repete src/orders\.js:\d+-\d+ \(\d+ linhas, \d+ da branch\)",
                     output), output


def test_renamed_copy_fails_duplication_only_when_the_project_asks(repo):
    # o miolo de orderTotal com os nomes trocados: nenhuma linha fica identica a original
    add_function(repo, '''
function lifetimeValue(purchases) {
  let amount = 0;
  for (const purchase of purchases) {
    if (purchase.quantity <= 0) {
      continue;
    }
    let cost = purchase.price * purchase.quantity;
    if (purchase.discount) {
      cost = cost * (1 - purchase.discount);
    }
    amount += cost;
  }
  return amount;
}
''', "lifetimeValue", '''  const items = [{ price: 10, quantity: 1, discount: 0.5 }, { price: 1, quantity: 0 }];
  assert.strictEqual(lifetimeValue(items), 5);''')
    code, statuses, output = run_gates(repo)
    assert code == 0, output
    assert statuses["duplicacao"] == "PASSOU"

    append(repo, "quality-gates.toml", "duplication_renamed = true\n")
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"duplicacao"}, output
    assert "repete com nomes ou valores trocados src/orders.js:" in output


def test_function_born_above_the_limit_fails_complexity(repo):
    branches = "".join(f"  if (score < {(i + 1) * 5}) {{\n    return 'faixa-{i}';\n  }}\n" for i in range(17))
    add_function(repo, f"\nfunction classify(score) {{\n{branches}  return 'topo';\n}}\n", "classify",
                 "  for (let score = 0; score < 120; score += 5) {\n"
                 "    assert.ok(classify(score));\n  }")
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"complexidade"}, output
    assert "classify nasceu com complexidade 18" in output


def test_changed_dependency_file_only_warns(repo):
    write(repo, "package.json", PACKAGE % '\n    "left-pad": "1.3.0"')
    code, statuses, output = run_gates(repo)
    assert code == 0, output
    assert statuses["dependencias"] == "AVISO"
    assert 'package.json: + "left-pad": "1.3.0"' in output


# --- diff_coverage_include: a cobertura minima vale so nas pastas escolhidas ---

# Corpos longos e diferentes entre si: sem teste, derrubam a cobertura das linhas
# alteradas do PR; iguais, cairiam no gate de duplicacao.
TAX = '''function tax(value) {
  let rate = 0.05;
  if (value > 100) {
    rate = 0.1;
  }
  if (value > 1000) {
    rate = 0.2;
  }
  if (value > 10000) {
    rate = 0.3;
  }
  let due = value * rate;
  if (due > 5000) {
    due = 5000;
  }
  const rounded = Math.round(due * 100) / 100;
  return rounded;
}

module.exports = { tax };
'''
BANNER = '''function banner(name, unread) {
  const parts = [];
  parts.push("Ola");
  parts.push(name.trim());
  const plural = unread === 1 ? "mensagem" : "mensagens";
  const suffix = unread > 0 ? `voce tem ${unread} ${plural}` : "nada novo";
  const text = `${parts.join(", ")}: ${suffix}`;
  const limit = 60;
  const clipped = text.length > limit ? `${text.slice(0, limit)}...` : text;
  const words = clipped.split(" ");
  const first = words.shift();
  const rest = words.join(" ");
  const shout = unread > 10;
  const head = shout ? first.toUpperCase() : first;
  return `${head} ${rest}`;
}

module.exports = { banner };
'''


def add_logic_and_page(repo: Path, tested: str) -> None:
    """O PR cria uma regra (src/domain) e uma tela (src/pages). So `tested` ganha teste de verdade.

    O outro arquivo e carregado pelo teste, mas a funcao dele nunca e chamada: aparece
    no relatorio de cobertura com as linhas novas descobertas.
    """
    write(repo, "src/domain/tax.js", TAX)
    write(repo, "src/pages/banner.js", BANNER)
    calls = {"domain": "assert.strictEqual(tax(100000), 5000);",
             "pages": 'assert.strictEqual(banner(" Ana ", 2), "Ola, Ana: voce tem 2 mensagens");'}
    write(repo, "test/new.test.js", f'''const test = require("node:test");
const assert = require("node:assert");
const {{ tax }} = require("../src/domain/tax.js");
const {{ banner }} = require("../src/pages/banner.js");

test("novo", () => {{
  assert.ok(tax && banner);
  {calls[tested]}
}});
''')


def test_without_the_option_untested_code_fails_in_any_folder(repo):
    add_logic_and_page(repo, tested="domain")
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"testes"}, output
    assert "src/pages/banner.js" in output
    assert "cobertura cobrada so em" not in output


def test_coverage_scope_lets_untested_code_pass_outside_the_folders(repo):
    add_logic_and_page(repo, tested="domain")
    append(repo, "quality-gates.toml", 'diff_coverage_include = ["src/domain/**"]\n')
    code, statuses, output = run_gates(repo)
    assert code == 0, output
    assert statuses["testes"] == "PASSOU", output
    assert "cobertura cobrada so em: src/domain/**" in output


def test_coverage_scope_still_fails_untested_code_inside_the_folders(repo):
    add_logic_and_page(repo, tested="pages")
    append(repo, "quality-gates.toml", 'diff_coverage_include = "src/domain/**"\n')  # texto simples tambem vale
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"testes"}, output
    assert "src/domain/tax.js" in output
    assert "src/pages/banner.js" not in output
    assert "cobertura cobrada so em: src/domain/**" in output


def test_coverage_scope_pattern_that_matches_nothing_is_a_setup_error(repo):
    append(repo, "quality-gates.toml", 'diff_coverage_include = ["src/domian/**"]\n')
    code, _, output = run_gates(repo)
    assert code == 2, output
    assert "'src/domian/**' nao casa com nenhum arquivo" in output


def test_coverage_scope_with_the_wrong_type_is_a_setup_error(repo):
    append(repo, "quality-gates.toml", "diff_coverage_include = 70\n")
    code, _, output = run_gates(repo)
    assert code == 2, output
    assert "deve ser uma lista de padroes" in output


def test_empty_coverage_scope_behaves_as_if_it_was_not_declared(repo):
    add_logic_and_page(repo, tested="domain")
    append(repo, "quality-gates.toml", "diff_coverage_include = []\n")
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"testes"}, output
    assert "cobertura cobrada so em" not in output


# --- {changed_files}: o comando de teste recebe os arquivos alterados ---

NODE_TEST = "node --test --experimental-test-coverage --test-reporter=lcov --test-reporter-destination=lcov.info"
ALWAYS_FAILS = '''const test = require("node:test");
const assert = require("node:assert");

test("teste que ninguem deveria rodar neste PR", () => {
  assert.fail("rodou a suite inteira");
});
'''


@pytest.fixture
def related_repo(tmp_path: Path) -> Path:
    """Projeto cujo comando roda so os arquivos alterados, com um teste quebrado na base."""
    config = f'source = "src"\ntest_command = "{NODE_TEST} {{changed_files}}"\ncoverage_report = "lcov.info"\n'
    return make_repo(tmp_path, {**PROJECT, "quality-gates.toml": config, "test/unrelated.test.js": ALWAYS_FAILS})


def test_changed_files_placeholder_runs_only_what_the_pr_touched(related_repo):
    write(related_repo, "src/customers.js", CUSTOMERS + INITIALS + "\nmodule.exports = { displayName, initials };\n")
    write(related_repo, "test/initials com espaco.test.js", '''const test = require("node:test");
const assert = require("node:assert");
const { initials } = require("../src/customers.js");

test("initials", () => {
  assert.strictEqual(initials("ana", "lima"), "AL");
});
''')
    code, statuses, output = run_gates(related_repo)
    assert code == 0, output  # o teste quebrado da base nao foi tocado, entao nao rodou
    assert set(statuses.values()) == {"PASSOU"}, output


def test_changed_files_placeholder_still_demands_coverage(related_repo):
    write(related_repo, "src/customers.js", CUSTOMERS + INITIALS + "\nmodule.exports = { displayName, initials };\n")
    code, statuses, output = run_gates(related_repo)
    assert code == 1
    assert failed(statuses) == {"testes"}, output
    assert "cobertura das linhas alteradas abaixo de 70%" in output


def test_changed_files_placeholder_with_no_file_left_skips_the_command(related_repo):
    git(related_repo, "rm", "-q", "test/unrelated.test.js")
    code, statuses, output = run_gates(related_repo)
    assert code == 0, output
    assert statuses["testes"] == "PULADO", output
    assert "o comando de teste nao rodou" in output


def test_without_the_placeholder_the_whole_suite_runs(related_repo):
    write(related_repo, "quality-gates.toml",
          f'source = "src"\ntest_command = "{NODE_TEST}"\ncoverage_report = "lcov.info"\n')
    code, statuses, output = run_gates(related_repo)
    assert code == 1
    assert failed(statuses) == {"testes"}, output
    assert "testes falharam" in output  # o teste quebrado da base rodou junto


# --- arquivo com funcao nova que nenhum teste executa ---

HALF = "function half(value) {\n  return value / 2;\n}\n\nmodule.exports = { half };\n"


def test_new_file_that_no_test_loads_counts_as_uncovered(repo):
    write(repo, "src/domain/tax.js", TAX)  # ninguem importa: o runner nem o poe no relatorio
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"testes"}, output
    assert "src/domain/tax.js (0%): nenhum teste executa este arquivo" in output


def test_unloaded_file_is_weighed_with_the_rest_of_the_pr(repo):
    add_logic_and_page(repo, tested="domain")
    write(repo, "test/banner.test.js", '''const test = require("node:test");
const assert = require("node:assert");
const { banner } = require("../src/pages/banner.js");

test("banner", () => {
  assert.strictEqual(banner(" Ana ", 2), "Ola, Ana: voce tem 2 mensagens");
});
''')
    write(repo, "src/domain/half.js", HALF)  # pequeno e sem teste, no meio de muita linha coberta
    code, statuses, output = run_gates(repo)
    assert code == 0, output
    assert statuses["testes"] == "PASSOU", output
    assert "src/domain/half.js (0%): nenhum teste executa este arquivo; 3 linha(s)" in output


def test_new_file_outside_the_coverage_scope_is_not_charged(repo):
    write(repo, "src/domain/half.js", HALF)
    write(repo, "src/pages/banner.js", BANNER)  # tela sem teste, fora das pastas cobradas
    append(repo, "quality-gates.toml", 'diff_coverage_include = ["src/domain/**"]\n')
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"testes"}, output
    assert "src/domain/half.js (0%)" in output
    assert "src/pages/banner.js" not in output


# Relatorio fixo, para reproduzir o que alguns runners gravam: o arquivo aparece no
# relatorio sem nenhuma linha medida (caso de quem le o fonte como texto em um teste).
FIXED_REPORT = '''TN:
SF:src/orders.js
DA:2,1
DA:3,1
DA:4,1
LF:3
LH:3
end_of_record
TN:
SF:src/domain/tax.js
LF:0
LH:0
end_of_record
'''


@pytest.fixture
def fixed_repo(tmp_path: Path) -> Path:
    copy = "import shutil; shutil.copy('fixed.info', 'lcov.info')"
    config = f'source = "src"\ntest_command = "{{python}} -c \\"{copy}\\""\ncoverage_report = "lcov.info"\n'
    return make_repo(tmp_path, {**PROJECT, "quality-gates.toml": config, "fixed.info": FIXED_REPORT})


def test_file_listed_in_the_report_without_any_line_counts_as_uncovered(fixed_repo):
    write(fixed_repo, "src/domain/tax.js", TAX)
    code, statuses, output = run_gates(fixed_repo)
    assert code == 1
    assert failed(statuses) == {"testes"}, output
    assert "src/domain/tax.js (0%): nenhum teste executa este arquivo" in output


def test_comment_inside_a_function_of_a_measured_file_is_not_flagged(fixed_repo):
    changed = PROJECT["src/orders.js"].replace("    total += price;", "    // soma o item\n    total += price;")
    write(fixed_repo, "src/orders.js", changed)
    code, statuses, output = run_gates(fixed_repo)
    assert code == 0, output
    assert statuses["testes"] == "PASSOU", output
    assert "nenhum teste executa" not in output


def test_test_file_next_to_the_code_is_not_flagged(fixed_repo):
    write(fixed_repo, "src/orders.test.js", '''const test = require("node:test");

test("exemplo", () => {
  const total = 1 + 1;
  return total;
});
''')
    code, statuses, output = run_gates(fixed_repo)
    assert code == 0, output
    assert "nenhum teste executa" not in output


def test_file_type_the_report_does_not_measure_is_not_flagged(fixed_repo):
    # migracao SQL com funcao dentro: a cobertura deste projeto so mede .js
    write(fixed_repo, "src/migrations/0001_vincular.sql", '''create or replace function vincular(alvo uuid)
returns integer
language plpgsql
as $$
declare
    quantos integer;
begin
    update contas set vinculada = true where id = alvo;
    get diagnostics quantos = row_count;
    if quantos = 0 then
        raise notice 'nada a vincular';
    end if;
    return quantos;
end;
$$;
''')
    code, statuses, output = run_gates(fixed_repo)
    assert code == 0, output
    assert statuses["testes"] == "PASSOU", output
    assert "nenhum teste executa" not in output


# --- arquivo novo ainda nao commitado ---

def test_new_file_not_committed_yet_counts_for_coverage(repo):
    add_logic_and_page(repo, tested="domain")
    code, statuses, output = run_gates(repo, commit_first=False)
    assert code == 1
    assert failed(statuses) == {"testes"}, output
    assert "src/pages/banner.js" in output


# --- nome de arquivo com acento ---

def test_file_with_accent_in_the_name_is_seen_by_the_complexity_gate(repo):
    branches = "".join(f"  if (score < {(i + 1) * 5}) {{\n    return 'faixa-{i}';\n  }}\n" for i in range(17))
    write(repo, "src/classificação.js",
          f"function classify(score) {{\n{branches}  return 'topo';\n}}\n\nmodule.exports = {{ classify }};\n")
    write(repo, "test/classify.test.js", '''const test = require("node:test");
const assert = require("node:assert");
const { classify } = require("../src/classificação.js");

test("classify", () => {
  for (let score = 0; score < 120; score += 5) {
    assert.ok(classify(score));
  }
});
''')
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"complexidade"}, output
    assert "src/classificação.js: classify nasceu com complexidade 18" in output


def test_file_with_accent_in_the_name_is_seen_by_the_tests_gate(repo):
    write(repo, "src/cobrança.js", TAX)
    write(repo, "test/tax.test.js", '''const test = require("node:test");
const assert = require("node:assert");
const { tax } = require("../src/cobrança.js");

test("carrega sem exercitar", () => {
  assert.ok(tax);
});
''')
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"testes"}, output
    assert "src/cobrança.js" in output
