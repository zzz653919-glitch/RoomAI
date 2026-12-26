#!/usr/bin/env bash
# Installs ComfyUI (GPL-3.0) next to the app. Downloads Python packages, NOT models.
set -euo pipefail
cd "$(dirname "$0")"
PY="${PYTHON:-python3}"
[ -d ComfyUI ] || git clone --depth 1 https://github.com/Comfy-Org/ComfyUI.git
cd ComfyUI
[ -d .venv ] || "$PY" -m venv .venv
.venv/bin/pip install torch torchvision torchaudio
.venv/bin/pip install -r requirements.txt
echo "Start it with:  cd ComfyUI && .venv/bin/python main.py"
