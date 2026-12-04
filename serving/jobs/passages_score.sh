#!/usr/bin/env bash
# The GPU step of the MedCPT passages: score a segmented set with the MedCPT cross-encoder (one GPU; the paper: 526
# SIGNOR training statements in 3 minutes on one A100):
#   DIR=<the folder `python -m build.passages segment` wrote> bash serving/jobs/passages_score.sh
# The models come from the settings MEDCPT_CROSS_ENCODER (empty: ncbi/MedCPT-Cross-Encoder at revision 71caf65d...,
# else a local path or a Hugging Face id) and GLIDE_TOKENIZER (GLiDE's tokeniser, which measures the 2,000-token budget:
# a tokenizer.json, a folder, or a Hugging Face id, loaded at the paper's revision). torch and transformers come from
# make setup-rebuild. Then `python -m build.passages install` puts the passages where the methods read them.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../common.sh"
DIR=${DIR:?set DIR to the segmented set}
require GLIDE_TOKENIZER
gpu_info
cd "$ROOT"
"$PYTHON" -m build.passages score "$DIR"
echo "done $(date -u +%FT%TZ)"
