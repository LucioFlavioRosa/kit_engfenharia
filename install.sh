#!/bin/sh
# Execute a partir de um pacote verificado. O instalador nunca usa sudo.
set -eu
base=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
required=any
if [ -f "$base/python-version.txt" ]; then
    required=$(cat "$base/python-version.txt")
    case "$required" in
        3.1[1-9]|3.[2-9][0-9]) ;;
        *) printf '%s\n' 'Versão de Python do pacote inválida.' >&2; exit 2 ;;
    esac
fi
preferred=3.12
if [ "$required" != any ]; then preferred=$required; fi
assist=0
if [ "${1:-}" = "--dependencies" ]; then assist=1; shift; fi
find_python() {
    for python in "python$preferred" python3 python3.13 python3.11; do
        if command -v "$python" >/dev/null 2>&1 && "$python" -I -c 'import sys,venv; v=sys.version_info; sys.exit(not (v >= (3,11) and sys.argv[1] in ("any", f"{v.major}.{v.minor}")))' "$required" >/dev/null 2>&1; then
            if [ -f "$base/plataformas.json" ] && ! "$python" -I "$base/workstation/bootstrap.py" --check-runtime; then
                continue
            fi
            exec "$python" -I "$base/workstation/bootstrap.py" "$@"
        fi
    done
}
find_python "$@"
for option in "$@"; do
    if [ "$option" = "--dry-run" ]; then assist=0; fi
done
if [ "$assist" -eq 1 ]; then
    if command -v uv >/dev/null 2>&1; then
        uv python install "$preferred"
        exec "$(uv python find "$preferred")" -I "$base/workstation/bootstrap.py" "$@"
    elif command -v brew >/dev/null 2>&1; then
        brew install "python@$preferred"
        find_python "$@"
    elif command -v apt-get >/dev/null 2>&1; then
        if [ "$required" = any ]; then
            apt-get install python3 python3-venv
        else
            apt-get install "python$required" "python$required-venv"
        fi
        find_python "$@"
    fi
fi
if [ -f "$base/plataformas.json" ]; then
    printf '%s\n' 'Selecione Python 3.12 ou 3.11 de 64 bits com venv compatível com o pacote.' >&2
    exit 2
fi
if [ "$required" != any ]; then
    printf 'O pacote requer Python %s com venv no PATH. Selecione essa versão ou use um ZIP compatível.\n' "$required" >&2
    exit 2
fi
printf '%s\n' 'É preciso Python 3.11+ com venv. Use --dependencies como primeiro argumento para autorizar a instalação pelo gerenciador disponível.' >&2
exit 2
