# connectomeDB2025: sources

## The curators' decisions

Supplementary Table 1 of Liu et al., "connectomeDB2025", Nucleic Acids Research 2025
(https://doi.org/10.1093/nar/gkaf1108), downloaded on 22 October 2026 from the paper's supplementary files on Europe PMC
(PMC12807709). SHA-256 of `Supplementary_table_1.xlsx`:
`58233347c579808956d8d2922cadbd40df3da48636bbad9a92f724c0a40e08d3`. Supplementary Table 2 (the per-species tables)
gave the mouse-to-human orthologue mapping. Neither table is in this repository.

Each statement is one curation decision of the table: an accepted ligand-receptor pair with the paper that supports
it (true), or a pair the curators rejected for that paper (false), with their rejection reason (`curator_comment`)
and the source database the pair came from (`source_db`).

## Gene symbols

Statements name the human gene. `symbol_map.json` records the mapping: `mapped` (a mouse-style symbol and the human
orthologue used, from connectomeDB2025's orthologue table or HGNC), `unmapped` (mouse genes without a human orthologue,
which keep their names) and `dropped_training` (two training statements whose pair, once mapped, equalled a test pair;
they were replaced).

Nine mouse-style symbols remain in the statements (six statements in each half). Six are listed
under `unmapped`. The other three (Ccl12, Ccl21c, Zp3r) are under `mapped`, each mapped to itself, because the
orthologue table maps each of them to its own name: none has a human orthologue.

## Source statistics

`source_stats.json`: per source collection of Supplementary Table 1, the distinct ligand-receptor pairs and those the
curators found without primary evidence, written by `python -m build.cdb source-stats --install` from the table above.

## Papers

PubMed titles and abstracts (NCBI E-utilities) and Europe PMC open-access full texts, retrieved between 22 October and
5 November 2026. The texts are not in this repository; `has_fulltext` in `train.jsonl` and `test.jsonl` records which
papers had an open-access full text then.

## Protein names

`aliases.json`: for each gene symbol, the protein names and gene synonyms of its reviewed human UniProt entry
(UniProt REST API, retrieved in October 2026; the UniProt release was not recorded).

## Licence

connectomeDB2025's terms (https://github.com/bioinfo-YCU/ConnectomeDB/blob/main/docs/policy.qmd) license its content
under CC BY-NC 4.0 and list redistribution among the commercial uses that need a separate licence; its Zenodo record
(https://zenodo.org/records/17282500) states CC BY 4.0 in its metadata and CC BY-NC 4.0 in its description; the paper
and its supplement are CC BY-NC. Everything in this folder, and every result about these statements, is for
non-commercial use (`DATA_LICENSES.md`). UniProt names: CC BY 4.0.
