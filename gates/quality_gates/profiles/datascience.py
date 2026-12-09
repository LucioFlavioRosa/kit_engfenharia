"""Modulo de ciencia de dados: tudo do modulo Python, mais tres gates proprios.

    notebooks  notebook sem resultado salvo e sem funcao ou classe nova
    arquivos   nada de arquivo de dados, de modelo ou grande demais dentro do git
    modelo     a metrica do modelo nao pode piorar em relacao a referencia

Os gates de Python so alcancam o que esta em arquivo .py. Estes tres cobrem o que e
proprio de um projeto de dados e que nenhuma ferramenta de codigo enxerga.
"""
from __future__ import annotations

import ast
import fnmatch
import json
import math
import re
import subprocess
import sys

from ..common import CONFIG_FILE, ConfigurationError, Context, Result, SetupError, file_at, git, quote, report_stamp, report_target, run
from ..redaction import sanitize
from . import python

NAME = "datascience"

DEFAULTS = {
    **python.DEFAULTS,
    # Notebooks que podem guardar o resultado das celulas (um relatorio, por exemplo).
    "notebook_outputs_allowed": [],
    # Tamanho maximo, em KB, de um arquivo que o PR cria ou altera.
    "max_file_kb": 1024,
    # Extensoes de dados e de modelos: nao entram no git...
    "data_extensions": [
        ".csv", ".tsv", ".parquet", ".feather", ".xlsx", ".xls", ".pkl", ".pickle", ".joblib",
        ".h5", ".hdf5", ".npy", ".npz", ".pt", ".pth", ".onnx", ".ckpt", ".safetensors", ".sav",
        ".db", ".sqlite",
    ],
    # ...a nao ser nestas pastas: amostra pequena usada pelos testes.
    "data_allowed": ["tests/**"],
    # Gate do modelo: so roda se `model_command` for declarado.
    "model_higher_is_better": [],
    "model_lower_is_better": [],
    "model_tolerance": 0.0,
}

HINTS = {
    **python.HINTS,
    "notebooks": "Limpe os resultados antes de commitar (jupyter nbconvert --clear-output "
                 "--inplace <arquivo>). Leve funcao e classe para um arquivo .py do pacote e "
                 "importe no notebook: so la os testes e os outros gates alcancam.",
    "arquivos": "Tire o arquivo do git. Dados e modelos ficam fora do repositorio (armazenamento "
                "de objetos, DVC ou Git LFS) e o codigo guarda so o caminho. Amostra pequena "
                "para teste vai na pasta de testes.",
    "modelo": "Descubra o que derrubou a metrica e corrija. Se a piora e aceita, quem decide e o "
              "revisor obrigatorio do arquivo de referencia. Nao troque o conjunto de validacao "
              "nem a metrica para passar.",
}

dependency_names = python.dependency_names


def _matches(path: str, patterns: list[str]) -> bool:
    return any(fnmatch.fnmatchcase(path, pattern) for pattern in patterns)


# --- notebooks ---

def _code_cells(text: str) -> list[tuple[str, bool]] | None:
    """Celulas de codigo do notebook: (codigo, tem resultado salvo). None se nao for JSON."""
    try:
        notebook = json.loads(text)
    except json.JSONDecodeError:
        return None
    if not isinstance(notebook, dict):
        return None
    cells = []
    for cell in notebook.get("cells", []):
        if cell.get("cell_type") == "code":
            source = cell.get("source", "")
            cells.append(("".join(source) if isinstance(source, list) else source,
                          bool(cell.get("outputs"))))
    return cells


def _definitions(cells: list[tuple[str, bool]]) -> set[str]:
    """Nomes das funcoes e classes definidas no notebook."""
    names: set[str] = set()
    for source, _ in cells:
        # comandos do Jupyter (%matplotlib, !pip) nao sao Python
        code = "\n".join("" if line.lstrip().startswith(("%", "!")) else line
                         for line in source.splitlines())
        try:
            tree = ast.parse(code)
        except SyntaxError:
            names.update(re.findall(r"^\s*(?:async\s+def|def|class)\s+(\w+)", code, re.M))
            continue
        names.update(node.name for node in ast.walk(tree)
                     if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef))
    return names


def gate_notebooks(ctx: Context) -> Result:
    """Notebook que o PR criou ou alterou: sem resultado salvo e sem funcao ou classe nova."""
    notebooks = sorted(path for path in ctx.changed
                       if path.endswith(".ipynb") and (ctx.root / path).is_file())
    problems = []
    for path in notebooks:
        cells = _code_cells((ctx.root / path).read_text(encoding="utf-8", errors="replace"))
        if cells is None:
            problems.append(f"{path}: nao e um notebook valido")
            continue
        saved = sum(1 for _, has_output in cells if has_output)
        if saved and not _matches(path, ctx.config["notebook_outputs_allowed"]):
            problems.append(f"{path}: {saved} celula(s) com resultado salvo")
        # o que ja estava no notebook antes do PR nao e cobrado
        before = _code_cells(file_at(ctx.merge_base, path) or "") or []
        new = sorted(_definitions(cells) - _definitions(before))
        if new:
            problems.append(f"{path}: funcao ou classe nova no notebook: {', '.join(new)}")
    if problems:
        return "FALHOU", problems
    return "PASSOU", [f"{len(notebooks)} notebook(s) conferido(s)"] if notebooks else []


# --- arquivos ---

def gate_files(ctx: Context) -> Result:
    """Arquivo que o PR criou ou alterou: nem dado, nem modelo, nem grande demais."""
    limit = ctx.config["max_file_kb"]
    extensions = {extension.lower() for extension in ctx.config["data_extensions"]}
    problems = []
    for path in sorted(ctx.changed):
        file = ctx.root / path
        if not file.is_file():
            continue
        size = file.stat().st_size / 1024
        suffix = file.suffix.lower()
        if suffix in extensions and not _matches(path, ctx.config["data_allowed"]):
            problem = f"{path}: arquivo de dados ou de modelo ({suffix}) dentro do git"
        elif size > limit:
            problem = f"{path}: {size:.0f} KB, acima do limite de {limit} KB"
        else:
            continue
        # arquivo no Git LFS nao pesa no repositorio: o git guarda so o ponteiro
        if not run(["git", "check-attr", "filter", "--", path]).stdout.strip().endswith(": lfs"):
            problems.append(problem)
    return ("FALHOU", problems) if problems else ("PASSOU", [])


# --- modelo ---

def _metrics(text: str, where: str) -> dict[str, float]:
    """Le um JSON plano {"metrica": numero}."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise SetupError(f"{where} nao e um JSON valido: {exc}") from exc
    if not isinstance(data, dict):
        raise SetupError(f'{where} deve ser um objeto JSON como {{"auc": 0.91}}.')
    metrics = {}
    for name, value in data.items():
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            continue
        try:
            number = float(value)
        except OverflowError as exc:
            raise SetupError(f"{where}: a metrica '{name}' deve ser finita.") from exc
        if not math.isfinite(number):
            raise SetupError(f"{where}: a metrica '{name}' deve ser finita.")
        metrics[name] = number
    return metrics


def _worse(value: float, reference: float, higher_is_better: bool, tolerance: float) -> bool:
    slack = abs(reference) * tolerance
    return value < reference - slack if higher_is_better else value > reference + slack


def gate_model(ctx: Context) -> Result:
    """Avalia o modelo com o comando do projeto e compara com a referencia versionada."""
    command = ctx.config.get("model_command")
    if not command:
        return "DESLIGADO", [f"sem `model_command` em {CONFIG_FILE}: a metrica do modelo nao e conferida."]
    higher = ctx.config["model_higher_is_better"]
    lower = ctx.config["model_lower_is_better"]
    if set(higher).intersection(lower):
        raise SetupError("cada metrica do modelo deve ter uma unica direcao.")
    directions = {**dict.fromkeys(higher, True), **dict.fromkeys(lower, False)}
    tolerance = ctx.config["model_tolerance"]
    if (isinstance(tolerance, bool) or not isinstance(tolerance, (int, float))
            or not 0 <= tolerance <= sys.float_info.max):
        raise SetupError("`model_tolerance` deve ser um numero finito e nao negativo.")
    baseline = ctx.config.get("model_baseline")
    if not baseline or not directions:
        raise ConfigurationError(f"o gate do modelo precisa, em {CONFIG_FILE}, de `model_baseline` (arquivo de "
                         "referencia) e de ao menos uma metrica em `model_higher_is_better` ou "
                         "`model_lower_is_better`.")
    paths = ctx.config.get("model_paths") or []
    if paths:
        deleted = git("diff", "--name-only", "-z", "--no-renames", "--diff-filter=D", ctx.merge_base)
        affected = ctx.changed | set(filter(None, deleted.split("\0")))
        if baseline not in affected and not any(_matches(path, paths) for path in affected):
            return "PULADO", ["nenhum arquivo do modelo mudou: a avaliacao nao rodou."]

    report = report_target(ctx, "model_report", command, "model-metrics.json")
    previous = report_stamp(report)
    command = command.replace("{python}", quote(sys.executable)).replace("{model_report}", quote(str(report)))
    proc = subprocess.run(command, shell=True, encoding="utf-8", errors="replace", capture_output=True)
    if proc.returncode != 0:
        return "FALHOU", ["a avaliacao do modelo falhou:",
                          *sanitize(proc.stdout + "\n" + proc.stderr).strip().splitlines()[-15:]]
    if not report.is_file() or report_stamp(report) == previous:
        return "FALHOU", [f"a avaliacao nao gravou as metricas em {report}."]
    measured = _metrics(report.read_text(encoding="utf-8"), "o arquivo de metricas")

    if not (ctx.root / baseline).is_file():
        values = json.dumps({name: measured.get(name) for name in directions})
        return "FALHOU", [f"referencia nao encontrada em {baseline}. Crie o arquivo com o que foi "
                          f"medido agora: {values}"]
    reference = _metrics((ctx.root / baseline).read_text(encoding="utf-8"), baseline)
    missing = [name for name in directions if name not in measured or name not in reference]
    if missing:
        return "FALHOU", [f"metrica sem valor na avaliacao ou na referencia: {', '.join(missing)}"]

    lines, worse, better = [], [], []
    for name, higher in directions.items():
        sense = "maior e melhor" if higher else "menor e melhor"
        lines.append(f"{name}: {measured[name]:g} (referencia {reference[name]:g}, {sense})")
        if _worse(measured[name], reference[name], higher, tolerance):
            worse.append(name)
        elif _worse(reference[name], measured[name], higher, tolerance):
            better.append(name)
    if worse:
        return "FALHOU", [f"a metrica piorou: {', '.join(worse)}", *lines]

    # O PR pode ter baixado a propria referencia. Nao bloqueia: fica visivel, e quem
    # aprova e o revisor obrigatorio do arquivo.
    base = _metrics(file_at(ctx.merge_base, baseline) or "{}", f"{baseline} na base")
    loosened = [f"{name} de {base[name]:g} para {reference[name]:g}" for name, higher in directions.items()
                if name in base and _worse(reference[name], base[name], higher, 0)]
    if loosened:
        return "AVISO", [f"a referencia foi afrouxada neste PR: {'; '.join(loosened)}", *lines]
    if better:
        lines.append(f"melhorou: {', '.join(better)}. Atualize {baseline} para travar o ganho.")
    return "PASSOU", lines


GATES = [
    *python.GATES,
    ("notebooks", gate_notebooks),
    ("arquivos", gate_files),
    ("modelo", gate_model),
]
