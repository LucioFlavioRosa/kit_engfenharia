#!/bin/sh
# Execute a partir de um pacote verificado. O instalador nunca usa sudo.
set -eu
base=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
assist=0
if [ "${1:-}" = "--dependencies" ]; then assist=1; shift; fi
find_python() {
    for python in python3.12 python3.13 python3.11 python3; do
        if command -v "$python" >/dev/null 2>&1 && "$python" -I -c 'import sys,venv; assert sys.version_info >= (3,11)' >/dev/null 2>&1; then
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
        uv python install 3.12
        exec "$(uv python find 3.12)" -I "$base/workstation/bootstrap.py" "$@"
    elif command -v brew >/dev/null 2>&1; then
        brew install python@3.12
        find_python "$@"
    elif command -v apt-get >/dev/null 2>&1; then
        apt-get install python3 python3-venv
        find_python "$@"
    fi
fi
printf '%s\n' 'É preciso Python 3.11+ com venv. Use --dependencies como primeiro argumento para autorizar a instalação pelo gerenciador disponível.' >&2
exit 2
