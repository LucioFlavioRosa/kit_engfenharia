"""Arquivos que mudam a política dos gates e exigem revisão dos responsáveis."""
from __future__ import annotations

import fnmatch
import tomllib

from .common import CONFIG_FILE, Context, file_at, git

POLICY_NAMES = (
    CONFIG_FILE, ".quality-kit.json", ".mcp.json", "azure-pipelines.yml", "azure-pipelines.yaml", "pyproject.toml",
    "requirements*.txt", "package.json", "package-lock.json", "npm-shrinkwrap.json",
    "pnpm-lock.yaml", "yarn.lock", "bun.lock*", "uv.lock", "poetry.lock", "Pipfile.lock",
    "biome.json*", ".dependency-cruiser*", ".importlinter", "knip.json*", "knip.config.*",
    "ruff.toml", ".ruff.toml", "vulture_whitelist.py", "tsconfig*.json",
    ".gitleaks.toml", ".gitleaksignore", "osv-scanner.toml",
)


def policy_changes(ctx: Context) -> list[str]:
    # Inclui o caminho removido de um rename e usa NUL para preservar nomes reais.
    tracked = git("diff", "--name-only", "--no-renames", "-z", ctx.merge_base, "--")
    untracked = git("ls-files", "--others", "--exclude-standard", "-z")
    changed = set(filter(None, (tracked + untracked).split("\0")))

    try:
        old = tomllib.loads(file_at(ctx.merge_base, CONFIG_FILE) or "")
    except tomllib.TOMLDecodeError:
        old = {}
    protected = {".codex/config.toml", ".github/CODEOWNERS", "CODEOWNERS", "docs/CODEOWNERS",
                 ".gitattributes", "metricas/referencia.json"}
    extra_patterns = []
    for config in (ctx.config, old):
        paths = config.get("policy_paths", [])
        if isinstance(paths, list):
            extra_patterns.extend(path for path in paths if isinstance(path, str))
        baseline = config.get("model_baseline")
        if isinstance(baseline, str):
            protected.add(baseline.removeprefix("./"))
    return sorted(path for path in changed
                  if path in protected or path.startswith(".github/")
                  or any(fnmatch.fnmatchcase(path, pattern) for pattern in extra_patterns)
                  or any(fnmatch.fnmatchcase(path.rsplit("/", 1)[-1], pattern)
                         for pattern in POLICY_NAMES))
