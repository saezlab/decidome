# Level c: the models

[Back to the README](../README.md) · before: [level b](level-b-data.md) · see also:
[serving/README.md](../serving/README.md) · words: [glossary](glossary.md)

The models' answers are shipped (`results/answers/`). They can be checked in two ways: replayed from the recorded
replies, without a model, or asked of the models again.

## Replay: every answer from the recorded replies

Each model's reply to every request it received is shipped in `results/replies/` (59 MB, no paper text;
[results/README.md](../results/README.md) lists the files). A replay rebuilds each request from the texts and
passages, finds its reply there and compares the answer with the shipped line. It therefore needs **level b first**:
SIGNOR's export, the snapshot, the texts, the statements and the passages (on a CUDA GPU, for passages equal to the
paper's).

```
make setup-models
make snapshot texts statements passages    # level b
make replay                                # work/replay/replay.json
```

**Three tokenisers.** Each decision model's input limit is counted with its own tokeniser, so besides
`GLIDE_TOKENIZER` ([level b](level-b-data.md)), `settings.env` must name `MAMMOTH_TOKENIZER` and
`PPLX_DECIDER_TOKENIZER`: the `tokenizer.json` of each model's repository ([serving/README.md](../serving/README.md)
names the repositories). `python -m verifier replay --model glide` replays one model alone.

**What cannot be replayed.** A statement whose paper changed in Europe PMC since the paper's fetch rebuilds to another
fingerprint, and so to another request. Unanswered language-model requests have no recorded reply. A twin request
replays its one recorded reply, which can differ from the other statement's shipped answer by at most 0.03 in the
probability: GLiDE scored the two in different batches, and a language model was asked twice and one of its two
replies was recorded.

**Measured.** With a rebuild of 2 December 2026, `make replay` took 306 s on one cluster node, without a GPU, for
the benchmarks' 63 answer files (49,072 answers; every answer file except those of GLM-5.3's second run,
`glm-5.3-ebi`, which prices GLM-5.3 and whose verdicts are not used). Every answer of a statement whose paper was unchanged in Europe PMC
replayed: 47,758 lines, 47,680 of them identical to the shipped line and 78 twin requests. Another 1,042 lines are
unanswered language-model requests. The remaining 272 belong to the 26 connectomeDB2025 statements whose paper had
changed: 143 rebuilt to a request that has no recorded reply, and 129 to one that has, which the replay lists as
"unexplained" because the fingerprint differs. Every SIGNOR and ProClaim-eval file replayed without an unexplained
line.

**The INDRA answers** are replayed gene by gene, from the gene's items and its papers' PubMed records:

```
uv run --locked --extra rebuild --extra models python -m build.indra --gene PLN fetch items pubmed
uv run --locked --extra rebuild --extra models python -m verifier.indra.verify --gene PLN --offline
```

With `--offline`, the second command answers from the gene's recorded replies (`results/replies/glide/indra/PLN.jsonl`).

INDRA's content changes with every update of its database, so a new fetch no longer gives every sentence the paper's
run read, and the second command then ends with exit status 1. With a fetch of 2 December 2026, 4,228 of PLN's 4,725
shipped answers replayed exactly, in under a minute ([results/indra/README.md](../results/indra/README.md)).

## Running the models again

Fill in `settings.env` (copy `settings.example.env`). Answers go to `work/`, never over the shipped files.
`rerun-glide` and `rerun-later` end by comparing the new answers with the shipped ones; for another run,
`python -m verifier compare` does the same (`python -m verifier compare --help`).

| Target | What runs | Needs | The paper's run took |
|---|---|---|---|
| `rerun-glide` | GLiDE, every method, both test halves | one GPU of about 60 GB (the paper: NVIDIA H200); `serving/glide/setup.sh` once | not timed |
| `rerun-later` | GLiDE on the two further runs on the test halves, each with its reference method asked again | one GPU of about 60 GB (the paper: NVIDIA A100) | not timed (66 minutes in the release's check, below) |
| `rerun-decision-models` | mammoth-1 and pplx-decider-v1.1, every method, both test halves | one GPU each | 52 and 38 minutes on one H200 |
| `rerun-chat-models` | Claude Opus 5.5, GPT-6.1 sol and GLM-5.3 on both test halves and, when `make statements` has built them, on the ProClaim-eval statements | an endpoint and key for each model, and its id there (below) | 43 minutes, 38 minutes and about 5 hours for the test halves |
| `rerun-timing` | one repeat of GLiDE's latency and capacity: `make rerun-timing REPEAT=1 HARDWARE="..."`, where `HARDWARE` is your own description of the GPU and server, written into every timing record | one GPU | not timed |
| `rerun-batching` | GLiDE with one request per batch, and 500 repeated requests | one GPU | not timed |
| `rerun-indra` | the verifier on PLN's 4,725 sentences, timed | one GPU; `make indra-data` | not timed |
| `rerun-loop` | the self-improvement agent on SIGNOR | Claude Code, a GLiDE server, and the curation sources (below) | one Claude Code call of 611 s |

[serving/README.md](../serving/README.md) explains how the decision models are set up and served, and lists the job
scripts behind these targets.

**What to expect.** A re-run of GLiDE need not equal the shipped answers exactly, because of batching
([differences.md](differences.md)), and the language models' answers are not repeatable at all. Two checks with the
release's scripts:

- GLiDE answered the SIGNOR training half (1,226 statements, five methods) with the paper's fingerprints, 98-99% of
  its probabilities within 0.02 of the shipped ones (the largest difference 0.077) and at most 6 verdicts changed per
  method.
- `make rerun-later` took 66 minutes on one NVIDIA A100 (80 GB). All 842 SIGNOR statements and 862 of the 874
  connectomeDB2025 statements had the paper's fingerprints; the other 12 are statements whose paper had changed in
  Europe PMC. Of the probabilities, 98-99% were within 0.02 of the shipped ones (the largest difference 0.078), and 1
  verdict changed per SIGNOR method and 4 per connectomeDB2025 method.

To try an endpoint on ten statements before a whole run:
`python -m verifier run --model <model> --split test --benchmarks signor --methods optimized --sample 10`; the three
language models gave the paper's verdict for 10, 10 and 9 of the ten.

### The language models' endpoints

The code sends each model the request format of the paper's runs (`verifier/language_models.py`): streamed, with a
JSON schema for the answer, and at the reasoning effort below, which the endpoint must accept. The model's id comes
from a setting, so that a provider other than the paper's can serve it.

| Model | API the endpoint must speak | Endpoint settings | Model id setting (default: the paper's id) |
|---|---|---|---|
| Claude Opus 5.5 | Anthropic Messages API, effort `xhigh` | `CHAT_GATEWAY_URL`, `CHAT_GATEWAY_KEY` | `CLAUDE_OPUS_MODEL` (`global.anthropic.claude-opus-5-5`, Amazon Bedrock's global inference profile) |
| GPT-6.1 sol | OpenAI chat completions, `reasoning_effort` `xhigh` | `BEDROCK_OPENAI_URL`, `AWS_BEARER_TOKEN_BEDROCK` | `GPT_SOL_MODEL` (`global.openai.gpt-6.1-sol`, Amazon Bedrock's) |
| GLM-5.3 | OpenAI chat completions, `reasoning_effort` `max`, temperature 0 | `CHAT_GATEWAY_URL`, `CHAT_GATEWAY_KEY` | `GLM_MODEL` (`zai-org/GLM-5.3`, its Hugging Face name) |
| GLM-5.3, second run (`glm-5.3-ebi`) | as GLM-5.3, from a server that counts the reasoning in the output tokens | `CHAT_GATEWAY_URL`, `CHAT_GATEWAY_KEY` | `GLM_EBI_MODEL` (`embl-ebi/glm-5.3-max`, EMBL-EBI's server of the model on the paper's gateway) |

The paper reached Claude Opus 5.5 and GLM-5.3 through one gateway, and GPT-6.1 sol through Amazon Bedrock. With two
providers for Claude Opus 5.5 and GLM-5.3, run their jobs one at a time with each endpoint in the environment, which
takes precedence over `settings.env` (`MODEL=glm-5.3 CHAT_GATEWAY_URL=... bash serving/jobs/chat_model_test.sh`). The
request caches key every request under the paper's id, whatever id the endpoint is sent.

**GLM-5.3's second run.** The server of GLM-5.3's test runs left the reasoning out of its token counts, so GLM-5.3's
tokens and cost come from a second run on both test halves with the same prompt and settings, on a server that counts
them (`results/answers/glm-5.3-ebi/`, `results/tokens/glm-5.3-ebi/`; its verdicts serve only to compare its accuracy
with the scored run's). It is not part of `make rerun-chat-models`: `MODEL=glm-5.3-ebi bash
serving/jobs/chat_model_test.sh` runs it (about 3 hours for the paper's run). `analysis/cost_time.py` stops if a reply
of that run lacks the server's token counts.

**What a run costs.** `make rerun-chat-models` sends the 1,716 statements of the two test halves with the optimised
prompt to all three models and with the plain question to Claude Opus 5.5 and GPT-6.1 sol, and the 95 ProClaim-eval
statements with both. At the list prices of 10 November 2026 (`analysis/cost_time.py`), the paper's test runs cost,
per million statements, US$23,521 (Claude Opus 5.5), 6,722 (GPT-6.1 sol) and 36,327 (GLM-5.3) with the optimised
prompt, and US$29,192 and 9,900 with the plain question (Supplementary Table 6): about US$90, 30 and 60 for the test
halves. The decision model's cost was US$78 per million statements.

### The self-improvement loop's inputs

`make rerun-loop` starts the agent (Claude Code; the paper's agent was Claude Opus 5.5 at effort high) in a workspace
that holds, besides the shipped files, the curation sources it read. It needs `GLIDE_URLS` (a running GLiDE server), a
Claude Code login (`CLAUDE_CODE_CLI`, or `claude` on the PATH), and these sources. The authors' three files ship under
`data/<bench>/reference/`; SIGNOR's manual is not shipped and goes under `work/reference/`:

| File | What it is | SHA-256 of the paper's copy |
|---|---|---|
| `signor/reference/curation_manual.md` | SIGNOR's curation manual (July 2021) as Markdown: download the Word file from the Internet Archive's copy of SIGNOR's Documentation page ([data/signor/SOURCE.md](../data/signor/SOURCE.md) gives the address and the file's SHA-256) and convert it with pandoc (for example `pandoc -t gfm`). The options and the pandoc version of the paper's conversion were not recorded, so yours may differ slightly | `c03ac36d4294106af0efdf7e142db476126cc732a7f39368fc5feb769904dd3b` |
| `signor/reference/judging_rules.md` | the authors' summary of the manual's rules for judging a SIGNOR record against its paper. Shipped: [data/signor/reference/judging_rules.md](../data/signor/reference/judging_rules.md) | `4263d4359a6d6989ce28c8b842fcc1919cbb08fa5bed1da2594ef5f75c8ec754` |
| `cdb/reference/sources.md` | for a run on connectomeDB2025 (`python -m verifier.self_improvement.agent run cdb`): the authors' collection of the curation rules stated in connectomeDB's papers. Shipped: [data/cdb/reference/sources.md](../data/cdb/reference/sources.md) | `b7ed5cd91dadb24fdfde4ed37a48880f3ec74fd445f4f3007752ea757fa1ef42` |
| `cdb/reference/judging_rules.md` | the authors' summary of that collection. Shipped: [data/cdb/reference/judging_rules.md](../data/cdb/reference/judging_rules.md) | `e370b62206a97ee2dcf15a8f28df050ad941728deab7d591696326ac53c3fc98` |
