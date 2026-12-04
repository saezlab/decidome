#!/usr/bin/env bash
# pplx-decider-v1.1 (perplexity-ai/pplx-decider-v1.1-27b, a 27-billion-parameter decision model, 52 GB in bfloat16), once
# per machine: downloads the model repository at the revision the paper used, which holds the weights and its own
# inference server (source/src/autojev), into PPLX_DECIDER_MODEL_DIR, and builds PPLX_DECIDER_VENV from the
# repository's pinned requirements.txt (Python 3.12, torch for CUDA 13.0). Needs network and uv 0.9.4 or later
# (--torch-backend=cu130). Running it again resumes.   bash serving/pplx-decider-v1.1/setup.sh
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../common.sh"
require PPLX_DECIDER_MODEL_DIR PPLX_DECIDER_VENV
REVISION=14c9d90137962d300f3de95633f7b6535e80c5ce

[[ -x $PPLX_DECIDER_VENV/bin/python ]] || uv venv --python 3.12 --seed "$PPLX_DECIDER_VENV"
# shellcheck disable=SC1091
source "$PPLX_DECIDER_VENV/bin/activate"
uv pip install huggingface_hub
hf download perplexity-ai/pplx-decider-v1.1-27b --revision "$REVISION" --local-dir "$PPLX_DECIDER_MODEL_DIR"
# the torch build must be named: on a machine without a GPU uv would otherwise pick the CPU build
uv pip install -r "$PPLX_DECIDER_MODEL_DIR/requirements.txt" --torch-backend=cu130
python - <<'PY'
import torch, transformers, tokenizers
print("torch", torch.__version__, "cuda", torch.version.cuda, "| transformers", transformers.__version__,
      "| tokenizers", tokenizers.__version__)
PY
uv pip freeze > "$PPLX_DECIDER_VENV/freeze.txt"
echo "pplx-decider-v1.1 at $REVISION in $PPLX_DECIDER_MODEL_DIR; environment $PPLX_DECIDER_VENV (versions in freeze.txt)"
