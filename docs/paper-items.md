# Where each item of the paper comes from

[Back to the README](../README.md) · see also: [level a](level-a-paper.md),
[reference/README.md](../reference/README.md)

Every number that a figure or the text prints is a key of the ledger, `outputs/numbers.json`, and
`reference/text_numbers.tsv` maps each number of the manuscript to its key. The figure files carry the manuscript's
own file names (such as `method`, `brief_fig1`, `ed_*` and `supp_*`), so that the manuscript can include them
unchanged. `python -m figures --list` prints each figure script with the file it writes, and
[reference/README.md](../reference/README.md) lists the labels by which the code names the paper's items.

| Paper item | Code | Output |
|---|---|---|
| Graphical abstract | `figures/graphical_abstract.py` | `outputs/figures/graphical_abstract.pdf` |
| Fig. 1, the decision model against the language models: accuracy, cost, time and confidence | `analysis/comparison.py`, `analysis/cost_time.py`, `analysis/thresholds.py`; `figures/display_language_models.py` (a and b drawn by `figures/cost_accuracy.py`, c and d by `figures/rejection_calibration.py`) | `outputs/figures/brief_fig1.pdf` |
| Fig. 2, the steps of the prompt, passages, abstract against paper, text-mined interactions | `analysis/comparison.py`, `analysis/errors.py`, `analysis/later_runs.py`, `analysis/cost_time.py`, `analysis/fulltext.py`, `analysis/indra.py`; `figures/display_accuracy_interactions.py` (a to c drawn by `figures/steps_panel.py`, `passages_panel.py` and `abstract_paper_panel.py`, d and e by `figures/indra_belief.py`) | `outputs/figures/brief_fig2.pdf` |
| Supplementary Fig. 1, the approach | `figures/approach.py` | `outputs/figures/method.pdf` |
| Supplementary Fig. 2, the benchmarks | `analysis/benchmarks.py`, `analysis/errors.py`; `figures/benchmarks.py` | `outputs/figures/benchmarks.pdf` |
| Supplementary Fig. 3, statements left unanswered | `analysis/comparison.py`; `figures/unanswered.py` | `outputs/figures/unanswered.pdf` |
| Supplementary Fig. 4, the statements Claude Opus 5.5 answered | `analysis/comparison.py`; `figures/answered_subset.py` | `outputs/figures/answered_subset.pdf` |
| Supplementary Fig. 5, thresholds and agreement | `analysis/thresholds.py`; `figures/thresholds.py` | `outputs/figures/ed_thresholds.pdf` |
| Supplementary Fig. 6, rejecting false statements on connectomeDB2025 | `analysis/thresholds.py`; `figures/rejection_calibration.py` | `outputs/figures/brief_cdb_curves.pdf` |
| Supplementary Fig. 7, the paper against its abstract | `analysis/fulltext.py`; `figures/abstract_vs_paper.py` (two panels put together by `figures/compose.py`) | `outputs/figures/brief_abstract_vs_paper.pdf` |
| Supplementary Fig. 8, INDRA's data | `analysis/indra.py`; `figures/indra_structure.py` | `outputs/figures/supp_indra.pdf` |
| Supplementary Fig. 9, INDRA belief by OmniPath status and sentences per new interaction | `analysis/indra.py`; `figures/indra_belief.py` | `outputs/figures/brief_indra_belief.pdf` |
| Supplementary Fig. 10, belief by number of sentences | `analysis/indra.py`; `figures/belief_values.py` | `outputs/figures/supp_belief_values.pdf` |
| Supplementary Fig. 11, what PLN's abbreviations mean | `analysis/pln.py`; `figures/grounding.py` | `outputs/figures/ed_grounding.pdf` |
| Supplementary Fig. 12, PLN's partners | `analysis/pln.py`; `figures/pln_partners.py` | `outputs/figures/pln.pdf` |
| Supplementary Fig. 13, a worked example | `analysis/pln.py`; `figures/example_interaction.py` | `outputs/figures/ed_example.pdf` |
| Supplementary Fig. 14, recovery of curated partners | `analysis/pln.py`; `figures/recovery.py` | `outputs/figures/ed_recovery.pdf` |
| Supplementary Fig. 15, verdicts on decoys, rejections and excluded records | `analysis/comparison.py`, `analysis/errors.py`; `figures/verdicts.py` | `outputs/figures/brief_verdicts.pdf` |
| Supplementary Table 1, other decision models | `analysis/decision_models.py`; `analysis/tables.py` | `outputs/tables/models.tex` |
| Supplementary Table 2, the four models on ProClaim-eval | `analysis/comparison.py`; `analysis/tables.py` | `outputs/tables/proclaim_models.tex` |
| Supplementary Table 3, paired differences | `analysis/comparison.py`; `analysis/tables.py` | `outputs/tables/paired.tex` |
| Supplementary Table 4, every model and prompt | `analysis/comparison.py`; `analysis/tables.py` | `outputs/tables/metrics.tex` |
| Supplementary Table 5, calibration on the statements each model answered | `analysis/thresholds.py`; `analysis/tables.py` | `outputs/tables/calibration.tex` |
| Supplementary Table 6, tokens, cost and time | `analysis/cost_time.py`; `analysis/tables.py` | `outputs/tables/tokens.tex` |
| Supplementary Table 7, the decision model's prompts on ProClaim-eval | `analysis/errors.py`; `analysis/tables.py` | `outputs/tables/proclaim.tex` |
| Supplementary Table 8, the loop's fixes | `analysis/self_improvement.py`; `analysis/tables.py` | `outputs/tables/fixes.tex` |
| Supplementary Table 9, accuracy by full-text access | `analysis/fulltext.py`; `analysis/tables.py` | `outputs/tables/fulltext.tex` |
| Supplementary Table 10, INDRA error categories | `analysis/indra.py` | `outputs/tables/indra_categories.tex` |
| Supplementary Table 11, excluded SIGNOR records | `analysis/errors.py`; `analysis/tables.py` | `outputs/tables/excluded.tex` |
| Every Supplementary Table on one page each, to look at | `analysis/tables.py` | `outputs/tables/all_tables.tex` |
| The two further runs on the test halves (Fig. 2a,b; Supplementary Note 7) | `analysis/later_runs.py` | `outputs/results/later_runs.json` |
| Numbers of the text, the legends, the Methods, the Supplementary Notes and the Supplementary Discussion | every module of `analysis/`; `analysis/external.yaml` for numbers from the literature | `outputs/numbers.json` (keys in `reference/text_numbers.tsv`) |
| Supplementary Note 8, the benchmarks' prompts | `prompts/`; `tools/prompt_notes.py` | `outputs/prompt_notes/prompts.tex` |
| Prompts not in the manuscript (language models' request, INDRA, benchmark construction, self-improvement) | `prompts/README.md` | |
