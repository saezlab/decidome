# OmniPath: the curated partners of PLN and the sampled genes

Source: OmniPath's web service (`https://omnipathdb.org`), retrieved on 11 November 2026: interactions (datasets
omnipath, pathwayextra, kinaseextra, ligrecextra, dorothea, collectri, tf_target), enzyme-substrate relations and
complexes, with sources and references; no licence filter was passed, so the service's default applied. `sources.json`
gives the URLs, the date and the row counts. The 57 MB download is not shipped; `python -m build.omnipath fetch`
downloads the current network, and `pool` and `tables` remake the files below from it (a new download will differ).

| File | Content |
|---|---|
| `partner_status.tsv` | every OmniPath partner of PLN and of the ten sampled genes: `gene`, `partner` (an OmniPath symbol; a complex of the interactions table is its members joined by "_"), `status` (curated, uncurated, text mining), `references` (papers behind at most 20 pairs, cited for the pair by a source that is neither text mining nor prediction), `resources` (every source listing the pair) |
| `summary.json` | the whole network: pairs, curated pairs (and those with a complex as one side), their references, and the same for gene pairs; the rule's settings |
| `sources.json` | what was retrieved, from where and when |

A pair counts as curated if a source that is neither text mining (REACH, Sparser and RLIMS-P via ProtMapper; ExTRI)
nor prediction (MIMP, CFinder) gives a reference to a paper that supports at most 20 pairs in OmniPath
(`build/omnipath.py`).

Terms: OmniPath's data carry the licences of its original resources, some non-commercial or share-alike (see
https://omnipathdb.org/info); `resources` names the sources behind each shipped pair. Cite OmniPath and the resources.
