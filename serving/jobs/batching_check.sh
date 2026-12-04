#!/usr/bin/env bash
# The batching check: do GLiDE's answers depend on which requests its server batches together? (one GPU; the paper's job
# limit was 3 h):   bash serving/jobs/batching_check.sh
# One GLiDE server that never batches (GLIDE_MAX_BATCH=1), one client worker (VERIFIER_WORKERS=1) and an empty request
# cache of its own answer every training statement with the methods of the paper's batched training run (SIGNOR: plain,
# guideline, guideline_passages, optimized; connectomeDB2025: plain, guideline, guideline_passages), into
# work/runs/glide_one_request_per_batch/; a second pass asks again only what failed. Then 500 of these requests (seed 0)
# are sent once more, one at a time and through no cache (work/runs/glide_one_request_per_batch/repeat.jsonl), to see
# whether one-at-a-time answers repeat exactly. Finally the answers are compared, statement by statement, with the
# paper's batched answers (results/answers/glide/, python -m verifier compare); analysis/batching.py turns the shipped
# results of this check into the paper's numbers.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../common.sh"
NAME=glide_one_request_per_batch
OUT=$ROOT/work/runs/$NAME
[[ ! -e $OUT/requests.sqlite ]] || { echo "$OUT already holds a request cache: move it away so that every request reaches the server" >&2; exit 1; }
cd "$ROOT"
"$PYTHON" -m verifier methods --check > /dev/null   # the method hashes must be the paper's

export GLIDE_MAX_BATCH=1 GLIDE_TOKEN_BUDGET=16384 VERIFIER_WORKERS=1
gpu_info
start_server glide
curl -sf "$GLIDE_URLS/health" | grep -q '"max_batch":1,' || { echo "the server batches: refusing" >&2; exit 1; }
mkdir -p "$OUT"
curl -sf "$GLIDE_URLS/health" > "$OUT/health_0_start.json"

for pass in 1 2; do
    echo "### main pass, round $pass ($(date -u +%FT%TZ))"
    "$PYTHON" -m verifier run --model glide --name "$NAME" --split train --benchmarks signor --methods plain,guideline,guideline_passages,optimized
    "$PYTHON" -m verifier run --model glide --name "$NAME" --split train --benchmarks cdb --methods plain,guideline,guideline_passages
done
curl -sf "$GLIDE_URLS/health" > "$OUT/health_1_after_main.json"

echo "### repeat: 500 of the same requests, uncached ($(date -u +%FT%TZ))"
"$PYTHON" -m verifier repeat --model glide --split train --methods plain,guideline,guideline_passages,optimized \
    --n 500 --seed 0 --out "$OUT/repeat.jsonl"
curl -sf "$GLIDE_URLS/health" > "$OUT/health_2_after_repeat.json"
cp "$SERVER_LOG" "$OUT/server.log"
stop_server

"$PYTHON" -m verifier compare results/answers/glide "$OUT" --split train \
    --methods plain,guideline,guideline_passages,optimized --out "$ROOT/work/batching"
echo "done $(date -u +%FT%TZ)"
