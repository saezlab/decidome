# Level a: the paper from the shipped answers

[Back to the README](../README.md) · before: [setup](setup.md) · next: [level b](level-b-data.md)

Every table, figure and number of the paper is computed from the shipped files (`data/`, `results/`, `prompts/`), on
a laptop, without network and without a model.

```
make setup     # once
make paper     # outputs/: numbers, results, tables, figures, prompt note
make check     # the tests, and every comparison with the manuscript
```

## What `make paper` does

Four steps, all offline; each is a target of its own (`make help`):

1. `python -m build.proclaim labels` derives the ProClaim-eval labels from the archive its authors distribute
   (`data/proclaim/`). They ask that the labels not be redistributed in plain text, so the labels are written to
   `work/`.
2. `python -m analysis` runs every analysis in a fixed order and records every number in the **ledger**,
   `outputs/numbers.json` (with `outputs/numbers.tsv` beside it, to read). It saves each analysis's full results in
   `outputs/results/` and writes the Supplementary Tables to `outputs/tables/`. `python -m analysis --only indra,pln`
   reruns some modules.
3. `python -m figures` draws every figure from `outputs/results/` into `outputs/figures/` (PDF and PNG). Figs. 1 and 2
   are put together last, from panels of the figures drawn before them, and Supplementary Fig. 7 from two parts of the
   chart `figures/abstract_vs_paper.py` draws (`figures/compose.py`).
4. `python tools/prompt_notes.py` typesets the prompt blocks of Supplementary Note 8 from `prompts/` into
   `outputs/prompt_notes/prompts.tex`.

`make paper` takes about 5 minutes on a laptop, most of it for the bootstrap intervals and for the Bayesian models
that compare the decision model's accuracy on a paper with its accuracy on the abstract alone; the figures take
seconds. [paper-items.md](paper-items.md) lists the code and the output file behind each item of the paper.

**Expected messages.** `make paper` prints three lines that are not errors:

- "labels only: the ProClaim-eval statements need the papers' texts, which only level b fetches": `make paper` needs
  the labels only.
- PyMC's "The effective sample size per chain is smaller than 100 for some parameters", from one of the Bayesian
  models. Every fit converged: its largest R-hat (at most 1.002) and its divergences (none) are in
  `outputs/results/fulltext.json`, under `abstract_against_paper`.
- "note: cdb panel, threshold label 0.5 crosses a line": in Supplementary Fig. 5b this label cannot be placed clear of
  every line and is drawn with a white halo, as in the paper's figure.

**Looking at the tables.** `outputs/tables/*.tex` are the manuscript's own table files, LaTeX tabulars without
captions. `outputs/tables/all_tables.tex` prints them all under short titles:
`cd outputs/tables && pdflatex all_tables.tex` (optional; needs a LaTeX installation).

## What `make check` compares

| Check | What it compares | Expected |
|---|---|---|
| `make test` (`pytest`) | unit tests of the code; the golden values of the paper's numbers (`tests/golden/paper_numbers.json`); the acceptance tests | all pass; five are skipped at level a (one needs the manuscript, four the packages of levels b and c) |
| `make scan` | the tree: no keys, private paths or hosts, e-mail addresses, files that must not ship | clean |
| `make check-numbers` | every number of the manuscript's text, captions and Supplementary Notes (`reference/text_numbers.tsv`) against the ledger, in the format the manuscript prints it | 836 numbers listed; the 649 that are results all equal; the other 187 are not results (model versions, labels, numbers inside prompts, definitions) |
| `make check-tables` | `outputs/tables/*.tex` against the manuscript's tables in `reference/tables/` | 11 of 11 identical, byte for byte |
| `make check-figures` | every figure: one page, the manuscript's size, every number it prints equal to the ledger and, with poppler installed, embedded fonts and the same words as `reference/figures/` | 18 of 18 |

[reference/README.md](../reference/README.md) describes the reference files and says which manuscript version they
come from. With the manuscript's source at hand, `make check-numbers check-prompts MANUSCRIPT=path/to/manuscript.tex`
also checks that the manuscript holds exactly the numbers of `reference/text_numbers.tsv` and prints every prompt of
`prompts/` word for word.

**The scan is for the maintainers**, before publication. Two of its lines are expected: "private words checked: 0"
(it looks for the maintainers' names and machines only when given them, `python tools/scan_release.py --help`) and
the "review" lines, which list long JSON text fields for a person to read once.

## On another machine

The tables and all numbers but two print the same on macOS (Apple silicon) and Linux (x86-64). The two are odds ratios
of a Bayesian model, whose draws differ between platforms, and `make check` allows for them. The figures need Arial,
or a font of its letter widths, to keep every label whole. [differences.md](differences.md) gives the measurements.
