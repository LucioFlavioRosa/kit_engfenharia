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
# Limite apenas a descoberta. O tempo de instalação é controlado separadamente.
probe() {
    "$1" -I -X utf8 "$base/workstation/bootstrap.py" --check-runtime "$2" </dev/null >/dev/null 2>&1 &
    candidate=$!
    (
        trap 'test -z "${timer:-}" || kill "$timer" 2>/dev/null || :; exit 0' TERM
        sleep 5 &
        timer=$!
        wait "$timer" || exit 0
        kill -KILL "$candidate" 2>/dev/null || :
    ) &
    watchdog=$!
    code=0
    wait "$candidate" 2>/dev/null || code=$?
    kill "$watchdog" 2>/dev/null || :
    wait "$watchdog" 2>/dev/null || :
    case "$code" in
        0) return 0 ;;
        11) printf '%s\n' 'KIT_PACKAGE_INVALID Confira a integridade do pacote aprovado.' >&2; exit 2 ;;
        137) timed_out=1; printf '%s\n' 'KIT_RUNTIME_TIMEOUT O Python não respondeu em 5 s. Verificando alternativas locais.' >&2 ;;
    esac
    return 1
}
find_python() {
    timed_out=0
    versions="$required"
    if [ "$required" = any ]; then
        versions="3.12 3.11"
        if [ ! -f "$base/plataformas.json" ]; then versions="$versions any"; fi
    fi
    for version in $versions; do
        if [ "$version" = any ]; then candidates="python3 python3.13"; else candidates="python$version python3"; fi
        for python in $candidates; do
            if command -v "$python" >/dev/null 2>&1 && probe "$python" "$version"; then
                exec "$python" -I -X utf8 "$base/workstation/bootstrap.py" "$@"
            fi
        done
    done
    if [ "$timed_out" = 1 ]; then exit 2; fi
}
find_python "$@"
for option in "$@"; do
    case "$option" in --dry-run|rollback|uninstall|--action=rollback|--action=uninstall) assist=0 ;; esac
done
if [ "$assist" -eq 1 ]; then
    if command -v uv >/dev/null 2>&1; then
        uv python install "$preferred"
        python=$(uv python find "$preferred")
        if probe "$python" "$required"; then exec "$python" -I -X utf8 "$base/workstation/bootstrap.py" "$@"; fi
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
    printf '%s\n' 'KIT_RUNTIME_MISSING Procure Python 3.12 ou 3.11 de 64 bits com venv ou solicite autorização para instalar.' >&2
    exit 2
fi
if [ "$required" != any ]; then
    printf 'KIT_RUNTIME_MISSING O pacote requer Python %s com venv. Confira a versão aprovada.\n' "$required" >&2
    exit 2
fi
printf '%s\n' 'KIT_RUNTIME_MISSING Procure um Python 3.11+ com venv ou solicite autorização para instalar.' >&2
exit 2
