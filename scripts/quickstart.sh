#!/usr/bin/env sh
# LIVO Nexus Reborn quickstart (Linux/macOS; not executed for this candidate). Creates .venv, installs, starts the studio.
set -eu
cd "$(dirname "$0")/.."
[ -x .venv/bin/python ] || python3 -m venv .venv
.venv/bin/python -m pip install --disable-pip-version-check -r requirements.txt
SEED=""
[ -f native-workspace/studio.rl ] || SEED="--seed"
echo "Open http://127.0.0.1:8765 in your browser. Press Ctrl+C to stop."
exec .venv/bin/python -m nexus.studio --mode relate --workspace ./native-workspace $SEED --port 8765
