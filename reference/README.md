# Reference files: the manuscript's tables, figures and numbers

[Back to the README](../README.md) · the checks: [docs/level-a-paper.md](../docs/level-a-paper.md)

`make check` compares what `make paper` writes with these files. The tables, the figures and `text_numbers.tsv` come
from the manuscript as of 4 December 2026, the version these checks were run against. After publication, compare with
the published paper (**[DOI — on publication]**): a later edit of the manuscript can change a number, a table or a
figure that these files still hold as they were.

| File | What it is | Checked by |
|---|---|---|
| `tables/*.tex` (11) | the manuscript's own input files for Supplementary Tables 1-11: LaTeX tabulars without captions, which the manuscript inputs under its captions. Only their first line, a LaTeX comment, was changed: it names the script of this repository that writes the table (`analysis/tables.py`, or `analysis/indra.py` for `indra_categories.tex`), so that the comparison is byte for byte | `tools/check_tables.py`: every file equal to `outputs/tables/` byte for byte |
| `figures/*.pdf` (18) | the manuscript's figure files: the graphical abstract, Figs. 1 and 2 and Supplementary Figs. 1-15, under the manuscript's file names | `tools/check_figures.py`: one page each, the same page size, every number printed in `outputs/figures/` equal to the ledger and, with poppler installed, all fonts embedded and the same words |
| `text_numbers.tsv` | every number of the manuscript's text, figure and table captions and Supplementary Notes (836 rows, from the abstract on): where it is (`where`, a label of the list below), as printed (`printed`), its ledger key and part (`key`, `part`), its print format (`fmt`), by how many units the last digit may differ where the value comes from Markov chain Monte Carlo (`tolerance`), or, for a number that is not a result, why (`note`), and about 100 characters of the manuscript's text around it (`context`) | `tools/check_numbers.py`: every keyed number equal to the ledger in the manuscript's format; with `--manuscript` and the manuscript's `.tex` file, also that the manuscript holds exactly these numbers |

How they were made: the table and figure files were copied from the manuscript's source folder. The figures were drawn
by the scripts in `figures/` (Matplotlib 3.10.0, Graphviz; Figs. 1 and 2 are put together from panels with PyMuPDF
1.26.0), so `tools/check_figures.py` shows that this repository draws the manuscript's figures with the same words and
numbers; it is not a comparison with the typeset journal figures. The manuscript's `answered_subset.pdf`,
`brief_verdicts.pdf` and the panels of Fig. 1a,b were drawn with Matplotlib 3.9.2: in this repository's drawings of them, a few labels sit less than
half a point away from the manuscript's. The numbers were
extracted from the manuscript's LaTeX source, every number token from the abstract on, and each was keyed to its ledger
entry or given a note; `python tools/check_numbers.py --manuscript` with the manuscript's `.tex` file repeats the
extraction and fails on any number the table does not list.

## The numbers that are not results

Of the 836 numbers, 649 are results, keyed to the ledger. The other 187 carry a `note` that says what they are:
**name** (100), part of a name, such as a model version or a licence; **label** (36), a label or position, such as the
95 of "95% interval", a fold or a step number; **prompt** (26), a number inside a prompt's text, which
`tools/prompt_notes.py` checks word for word; **definition** (21), a fixed number of a definition or setting, such as
the Brier score's range of 0 to 2; **provenance** (3), a fact about a source that no file the analyses read holds
(SIGNOR's export of 4 November 2026, twice; the number of resources OmniPath combines); and **bound** (1), a limit the
text states ("within 5%"), with the ledger's value that lies inside it.

## The labels, and where the paper shows each item

The code, the ledger's sources and the `where` column name an item of the paper by its label in the manuscript's
source, which stays the same when the paper's numbering changes. In the manuscript these files come from, the labels
stand for the items below. The figures are numbered in one more place, `python -m figures --list`.

| Label | In the paper | What it is |
|---|---|---|
| `abstract` | abstract and main text | the text before the Methods, with the legends of Figs. 1 and 2 |
| `fig:one` | Fig. 1 (`brief_fig1`) | cost, time and confidence against the language models |
| `fig:two` | Fig. 2 (`brief_fig2`) | prompt steps, passages, abstract against paper, text-mined interactions |
| `m:benchmarks`: `m:signor`, `m:excluded`, `m:proclaim`, `m:cdb`, `m:folds` | Methods, "Benchmarks" | the SIGNOR benchmark and its excluded records, ProClaim-eval, connectomeDB2025, training and validation sets |
| `m:statements` (also `m:rendering`), `m:passages` | Methods, "Statements and evidence" | statements and evidence; MedCPT passages |
| `m:model`, `m:others` | Methods, "Decision model and serving" | the decision model and its serving, with the check of requests scored together; the other decision models |
| `m:prompts` (also `m:guidelines`), `m:loop` | Methods | the prompts and the guideline prompts; the self-improvement protocol |
| `m:models` | Methods | the three language models |
| `m:evaluation` | Methods | evaluation |
| `m:costtime` (also `m:cost`, `m:time`) | Methods | cost and time |
| `m:textmined`: `m:sample`, `m:indra`, `m:facts` (also `m:paperfacts`, `m:similar`), `m:partners`, `m:review` | Methods, "Text-mined interactions" | the eleven genes, interactions and sentences, what the decision model is told about each name, curated and new interactions, the expert review |
| `data_availability` | Data availability | the data's licences |
| `sn:background` | Supplementary Note 1 | background |
| `sn:models` | Supplementary Note 2 | the other decision models |
| `sn:signor` | Supplementary Note 3 | how the SIGNOR benchmark was built |
| `r:models` | Supplementary Note 4 | the decision model against the language models: accuracy, cost and time |
| `r:confidence` | Supplementary Note 5 | confidence and calibration |
| `r:thresholds` | Supplementary Note 6 | acceptance thresholds |
| `r:steps` | Supplementary Note 7 | what each step of the prompt adds, and the two further runs on the test halves |
| `sn:prompts` | Supplementary Note 8 | the prompts of the two benchmarks (`make prompt-notes`) |
| `r:fulltext` | Supplementary Note 9 | abstract against paper |
| `r:belief` | Supplementary Note 10 | text mining: INDRA belief and the decision model |
| `sn:names` | Supplementary Note 11 | what the decision model is told about each name |
| `r:pln` | Supplementary Note 12 | the case study of PLN |
| `r:errors` | Supplementary Note 13 | curation errors the decision model detects: ProClaim-eval and the excluded SIGNOR records |
| `sd:discussion` | Supplementary Discussion | |
| `fig:approach` | Supplementary Fig. 1 (`method`) | verifying a statement against its paper |
| `ed:benchmarks` | Supplementary Fig. 2 (`benchmarks`) | the two benchmarks and their sets |
| `ed:unanswered` | Supplementary Fig. 3 (`unanswered`) | statements left unanswered |
| `sf:answered` | Supplementary Fig. 4 (`answered_subset`) | accuracy on the statements one language model answered |
| `ed:thresholds` | Supplementary Fig. 5 (`ed_thresholds`) | acceptance thresholds and agreement |
| `fig:curves` | Supplementary Fig. 6 (`brief_cdb_curves`) | rejecting false statements on connectomeDB2025 |
| `fig:fulltext` | Supplementary Fig. 7 (`brief_abstract_vs_paper`) | the paper against its abstract |
| `sf:indra` | Supplementary Fig. 8 (`supp_indra`) | how INDRA's data are structured |
| `fig:belief` | Supplementary Fig. 9 (`brief_indra_belief`) | INDRA belief by OmniPath status, and sentences per new interaction |
| `sf:beliefvalues` | Supplementary Fig. 10 (`supp_belief_values`) | belief by number of sentences |
| `ed:grounding` | Supplementary Fig. 11 (`ed_grounding`) | what a gene's abbreviations mean |
| `fig:pln` | Supplementary Fig. 12 (`pln`) | the partners of PLN |
| `ed:example` | Supplementary Fig. 13 (`ed_example`) | one text-mined interaction verified |
| `ed:recovery` | Supplementary Fig. 14 (`ed_recovery`) | recovery of curated partners along each ranking |
| `fig:verdicts` | Supplementary Fig. 15 (`brief_verdicts`) | verdicts on decoys, curators' rejections and excluded SIGNOR records |
| `st:models` | Supplementary Table 1 (`models.tex`) | the other decision models |
| `st:proclaimmodels` | Supplementary Table 2 (`proclaim_models.tex`) | the four models on ProClaim-eval |
| `ed:paired` | Supplementary Table 3 (`paired.tex`) | paired differences in accuracy |
| `ed:metrics` | Supplementary Table 4 (`metrics.tex`) | every model and prompt |
| `st:calibration` | Supplementary Table 5 (`calibration.tex`) | calibration of the four models on the statements each answered |
| `st:tokens` | Supplementary Table 6 (`tokens.tex`) | tokens, cost and time |
| `st:proclaim` | Supplementary Table 7 (`proclaim.tex`) | the decision model's prompts on ProClaim-eval |
| `st:fixes` | Supplementary Table 8 (`fixes.tex`) | the fixes the self-improvement loop tested |
| `st:fulltext` | Supplementary Table 9 (`fulltext.tex`) | accuracy by full-text access |
| `st:indracat` | Supplementary Table 10 (`indra_categories.tex`) | INDRA error categories |
| `st:excluded` | Supplementary Table 11 (`excluded.tex`) | excluded SIGNOR records |
