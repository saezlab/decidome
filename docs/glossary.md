# Words used in this repository

[Back to the README](../README.md)

| Word | Meaning |
|---|---|
| decision model | a language model that returns a probability for each allowed answer instead of writing text. "The decision model" is GLiDE v1.2; mammoth-1 and pplx-decider-v1.1 are the two other decision models |
| re-curation | a set in which experts accepted or rejected existing statements: the connectomeDB2025 test half and ProClaim-eval |
| method | a prompt together with the text it reads, by its name in the answers' file names, such as `plain`, `guideline_passages` or `optimized` ([results/README.md](../results/README.md) lists them; `prompts/methods.yaml`) |
| plain question, guideline prompt, optimised prompt | the three prompts: the bare question whether the paper supports the statement; the question with the resource's curation rules; and the guideline prompt on MedCPT passages with the fix the self-improvement loop kept (on connectomeDB2025 it kept none, so the optimised prompt is the guideline prompt on passages) |
| ledger | `outputs/numbers.json`: every number the analyses compute, under a key such as `models.cdb.glide.optimized.accuracy` (`analysis/ledger.py`) |
| training half, test half | each benchmark is split by paper and protein pair into two halves that share neither. The training half is in five folds: folds 1-3 are the **training set** (the self-improvement agent read its errors there) and folds 4-5 the **validation set** (a fix was kept only if it raised accuracy there). The test half was kept for the evaluation |
| decoy | a false SIGNOR statement that a language model wrote from the true statement's paper |
| excluded records | the SIGNOR records left out while the benchmark was built (no evidence in the text, a protein not named, a conflict, or flagged by the decoy writer); the decision model was also run on them |
| ProClaim-eval | a published evaluation set of statements about proteins, each with its paper and a true-or-false label that experts gave, distributed by the ProClaim authors (`data/proclaim/SOURCE.md`). Its 95 SIGNOR statements are a re-curated subset of SIGNOR: the paper reports the models' accuracy on SIGNOR on these statements |
| later methods | two further methods asked on the test halves (`later_methods`), each with its reference method asked again in the same run: on connectomeDB2025 the best fix the loop tested and did not keep (`tested_fix`), on SIGNOR the optimised prompt on all available text in place of the passages (`optimized_fulltext`). They are listed apart from the evaluation's methods (`prompts/methods.yaml`, `later_methods`; `results/README.md`) |
| MedCPT passages | the sentences of a paper most relevant to the statement, as MedCPT (NCBI's biomedical cross-encoder, which scores a text against a query) ranks them, up to 2,000 of GLiDE's tokens. Some methods read them in place of the full text |
| snapshot | the titles, abstracts and full texts of every candidate SIGNOR paper, taken once from Europe PMC (5 November 2026) and kept unchanged for the whole study (`build/signor/freeze.py`) |
| fingerprint | a hash of a statement with all the fields a method received, texts included (`input` in every answer line). A rebuilt statement with the same fingerprint is the statement that was answered |
| recorded replies | each model's reply to every request behind the shipped answers, under a key computed from the request's content (`results/replies/`; no paper text). A **replay** rebuilds the requests and answers them from the recorded replies, without a model |
| request cache | where the verifier keeps the replies while it runs (`requests.sqlite` in each run's folder), so an identical request is answered once; the recorded replies are the paper's runs' caches |
| drift | what a rebuild of level b finds changed since the paper: statements whose fingerprint differs, papers that gained or lost a full text (`make drift`) |
| batching | GLiDE's server scores up to 16 requests together, and a probability can depend slightly on the other requests in its batch ([differences.md](differences.md)) |
| twin request | two statements of one run whose requests were byte for byte the same and were sent at the same time: the cache kept one answer, and the other statement's shipped answer differs from it by batching |
