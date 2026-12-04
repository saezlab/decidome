# SIGNOR: sources

## SIGNOR data

The benchmark's true statements are SIGNOR relations. Two files were downloaded from SIGNOR's website
(https://signor.uniroma2.it) on 4 November 2026:

| File | What | SHA-256 of the compressed file | SHA-256 of the uncompressed file |
|---|---|---|---|
| `signor_causalTab.txt.gz` | SIGNOR's causal export (MITAB, 39,867 lines): every step of the construction reads it | `36cbcaf1ac8e4df54fdeaf5f13bdacb25130bb7889885429ed4b210f675b1065` | `ebb54582832d07440aedd7472269e4b8785b39f9c5ce823f6f1c3205c51b5022` |
| `signor_human_2026-11-04.tsv.gz` | SIGNOR's full human data (https://signor.uniroma2.it/getData.php?organism=9606, 43,671 rows, no header), read for its DIRECT column only | `7695c3bd4527adf9cf93cb470bfab74076953dc2a1d068fb64859eeaf2b7e9ec` | `399a2cc4982f188bd7098a8ed655416b993a11618f654425144694ef72e823ac` |

Neither file is in this repository: both carry the curators' evidence sentences, which are quoted from the papers,
and the files derived from them here are shared under CC BY-NC 4.0 (`DATA_LICENSES.md`). SIGNOR's current exports may
differ from these; the SHA-256 values above tell whether a downloaded file is the one we used.

SIGNOR's curation manual (July 2021) and its score documentation (SIGNOR 3.0) were read when the guideline prompt was
written. They were taken from the Internet Archive's copy of SIGNOR's Documentation page
(https://web.archive.org/web/20260712121828/https://signor.uniroma2.it/documentation/), on 30 October 2026, and are
not in this repository (no licence is stated for them). SHA-256: manual
`b30491b1d61cbca8ede75c7b188bd5865c81fbbf793663d4931cd1b7fb3a2e28`, score documentation
`baa44f2537b2290d6320507ef1c32e19e9af2804b4f8cb3aa9a4f343b9f9ff05`.

## Papers

Every paper of a candidate relation was frozen from Europe PMC's REST API on 5 November 2026 (title, abstract,
publication types, open-access status and, for open-access papers whose body has 500 words or more, the full text
with figure and table legends). The texts are not in this repository; `construction/frozen_manifest.json` holds the
SHA-256 of every frozen Europe PMC reply and paper record, so a new download can be compared with ours file by file.

## Protein names

`aliases.json`: for each gene symbol of the benchmark, the protein names and gene synonyms of its reviewed human
UniProt entry (UniProt REST API, retrieved in October 2026; the UniProt release was not recorded).

## Licences

SIGNOR's data: see `DATA_LICENSES.md` (CC BY-NC 4.0, the stricter of the two licences stated for SIGNOR:
CC BY 4.0 on SIGNOR's own page, CC BY-NC 4.0 in two registries). UniProt: CC BY 4.0. The false statements were
written by a language model (Claude Opus 5.5).
