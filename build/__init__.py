"""Rebuild what the repository cannot ship, from public sources, and construct the benchmarks.

Levels b and c of the repository. Each module is one step, run as `python -m build.<module>` from the repository
root; each writes into `work/` (git-ignored) and never over the shipped files in `data/` and `results/`, so that
`python -m build.drift` can compare a rebuild with what the paper used. Only an explicit `--install` (INDRA,
OmniPath, FamPlex, HGNC) writes into `data/`.

  texts       titles, abstracts and open-access full texts of the papers behind a set of statements
  passages    MedCPT passages: sentence segments, cross-encoder scores, the selection a method reads
  signor/     the SIGNOR benchmark: the frozen papers, candidates, evidence check, choice of papers, decoys
  cdb         the connectomeDB2025 benchmark from its Supplementary Tables, and the statistics of Table 1
  proclaim    ProClaim-eval's SIGNOR statements and labels, from the archive its authors distribute
  excluded    the SIGNOR records the construction set aside, as statements
  hgnc        HGNC's names of the protein-coding genes
  indra, omnipath, famplex   INDRA statements and evidence, curated partners, protein families
  drift       a rebuild in work/ against the shipped files

This file also keeps the folder a package: without it, PyPA's `build` package, installed in many environments,
would shadow it and `python -m build.<module>` would fail.
"""
