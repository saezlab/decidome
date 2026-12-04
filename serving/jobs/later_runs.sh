#!/usr/bin/env bash
# The two further runs on the test halves, on this machine's GPU:
#   bash serving/jobs/later_runs.sh
# Starts GLiDE and asks, in one run each, a further method (prompts/methods.yaml, `later_methods`)
# and its reference method again:
#   connectomeDB2025   tested_fix (the guideline prompt with retrieved passages and the fix with the largest
#                      validation gain among those the loop tested and did not keep) and guideline_passages
#   SIGNOR             optimized_fulltext (the optimised prompt on all available text) and optimized (its passages)
# Answers go to work/runs/glide_later/, with a request cache of its own, so that the reference methods are asked
# again and not answered from an earlier run. The shipped answers of these runs are
# results/answers/glide/<benchmark>/<later method>_test.jsonl and <reference method>_again_test.jsonl. Needs the
# statements' texts and passages under work/ (make texts passages).
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../common.sh"
export VERIFIER_WORKERS=${VERIFIER_WORKERS:-8}
NAME=${NAME:-glide_later}
gpu_info
start_server glide
cd "$ROOT"
for pass in 1 2; do
    echo "### GLiDE, the later methods on the test halves, pass $pass ($(date -u +%FT%TZ))"
    "$PYTHON" -m verifier run --model glide --split test --benchmarks cdb --methods tested_fix,guideline_passages --name "$NAME"
    "$PYTHON" -m verifier run --model glide --split test --benchmarks signor --methods optimized_fulltext,optimized --name "$NAME"
done
stop_server
echo "done $(date -u +%FT%TZ): answers in work/runs/$NAME/; compare with python -m verifier compare results/answers/glide work/runs/$NAME --split test --out work/compare/$NAME"
