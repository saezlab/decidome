# Rebuilding the data from public sources (level b)

[Back to the README](../README.md) · guide: [docs/level-b-data.md](../docs/level-b-data.md)

The code here fetches what the repository does not ship (the papers' texts, the passages, the source tables), rebuilds
the benchmarks and the INDRA data from them into `work/`, and reports how the rebuild differs from the shipped files.
It never overwrites a shipped file unless a command is given `--install`. Run every command from the repository's root
in the rebuild environment (`make setup-rebuild`, or `uv run --extra rebuild python -m ...`). Settings (Europe PMC's
base URL, SIGNOR's export, the MedCPT and GLiDE model files, the construction models) come from `settings.env`
(`settings.example.env` lists them).

Europe PMC is asked through its public REST API unless `EUROPEPMC_BASE` names a mirror of its search and full-text
API (`docs/level-b-data.md`, which also gives each target's requirements and measured time).

## Run order

1. **ProClaim-eval labels** (offline): `python -m build.proclaim labels` derives the 95 statements and their labels
   from the shipped archive into `work/proclaim/` (also part of `make paper`).
2. **Texts**, into `work/texts/<set>/`:
   - the SIGNOR snapshot (the titles, abstracts and full texts of every candidate paper, taken once and kept
     unchanged): `python -m build.signor.freeze freeze` fetches every candidate paper from Europe PMC (needs SIGNOR's
     export, `SIGNOR_EXPORT`); `python -m build.signor.freeze rebuild` remakes a snapshot's paper records offline from
     the Europe PMC replies it saved, and `verify` checks a snapshot against
     `data/signor/construction/frozen_manifest.json` (the paper's own replies are not shipped: they hold the papers'
     texts);
   - then `python -m build.texts all` (SIGNOR and the excluded records from the snapshot, connectomeDB2025 from PubMed
     and Europe PMC, ProClaim-eval from the snapshot and, for the 8 papers outside it, from PubMed and Europe PMC);
   - without SIGNOR's export: `python -m build.texts signor --fetch` fetches only the benchmark's 1,034 papers anew,
     as a snapshot of their own, and `python -m build.texts cdb` fetches connectomeDB2025's (`make texts-benchmarks`).
3. **Statements of the other sets**: `python -m build.excluded statements`, `python -m build.proclaim aliases` and
   `python -m build.proclaim statements` write `work/statements/{signor_excluded,proclaim}.jsonl`.
4. **Passages**: `python -m build.passages all` segments every set's full texts into sentences (CPU; nltk's
   `punkt_tab`), scores the windows with the MedCPT cross-encoder (GPU), and installs the passages where the methods
   read them (`work/passages/<set>/medcpt.json`). On a cluster, segment on a CPU and run
   `DIR=work/passages/<set> bash serving/jobs/passages_score.sh` per set on a GPU, then `install`. Exact passages need
   CUDA: CPU and Apple GPUs round bfloat16 differently and change a few lines of a few statements.
5. **connectomeDB2025**: `python -m build.cdb fetch` downloads the paper's Supplementary Tables from Europe PMC's
   public API;
   `source-stats` counts the Introduction's statistics; `build` rebuilds the benchmark (four steps, seeds 0, 1 and 2)
   and `check` compares it with `data/cdb/`.
6. **HGNC**: `python -m build.hgnc fetch`, then `names`.
7. **INDRA, OmniPath, FamPlex**: `python -m build.famplex fetch` and `check`; `python -m build.omnipath fetch`, `pool`
   and `tables`; `python -m build.indra --all-genes fetch items tables pubmed embed neighbours check`, and
   `python -m build.indra --gene PLN map`.
8. **Drift**: `python -m build.drift all` compares every rebuild in `work/` with the shipped files and writes
   `work/drift/<set>.json`: per set, the statements whose rebuilt fingerprint differs from the `input` of the shipped
   answers, the papers that gained or lost a full text, and, for the passages, the training digest against
   `prompts/methods.yaml`.

## The SIGNOR construction (steps 2 to 5)

`python -m build.signor.candidates` (step 2, code only), then `python -m build.signor.papers --workers 8` (step 3, the
evidence check), then `python -m build.signor.decoys generate` (step 4, the decoys) and `assemble` (step 5), then
`python -m build.excluded records` (`make signor-construction` runs them all). Outputs go to `work/signor/`, with
`construction.json` in the layout of the shipped `data/signor/construction/construction.json`.

Steps 3 and 4 call three language models, all through one endpoint that speaks the Anthropic Messages API: Claude
Sonnet 5.5 (the evidence check), Claude Opus 5.5 (the decoy writer) and Gemini 4 Argon (the decoy reviewer). The
paper used a LiteLLM gateway that served all three; the Anthropic API alone has no Gemini model. Set
`CONSTRUCTION_LM_URL` and `CONSTRUCTION_LM_KEY`, and set `EVIDENCE_CHECK_MODEL`, `DECOY_MODEL` and `REVIEW_MODEL` to
the names your endpoint gives the three models: their defaults are the route names of the paper's endpoint, which no
other endpoint knows.

Every reply is cached under the SHA-256 of its request, and a step run with its cache and `--offline` replays it
without a model (`--workers 8` matters: the evidence check works in batches of 16). The paper's caches are not
shipped, because they quote the papers: the paper's construction can be run again but not replayed, and a new run
writes other false statements than the paper's. `python -m build.drift signor_construction` compares a run with
`data/signor/`.

## Files

| File | What it does |
|---|---|
| `texts.py` | titles, abstracts and open-access full texts (the JATS parser), from the snapshot or the network |
| `passages.py` | MedCPT passages: segment, score, install |
| `signor/` | the SIGNOR construction: `freeze`, `export`, `candidates`, `names`, `evidence_check`, `papers`, `decoys`, `decoy_checks`, `decoy_review`, `construction_lm` |
| `cdb.py` | the connectomeDB2025 benchmark and its source statistics |
| `proclaim.py` | ProClaim-eval's labels and statements |
| `excluded.py` | the excluded SIGNOR records as statements |
| `hgnc.py`, `famplex.py`, `omnipath.py` | name lists, FamPlex families, OmniPath's curated partners |
| `indra.py` | INDRA's interactions, their papers, embeddings, similar papers, the PLN map, the gene draw |
| `drift.py` | a rebuild against the shipped files |
