#!/usr/bin/env bash
# GLiDE v1.2 (fastino/GLiDE-27B, a 27-billion-parameter decision model, a 49 GB download), once per machine: downloads
# the model repository at the revision the paper used (tag glide-v1.2), which holds the weights and GLiDE's own server
# (glide/server.py, POST /v1/systemone, GET /health), into GLIDE_MODEL_DIR, and builds GLIDE_VENV from the repository's
# pinned requirements (torch 2.14.0 for CUDA 13.0, transformers 5.17.0, tokenizers 0.23.2, flash-linear-attention 0.5.2,
# fastapi 0.142.2, uvicorn 0.54.0 at that revision). Needs network and uv 0.9.4 or later (--torch-backend=cu130); the
# GPU machine needs a CUDA 13 driver. Running it again resumes.   bash serving/glide/setup.sh
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../common.sh"
require GLIDE_MODEL_DIR GLIDE_VENV
# The model repository was published as fastino/GLiDE and later renamed. Its main branch now holds a later model, so
# the download names the paper's revision (tag glide-v1.2). Requests still name the model "fastino/GLiDE", as the
# paper's did: that name is part of every request-cache key (verifier/decision_models.py).
REPOSITORY=fastino/GLiDE-27B
REVISION=d199b6d7e04523d87986b8b68cd62272ed1cefc0  # tag glide-v1.2

[[ -x $GLIDE_VENV/bin/python ]] || uv venv --python 3.12 --seed "$GLIDE_VENV"
# shellcheck disable=SC1091
source "$GLIDE_VENV/bin/activate"
uv pip install huggingface_hub
hf download "$REPOSITORY" --revision "$REVISION" --local-dir "$GLIDE_MODEL_DIR"
# the torch build must be named: on a machine without a GPU uv would otherwise pick the CPU build
uv pip install -r "$GLIDE_MODEL_DIR/requirements.txt" --torch-backend=cu130
python - <<'PY'
import torch, transformers
print("torch", torch.__version__, "cuda", torch.version.cuda, "| transformers", transformers.__version__)
PY
uv pip freeze > "$GLIDE_VENV/freeze.txt"
echo "GLiDE ($REPOSITORY at $REVISION) in $GLIDE_MODEL_DIR; environment $GLIDE_VENV (versions in freeze.txt)"
