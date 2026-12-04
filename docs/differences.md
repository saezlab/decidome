# What can differ from the paper

[Back to the README](../README.md)

Level a computes the paper's numbers from shipped files and is expected to give them exactly, with the two exceptions
below. Levels b and c depend on sources and models that change, and report what changed.

## Level a on another machine

**Numbers.** Measured on a Mac (Apple silicon) and on Linux (x86-64): 3,064 of the ledger's 3,079 numbers are
identical to the last bit, and 10 more to nine digits. The other five come from the two Bayesian models of the paper
against its abstract, whose draws differ between platforms:

- two print differently, the odds ratios of the mixed model of Supplementary Note 9: 4.57 (2.43--9.22) and 2.87
  (1.27--7.01) on the Mac, 4.56 (2.43--9.13) and 2.87 (1.27--7.21) on Linux. The Monte Carlo standard error of the two
  upper ends is 0.1;
- three differ only below what is printed.

`make check` allows the Bayesian models' numbers one unit in the last printed digit, and the upper ends of the mixed
model's two intervals five units. The tables are identical on both platforms.

**Figures.** The figures use Arial. Where it is missing they are set in Liberation Sans or Arimo if one of them is
installed: both have Arial's letter widths, so every drawing keeps its layout (checked with Liberation Sans). With
none of the three, matplotlib falls back to DejaVu Sans, whose letters are wider: the numbers are the same, but some
labels overrun their boxes, and Figs. 1 and 2, whose panels are cut at fixed rectangles, lose the end of a few labels.
`python -m figures` then says which font it used. The two figures laid out by Graphviz take the font that fontconfig
gives for Arial. Without poppler, `make check-figures` compares page sizes and numbers but not fonts and words.

## A rebuild or a new run (levels b and c)

- **Sources change.** PubMed corrects titles and abstracts and marks retractions; Europe PMC adds or withdraws
  open-access full texts and changes its rendering; SIGNOR, INDRA, OmniPath and HGNC grow and revise. The SIGNOR
  snapshot came from a local mirror of Europe PMC's API (5 November 2026) that keeps no history. `make drift` reports
  every change.
- **SIGNOR's export of 4 November 2026 is not shipped** (it carries curators' evidence sentences, which are quoted from
  the papers). A newer export gives a different set of candidate relations.
- **Passages depend on the device.** CUDA reproduces them; CPU and Apple GPUs change a few lines.
- **GLiDE batches requests** (up to 16 are scored together). A re-run changes some probabilities slightly, by at most
  0.07 in the paper's check, and verdicts near 0.5 can flip (18 of 7,904; `results/batching/`).
- **Language models are not repeatable**, and their providers may retire the versions used.
- **The SIGNOR construction's language models** write other decoys on every run, and the paper's run cannot be
  replayed.
