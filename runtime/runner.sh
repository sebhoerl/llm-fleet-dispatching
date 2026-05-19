#/bin/bash
set -e

# update path
source ${HOME}/.local/bin/env

# run
uv run runner.py
