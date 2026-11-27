"""Cenarios do modulo de front (TypeScript e JavaScript): nucleo + lint, arquitetura e sem-uso.

O projeto de exemplo nao tem dependencias: os testes rodam com o test runner do Node,
que executa TypeScript direto. As ferramentas do modulo vem por npx, nas versoes do kit.
"""
from __future__ import annotations

from pathlib import Path

import pytest
from helpers import KIT_ROOT, append, failed, make_repo, run_gates, write

SERVICE = "src/features/customers/service.ts"

CUSTOMERS = '''export function displayName(first: string, last: string): string {
  return `${first.trim()} ${last.trim()}`.trim();
}
'''

PACKAGE = '''{
  "name": "sample",
  "version": "1.0.0",
  "private": true,
  "type": "module",
  "scripts": {
    "test:coverage": "mkdir -p coverage && node --test --experimental-test-coverage --test-reporter=lcov --test-reporter-destination=coverage/lcov.info"
  },
  "dependencies": {%s
  }
}
'''

MAIN = '''import { displayName } from "./features/customers/service.ts";
import { type Item, orderTotal } from "./features/orders/service.ts";

export function summary(first: string, last: string, items: Item[]): string {
  return `${displayName(first, last)}: ${orderTotal(items)}`;
}
'''

PROJECT = {
    "quality-gates.toml": 'profile = "typescript"\n',
    ".gitignore": "coverage/\nnode_modules/\n",
    "package.json": PACKAGE % "",
    "tsconfig.json": '''{
  "compilerOptions": {
    "target": "es2022",
    "module": "nodenext",
    "strict": true,
    "noEmit": true,
    "allowImportingTsExtensions": true
  },
  "include": ["src", "test"]
}
''',
    ".dependency-cruiser.cjs": (KIT_ROOT / "examples/dependency-cruiser.example.cjs").read_text(),
    "src/shared/money.ts": '''export function roundMoney(value: number): number {
  return Math.round(value * 100) / 100;
}
''',
    "src/features/orders/service.ts": '''import { roundMoney } from "../../shared/money.ts";

export interface Item {
  price: number;
  quantity: number;
  discount?: number;
}

export function orderTotal(items: Item[]): number {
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
  return roundMoney(total);
}
''',
    SERVICE: CUSTOMERS,
    "src/main.ts": MAIN,
    "test/app.test.ts": '''import assert from "node:assert";
import test from "node:test";
import { summary } from "../src/main.ts";

test("summary", () => {
  const items = [
    { price: 10, quantity: 2, discount: 0.5 },
    { price: 1, quantity: 0 },
  ];
  assert.strictEqual(summary(" Ana ", "Lima", items), "Ana Lima: 10");
});
''',
}

INITIALS = '''
export function initials(first: string, last: string): string {
  return `${first.trim().slice(0, 1)}${last.trim().slice(0, 1)}`.toUpperCase();
}
'''


def add_test(repo: Path, name: str, body: str) -> None:
    write(repo, f"test/{name}.test.ts", f'''import assert from "node:assert";
import test from "node:test";
import {{ {name} }} from "../{SERVICE}";

test("{name}", () => {{
{body}
}});
''')


def add_initials_with_test(repo: Path) -> None:
    append(repo, SERVICE, INITIALS)
    add_test(repo, "initials", '  assert.strictEqual(initials("ana", "lima"), "AL");')


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return make_repo(tmp_path, PROJECT)


def test_clean_change_passes_all_gates(repo):
    add_initials_with_test(repo)
    code, statuses, output = run_gates(repo)
    assert code == 0, output
    assert set(statuses.values()) == {"PASSOU"}, output
    assert len(statuses) == 7
    assert "modulo typescript" in output


def test_javascript_is_an_alias_of_the_same_module(repo):
    write(repo, "quality-gates.toml", 'profile = "javascript"\n')
    add_initials_with_test(repo)
    code, statuses, output = run_gates(repo)
    assert code == 0, output
    assert len(statuses) == 7
    assert "modulo typescript" in output


def test_untested_change_fails_only_the_tests_gate(repo):
    append(repo, SERVICE, INITIALS)
    write(repo, "src/main.ts", MAIN.replace("{ displayName }", "{ displayName, initials }") + '''
export function badge(first: string, last: string): string {
  return initials(first, last);
}
''')
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"testes"}, output


def test_unused_variable_fails_lint(repo):
    append(repo, SERVICE, '''
export function shout(value: string): string {
  const unused = value.length;
  return value.toUpperCase();
}
''')
    add_test(repo, "shout", '  assert.strictEqual(shout("a"), "A");')
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"lint"}, output
    assert "noUnusedVariables" in output


def test_lint_floor_holds_when_the_project_turns_the_rule_off(repo):
    write(repo, "biome.json", '''{
  "linter": { "rules": { "correctness": { "noUnusedVariables": "off" } } }
}
''')
    append(repo, SERVICE, '''
export function shout(value: string): string {
  const unused = value.length;
  return value.toUpperCase();
}
''')
    add_test(repo, "shout", '  assert.strictEqual(shout("a"), "A");')
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"lint"}, output
    assert "noUnusedVariables" in output


def test_feature_importing_another_feature_fails_architecture(repo):
    write(repo, SERVICE, 'import { type Item, orderTotal } from "../orders/service.ts";\n\n' + CUSTOMERS + '''
export function customerTotal(items: Item[]): number {
  return orderTotal(items);
}
''')
    add_test(repo, "customerTotal", "  assert.strictEqual(customerTotal([{ price: 5, quantity: 2 }]), 10);")
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"arquitetura"}, output
    assert "funcionalidades-independentes" in output


def test_undeclared_architecture_fails(tmp_path):
    files = {path: text for path, text in PROJECT.items() if path != ".dependency-cruiser.cjs"}
    repo = make_repo(tmp_path, files)
    add_initials_with_test(repo)
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"arquitetura"}, output
    assert "arquitetura nao declarada" in output


def test_copied_block_fails_duplication(repo):
    append(repo, SERVICE, '''
export function lifetimeValue(items: { price: number; quantity: number; discount?: number }[]): number {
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
''')
    add_test(repo, "lifetimeValue", '''  const items = [
    { price: 10, quantity: 1, discount: 0.5 },
    { price: 1, quantity: 0 },
  ];
  assert.strictEqual(lifetimeValue(items), 5);''')
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"duplicacao"}, output


def test_function_born_above_the_limit_fails_complexity(repo):
    branches = "".join(f'  if (score < {(i + 1) * 5}) {{\n    return "faixa-{i}";\n  }}\n' for i in range(17))
    append(repo, SERVICE, f'\nexport function classify(score: number): string {{\n{branches}  return "topo";\n}}\n')
    add_test(repo, "classify", "  for (let score = 0; score < 120; score += 5) {\n"
                               "    assert.ok(classify(score));\n  }")
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"complexidade"}, output
    assert "classify nasceu com complexidade 18" in output


def test_export_nobody_uses_fails_unused(repo):
    append(repo, SERVICE, "\nexport const LIMIT = 10;\n")
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"sem-uso"}, output
    assert "export 'LIMIT' sem uso" in output


def test_file_nobody_imports_fails_unused(repo):
    write(repo, "src/features/customers/orphan.ts", '''export function orphan(value: string): string {
  return value.toLowerCase();
}
''')
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"sem-uso"}, output
    assert "src/features/customers/orphan.ts: arquivo que ninguem importa" in output


def test_new_dependency_only_warns(repo):
    write(repo, "package.json", PACKAGE % '\n    "left-pad": "1.3.0"')
    code, statuses, output = run_gates(repo)
    assert code == 0, output
    assert statuses["dependencias"] == "AVISO"
    assert "dependencia nova: left-pad" in output
