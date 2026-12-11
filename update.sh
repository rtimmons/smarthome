#!/bin/sh
# Operator entry point. --check and --session are read-only.
set -eu
umask 077
cd "$(dirname "$0")"
python="${PYENV_ROOT:-$HOME/.pyenv}/versions/$(cat .python-version)/bin/python3"
if [ ! -x "$python" ]; then
    python=python3
fi
exec "$python" -I -B tools/checkout/codex_approvals.py "$@"
