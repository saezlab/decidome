#!/usr/bin/env bash
# One repeat of the latency and throughput measurement for a language model, through the same API as its test run
# (no GPU; the paper's job limit was 14 h):
#   MODEL=<claude-opus-5-5|gpt-6.1-sol|glm-5.3> REPEAT=<1|2|3> HARDWARE="<the API route, in your words>" \
#       bash serving/jobs/timing_chat.sh
# Times the optimised prompt one request at a time on the fixed sample, then 16 requests in flight for 10 minutes.
# Throughput through an API also depends on the account's rate limits. Writes work/timing/<model>/.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../common.sh"
MODEL=${MODEL:?set MODEL}
REPEAT=${REPEAT:?set REPEAT to the repeat number}
HARDWARE=${HARDWARE:?describe the route in HARDWARE}
cd "$ROOT"
"$PYTHON" -m verifier.timing run "$MODEL" --repeat "$REPEAT" --hardware "$HARDWARE"
"$PYTHON" -m verifier.timing throughput "$MODEL" --repeat "$REPEAT" --hardware "$HARDWARE"
echo "done $(date -u +%FT%TZ)"
