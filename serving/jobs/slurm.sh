#!/usr/bin/env bash
#SBATCH --gres=gpu:1
#SBATCH --time=12:00:00
# Run one of the job scripts as a Slurm batch job, from the repository's root:
#   sbatch [--time=3:00:00] [--gres=gpu:<type>:1] serving/jobs/slurm.sh serving/jobs/<job>.sh   (settings as for the job)
# Only a GPU and a time limit are requested; add your site's account, partition or memory on the sbatch command line.
# The paper's jobs ran on one H200 (141 GB); each decision model needs about 60 GB of GPU memory. The language-model
# and passages jobs need no H200: chat_model_test.sh and timing_chat.sh need no GPU at all (submit them with --gres=none
# or run them directly).
set -euo pipefail
echo "job ${SLURM_JOB_ID:-none} on $(hostname) from $(date -u +%FT%TZ): $*"
exec bash "$@"
