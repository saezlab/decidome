# FamPlex relations

`relations.csv` is FamPlex's `relations.csv` (https://github.com/sorgerlab/famplex), downloaded on 11 November 2026
from the repository's default branch; the commit was not recorded at download. The file's SHA-256 is
`8ff814d1fd238b41f8d40eac0d5f868d46d54966f4c27a12351f8314adc07924` and its git blob hash (`git hash-object`) is
`9bd0d3446e64908cc3a94482ed47285d59b478fa`, which identifies the FamPlex commits that contain this exact file.
`python -m build.famplex fetch --ref <commit> && python -m build.famplex check` compares a download with it.

The study uses the `isa` and `partof` rows whose parent is a FamPlex entry, followed down to HGNC genes, as a
family's members (`verifier/indra/facts.py` `members`).

Licence: CC0 (FamPlex; Bachman et al., BMC Bioinformatics 2018).
