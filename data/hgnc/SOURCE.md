# HGNC gene names: source

`names.json`: for each of the 19,299 approved human protein-coding gene symbols, its approved name (`name`), alias
symbols and names (`aliases`), previous symbols and names (`previous`) and HGNC gene groups (`groups`). Built from
HGNC's complete set, downloaded on 23 October 2026 (file dated 16 October 2026) from
https://storage.googleapis.com/public-download-files/hgnc/tsv/tsv/hgnc_complete_set.txt. SHA-256 of `names.json`:
`f19f364ff3c8a62b0bdf74873fd9aed85b026ea2396b02610ee976889c48eae1`.

HGNC releases its data under CC0 (https://www.genenames.org/about/license/) and asks to be cited. HGNC changes daily:
`python -m build.hgnc` rebuilds the file from the current download, which will differ from this one.
