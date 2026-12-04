# <img src="docs/logo.svg" align="right" width="150" alt="Decidome logo: a dome of panels, each one a decision"> Decidome: code and data for verifying molecular knowledge with decision models

> **Decidome** · <https://github.com/saezlab/decidome> · archived on Zenodo, [doi:10.5281/zenodo.24830832](https://doi.org/10.5281/zenodo.24830832) · code under **MIT**, data under the licences in [DATA_LICENSES.md](DATA_LICENSES.md)

This repository reproduces the paper *Scalable and accurate verification of molecular knowledge with decision models*.
It holds the code, the benchmarks, every prompt as the models received it, and every answer each model gave, with the
model's recorded reply to each request. From these files one command regenerates every table, figure and number of the
paper on a laptop, without network. Other commands rebuild the evidence from public sources and run the models again.

## Quick start

Install [uv](https://docs.astral.sh/uv/) and Graphviz, then, from the repository's root:

```
make setup     # once: the environment, from uv.lock (the only step that needs network)
make paper     # every number, table and figure of the paper, into outputs/ (about 5 minutes on a laptop)
make check     # the tests, and every comparison with the manuscript (about 1.5 minutes)
```

`make check` should end with every test passing, 11 of 11 tables identical, the 649 results that the manuscript prints
all equal to the computed ones, and 18 of 18 figures passing. [Setup](docs/setup.md) and
[level a](docs/level-a-paper.md) give the details.

## The study in brief

Curated databases of molecular biology, such as SIGNOR and connectomeDB2025, record statements like "PIM1
phosphorylates SKP2, which increases its activity", each with the paper a curator read. Text mining produces far more
such statements, many of them wrong, and nobody checks them against the papers. The paper asks whether a **decision
model** can make this check: a language model that returns a probability for each allowed answer instead of writing
text. It uses GLiDE v1.2, an open-weight decision model of 27 billion parameters, and asks it whether each paper
supports its statement.

Two benchmarks hold true and false statements in equal numbers. connectomeDB2025's curators accepted some
ligand-receptor pairs and rejected others. SIGNOR records no rejections, so each SIGNOR statement is paired with a
realistic false statement that a language model wrote from the same paper. Each benchmark has a training half, on
which the prompt was built (curation rules, retrieved passages, and fixes that an AI agent wrote from the model's
errors), and a test half kept for the evaluation. Agreement with curators is measured on two re-curations by experts:
the connectomeDB2025 test half (874 statements) and the 95 SIGNOR statements of ProClaim-eval. The SIGNOR test half
stands behind cost, time and, with the two re-curations, the analysis of confidence (1,811 statements in all).

On the two re-curations the decision model was right about as often as the most accurate of three frontier language
models (Claude Opus 5.5, GPT-6.1 sol and GLM-5.3), at 87 to 469 times lower cost and 17 to 31 times faster, and its
confidence was the best calibrated. Two other decision models (mammoth-1 and pplx-decider-v1.1) behaved alike. Applied
to INDRA's text-mined interactions for phospholamban (PLN) and ten genes drawn at random, it separated the
interactions a domain expert found supported from the others, where INDRA's own belief score did not.

## The three levels of reproduction

| Level | What you get | Command | Needs | Guide |
|---|---|---|---|---|
| **a** | every table, figure and number of the paper, from the shipped answers | `make setup paper check` | a laptop (macOS or Linux), uv, Graphviz; about 8 minutes | [docs/level-a-paper.md](docs/level-a-paper.md) |
| **b** | the evidence and the benchmarks rebuilt from their public sources, and a report of what changed since the paper | `make setup-rebuild texts-benchmarks cdb-source drift`, and further targets | network; SIGNOR's export for the whole snapshot; a CUDA GPU for the passages | [docs/level-b-data.md](docs/level-b-data.md) |
| **c** | every answer replayed from the recorded replies, or the models run again | `make setup-models replay` (no model), `make rerun-glide` and others | for a replay, level b's rebuild; GPUs for the decision models; endpoints and keys for the language models | [docs/level-c-models.md](docs/level-c-models.md) |

Every command runs from the repository's root, and `make help` lists all targets. What the commands write goes to
`outputs/` (level a) and `work/` (levels b and c), both ignored by git; the shipped files are never overwritten.

## Documentation

The guides, in the order a reader needs them:

1. [docs/setup.md](docs/setup.md): installing, the environments of the three levels, measured times.
2. [docs/level-a-paper.md](docs/level-a-paper.md): the paper from the shipped answers, and the checks against the
   manuscript.
3. [docs/level-b-data.md](docs/level-b-data.md): the papers' texts, the passages and the benchmarks from their sources.
4. [docs/level-c-models.md](docs/level-c-models.md): replaying every answer, and running the models again.

Reference pages:

- [docs/paper-items.md](docs/paper-items.md): the code and the output file behind each figure, table and note.
- [docs/differences.md](docs/differences.md): what can differ from the paper, on another machine or in a rebuild.
- [docs/glossary.md](docs/glossary.md): the words used throughout (training half, decoy, fingerprint, replay, ...).

Each folder then documents its own files:

| Folder | What it holds | Its documentation |
|---|---|---|
| `data/` | the benchmarks' statements (no paper text), the construction's records, and the name lists and tables the analyses read | [data/README.md](data/README.md); each source in its `SOURCE.md` |
| `results/` | every model's answers and recorded replies, token counts, timings, the self-improvement loop's runs, the batching check, the INDRA answers and the expert review | [results/README.md](results/README.md) |
| `prompts/` | every prompt, as the models received it | [prompts/README.md](prompts/README.md) |
| `reference/` | the manuscript's tables and figures, and the map of its numbers to the ledger | [reference/README.md](reference/README.md) |
| `verifier/` | the library: statements, evidence, prompts, model clients, request cache, runner, scoring | docstrings |
| `analysis/`, `figures/` | level a: every number and table, and one script per figure | docstrings; [docs/paper-items.md](docs/paper-items.md) |
| `build/` | level b: texts, passages, the benchmarks' construction, the INDRA data, drift | [build/README.md](build/README.md) |
| `serving/` | level c: serving the decision models, and the jobs of the paper's runs | [serving/README.md](serving/README.md) |
| `tools/`, `tests/` | the checks (tables, numbers, figures, prompts, the scan before publication); unit tests, golden values of the paper's numbers, acceptance tests | docstrings |

## How to cite

The paper: Carli F, Schaul J, Ai L, Gyori BM, Dugourd A, Saez-Rodriguez J. *Scalable and accurate verification of
molecular knowledge with decision models.* 2026. **[journal and DOI — on publication]**

The code and data: Decidome, <https://github.com/saezlab/decidome>, archived on Zenodo,
[doi:10.5281/zenodo.24830832](https://doi.org/10.5281/zenodo.24830832).

`CITATION.cff` holds the same, in a form GitHub and reference managers read.

## Licence

Code: **MIT** (`LICENSE`). This study's own records in `results/` are under **CC BY 4.0**. The data derive from
public resources under their own terms, listed with the files they cover and what a user must do in
[DATA_LICENSES.md](DATA_LICENSES.md); everything about SIGNOR or connectomeDB2025 statements, and the recorded replies,
is for non-commercial use.
