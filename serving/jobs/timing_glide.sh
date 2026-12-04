#!/usr/bin/env bash
# One repeat of the latency and throughput measurement for GLiDE on this machine's GPU (the paper: one H200, three
# repeats at different times of day):
#   REPEAT=<1|2|3> HARDWARE="<your description of the GPU and server settings>" bash serving/jobs/timing_glide.sh
# Starts one GLiDE server (batch 16, as in the test runs), times every GLiDE method one request at a time on the fixed
# sample (python -m verifier.timing run), then keeps 16 requests in flight for 10 minutes (throughput), and stops the
# server. Writes work/timing/glide/. The paper's job limit was 3 h 45 min.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../common.sh"
REPEAT=${REPEAT:?set REPEAT to the repeat number}
HARDWARE=${HARDWARE:?describe the hardware in HARDWARE}
gpu_info
start_server glide
cd "$ROOT"
"$PYTHON" -m verifier.timing run glide --repeat "$REPEAT" --hardware "$HARDWARE"
"$PYTHON" -m verifier.timing throughput glide --repeat "$REPEAT" --hardware "$HARDWARE"
stop_server
echo "done $(date -u +%FT%TZ)"
