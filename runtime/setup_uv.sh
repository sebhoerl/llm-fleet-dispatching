#/bin/bash
set -e

# setup uv
sh uv-installer.sh && rm uv-installer.sh

# update path
source ${HOME}/.local/bin/env

# sync
uv sync && uv add tqdm
