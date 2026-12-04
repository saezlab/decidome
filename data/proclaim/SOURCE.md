# ProClaim-eval: source

`proclaim_eval.zip` is the ProClaim-eval dataset exactly as its authors distribute it:
https://github.com/saezlab/ProClaim, file `datasets/proclaim_eval.zip`, commit
`291677dc2519377a9a67556e8ed2552cfb1cc48e`, downloaded on 20 October 2026. SHA-256 of the zip:
`c32cfaf7b4d4a0ddbb18f1f5a5bcb084f53f52b14dcd0cb953027df5d19c6d65`. Licence: GPL-3.0 (the repository's licence;
its text, the repository's `LICENSE.txt` at that commit, is `LICENSE` here).

The authors keep the statements and their labels in this password-protected zip so that web crawlers do not collect
them, publish the password in their repository's `datasets/README.md` (it is `proclaim-eval`), and ask that the
unpacked files not be redistributed in plain text. This repository follows that request: it holds only the zip.
`python -m build.proclaim labels` unpacks it and writes the labels of the statements we used to `work/`
(git-ignored); `make paper` runs it first.

We used `signor.csv`, ProClaim-eval's SIGNOR subset: 101 statements "A directly activates (inhibits) B" from 65 SIGNOR
records and 59 papers. The 6 statements whose paper or protein pair is in our SIGNOR training half were left out; the
other 95 (55 papers) were answered (`results/answers/glide/proclaim/`, with opaque ids).

`papers_fulltext.json`: for each of these 55 papers (PubMed ID), whether it had an open-access full text of 500 words or
more when the statements were run (2 had one).

`aliases.json`: gene symbol -> its UniProt protein names and gene synonyms, for the 76 genes of these statements, as
they were when the statements were run (48 as in `data/signor/aliases.json`; 28 from the reviewed human UniProt entry).
The MedCPT query of a statement lists these names, so the passages rebuild exactly without a network;
`python -m build.proclaim aliases --fetch` asks UniProt again and lists the genes whose names have changed. The file
holds names only (UniProt, CC BY 4.0, `DATA_LICENSES.md`), no statement and no label.
