#!/bin/sh
# ColorsChat 8-Ball. Run from an extracted folder, without sudo.
set -eu
if [ "$#" -gt 1 ] || { [ "$#" -eq 1 ] && [ "$1" != "--check" ]; }; then
    echo 'Usage: sh install-chromebook-arm64.sh [--check]' >&2
    exit 2
fi
case "$0" in
    /*) script=$0 ;;
    *)  script=$PWD/$0 ;;
esac
tool=${script%/*}/contact8.py
if [ ! -f "$tool" ]; then
    echo 'Extract the complete 8-Ball ZIP. Keep contact8.py beside this installer.' >&2
    exit 1
fi
for py in python3 python3.15 python3.14 python3.13 python3.12 python3.11 python3.10 python; do
    if command -v "$py" >/dev/null 2>&1 &&
       "$py" -I -B -c 'import sqlite3, sys; sys.exit(sys.version_info < (3, 10))' >/dev/null 2>&1; then
        exec "$py" -I -B "$tool" install chromebook-arm64 "$@"
    fi
done
echo '8-Ball needs Python 3.10 or newer with SQLite. See https://www.python.org/downloads/' >&2
exit 1
