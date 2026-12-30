#!/bin/zsh
set -eu
cd "$(dirname "$0")"
unset PYTHONPATH PYTHONHOME
export PYTHONNOUSERSITE=1
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
echo 'Open http://127.0.0.1:8787 — keep this window open for scheduled posts.'
exec "./.venv/bin/python" -B -m uvicorn server:app --host 127.0.0.1 --port 8787 --no-access-log
