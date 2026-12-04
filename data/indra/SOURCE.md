# INDRA: what was retrieved, and the text-free tables made from it

Source: the INDRA Discovery API (`https://discovery.indra.bio/api/get_statements`), every statement (mechanistic
interaction) with the gene as an agent, up to 100 pieces of evidence each, for PLN (29 October 2026) and the ten
sampled genes (11 November 2026); PubMed (NCBI E-utilities) for the titles, abstracts and MeSH indexing of the papers;
`NeuML/pubmedbert-base-embeddings` at revision `b79526d6ef3645e0df4530322e266f24c829f5ef` for the embeddings.
`sources.json` records, per gene, the retrieval date, the number of statements and papers, and the SHA-256 of
INDRA's reply and of the PubMed records, so that a rebuild can be compared with what the paper used. INDRA's database
changes with every update; a new download will differ.

INDRA's sentences, the papers' titles and abstracts, and the embeddings are not shipped (they quote the papers).
`python -m build.indra` rebuilds them into `work/indra/<GENE>/` (network) and remakes every table below.

| File | One line or row | Fields |
|---|---|---|
| `genes/<GENE>/statements.jsonl` | an INDRA statement, in INDRA's order | `matches_hash` (INDRA's hash), `type`, `fields` (the names the decision model is told: subject, object, enzyme, substrate, members, activity, residue, position), `partners` (the other entities' names), `agent_namespaces` (each entity's database namespaces), `belief` (INDRA's belief score) |
| `genes/<GENE>/evidence.tsv` | a piece of evidence, in INDRA's order, repeats dropped | `item_id` (statement hash and source hash: the id of the decision model's answer), `matches_hash`, `order` (position within the statement), `pmid` (empty when INDRA gives none), `source_api` (the reader or database), `from_database` (1: imported from a database), `has_text` (1: has a sentence), `verified` (1: one of the first 10 text-mined sentences of its statement, which the decision model checked) |
| `genes/<GENE>/neighbours.json` | one key per line | `model`, `papers`, `k` (20), `pmids` (the gene's papers, sorted), `nearest` (each paper's 20 most similar papers, as positions in `pmids`, nearest first), `definitions` (per paper, the long forms its title or abstract defines for each abbreviation), `definitions_all` (counts over all papers) |
| `genes/<GENE>/neighbours_check.json` | | the label-free check of the similar papers (absent for NKX6-1, whose papers define none of its abbreviations) |
| `genes/PLN/paper_map.tsv` | a paper | `pmid`, `x`, `y`: a 2-D UMAP projection of the embeddings (15 neighbours, minimum distance 0.1, cosine, seed 42), for display only |
| `sample/pool.tsv` | an approved protein-coding gene (HGNC) | `gene`, `curated_partners` (in OmniPath, `build/omnipath.py`), `eligible` (at least 10, PLN excluded), `gene_groups` |
| `sample/order.tsv` | an eligible gene | `order`, `sampled` (1 for the first ten), `gene`, `curated_partners`, `gene_groups`: the eligible genes shuffled with seed 0 |

Terms: INDRA's statements, hashes and beliefs are shipped as identifiers and numbers; no terms of use for INDRA's
served content were found (see DATA_LICENSES.md). PubMed identifiers and abbreviation definitions are facts derived
from NLM's records (acknowledge NLM; MeSH as indexed in October and November 2026).
