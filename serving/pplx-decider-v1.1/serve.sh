#!/usr/bin/env bash
# pplx-decider-v1.1 on one GPU, in the foreground: the repository's own autojev server at the System One route, which
# answers to the model name autojev-qwen3.8-27b and refuses a request over its 8,192-token limit with HTTP 422. The
# verifier reaches it through PPLX_DECIDER_URLS and counts tokens with PPLX_DECIDER_TOKENIZER (the repository's
# tokenizer.json).   bash serving/pplx-decider-v1.1/serve.sh
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../common.sh"
require PPLX_DECIDER_MODEL_DIR PPLX_DECIDER_VENV
SERVE_PORT=${SERVE_PORT:-$(free_port)}
export XDG_CACHE_HOME=$SERVING_CACHE/pplx-decider-v1.1/cache TRITON_CACHE_DIR=$SERVING_CACHE/pplx-decider-v1.1/triton
export HF_HUB_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1
mkdir -p "$XDG_CACHE_HOME" "$TRITON_CACHE_DIR"
echo "pplx-decider-v1.1 at http://$SERVE_HOST:$SERVE_PORT (set PPLX_DECIDER_URLS to it); $(date -u +%FT%TZ)"
gpu_info
export PYTHONPATH=$PPLX_DECIDER_MODEL_DIR/source/src AUTOJEV_CHECKPOINT=$PPLX_DECIDER_MODEL_DIR
export AUTOJEV_HOST=$SERVE_HOST PORT=$SERVE_PORT
exec "$PPLX_DECIDER_VENV/bin/python" -m autojev.server
