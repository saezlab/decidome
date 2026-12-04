#!/usr/bin/env bash
# One decision model on a benchmark half, every method, on this machine's GPU:
#   MODEL=<glide|mammoth-1|pplx-decider-v1.1> [SPLIT=test|train] bash serving/jobs/decision_model_test.sh
# Starts the model's server, answers every statement of both benchmarks with every method into work/runs/<model>/
# (answers already there for an unchanged statement are kept), asks once more for the statements that failed, and
# writes the report. As in the paper's runs, mammoth-1 and pplx-decider-v1.1 answer one request at a time
# (VERIFIER_WORKERS=1); GLiDE batches up to 16. Needs the statements' texts and passages under work/ (make texts
# passages). Paper's times on one H200, the test halves of both benchmarks: mammoth-1 52 min, pplx-decider-v1.1 38 min.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../common.sh"
MODEL=${MODEL:?set MODEL to glide, mammoth-1 or pplx-decider-v1.1}
SPLIT=${SPLIT:-test}
case $MODEL in
    glide) export VERIFIER_WORKERS=${VERIFIER_WORKERS:-8} ;;
    mammoth-1|pplx-decider-v1.1) export VERIFIER_WORKERS=1 ;;
    *) echo "MODEL must be a decision model: glide, mammoth-1 or pplx-decider-v1.1" >&2; exit 2 ;;
esac
gpu_info
start_server "$MODEL"
cd "$ROOT"
for pass in 1 2; do
    echo "### $MODEL, $SPLIT half, pass $pass ($(date -u +%FT%TZ))"
    "$PYTHON" -m verifier run --model "$MODEL" --split "$SPLIT"
done
"$PYTHON" -m verifier report --model "$MODEL" --split "$SPLIT" --name "$MODEL" > /dev/null
stop_server
echo "done $(date -u +%FT%TZ): answers in work/runs/$MODEL/; compare with python -m verifier compare results/answers/$MODEL work/runs/$MODEL --split $SPLIT --out work/compare/$MODEL"
