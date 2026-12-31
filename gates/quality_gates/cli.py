"""Gates de qualidade: o mesmo comando roda no GitHub Actions, no Azure Pipelines
e na maquina de quem desenvolve (pessoa ou agente).

Uso:  quality-gates [--base origin/main] [--skip GATES]
      quality-gates --install-hook [--skip GATES] | --remove-hook

Compara o estado atual com o ponto em que a branch saiu da base e aplica os gates do
nucleo (qualquer linguagem) mais os do modulo de linguagem declarado em
quality-gates.toml, se houver.

Sai com 0 se tudo passou, 1 se algum gate falhou, 2 se o ambiente esta incompleto.
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
import tempfile
import time
import shutil

from . import suite_evidence
from .executables import front_compatible, probe
import tomllib
import traceback
from pathlib import Path
from types import ModuleType

from . import VERSION, core, hook, profiles
from .checks import CHECK_NAMES, configured_checks
from .common import (
    CONFIG_FILE,
    ConfigurationError,
    Context,
    SetupError,
    changed_files,
    git,
    resolve_base,
    show_real_paths_in_git,
)
from .policy import policy_changes
from .redaction import sanitize
from .report import Report

LOGGER = logging.getLogger(__name__)

# Ordem em que os gates aparecem no resultado. Gates fora da lista vao para o fim.
ORDER = ["lint", "docstring", "testes", "arquitetura", "duplicacao", "complexidade", "sem-uso",
         "notebooks", "arquivos", "modelo", "dependencias", *CHECK_NAMES]


def load_config(root: Path) -> tuple[dict, ModuleType | None]:
    """Padroes do nucleo < padroes do modulo de linguagem < quality-gates.toml do projeto."""
    path = root / CONFIG_FILE
    if not path.exists():
        raise ConfigurationError(f"{CONFIG_FILE} nao encontrado na raiz do repositorio. "
                         "Modelo em examples/ no kit.")
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        raise ConfigurationError(f"{CONFIG_FILE} invalido: {exc}") from exc
    name = data.get("profile", "")
    if not isinstance(name, str):
        raise ConfigurationError(f"`profile` em {CONFIG_FILE} deve ser texto.")
    profile = profiles.load(name) if name else None
    config = {**core.DEFAULTS, **(profile.DEFAULTS if profile else {}), **data}
    if not isinstance(config.get("source"), str) or not config["source"].strip():
        raise ConfigurationError(f"declare `source` em {CONFIG_FILE}: a pasta do codigo de producao.")
    policy_paths = config.get("policy_paths", [])
    if not isinstance(policy_paths, list) or any(not isinstance(path, str) or not path for path in policy_paths):
        raise ConfigurationError("`policy_paths` deve ser uma lista de padroes nao vazios.")
    return config, profile


def assemble_gates(config: dict, profile: ModuleType | None) -> list:
    """Gates do nucleo, do modulo de linguagem e os checks do projeto, na ordem do resultado."""
    gates = core.GATES + (profile.GATES if profile else []) + configured_checks(config)
    gates.sort(key=lambda gate: ORDER.index(gate[0]) if gate[0] in ORDER else len(ORDER))
    return gates


def parse_skip(value: str | None) -> list[str]:
    return [name.strip() for name in (value or "").split(",") if name.strip()]


def check_skip_names(skip: list[str], gates: list) -> None:
    """Nome errado em --skip nao pode virar gate ignorado em silencio."""
    known = [name for name, _ in gates]
    unknown = [name for name in skip if name not in known]
    if unknown:
        raise ConfigurationError(f"--skip: gate desconhecido: {', '.join(unknown)}. "
                                 f"Disponiveis: {', '.join(known)}.")


def publish(report: Report) -> None:
    """Resumo na pagina do pipeline e anotacoes de erro (GitHub ou Azure)."""
    rows = ["| Gate | Resultado |", "|---|---|"]
    rows.extend(f"| {check['gate']} | {check['status']} |" for check in report.checks.values())
    lines = ["### Gates de qualidade", "", *rows, ""]
    if report.error:
        lines += [f"Execução interrompida ({report.error['kind']}). Consulte o relatório e o log.", ""]
    if report.policy_changes:
        lines += ["Alterações na política dos gates requerem revisão dos responsáveis.", ""]
    markdown = "\n".join(lines)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write(markdown + "\n")
    if os.environ.get("TF_BUILD"):
        # fora do diretorio temporario do script: o agente do Azure le o arquivo depois
        summary = Path(os.environ.get("AGENT_TEMPDIRECTORY", tempfile.gettempdir())) / "gates.md"
        summary.write_text(markdown, encoding="utf-8")
        print(f"##vso[task.uploadsummary]{summary}")
    for result in report.checks.values():
        if result["status"] == "FALHOU":
            name = result["gate"]
            hint = result.get("hint", "veja o detalhe no log")
            if os.environ.get("GITHUB_ACTIONS"):
                print(f"::error title=Gate {name}::{hint}")
            if os.environ.get("TF_BUILD"):
                print(f"##vso[task.logissue type=error]Gate {name}: {hint}")


def run_checks(base: str | None, report: Report, skip: list[str] | None = None, *, station=None) -> int:
    show_real_paths_in_git()
    root = Path(git("rev-parse", "--show-toplevel").strip())
    os.chdir(root)
    report.commit = git("rev-parse", "HEAD").strip()
    report.worktree_dirty = bool(git("status", "--porcelain", "-z"))
    config, profile = load_config(root)
    report.profile = profile.NAME if profile else None
    merge_base = resolve_base(base)
    report.base = merge_base
    changed = changed_files(merge_base)

    gates = assemble_gates(config, profile)
    skip = skip or []
    check_skip_names(skip, gates)
    proof = suite_evidence.policy(config, station)
    if proof is not None and "testes" in skip:
        raise ConfigurationError("A política de evidências não permite --skip testes.")
    report.skipped = skip
    hints = {**core.HINTS, **(profile.HINTS if profile else {})}
    module = report.profile or "nenhum (so o nucleo)"
    print(f"gates {VERSION} | modulo {module} | base {merge_base[:10]} | "
          f"{len(changed)} arquivo(s) alterado(s)\n")

    for name, _ in gates:
        report.record(name, "NAO_EXECUTADO", [])
    with tempfile.TemporaryDirectory() as tmp_name:
        ctx = Context(root=root, config=config, profile=profile, merge_base=merge_base,
                      changed=changed, tmp=Path(tmp_name))
        report.policy_changes = [sanitize(path) for path in policy_changes(ctx)]
        if report.policy_changes:
            print("[AVISO] politica dos gates: solicite revisao dos responsaveis")
            for path in report.policy_changes:
                print(f"    {path}")

        for name, gate in gates:
            report.active_gate = name
            start = time.monotonic()
            if name == "testes" and proof is not None:
                observed = {}
                if station is not None and report.profile == "typescript" and not (
                    (node := shutil.which("node")) and front_compatible(probe(node, "--version"))
                ):
                    status, detail = "FALHOU", ["Node incompatível no ambiente que executa o front."]
                else:
                    status, detail = suite_evidence.run_suite(ctx, gate, proof, observed)
                report.tests = observed.get("tests")
            else:
                status, detail = ("PULADO", ["ignorado por --skip"]) if name in skip else gate(ctx)
            hint = hints.get(name) if status == "FALHOU" else None
            result = report.record(name, status, detail, hint)
            if station is not None:
                result["seconds"] = round(time.monotonic() - start, 3)
            report.active_gate = None
            print(f"[{status}] {name}")
            for line in result["evidence"]:
                print(f"    {line}")
            if "hint" in result:
                print(f"    Como corrigir: {result['hint']}")

    failed = [name for name, result in report.checks.items() if result["status"] == "FALHOU"]
    outcome = "FALHOU em " + ", ".join(failed) if failed else "nenhum gate bloqueou"
    print(f"\nResultado: {outcome}" + (f" (pulados por --skip: {', '.join(skip)})" if skip else ""))
    return 1 if failed else 0


def manage_hook(args: argparse.Namespace) -> int:
    """Instala ou remove o pre-push; sem rodar os gates."""
    try:
        show_real_paths_in_git()
        root = Path(git("rev-parse", "--show-toplevel").strip())
        os.chdir(root)
        if args.remove_hook:
            removed = hook.remove(root)
            print(f"Hook removido: {removed}" if removed else "Nenhum hook do kit para remover.")
            return 0
        skip = parse_skip(args.skip) if args.skip is not None else list(hook.DEFAULT_SKIP)
        config, profile = load_config(root)
        check_skip_names(skip, assemble_gates(config, profile))
        installed = hook.install(root, skip)
    except (SetupError, OSError) as exc:
        print(f"Ambiente incompleto: {sanitize(str(exc))}", file=sys.stderr)
        return 2
    left_out = f"; deixa de fora: {', '.join(skip)}" if skip else ""
    print(f"Hook instalado: {installed}\nRoda `quality-gates` antes de cada push de branch{left_out}.")
    return 0


def tolerate_console() -> None:
    """Use UTF-8 inclusive com saída redirecionada em contas com acentos."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def main(*, station=None) -> int:
    tolerate_console()
    from .adoption.commands import ACTIONS, dispatch
    if sys.argv[1:2] and sys.argv[1] in ACTIONS:
        return dispatch(sys.argv[1], sys.argv[2:])
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0],
        epilog="Comandos adicionais: " + ", ".join(ACTIONS) + ". Use quality-gates COMANDO --help.")
    parser.add_argument("--base", help="ref da branch de destino (padrao: detecta no CI, senao origin/main)")
    parser.add_argument("--report-json", type=Path, metavar="ARQUIVO", help="grava os resultados em JSON")
    parser.add_argument("--skip", metavar="GATES",
                        help="gates que nao rodam, separados por virgula (ex.: testes). "
                             "Com --install-hook, os que o hook deixa de fora (padrao: testes)")
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--install-hook", action="store_true",
                         help="instala o hook de pre-push que roda os gates antes de cada push de branch")
    actions.add_argument("--remove-hook", action="store_true", help="remove o hook instalado por --install-hook")
    args = parser.parse_args()
    if args.install_hook or args.remove_hook:
        return manage_hook(args)
    path = args.report_json.absolute() if args.report_json else None

    report = Report()
    try:
        code = run_checks(args.base, report, parse_skip(args.skip), station=station)
    except (SetupError, OSError) as exc:
        kind = "configuracao" if isinstance(exc, ConfigurationError) else "ambiente"
        message = report.record_error(kind, str(exc))
        print(f"Ambiente incompleto: {message}", file=sys.stderr)
        code = 2
    except Exception as exc:  # noqa: BLE001 — limite do CLI, publica evidência sanitizada
        report.record_error("interno", str(exc))
        code = 2
        LOGGER.error("Falha interna ao executar os gates\n%s", sanitize(traceback.format_exc()))

    try:
        if path:
            report.write(path, code)
        publish(report)
    except OSError as exc:
        print(f"Falha ao publicar os resultados: {sanitize(str(exc))}", file=sys.stderr)
        return 2
    return code


def cli() -> None:
    sys.exit(main())


if __name__ == "__main__":
    cli()
