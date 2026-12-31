"""Nucleo: gates que valem para qualquer linguagem.

Nada aqui conhece Python, Java ou TypeScript. O que varia por projeto vem da
configuracao (quality-gates.toml) ou dos padroes do modulo de linguagem.
"""
from __future__ import annotations

import ast
import fnmatch
import glob
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from .common import (CONFIG_FILE, ConfigurationError, Context, Result, SetupError, file_at, git, npx, project_dir,
                     quote, repo_path, report_stamp, report_target, run, tool)
from .redaction import sanitize
from .checks import validate_shell

JSCPD = "jscpd@5.4.3"

# Bloco copiado aceito por quem revisa: o pipeline poe nesta variavel quem pos o rotulo e
# aprovou o PR no commit verificado (no GitHub, o action.yml; nunca o autor do PR). Com ela,
# o gate de duplicacao vira AVISO.
ACCEPTED_DUPLICATION_LABEL = "duplicacao-aceita"
ACCEPTED_DUPLICATION_ENV = "QUALITY_GATES_DUPLICACAO_ACEITA"

DEFAULTS = {
    "diff_coverage_min": 70,   # % minimo de cobertura das linhas alteradas
    "complexity_limit": 15,    # acima disso, funcao nao pode nascer nem piorar
    "duplication_min_new_share": 0,  # fracao minima do bloco copiado que a branch escreveu (0 a 1)
    "manifests": ["pyproject.toml", "requirements*.txt", "package.json", "pom.xml",
                  "build.gradle", "build.gradle.kts", "go.mod", "Cargo.toml", "*.csproj"],
    # arquivos de teste: nao sao cobrados por ficarem fora do relatorio de cobertura
    # pasta do projeto, quando ele fica numa subpasta do repositorio (ex.: "frontend"); vazio: a raiz
    "project_dir": "",
    "test_files": ["*.test.*", "*.spec.*", "*_test.*", "test_*.py", "*Test.java", "*Tests.java",
                   "*Test.cs", "*Tests.cs", "*/__tests__/*"],
}

HINTS = {
    "testes": "Teste o comportamento novo. Inclua assercoes que verificam o resultado esperado.",
    "duplicacao": "Reutilize a implementacao que ja existe em vez de copiar. Se as duas "
                  "precisam existir, extraia a parte comum. Se a repeticao for mesmo "
                  "necessaria, explique no PR: quem revisa (nao o autor) aceita com o "
                  "rotulo duplicacao-aceita. Se so poucas linhas do bloco sao da sua "
                  "mudanca, ele ja existia: nao refatore codigo antigo so para o gate "
                  "passar; mantenha e explique no PR. Depois de qualquer conserto, rode o "
                  "quality-gates inteiro: mexer em codigo que ja existia pode quebrar outro gate.",
    "complexidade": "Simplifique a logica. Nao fatie em funcoes minusculas so para baixar o numero.",
}


def coverage_scope(ctx: Context) -> list[str]:
    """Padroes de `diff_coverage_include`. Lista vazia: a cobertura vale no repositorio todo."""
    declared = ctx.config.get("diff_coverage_include", [])
    patterns = [declared] if isinstance(declared, str) else declared
    if not isinstance(patterns, list) or not all(isinstance(p, str) and p for p in patterns):
        raise ConfigurationError(f"`diff_coverage_include` em {CONFIG_FILE} deve ser uma lista de padroes, "
                         'como ["src/dominio/**"].')
    # O glob recursivo pode devolver o próprio diretório, até inexistente no Python 3.11.
    # Só arquivos do projeto podem satisfazer a política, inclusive fora do diff.
    candidates = set(git("ls-files", "-z", "--cached", "--others", "--exclude-standard").split("\0")) if patterns else set()
    for pattern in patterns:
        if (Path(pattern).anchor or ".." in Path(pattern).parts or "\\" in pattern or
                not any(Path(key).as_posix() in candidates and (ctx.root / key).is_file()
                        and not (ctx.root / key).is_symlink()
                        and (ctx.root / key).resolve().is_relative_to(ctx.root)
                        for key in glob.iglob(pattern, root_dir=ctx.root, recursive=True))):
            raise ConfigurationError(f"`diff_coverage_include` em {CONFIG_FILE}: o padrao '{pattern}' nao "
                             "casa com nenhum arquivo do repositorio.")
    return patterns


def new_function_lines(ctx: Context, path: str) -> int:
    """Quantas linhas que a branch adicionou ou alterou ficam dentro de alguma funcao."""
    import lizard

    if lizard.get_reader_for(path) is None:
        return 0
    text = (ctx.root / path).read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    inside: set[int] = set()
    for function in lizard.analyze_file.analyze_source_code(path, text).function_list:
        inside.update(range(function.start_line, function.end_line + 1))
    return sum(1 for number in inside
               if number <= len(lines) and lines[number - 1].strip() and ctx.is_new_line(path, number))


def diff_cover(ctx: Context, report: Path, *args: str) -> tuple[subprocess.CompletedProcess, dict]:
    """Roda o diff-cover. Devolve o processo e os numeros dele: arquivos medidos e totais."""
    numbers = ctx.tmp / "diff-cover.json"
    numbers.unlink(missing_ok=True)
    proc = run([tool("diff-cover"), str(report), "--format", f"json:{numbers}", *args])
    return proc, json.loads(numbers.read_text(encoding="utf-8")) if numbers.exists() else {}


def measured_suffixes(report: Path) -> set[str]:
    """Extensoes dos arquivos listados no relatorio: os tipos que a cobertura sabe medir.

    Vazio quando o relatorio nao lista arquivo nenhum (por exemplo, nenhum teste rodou).
    """
    text = report.read_text(encoding="utf-8", errors="replace")
    names = re.findall(r'(?:^SF:|\bfilename="|<sourcefile name="|\bpath=")([^"\n]+)', text, re.M)
    return {os.path.splitext(name.strip())[1].lower() for name in names} - {""}


def unmeasured_code(ctx: Context, report: Path, scope: list[str], measured: set[str]) -> dict[str, int]:
    """Arquivos com funcao nova em que o relatorio de cobertura nao mede nenhuma linha.

    E o arquivo que nenhum teste executa: fica fora do relatorio, ou entra nele sem
    linhas, e por isso o diff-cover nao o conta. Devolve {arquivo: linhas novas em funcao}.
    """
    in_scope = {path.replace("\\", "/") for pattern in scope
                for path in glob.glob(pattern, root_dir=ctx.root, recursive=True)}
    patterns = ctx.config["test_files"]
    # So entram os tipos de arquivo que o relatorio mede: uma migracao SQL com funcao
    # dentro nao e codigo que a cobertura de Python ou de TypeScript deixou de ver.
    kinds = measured_suffixes(report)
    candidates = {}
    for path in sorted(ctx.changed - measured):
        name = path.rsplit("/", 1)[-1]
        is_test = any(fnmatch.fnmatchcase(name, p) or fnmatch.fnmatchcase(path, p) for p in patterns)
        if kinds and os.path.splitext(path)[1].lower() not in kinds:
            continue
        if (ctx.in_source(path) and (ctx.root / path).is_file() and not is_test
                and (not scope or path in in_scope) and (count := new_function_lines(ctx, path))):
            candidates[path] = count
    if not candidates:
        return {}
    # A mudanca pode ter tocado so linhas sem codigo de um arquivo que o relatorio mede.
    # Tira a duvida com um diff em que todas as linhas de cada candidato sao novas.
    whole = ctx.tmp / "whole-files.diff"
    with open(whole, "w", encoding="utf-8") as handle:
        for path in candidates:
            total = len((ctx.root / path).read_text(encoding="utf-8", errors="replace").splitlines())
            handle.write(f"diff --git a/{path} b/{path}\n@@ -0,0 +1,{total} @@\n" + "+\n" * total)
    _, numbers = diff_cover(ctx, report, "--diff-file", str(whole), "--quiet")
    return {path: count for path, count in candidates.items() if path not in numbers.get("src_stats", {})}


def repo_relative_report(ctx: Context, report: Path) -> Path:
    """LCOV de um projeto em subpasta, com os caminhos a partir da raiz do repositorio.

    O runner roda na pasta do projeto e grava `src/a.ts`; o diff do git diz `frontend/src/a.ts`.
    Sem acertar isso, nenhuma linha casa e toda mudanca aparece com 0% de cobertura.
    """
    folder = project_dir(ctx.config)
    if not folder:
        return report
    text = report.read_text(encoding="utf-8", errors="replace")
    fixed = re.sub(rf"^SF:(?!/|[A-Za-z]:|{re.escape(folder)}/)", f"SF:{folder}/", text, flags=re.M)
    if fixed == text:
        return report
    adjusted = ctx.tmp / "coverage-from-the-repository-root.info"
    adjusted.write_text(fixed, encoding="utf-8")
    return adjusted


def gate_tests(ctx: Context) -> Result:
    """Roda o comando de teste do projeto e exige cobertura nas linhas alteradas."""
    command = ctx.config.get("test_command")
    if not command:
        return "FALHOU", [f"`test_command` nao declarado em {CONFIG_FILE}."]
    validate_shell(command)
    scope = coverage_scope(ctx)
    files = []
    if "{changed_files}" in command:  # o projeto escolheu rodar so os testes ligados ao PR
        files = sorted(f for f in ctx.changed if (ctx.root / f).is_file())
        if not files:
            return "PULADO", ["nenhum arquivo alterado existe na branch: o comando de teste nao rodou."]
    report = report_target(ctx, "coverage_report", command, "coverage.xml")
    previous = report_stamp(report)
    values = {"python": quote(sys.executable), "coverage_report": quote(str(report)),
              "source": ctx.config["source"], "tests": ctx.config.get("tests", ""),
              "changed_files": " ".join(quote(f) for f in files)}
    for key, value in values.items():
        command = command.replace("{" + key + "}", value)
    # O arquivo de dados da cobertura (`.coverage`) fica na pasta temporaria do gate: na raiz
    # ele sujaria a arvore, e se o projeto o versiona, entraria num commit sem ninguem ver.
    # Quem declarou COVERAGE_FILE no ambiente continua mandando.
    env = {**os.environ}
    env.setdefault("COVERAGE_FILE", str(ctx.tmp / ".coverage"))
    proc = subprocess.run(command, shell=True, encoding="utf-8", errors="replace", capture_output=True, env=env)
    if proc.returncode in (126, 127):
        raise SetupError(f"comando de teste indisponivel (saida {proc.returncode}).")
    if proc.returncode != 0:
        return "FALHOU", ["testes falharam:", *sanitize(proc.stdout + "\n" + proc.stderr).strip().splitlines()[-15:]]
    if not report.is_file() or report_stamp(report) == previous:
        return "FALHOU", [f"o comando de teste nao gerou o relatorio de cobertura em {report}."]
    report = repo_relative_report(ctx, report)

    minimum = ctx.config["diff_coverage_min"]
    where = [f"cobertura cobrada so em: {', '.join(scope)}"] if scope else []
    # arquivo novo ainda nao commitado tambem conta: na maquina, o resultado e o do CI
    proc, numbers = diff_cover(ctx, report, "--compare-branch", ctx.merge_base, "--include-untracked",
                               "--fail-under", str(minimum), *(["--include", *scope] if scope else []))
    detail = [line for line in sanitize(proc.stdout).splitlines() if line.strip() and not set(line) <= {"-"}]
    measured = set(numbers.get("src_stats", {}))
    unmeasured = unmeasured_code(ctx, report, scope, measured) if "src_stats" in numbers else {}
    if unmeasured:  # entram na conta como linhas sem cobertura
        extra = sum(unmeasured.values())
        total = numbers["total_num_lines"] + extra
        missing = numbers["total_num_violations"] + extra
        percent = int((total - missing) / total * 100)
        lines = [*where, *[line for line in detail if "%)" in line],
                 *[f"{path} (0%): nenhum teste executa este arquivo; {count} linha(s) nova(s) em funcao"
                   for path, count in unmeasured.items()],
                 f"Total: {total} linhas; sem cobertura: {missing}; cobertura: {percent}%"]
        if percent < minimum:
            return "FALHOU", [f"cobertura das linhas alteradas abaixo de {minimum}%:", *lines]
        return "PASSOU", lines
    if proc.returncode != 0:
        return "FALHOU", [f"cobertura das linhas alteradas abaixo de {minimum}%:", *where,
                          *detail, *sanitize(proc.stderr).strip().splitlines()[-3:]]
    return "PASSOU", [*where, *[line for line in detail if line.startswith(("Coverage", "No lines"))]]


# O minimo que o jscpd exige de um bloco (os padroes dele; o kit nao os muda).
JSCPD_MIN_LINES = 5
JSCPD_MIN_TOKENS = 50
# Linha que abre uma declaracao de import, em Python (`import x`, `from x import y`) e em
# JavaScript/TypeScript (`import ...`, `export ... from`).
IMPORT_START = re.compile(r"^(from\s+\S+\s+import\b|import\b|export\s+(\*|\{[^}]*\})\s+from\b)")
# Linha de dentro de um import entre parenteses ou chaves: um nome, com `as` e virgula.
IMPORT_NAME = re.compile(r"^(type\s+)?[\w$.]+(\s+as\s+[\w$]+)?\s*,?$")
# Linha que fecha o import: `)`, `}` ou `} from "x"`.
IMPORT_END = re.compile(r"^[)}\]]\s*(from\s+['\"].+['\"])?\s*;?$")
TOKEN = re.compile(r"\w+|[^\s\w]")


def split_imports(fragment: str) -> tuple[int, list[str]]:
    """Separa as linhas de import das demais em um trecho copiado.

    O trecho pode comecar ou terminar no meio de um import entre parenteses: as linhas de
    nomes antes da primeira abertura so contam como import se um fecho as encerra.

    Args:
        fragment: o texto do trecho, como o relatorio do jscpd o traz.
    Returns:
        Quantas linhas sao de import e as linhas com conteudo que nao sao (comentarios de
        linha inteira nao contam).
    """
    lines = [line.split("#")[0].strip() for line in fragment.splitlines()]
    lines = [line for line in lines if line and not line.startswith("//")]
    imports, rest, pending = 0, [], []
    depth, assumed = (0, False) if lines and IMPORT_START.match(lines[0]) else (1, True)
    for line in lines:
        if IMPORT_START.match(line):
            rest += pending  # nomes soltos que nenhum fecho encerrou: nao eram de import
            pending, assumed = [], False
            imports += 1
            depth = max(line.count("(") + line.count("{") - line.count(")") - line.count("}"), 0)
        elif depth > 0 and (IMPORT_NAME.match(line) or IMPORT_END.match(line)):
            depth = max(depth + line.count("(") + line.count("{") - line.count(")")
                        - line.count("}"), 0)
            if not assumed:
                imports += 1
                continue
            pending.append(line)
            if depth == 0 and IMPORT_END.match(line):  # o fecho confirma o import que comecou antes
                imports += len(pending)
                pending, assumed = [], False
        else:
            rest += pending + [line]
            pending, assumed, depth = [], False, 0
    return imports, rest + pending


def carried_by_imports(fragment: str) -> bool:
    """O bloco so foi acusado por causa das linhas de import que ele traz.

    Duas listas de import parecidas viram copia para o jscpd, sobretudo com nomes e valores
    ignorados, e nao ha o que reaproveitar nelas: cada arquivo importa o que usa. Tiradas as
    linhas de import, o que sobra do bloco precisa ainda alcancar o minimo do jscpd (linhas e
    tokens) para ele continuar sendo cobrado; codigo copiado ao lado do import nao escapa.

    Args:
        fragment: o texto do trecho, como o relatorio do jscpd o traz.
    Returns:
        True se o trecho tem import e o resto, sozinho, ficaria abaixo do minimo do jscpd.
    """
    imports, rest = split_imports(fragment)
    if not imports:
        return False
    tokens = sum(len(TOKEN.findall(line)) for line in rest)
    return len(rest) < JSCPD_MIN_LINES or tokens < JSCPD_MIN_TOKENS


def min_new_share(config: dict) -> float:
    """Fracao minima do bloco copiado que a branch precisa ter escrito, de `duplication_min_new_share`.

    Returns:
        Um numero de 0 a 1. Zero (o padrao) conta o bloco com qualquer linha da branch.
    """
    value = config.get("duplication_min_new_share", 0)
    if isinstance(value, bool) or not isinstance(value, int | float) or not 0 <= value <= 1:
        raise ConfigurationError(f"`duplication_min_new_share` em {CONFIG_FILE} deve ser um numero de 0 a 1, "
                         "como 0.5.")
    return float(value)


def new_clones(ctx: Context, report: Path, min_share: float = 0.0) -> tuple[list[str], int, int, int] | None:
    """Os blocos copiados que nasceram na branch, um por linha, com o lado novo na frente.

    Conta so o bloco com ao menos uma linha que a branch escreveu ou alterou. O bloco antigo
    em que a branch so apagou linhas muda de conteudo, e o jscpd o marca como novo; aqui ele
    sai, porque ninguem copiou nada. Sai tambem o bloco que so existe por causa das
    linhas de import (`carried_by_imports`): nao ha o que reaproveitar nelas. Com `min_share`,
    sai o bloco em que a branch escreveu uma fracao menor que essa: quase todo ele ja existia,
    e a copia que o jscpd acusa e a de um trecho antigo, nao a de codigo novo.

    Args:
        min_share: fracao minima, de 0 a 1, das linhas do lado novo que a branch escreveu.
    Returns:
        Os blocos novos, quantos blocos marcados como novos sairam por nao ter linha da
        branch, quantos sairam por serem so de import e quantos sairam por ter menos que
        `min_share` de linhas da branch. None quando o relatorio do jscpd nao existe ou nao
        pode ser lido.
    """
    try:
        clones = json.loads(report.read_text(encoding="utf-8"))["duplicates"]
    except (OSError, ValueError, KeyError):
        return None
    source = ctx.config["source"].strip("/")
    prefix = "" if source in ("", ".") else source + "/"

    def place(fragment: dict) -> tuple[str, int, int]:
        # o jscpd da o caminho a partir da pasta varrida; o detalhe mostra a partir da raiz
        # no Windows o jscpd usa barra invertida; o git, e o is_new_line, so a barra normal
        name = fragment["name"].replace("\\", "/")
        path = prefix + name if (ctx.root / (prefix + name)).is_file() else name
        return path, fragment["start"], fragment["end"]

    def lines_from_the_branch(where: tuple[str, int, int]) -> int:
        path, start, end = where
        return sum(ctx.is_new_line(path, number) for number in range(start, end + 1))

    found, shrunk, imports, below = [], 0, 0, 0
    for clone in clones:
        if not clone.get("isNew"):
            continue
        if carried_by_imports(clone.get("fragment") or ""):
            imports += 1
            continue
        new, old = sorted((place(clone["firstFile"]), place(clone["secondFile"])),
                          key=lines_from_the_branch, reverse=True)
        mine = lines_from_the_branch(new)
        if not mine:
            shrunk += 1
            continue
        if mine < min_share * (new[2] - new[1] + 1):
            below += 1
            continue
        renamed = " com nomes ou valores trocados" if clone.get("kind") == "renamed" else ""
        found.append(f"{new[0]}:{new[1]}-{new[2]} repete{renamed} {old[0]}:{old[1]}-{old[2]} "
                     f"({clone['lines']} linhas, {mine} da branch)")
    return found, shrunk, imports, below


def gate_duplication(ctx: Context) -> Result:
    """Nenhum bloco copiado que nao existia na branch de destino."""
    renamed = ctx.config.get("duplication_renamed", False)
    if not isinstance(renamed, bool):
        raise ConfigurationError(f"`duplication_renamed` em {CONFIG_FILE} deve ser true ou false.")
    min_share = min_new_share(ctx.config)
    report = ctx.tmp / "jscpd"
    cmd = npx([JSCPD], "jscpd", ctx.config["source"], "--baseline-from-ref", ctx.merge_base,
              "--fail-on-new-clones", "--reporters", "console,json", "--output", str(report),
              "--no-colors", "--no-tips")
    if ctx.config.get("duplication_format"):
        cmd += ["--format", ctx.config["duplication_format"]]
    if ctx.config.get("duplication_ignore"):
        cmd += ["--ignore", ctx.config["duplication_ignore"]]
    if renamed:  # a copia em que so mudaram os nomes ou os valores tambem conta
        cmd += ["--ignore-identifiers", "--ignore-literals"]
    proc = run(cmd)
    if proc.returncode == 0:
        return "PASSOU", []
    # So o que nasceu na branch. A saida do jscpd lista tambem os blocos antigos, e o fim
    # dela, que e o que cabe no detalhe, pode nao trazer nenhum dos novos.
    result = new_clones(ctx, report / "jscpd-report.json", min_share)
    if result is None or result == ([], 0, 0, 0):
        # sem relatorio, ou falha sem nenhum bloco novo: saida inesperada da ferramenta
        lines = [line for line in sanitize(proc.stdout + "\n" + proc.stderr).splitlines() if line.strip()]
        raise SetupError("jscpd falhou:\n" + "\n".join(lines[-25:]))
    clones, shrunk, imports, below = result
    if not clones:
        notes = []
        if shrunk:
            notes.append(f"so blocos antigos que a branch encolheu, sem linha nova ({shrunk})")
        if imports:
            notes.append(f"blocos so de import, que nao se reaproveitam ({imports})")
        if below:
            notes.append(f"blocos em que a branch escreveu menos de {min_share:.0%} das linhas ({below})")
        return "PASSOU", ["; ".join(notes)]
    rest = [f"... e mais {len(clones) - 25} bloco(s)."] if len(clones) > 25 else []
    detail = [*clones[:25], *rest]
    accepted_by = os.environ.get(ACCEPTED_DUPLICATION_ENV, "").strip()
    if accepted_by:
        return "AVISO", [*detail, f"aceito na revisao por {accepted_by} (rotulo "
                                  f"`{ACCEPTED_DUPLICATION_LABEL}` e aprovacao neste commit)"]
    return "FALHOU", detail


def python_function_names(code: str) -> dict[int, str]:
    """Nomes qualificados das funções Python por linha de declaração."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return {}
    names = {}
    pending = [(tree, "")]
    while pending:
        node, scope = pending.pop()
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            scope += node.name
            if not isinstance(node, ast.ClassDef):
                names[node.lineno] = scope
            scope += "."
        pending.extend((child, scope) for child in ast.iter_child_nodes(node))
    return names


def complexities(path: str, code: str) -> dict[tuple[str, int], int] | None:
    """Mantém uma medida por declaração, inclusive quando o leitor repete nomes."""
    import lizard

    if lizard.get_reader_for(path) is None:
        return None
    qualified = python_function_names(code) if path.endswith(".py") else {}
    result: dict[tuple[str, int], int] = {}
    occurrences: dict[str, int] = {}
    for function in lizard.analyze_file.analyze_source_code(path, code).function_list:
        name = qualified.get(function.start_line, function.name)
        occurrences[name] = occurrences.get(name, 0) + 1
        result[name, occurrences[name]] = function.cyclomatic_complexity
    return result


def gate_complexity(ctx: Context) -> Result:
    """Funcao acima do limite nao pode nascer nem piorar. Abaixo dele, cresce a vontade."""
    limit = ctx.config["complexity_limit"]
    problems = []
    changes = git("diff", "--name-status", "-z", "--diff-filter=R", "-M", ctx.merge_base)
    fields = changes.rstrip("\0").split("\0") if changes else []
    origins = {new: old for _, old, new in zip(fields[::3], fields[1::3], fields[2::3])}
    for path in sorted(f for f in ctx.changed if ctx.in_source(f) and (ctx.root / f).is_file()):
        head = complexities(path, (ctx.root / path).read_text(encoding="utf-8", errors="replace"))
        if head is None:
            continue
        base = complexities(path, file_at(ctx.merge_base, origins.get(path, path)) or "") or {}
        for identity, value in sorted(head.items()):
            name, _ = identity
            if value <= limit:
                continue
            if identity not in base:
                problems.append(f"{path}: {name} nasceu com complexidade {value} (limite {limit})")
            elif value > base[identity]:
                problems.append(f"{path}: {name} piorou de {base[identity]} para {value} (limite {limit})")
    return ("FALHOU", problems) if problems else ("PASSOU", [])


def gate_dependencies(ctx: Context) -> Result:
    """Avisa quando o PR mexe nas dependencias. Quem bloqueia e o revisor obrigatorio."""
    patterns = ctx.config["manifests"]
    manifests = {repo_path(path, ctx.root) for pattern in patterns
                 for path in ctx.root.glob(pattern) if path.is_file()}
    deleted = git("diff", "--name-only", "-z", "--no-renames", "--diff-filter=D", ctx.merge_base,
                  "--", *(f":(glob){pattern}" for pattern in patterns)) if patterns else ""
    head = {path: (ctx.root / path).read_text(encoding="utf-8", errors="replace") for path in sorted(manifests)}
    base = {path: text for path in sorted(manifests | set(filter(None, deleted.split("\0"))))
            if (text := file_at(ctx.merge_base, path)) is not None}
    changed = sorted(path for path in head.keys() | base.keys() if head.get(path) != base.get(path))
    if not changed:
        return "PASSOU", []

    approval = "Exige aprovacao do revisor obrigatorio dos arquivos de dependencia."
    detail = [f"arquivos de dependencia alterados: {', '.join(changed)}."]
    names = getattr(ctx.profile, "dependency_names", None)
    if names:
        added = sorted(names(head) - names(base))
        if added:
            detail.append(f"dependencia nova: {', '.join(added)}.")
    else:
        for path in changed:
            before = {line.strip() for line in base.get(path, "").splitlines()}
            new = [line.strip() for line in head.get(path, "").splitlines()
                   if line.strip() and line.strip() not in before]
            detail.extend(f"{path}: + {line}" for line in new[:10])
    return "AVISO", [*detail, approval]


GATES = [
    ("testes", gate_tests),
    ("duplicacao", gate_duplication),
    ("complexidade", gate_complexity),
    ("dependencias", gate_dependencies),
]
