"""Conteúdo compartilhado entre a árvore de desenvolvimento, o wheel e o sdist."""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SKILLS = ("kit/entrega", "kit/rodada", "mattpocock/tdd", "mattpocock/code-review")
EXAMPLES = ("github-workflow.yml", "azure-pipelines.yml")
CASES = (
    "cases",
    "filter_cases",
    "logic_specialist_cases",
    "specialist_cases",
    "v2_cases",
    "v2/development",
    "v2/regression",
    "v2/holdout",
)


def original():
    skills = ROOT / "skills"
    files = {}
    for folder in SKILLS:
        _owner, name = folder.split("/")
        base = skills / folder
        if not (base / "SKILL.md").is_file():
            raise FileNotFoundError(f"Skill ausente no pacote de origem: {folder}")
        for p in sorted(base.rglob("*")):
            if (
                p.suffix in (".md", ".toml", ".py", ".yaml")
                and p.is_file()
                and not p.is_symlink()
            ):
                files[name + "/" + p.relative_to(base).as_posix()] = p.read_text(
                    encoding="utf-8"
                )
    for name in ("LICENSE", "ORIGEM.md"):
        files["_mattpocock/" + name] = (skills / "mattpocock" / name).read_text(
            encoding="utf-8"
        )
    templates = {
        n: (ROOT / "examples" / n).read_text(encoding="utf-8") for n in EXAMPLES
    }
    return {"skills": files, "templates": templates}


def assets():
    packaged = HERE / "managed.json"
    if packaged.is_file():
        return json.loads(packaged.read_text(encoding="utf-8"))
    return original()


def bundle():
    """Compartilha as fontes sem manter uma cópia versionada na árvore do kit."""
    yield (
        "managed.json",
        json.dumps(assets(), ensure_ascii=False, sort_keys=True).encode(),
    )
    for source in ("v2/compare.py", "specialists/metrics.py", "specialists/paired.py"):
        name = "_evals/" + source.split("/")[1]
        src = (
            HERE / name if (HERE / "managed.json").exists() else ROOT / "evals" / source
        )
        yield name, src.read_bytes()
    for case in CASES:
        name = "benchmarks/" + case + ".json"
        src = HERE / name if (HERE / "managed.json").exists() else ROOT / name
        yield name, src.read_bytes()
