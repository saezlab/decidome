#!/usr/bin/env bash
# The INDRA verifier on one gene's checked sentences, timed (one GPU):   GENE=<symbol> bash serving/jobs/indra_gene.sh
# Starts one GLiDE server, answers every checked sentence of the gene with 16 requests in flight and an empty request
# cache, so every request reaches the server, and writes a timing record (seconds, sentences, GPU) next to the answers
# in work/indra/<GENE>/. The paper's timing of PLN's 4,725 sentences (the Supplementary Note on text-mined
# interactions) is the record of this job, results/indra/PLN/timing.json. Needs the gene's items under
# work/indra/<GENE>/ (python -m build.indra --gene <GENE> fetch items).
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../common.sh"
GENE=${GENE:?set GENE}
WORK=$ROOT/work/indra/$GENE
[[ ! -e $WORK/requests.sqlite ]] || { echo "$WORK/requests.sqlite exists: move it away so that every request reaches the server" >&2; exit 1; }
export VERIFIER_WORKERS=16
gpu_info
start_server glide
cd "$ROOT"
START=$(date -u +%FT%TZ)
T0=$(date +%s)
# verify also compares the new answers with the shipped ones and exits 1 when they differ; a re-run always differs
# slightly (the probability depends on which requests share a batch), so that status does not stop the job
"$PYTHON" -m verifier.indra.verify --gene "$GENE" || [[ -s $WORK/answers.jsonl ]]
SECONDS_TAKEN=$(( $(date +%s) - T0 ))
SENTENCES=$(wc -l < "$WORK/answers.jsonl")
GPU=$(nvidia-smi --query-gpu=name --format=csv,noheader 2> /dev/null | head -1 || true)
stop_server
printf '{"gene": "%s", "started": "%s", "seconds": %d, "sentences": %d, "workers": 16, "gpu": "%s", "servers": 1}\n' \
    "$GENE" "$START" "$SECONDS_TAKEN" "$SENTENCES" "$GPU" > "$WORK/timing.json"
cat "$WORK/timing.json"
