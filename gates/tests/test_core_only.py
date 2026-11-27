"""Cenarios do nucleo sem modulo de linguagem, em um projeto JavaScript.

Prova que os quatro gates do nucleo funcionam em uma linguagem para a qual o kit nao
tem modulo: basta o projeto declarar a pasta do codigo e o comando de teste.
"""
from __future__ import annotations

from pathlib import Path

import pytest
from helpers import failed, make_repo, run_gates, write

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
