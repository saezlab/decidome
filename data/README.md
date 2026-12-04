# Data

[Back to the README](../README.md) · rebuilding the texts: [docs/level-b-data.md](../docs/level-b-data.md)

The statements of the two benchmarks with their labels, the records of how the SIGNOR benchmark was built, and the
name lists the methods use. Nothing here quotes a paper: titles, abstracts, full texts and selected passages are not
redistributed (most are under the publishers' copyright or per-article licences). `make texts` and `make passages`
rebuild them from PubMed and Europe PMC (`docs/level-b-data.md`); the analyses of the paper (`make paper`) need none
of them.

Licences differ by source: see `DATA_LICENSES.md` at the top of the repository. In short, connectomeDB2025 and
everything derived from it, and everything derived from SIGNOR, are for non-commercial use only (SIGNOR is also to be
attributed); ProClaim-eval is shipped only as its authors distribute it.

| Folder | What |
|---|---|
| `signor/` | SIGNOR benchmark: 2,068 statements from 1,034 papers (one true and one false per paper); the records left out while building it; the construction records |
| `cdb/` | connectomeDB2025 benchmark: 1,874 statements, each one curation decision (accepted or rejected ligand-receptor pair) |
| `proclaim/` | ProClaim-eval, as its authors distribute it (password-protected zip) |
| `hgnc/` | HGNC names of the human protein-coding genes |
| `indra/`, `omnipath/`, `famplex/` | the INDRA case study's statements, evidence and partner lists (described in those folders) |

## The benchmark statements

`signor/train.jsonl`, `signor/test.jsonl`, `cdb/train.jsonl`, `cdb/test.jsonl`: one statement per line, with its
label. Each benchmark is split by paper and protein pair into a training half and a test half that share neither. The
training half is in five folds that keep papers and pairs whole: folds 1-3 are the "training set" (the self-improvement
agent read its errors there) and folds 4-5 the "validation set" (a fix was kept only if it raised accuracy there). The
test half has no folds. Lines are in the order the paper's runs used; analyses that resample papers depend on it.

| | Training half | Test half |
|---|---|---|
| SIGNOR | 1,226 statements, 613 papers (613 true, 613 false); 526 with an open-access full text | 842 statements, 421 papers (421 true, 421 false); 370 with a full text |
| connectomeDB2025 | 1,000 statements, 952 papers (500 true, 500 false); 169 with a full text | 874 statements, 794 papers (437 true, 437 false); 144 with a full text |

Fields of `signor/*.jsonl`:

| Field | Meaning |
|---|---|
| `claim_id` | `SIGNOR-<id>-pos` for the true statement of a paper, `SIGNOR-<id>-neg` for its false one. The results use the first 10 hexadecimal digits of the SHA-1 of this id (`sha1(claim_id)[:10]`), since the suffix gives the label away |
| `pmid` | PubMed ID of the paper the statement is judged against |
| `signor_id` | the SIGNOR relation the paper's statements come from (the true statement states it) |
| `a`, `b` | HGNC symbols of the regulator and the target |
| `claim` | the statement, as the model reads it, written from the fields below by code ("PHKG1 phosphorylates PYGM, which increases its activity") |
| `mechanism`, `effect`, `verb` | SIGNOR's mechanism and effect (for a false statement, those the model chose), and the sign of the effect (`activates` or `inhibits`) |
| `label` | `SUPPORT` (true) or `REFUTE` (false) |
| `kind` | `positive` for a true statement; for a false one, how it is wrong: `contrasted protein`, `wrong effect`, `wrong actor`, `skipped step`, `reversed step`, `wrong mechanism`, `alias confusion` |
| `evidence_in` | where the curator's evidence for the true statement was found: `abstract` or `fulltext` |
| `fold` | the fold, 1-5 (training half only): 1-3 the training set, 4-5 the validation set |
| `has_fulltext` | whether the paper had an open-access full text of 500 words or more when the benchmark was built; if not, a method reads the title and abstract only |

Fields of `cdb/*.jsonl`:

| Field | Meaning |
|---|---|
| `claim_id` | `<pmid>-<ligand>-<receptor>` |
| `a`, `b` | human gene symbols of the ligand and the receptor |
| `pmid` | PubMed ID of the paper the curators judged |
| `claim` | the statement ("CCL21 as ligand directly interacts extracellularly with CXCR3 as receptor") |
| `label` | `SUPPORT` (the curators accepted the pair for this paper) or `REFUTE` (they rejected it) |
| `kind` | `positive`, `no_support` (rejected: no primary evidence) or `not_lr_pair` (rejected: not a ligand-receptor pair) |
| `curator_comment` | the curators' rejection reason, in connectomeDB2025's own words (empty for accepted pairs) |
| `source_db` | the database the rejected pair came from (empty for accepted pairs) |
| `retracted` | whether the paper is retracted |
| `fold`, `has_fulltext` | as for SIGNOR |

What a method is given: the loader passes `claim`, `a`, `b`, `pmid`, `mechanism`, `effect`, `verb` (as `relation`),
`label` and `fold` (training half only), `has_fulltext`, `groups` (the paper and the unordered protein pair), the
paper's title, abstract and, when there is one, its full text and legends. It never passes `kind`, `curator_comment`,
`source_db` or `signor_id`, which would give the label away, and the methods do not read `label` or `fold`. Every
answer records a fingerprint of the statement exactly as it was passed (`input` in the results), so a statement
rebuilt with new texts can be checked against the one that was answered.

## SIGNOR: other files

`signor/flagged.jsonl` (105 lines: 61 training, 44 test papers): papers left out because the model writing the false
statement found that the text does not support SIGNOR's statement. Fields: `pmid`, `signor_id`, `statement` (SIGNOR's
statement), `evidence_in`, `reason` (the model's reason; `null` for 6 reasons that repeat 8 or more consecutive words of
the paper, withheld), `split`.

`signor/excluded.jsonl` (954 lines): every SIGNOR record that building the training half left out, as a statement, so
that the methods could be run on them (the results are in `results/answers/glide/signor_excluded/`). Fields: `id`
(`ex-<SIGNOR id>`, the `claim_id` of its answers), `group` (`evidence not found`: 358, `protein not named`: 380,
`conflict`: 87, `decoy writer flagged`: 61, and `control`: 68 records rejected only for naming fewer than two other
SIGNOR proteins), `reason` (the evidence check's outcome; for the flagged ones the model's reason, `null` for 4 that
repeat 8 or more words of the paper), `pmid`, `claim`, `a`, `b`. Records from test papers are not included.

`signor/aliases.json`: gene symbol -> its UniProt protein names and gene synonyms, used to match names in the texts
(UniProt's copyright statement, which goes with every file of UniProt names here: `UNIPROT_LICENSE`).

`signor/construction/`: the records of the construction (methods of the paper; the code is `build/signor/`).

| File | What |
|---|---|
| `construction.json` | every count of the construction, keyed: the candidate funnel, the evidence check's outcomes, the false statements' outcomes per half, the final sizes |
| `funnel.md` | relations and papers left after each candidate step |
| `gate/report.md`, `gate/runs.jsonl` | the evidence check (Claude Sonnet 5.5; its folder is named `gate`, and its report calls it the evidence gate): its counts; its run's settings, the SHA-256 of its prompt and of its inputs |
| `gate/conflicts.jsonl` | the 123 relations the evidence check found the text against: `signor_id`, `pmid`, `statement`, `conflict` (`different protein`, `contradicted`, `reversed`), `reason` (the model's) |
| `decoys/report.md`, `decoys/runs.jsonl` | the false statements (written by Claude Opus 5.5, reviewed by Gemini 4 Argon): counts per half; the run's settings and SHA-256 values |
| `positives_train.jsonl`, `positives_test.jsonl` | the 700 + 500 SIGNOR relations that passed the evidence check, as true statements (fields as in `train.jsonl` without `has_fulltext`, plus `named`: the SIGNOR proteins the text names). Papers for which no false statement passed are not in the benchmark |
| `frozen_manifest.json` | the snapshot's manifest (the snapshot: every candidate paper's title, abstract and full text, taken once from Europe PMC and kept unchanged): date, counts, papers without a full text and why, and the SHA-256 of every Europe PMC reply and paper record |

The two `runs.jsonl` records are trimmed for the release: the per-input paths and the SHA-256 values of the code,
which named files of the authors' working copy, were removed, and the endpoint setting carries the release's name
(`CONSTRUCTION_LM_URL`). The counts, the settings and the SHA-256 values of the prompts and of the inputs as a whole are
those the runs recorded; the prompts' values match the shipped prompts.

`signor/reference/judging_rules.md`, `cdb/reference/sources.md`, `cdb/reference/judging_rules.md`: the authors' summaries of
the curation rules (SIGNOR's manual; the rules stated in connectomeDB's papers), which the self-improvement agent read
(`docs/level-c-models.md`).

`signor/SOURCE.md`: SIGNOR's exports (dates, SHA-256 values, where to get them) and the documentation consulted.

## connectomeDB2025: other files

`cdb/aliases.json`: as for SIGNOR. `cdb/symbol_map.json`: the mouse-to-human symbol mapping (`cdb/SOURCE.md`).
`cdb/source_stats.json`: how many ligand-receptor pairs of each earlier collection connectomeDB2025's curators did
not support, counted from its Supplementary Table 1 by `python -m build.cdb source-stats` (the
Introduction's 37% and 16-50%).

## ProClaim-eval

`proclaim/proclaim_eval.zip`: the dataset as its authors distribute it, password-protected at their request; its
statements and labels are not stored here in plain text (`proclaim/SOURCE.md`); `proclaim/LICENSE` is its licence
(GPL-3.0). `proclaim/papers_fulltext.json`:
PubMed ID -> whether the paper had an open-access full text, for the 55 papers of the 95 statements used.

`proclaim/aliases.json`: as for SIGNOR, for the genes of the ProClaim-eval statements (`proclaim/SOURCE.md`).

## HGNC

`hgnc/names.json`: gene symbol -> `name`, `aliases`, `previous` (symbols and names), `groups` (HGNC gene groups), for
19,299 human protein-coding genes (`hgnc/SOURCE.md`).
