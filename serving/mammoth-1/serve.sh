#!/usr/bin/env bash
# mammoth-1 on one GPU, in the foreground, at the System One route (serve_mammoth.py: OneJev's server, model name
# mammoth-1, input limit 16,384 tokens). The verifier reaches it through MAMMOTH_URLS and counts tokens with
# MAMMOTH_TOKENIZER (the repository's tokenizer.json).   bash serving/mammoth-1/serve.sh
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../common.sh"
require MAMMOTH_MODEL_DIR MAMMOTH_VENV
SERVE_PORT=${SERVE_PORT:-$(free_port)}
export XDG_CACHE_HOME=$SERVING_CACHE/mammoth-1/cache TRITON_CACHE_DIR=$SERVING_CACHE/mammoth-1/triton
export HF_HUB_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1
mkdir -p "$XDG_CACHE_HOME" "$TRITON_CACHE_DIR"
echo "mammoth-1 at http://$SERVE_HOST:$SERVE_PORT (set MAMMOTH_URLS to it); $(date -u +%FT%TZ)"
gpu_info
exec "$MAMMOTH_VENV/bin/python" "$(dirname "${BASH_SOURCE[0]}")/serve_mammoth.py" "$MAMMOTH_MODEL_DIR" "$SERVE_HOST" "$SERVE_PORT"
