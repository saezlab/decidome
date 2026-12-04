# Serving the decision models, and the paper's runs as jobs

[Back to the README](../README.md) · guide: [docs/level-c-models.md](../docs/level-c-models.md)

The three decision models run on your own GPUs, each from its model repository at the revision the paper used, with
the server code and pinned packages of that repository, in an environment of its own (not the repository's uv
environment). Each needs one GPU with about 60 GB of memory; the paper used NVIDIA H200 GPUs (141 GB). The servers
have no authentication: keep them on the loopback address (the default) unless your network is private.

Every location comes from the settings: the environment, else `settings.env` at the repository's root (copy
`settings.example.env`, which lists every name). The scripts are plain bash and run with or without a batch scheduler.
The job scripts run the verifier with the repository's uv environment (`.venv/bin/python`, made by `make
setup-models`) when it exists, else with `python3`; the setting `PYTHON` overrides it.

## Once per machine: the models

| Model | Script | Downloads | Settings |
|---|---|---|---|
| GLiDE v1.2 | `glide/setup.sh` | `fastino/GLiDE-27B` at tag `glide-v1.2` (revision `d199b6d7…`; the repository's main branch now holds a later model), with its server, 49 GB; packages for CUDA 13 | `GLIDE_MODEL_DIR`, `GLIDE_VENV` |
| mammoth-1 | `mammoth-1/setup.sh` | `baselabs/mammoth-1` at `61cec44…`, and the serving runtime it pins (OneJev's `qev` with the repository's patch); packages for CUDA 12.8, Python 3.11 | `MAMMOTH_MODEL_DIR`, `MAMMOTH_VENV` |
| pplx-decider-v1.1 | `pplx-decider-v1.1/setup.sh` | `perplexity-ai/pplx-decider-v1.1-27b` at `14c9d90…`, with its server; packages for CUDA 13 | `PPLX_DECIDER_MODEL_DIR`, `PPLX_DECIDER_VENV` |

Each setup script needs network and **uv 0.9.4 or later**: it names the CUDA build of torch with `uv pip install
--torch-backend=cu130` (`cu128` for mammoth-1), and uv added CUDA 13.0 to `--torch-backend` in 0.9.4 (the scripts were
run with uv 0.10.2). It writes a `freeze.txt` of the installed packages into the environment, and resumes when run
again. `glide/setup.sh` took 126 s for the 49 GB download and the environment on a cluster's network, and 6 s when run
again; the other two were not timed.

## Serving and checking a model

- `bash serving/<model>/serve.sh` starts the model's server in the foreground on one GPU (`CUDA_VISIBLE_DEVICES`) at
  `SERVE_HOST:SERVE_PORT` (default: the loopback address and a free port) and prints the URL to put in `GLIDE_URLS`,
  `MAMMOTH_URLS` or `PPLX_DECIDER_URLS`. GLiDE batches up to `GLIDE_MAX_BATCH` requests (16, as in the paper) of up to
  `GLIDE_TOKEN_BUDGET` tokens (16,384).
- `bash serving/check_server.sh <url> <model name>` asks the model card's example and sends a request of about 40,000
  tokens, which a server with a shorter input limit must refuse (HTTP 422) rather than cut.
- `serving/common.sh` holds what the scripts share: the settings loader, starting a server in the background, waiting
  until it answers, and stopping it when the job ends.

## The paper's runs

Each job starts the server it needs on the machine's GPU, runs, and stops it. Answers go to `work/runs/<name>/`, never
over the shipped files; `python -m verifier compare` then compares them with `results/answers/`.

| Job | What it runs | Inputs | The paper's run took |
|---|---|---|---|
| `jobs/decision_model_test.sh` | one decision model, every method, a benchmark half (`MODEL`, `SPLIT`), then its report | texts and passages in `work/` (level b) | test halves on one H200: mammoth-1 52 min, pplx-decider-v1.1 38 min; GLiDE — |
| `jobs/later_runs.sh` | GLiDE on the test halves with the two further methods (`tested_fix` on connectomeDB2025, `optimized_fulltext` on SIGNOR), each with its reference method asked again in the same run | texts and passages | — |
| `jobs/chat_model_test.sh` | one language model on the test halves and, when its statements are built, on ProClaim-eval (`MODEL`); no GPU | texts and passages; the endpoint, key and model id in the settings | test halves: Claude Opus 5.5 43 min, GPT-6.1 sol 38 min, GLM-5.3 about 5 h; ProClaim-eval — |
| `jobs/timing_glide.sh`, `jobs/timing_chat.sh` | one repeat of latency and capacity (`REPEAT`; `HARDWARE`, your own description of the GPU and server or of the API route, written into every timing record; `MODEL` for a language model) | texts and passages | — (job limits 3 h 45 min and 14 h) |
| `jobs/batching_check.sh` | GLiDE with one request per batch on the training halves, then 500 repeated requests | texts and passages | — (job limit 3 h) |
| `jobs/indra_gene.sh` | the INDRA verifier on one gene's sentences (`GENE`), timed | `python -m build.indra --gene <GENE> fetch items` | — |
| `jobs/passages_score.sh` | the MedCPT scoring of one segmented set (`DIR`) | `python -m build.passages segment <set>` | 526 SIGNOR training statements in 3 min on one A100 |
| `jobs/slurm.sh` | any job above as a Slurm batch job: `sbatch serving/jobs/slurm.sh serving/jobs/<job>.sh` | asks for one GPU and a time limit only; add your site's account or partition on the command line | |

—: not timed (a job limit, where given, is the time the job was allowed, not the time it took).
