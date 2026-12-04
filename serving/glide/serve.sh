#!/usr/bin/env bash
# GLiDE's own server on one GPU, in the foreground: POST /v1/systemone, GET /health (which also reports requests
# answered and busy GPU-seconds). As in the paper's runs: model name glide-v1.2, at most GLIDE_MAX_BATCH requests
# batched together (16; the batching check sets 1) and GLIDE_TOKEN_BUDGET tokens per batch (16,384). It needs about
# 52 GB of GPU memory once loaded, 60 GB at a 40,000-token request. The verifier reaches it through GLIDE_URLS.
#   bash serving/glide/serve.sh        (SERVE_PORT, SERVE_HOST and CUDA_VISIBLE_DEVICES from the settings)
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../common.sh"
require GLIDE_MODEL_DIR GLIDE_VENV
SERVE_PORT=${SERVE_PORT:-$(free_port)}
[[ -f $GLIDE_MODEL_DIR/glide/server.py ]] || { echo "no glide/ package in $GLIDE_MODEL_DIR: run serving/glide/setup.sh" >&2; exit 1; }
# shellcheck disable=SC1091
source "$GLIDE_VENV/bin/activate"

# a persistent kernel cache: cold linear-attention kernels add seconds per new request shape
export XDG_CACHE_HOME=$SERVING_CACHE/glide/cache TRITON_CACHE_DIR=$SERVING_CACHE/glide/triton
export HF_HUB_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1
mkdir -p "$XDG_CACHE_HOME" "$TRITON_CACHE_DIR"
export GLIDE_MODEL=$GLIDE_MODEL_DIR GLIDE_MODEL_NAME=glide-v1.2
export GLIDE_MAX_BATCH=${GLIDE_MAX_BATCH:-16} GLIDE_TOKEN_BUDGET=${GLIDE_TOKEN_BUDGET:-16384}

echo "GLiDE at http://$SERVE_HOST:$SERVE_PORT (set GLIDE_URLS to it); batch $GLIDE_MAX_BATCH, token budget $GLIDE_TOKEN_BUDGET; $(date -u +%FT%TZ)"
gpu_info
python -c "import torch; print('torch', torch.__version__, 'cuda', torch.version.cuda, 'GPU', torch.cuda.is_available())"
cd "$GLIDE_MODEL_DIR"   # the glide/ package lives at the repository's root
exec python -m glide.server --model "$GLIDE_MODEL_DIR" --host "$SERVE_HOST" --port "$SERVE_PORT"
