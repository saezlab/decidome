#!/usr/bin/env bash
# mammoth-1 (baselabs/mammoth-1, a 27-billion-parameter decision model, 55 GB in bfloat16), once per machine: downloads
# the model repository at the revision the paper used into MAMMOTH_MODEL_DIR, and builds MAMMOTH_VENV with the serving
# runtime the repository pins: OneJev's qev package at commit 81ce62f with the repository's serve.patch applied, torch
# 2.8.0 for CUDA 12.8, and the package versions of the repository's constraints.txt (Python 3.11). The optional
# causal-conv1d kernel is built when nvcc is on PATH; without it transformers uses its own convolution. Needs git,
# network and a uv with --torch-backend=cu128 (uv 0.9.4 or later, as the other two setup scripts). Running it again
# resumes.   bash serving/mammoth-1/setup.sh
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../common.sh"
require MAMMOTH_MODEL_DIR MAMMOTH_VENV
REVISION=61cec44c281c693992e3d6ebeb44dd3402dfa186
ONEJEV=81ce62f1597c91e46767d4d02d6ac2e18534fe94

[[ -x $MAMMOTH_VENV/bin/python ]] || uv venv --python 3.11 --seed "$MAMMOTH_VENV"
# shellcheck disable=SC1091
source "$MAMMOTH_VENV/bin/activate"
uv pip install huggingface_hub==2.2.0 hf_xet==1.7.0
hf download baselabs/mammoth-1 --revision "$REVISION" --local-dir "$MAMMOTH_MODEL_DIR"

SRC=$MAMMOTH_VENV/src/OneJev
[[ -d $SRC ]] || git clone -q https://github.com/OmniJev/OneJev.git "$SRC"
git -C "$SRC" checkout -q -f "$ONEJEV"
git -C "$SRC" clean -fdq
git -C "$SRC" apply "$MAMMOTH_MODEL_DIR/serve.patch"
# the torch build must be named: on a machine without a GPU uv would otherwise pick the CPU build
uv pip install torch==2.8.0 torchvision==0.23.0 --torch-backend=cu128
python -c "import torch, torchvision; print(f'torch=={torch.__version__}\ntorchvision=={torchvision.__version__}')" > "$MAMMOTH_VENV/image-torch.txt"
uv pip install -c "$MAMMOTH_MODEL_DIR/constraints.txt" -c "$MAMMOTH_VENV/image-torch.txt" -e "$SRC[train]" \
    huggingface_hub hf_xet brotli flash-linear-attention httpx pyyaml
if command -v nvcc > /dev/null; then
    uv pip install -c "$MAMMOTH_MODEL_DIR/constraints.txt" -c "$MAMMOTH_VENV/image-torch.txt" --no-build-isolation causal-conv1d \
        && echo "causal-conv1d: installed" || echo "causal-conv1d: not installed (build failed)"
else
    echo "causal-conv1d: not installed (no nvcc on PATH)"
fi
MAMMOTH_MODEL_DIR=$MAMMOTH_MODEL_DIR python - <<'PY'
import os, torch, transformers, qev
from qev import readout  # the module serve.patch adds
print("torch", torch.__version__, "cuda", torch.version.cuda, "| transformers", transformers.__version__, "| qev", qev.__version__)
print("readout", readout.ReadoutConfig.load(os.environ["MAMMOTH_MODEL_DIR"]))
PY
uv pip freeze > "$MAMMOTH_VENV/freeze.txt"
echo "mammoth-1 at $REVISION in $MAMMOTH_MODEL_DIR; environment $MAMMOTH_VENV (versions in freeze.txt)"
