# Level b: the evidence and the benchmarks from their sources

[Back to the README](../README.md) · before: [level a](level-a-paper.md) · next: [level c](level-c-models.md) ·
words: [glossary](glossary.md)

No paper text is in this repository: titles, abstracts, full texts, passages and evidence sentences are copyrighted by
their publishers and authors. Level b fetches them again into `work/` and rebuilds what the benchmarks and the INDRA
case study were made from. Sources change, so a rebuild is not expected to equal the paper's inputs everywhere
([differences.md](differences.md)): `make drift` reports, statement by statement, what changed.

```
make setup-rebuild        # once
make texts-benchmarks     # the two benchmarks' titles, abstracts and full texts, from Europe PMC and PubMed
make cdb-source           # connectomeDB2025's Supplementary Tables, and the Introduction's statistics
make drift                # every rebuild in work/ against the shipped files: work/drift/*.json
```

These four need only network. The other targets are below; [build/README.md](../build/README.md) describes the
modules behind them and their order.

## The targets

| Target | What it rebuilds | Needs | Measured |
|---|---|---|---|
| `texts-benchmarks` | the texts of SIGNOR's 1,034 benchmark papers and of connectomeDB2025's papers, into `work/texts/` | network | SIGNOR: 2,068 of 2,068 statements identical to the paper's, 35 s. connectomeDB2025: 1,848 of 1,874 identical; the other 26 changed in Europe PMC since the paper's fetch, and `make drift` lists them |
| `snapshot` | SIGNOR's whole snapshot: every candidate paper (10,881) | SIGNOR's causal export, which is not shipped ([data/signor/SOURCE.md](../data/signor/SOURCE.md) says where to get it and gives its SHA-256), named by `SIGNOR_EXPORT`; network | about 1 minute through a mirror; hours through the public API. The paper's snapshot: 10,878 of the papers in Europe PMC, 2,251 open access, 2,240 with a full text of 500 words or more; `make drift` compares yours with it |
| `texts` | every set's texts (SIGNOR, the excluded records, ProClaim-eval, connectomeDB2025) | `make snapshot` | 22 s |
| `statements` | the ProClaim-eval and excluded-record statements | `make texts` | 1 s; 95 of 95 and 954 of 954 identical |
| `passages` | the MedCPT passages of every set | a CUDA GPU; `GLIDE_TOKENIZER` (below) | 272 s on one A100; equal to the paper's for every statement whose paper is unchanged in Europe PMC |
| `cdb-source` | connectomeDB2025's Supplementary Table 1, and the share of each earlier collection's pairs its curators did not support | network (10 MB) | 7 s; equal to `data/cdb/source_stats.json` |
| `cdb-build` | the connectomeDB2025 benchmark from its tables, checked against `data/cdb/` | network | 51 s with the tables already downloaded; identical statements, order, labels and folds |
| `hgnc` | HGNC's gene names | network (16 MB) | 1 s |
| `indra-data` | INDRA's interactions for PLN and the ten genes, their papers and similar papers, OmniPath's partners, FamPlex | network | not timed |
| `signor-construction` | SIGNOR's construction, steps 2 to 5 (below) | the snapshot; one endpoint for three language models | not timed |
| `drift` | what changed since the paper, per set: statements whose fingerprint differs from the shipped answers', papers that gained or lost a full text | the rebuilds above | 3 s |

Measured on one Linux cluster node with an A100 GPU, through a local mirror of Europe PMC's API; `cdb-source` on a
laptop through the public API.

## Europe PMC: the public API or a mirror

Every command uses Europe PMC's public REST API unless `EUROPEPMC_BASE` in `settings.env` names a mirror of its search
and full-text API. The public API limits how fast it may be asked, so the whole snapshot takes hours through it; the
paper's snapshot was made through a local mirror. A paper's supplementary files (`make cdb-source`, `make cdb-build`)
always come from the public API, which alone serves them. Through the public API, `make cdb-source` and samples of
`make texts-benchmarks` (3 SIGNOR papers, 4 connectomeDB2025 papers) gave the paper's statements.

## The passages

**GLiDE's tokeniser.** The passages are cut to 2,000 tokens of GLiDE's tokeniser, so `GLIDE_TOKENIZER` must name it:
a `tokenizer.json`, a folder, or the Hugging Face id `fastino/GLiDE-27B`, which is then loaded at the paper's revision
(tag `glide-v1.2`; the repository's main branch now holds a later model). To fetch the tokeniser without the 49 GB of
weights:

```
uv run --locked --extra rebuild hf download fastino/GLiDE-27B tokenizer.json \
    --revision d199b6d7e04523d87986b8b68cd62272ed1cefc0 --local-dir work/glide
# then, in settings.env: GLIDE_TOKENIZER=work/glide/tokenizer.json
```

**Exact passages need a CUDA GPU.** On CUDA, the passages reproduce the paper's exactly. On a laptop CPU or an Apple
GPU, a few lines of a few statements change, because those devices round differently.
`build.passages score --device cpu` works for a check on a sample, at about 2 minutes per statement.

## The SIGNOR construction

The SIGNOR benchmark was built in five steps: 1, the snapshot; 2, the candidate relations; 3, the evidence check, in
which a language model looks for the curator's evidence in the paper's text; 4, the decoys, written by a second
language model and reviewed by a third; 5, the assembly of both halves. `make signor-construction` runs steps 2 to 5.
It needs the snapshot and **one endpoint that speaks the Anthropic Messages API and serves all three models**: Claude
Sonnet 5.5 (evidence check), Claude Opus 5.5 (decoy writer) and Gemini 4 Argon (decoy reviewer). The settings
(`CONSTRUCTION_LM_URL`, `CONSTRUCTION_LM_KEY` and the three model names) are explained in
[build/README.md](../build/README.md).

This step can be run again but not replayed. The paper's request caches of steps 3 and 4 quote the papers and are not
shipped, so a new run asks the models anew, and they write other false statements than the paper's.
`python -m build.drift signor_construction` compares the result with `data/signor/`. The run records in
`data/signor/construction/` give the start and end of the paper's runs; what a run costs was not recorded.
