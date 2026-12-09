"""Cenarios do modulo de front (TypeScript e JavaScript): nucleo + lint, arquitetura e sem-uso.

O projeto de exemplo nao tem dependencias: os testes rodam com o test runner do Node,
que executa TypeScript direto. As ferramentas do modulo vem por npx, nas versoes do kit.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
from helpers import KIT_ROOT, append, commit, failed, git, make_repo, run_gates, write
from quality_gates.common import Context, SetupError, npx
from quality_gates.profiles import typescript as front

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
    # ninguem importa, nem os testes: alem de sem uso, o arquivo nao tem cobertura
    assert failed(statuses) == {"sem-uso", "testes"}, output
    assert "src/features/customers/orphan.ts: arquivo que ninguem importa" in output
    assert "src/features/customers/orphan.ts (0%): nenhum teste executa este arquivo" in output


def test_new_dependency_only_warns(repo):
    write(repo, "package.json", PACKAGE % '\n    "left-pad": "1.3.0"')
    code, statuses, output = run_gates(repo)
    assert code == 0, output
    assert statuses["dependencias"] == "AVISO"
    assert "dependencia nova: left-pad" in output


LEGACY = '''
export function isOne(value: number | string): boolean {
  return value == 1;
}

export const OLD_LIMIT = 10;
'''


def test_old_problems_in_a_touched_file_do_not_block(tmp_path):
    """Lint em linha antiga e export antigo sem uso ja existiam: so o que e novo e cobrado."""
    repo = make_repo(tmp_path, {**PROJECT, SERVICE: CUSTOMERS + LEGACY})
    add_initials_with_test(repo)
    code, statuses, output = run_gates(repo)
    assert code == 0, output
    assert set(statuses.values()) == {"PASSOU"}, output


def test_new_lint_problem_on_a_changed_line_blocks(tmp_path):
    repo = make_repo(tmp_path, {**PROJECT, SERVICE: CUSTOMERS + LEGACY})
    append(repo, SERVICE, '''
export function isTwo(value: number | string): boolean {
  return value == 2;
}
''')
    add_test(repo, "isTwo", "  assert.strictEqual(isTwo(2), true);")
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert failed(statuses) == {"lint"}, output
    assert output.count("noDoubleEquals") == 1, output  # so a comparacao nova, nao a antiga


def with_known_violation(tmp_path: Path) -> Path:
    """Projeto que ja tinha uma violacao de arquitetura, registrada na linha de base."""
    repo = make_repo(tmp_path, {**PROJECT, SERVICE: (
        'import { type Item, orderTotal } from "../orders/service.ts";\n\n' + CUSTOMERS + '''
export function customerTotal(items: Item[]): number {
  return orderTotal(items);
}
''')})
    git(repo, "checkout", "-q", "main")
    command = npx([front.DEPCRUISE, front.TYPESCRIPT], "depcruise", "src",
                  "--config", ".dependency-cruiser.cjs", "--baseline")
    subprocess.run(command, cwd=repo, capture_output=True, text=True)
    assert (repo / front.KNOWN_VIOLATIONS).exists()
    commit(repo, "linha de base das violacoes conhecidas")
    git(repo, "push", "-q", "origin", "main")
    git(repo, "checkout", "-q", "-B", "pr")
    return repo


def test_known_architecture_violation_does_not_block(tmp_path):
    repo = with_known_violation(tmp_path)
    add_initials_with_test(repo)
    code, statuses, output = run_gates(repo)
    assert statuses["arquitetura"] == "PASSOU", output
    assert "sem-uso" not in failed(statuses), output


def test_new_architecture_violation_blocks_despite_the_baseline(tmp_path):
    repo = with_known_violation(tmp_path)
    write(repo, "src/shared/money.ts", '''import { displayName } from "../features/customers/service.ts";

export function roundMoney(value: number): number {
  return Math.round(value * 100) / 100;
}

export function label(first: string, last: string): string {
  return displayName(first, last);
}
''')
    code, statuses, output = run_gates(repo)
    assert code == 1
    assert statuses["arquitetura"] == "FALHOU", output
    assert "shared-nao-conhece-funcionalidades" in output
    assert "funcionalidades-independentes" not in output  # a violacao antiga segue ignorada


def colocated_tests_with_a_repeated_block(repo: Path) -> None:
    add_initials_with_test(repo)
    body = "\n".join(f'  assert.strictEqual(initials("a{i}", "b{i}"), "AB");' for i in range(12))
    for name in ("primeiro", "segundo"):
        write(repo, f"src/features/customers/{name}.test.ts", f'''import assert from "node:assert";
import test from "node:test";
import {{ initials }} from "./service.ts";

test("{name}", () => {{
{body}
}});
''')


def test_repeated_block_in_test_files_is_not_duplication(repo):
    colocated_tests_with_a_repeated_block(repo)
    code, statuses, output = run_gates(repo)
    assert code == 0, output
    assert statuses["duplicacao"] == "PASSOU"


def test_test_files_count_as_duplication_when_the_project_asks(repo):
    write(repo, "quality-gates.toml", 'profile = "typescript"\nduplication_ignore = ""\n')
    colocated_tests_with_a_repeated_block(repo)
    code, statuses, output = run_gates(repo)
    assert failed(statuses) == {"duplicacao"}, output


# --- projeto numa subpasta do repositorio ------------------------------------------------

ROOT_FILES = ("quality-gates.toml", ".gitignore", ".dependency-cruiser.cjs")
SUBFOLDER_CONFIG = (
    'profile = "typescript"\n'
    'source = "frontend/src"\n'
    'project_dir = "frontend"\n'
    'manifests = ["frontend/package.json"]\n'
    'test_command = "cd frontend && npm run test:coverage"\n'
    'coverage_report = "frontend/coverage/lcov.info"\n'
)


@pytest.fixture
def subfolder_repo(tmp_path: Path) -> Path:
    """O mesmo projeto, com o codigo em frontend/ e a configuracao na raiz do repositorio."""
    files = {(name if name in ROOT_FILES else f"frontend/{name}"): text for name, text in PROJECT.items()}
    files["quality-gates.toml"] = SUBFOLDER_CONFIG
    files[".gitignore"] = "frontend/coverage/\nnode_modules/\n"
    return make_repo(tmp_path, files)


def test_project_in_a_subfolder_passes_all_gates(subfolder_repo):
    append(subfolder_repo, "frontend/" + SERVICE, INITIALS)
    add_test(subfolder_repo, "initials", '  assert.strictEqual(initials("ana", "lima"), "AL");')
    # os testes tambem foram para frontend/
    (subfolder_repo / "test/initials.test.ts").rename(subfolder_repo / "frontend/test/initials.test.ts")
    code, statuses, output = run_gates(subfolder_repo)
    assert code == 0, output
    assert set(statuses.values()) == {"PASSOU"}, output
    assert len(statuses) == 7


def test_project_in_a_subfolder_reports_unused_code_with_the_repository_path(subfolder_repo):
    write(subfolder_repo, "frontend/src/features/customers/orphan.ts", """export function orphan(value: string): string {
  return value.toLowerCase();
}
""")
    code, statuses, output = run_gates(subfolder_repo)
    assert code == 1
    assert "sem-uso" in failed(statuses), output
    # o knip devolve src/...; o gate acusa com o caminho a partir da raiz do repositorio
    assert "frontend/src/features/customers/orphan.ts: arquivo que ninguem importa" in output


def test_without_project_dir_a_subfolder_project_cannot_run_knip(subfolder_repo):
    write(subfolder_repo, "quality-gates.toml", SUBFOLDER_CONFIG.replace('project_dir = "frontend"\n', ""))
    code, _statuses, output = run_gates(subfolder_repo)
    assert code != 0
    assert "package.json" in output  # o knip nao acha o projeto, e o kit nao esconde isso


def test_project_dir_without_a_package_json_is_a_setup_error(subfolder_repo):
    write(subfolder_repo, "quality-gates.toml", SUBFOLDER_CONFIG.replace('"frontend"\n', '"naoexiste"\n', 1))
    code, _statuses, output = run_gates(subfolder_repo)
    assert code != 0
    assert "nao ha package.json em naoexiste/" in output


def test_project_dir_must_be_text(subfolder_repo):
    write(subfolder_repo, "quality-gates.toml", SUBFOLDER_CONFIG.replace('project_dir = "frontend"', "project_dir = 1"))
    code, _statuses, output = run_gates(subfolder_repo)
    assert code != 0
    assert "`project_dir` em quality-gates.toml deve ser texto" in output


# --- Caminhos com barra invertida, como o Windows os escreve --------------------------------------


def _windows_ctx(tmp_path, changed):
    return Context(tmp_path, {"source": "src"}, front, "origin/main", changed, tmp_path)


def test_biome_reads_the_backslash_paths_a_tool_may_print_on_windows(tmp_path, monkeypatch):
    diagnostic = {"severity": "error", "category": "lint/correctness/noUnusedVariables", "message": "sem uso",
                  "location": {"path": "src\\a.ts", "start": {"line": 3, "column": 7}}}
    report = SimpleNamespace(returncode=1, stdout=json.dumps({"diagnostics": [diagnostic]}), stderr="")
    monkeypatch.setattr(front, "run", lambda cmd, **kw: report)
    found = front._biome(_windows_ctx(tmp_path, {"src/a.ts"}), ["biome"])
    assert found == ["src/a.ts:3:7 lint/correctness/noUnusedVariables: sem uso"]


def test_knip_reads_the_backslash_paths_a_tool_may_print_on_windows(tmp_path, monkeypatch):
    report = SimpleNamespace(returncode=1, stdout=json.dumps({"issues": [{"file": "src\\b.ts", "files": [{"name": "b"}]}]}),
                             stderr="")
    monkeypatch.setattr(front, "npx", lambda *args, **kw: ["knip"])
    monkeypatch.setattr(front, "run", lambda cmd, **kw: report)
    status, detail = front.gate_unused(_windows_ctx(tmp_path, {"src/b.ts"}))
    assert (status, detail) == ("FALHOU", ["src/b.ts: arquivo que ninguem importa"])


# --- Node fora da faixa que o dependency-cruiser aceita ---------------------------------------------

NODE_REJECTED = ("ERROR: Your node version (25.9.0) is not supported. dependency-cruiser\n"
                 "       follows the node.js release cycle and runs on these node versions:\n"
                 "       ^22||^24||>=26\n"
                 "       See https://nodejs.org/en/about/releases/ for details.\n")


def _architecture_ctx(tmp_path):
    (tmp_path / ".dependency-cruiser.cjs").write_text("module.exports = { forbidden: [] };\n", encoding="utf-8")
    return _windows_ctx(tmp_path, set())


def test_a_node_version_the_architecture_tool_rejects_is_an_environment_error_not_a_violation(tmp_path, monkeypatch):
    monkeypatch.setattr(front, "npx", lambda *args, **kw: ["depcruise"])
    monkeypatch.setattr(front, "run", lambda cmd, **kw: SimpleNamespace(returncode=1, stdout="", stderr=NODE_REJECTED))
    with pytest.raises(SetupError) as raised:
        front.gate_architecture(_architecture_ctx(tmp_path))
    message = str(raised.value)
    assert "Node 25.9.0" in message and "^22||^24||>=26" in message
    assert "Isto nao e violacao de arquitetura" in message


def test_a_real_violation_still_fails_the_architecture_gate(tmp_path, monkeypatch):
    violation = "error no-cross-feature: src/a.ts -> src/b.ts\n\nx 1 dependency violations (1 errors, 0 warnings)\n"
    monkeypatch.setattr(front, "npx", lambda *args, **kw: ["depcruise"])
    monkeypatch.setattr(front, "run", lambda cmd, **kw: SimpleNamespace(returncode=1, stdout=violation, stderr=""))
    status, detail = front.gate_architecture(_architecture_ctx(tmp_path))
    assert status == "FALHOU" and any("no-cross-feature" in line for line in detail)
