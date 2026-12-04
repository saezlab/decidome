# One request per batch

The decision model's server scores the requests that arrive together in one batch, of up to 16, and the probability it
returns for a request can depend slightly on the others in its batch (Methods, "Decision model and serving"). To
measure this, the training halves of both benchmarks were scored again, with the plain question, the guideline
prompt on the full text and on passages, and SIGNOR's optimised prompt, by a GLiDE server that never batches (one
request at a time, one client, an empty request cache; `serving/jobs/batching_check.sh`). Then 500 of these requests, drawn at random (seed 0), were sent a second time,
again one at a time and uncached. `python -m analysis.batching` computes the paper's numbers from these files.

## `one_request_per_batch.tsv`

One row per statement and method (7,904 rows: 1,226 SIGNOR statements with four methods, 1,000 connectomeDB2025
statements with three), tab-separated:

| Column | Meaning |
|---|---|
| `benchmark` | `signor` or `cdb` |
| `method` | the method (`prompts/methods.yaml`): `plain`, `guideline`, `guideline_passages`, `optimized` |
| `statement_id` | the statement, as in `results/answers/` (for SIGNOR the opaque id a method sees) |
| `paper_id` | its paper's PubMed ID |
| `label` | the gold label (`SUPPORT` or `REFUTE`, from `data/<benchmark>/train.jsonl`) |
| `p_batched` | P(supported) as the paper's run returned it, batched (equal to `results/answers/glide/<benchmark>/<method>_train.jsonl`) |
| `p_unbatched` | P(supported) with one request per batch |
| `difference_unbatched_minus_batched` | `p_unbatched - p_batched` |
| `verdict_batched`, `verdict_unbatched` | the verdicts: `SUPPORT` when P >= 0.5 |

## `repeat_500.jsonl`

One line per repeated request, then a last line with the server's counters:

| Field | Meaning |
|---|---|
| `benchmark`, `method`, `claim_id` | the statement and method, as above |
| `hash` | the method's hash (`results/methods.json`) |
| `input` | the fingerprint of the statement as the method received it (as in `results/answers/`) |
| `key` | the request's cache key (`verifier/cache.py`) |
| `label`, `p` | the verdict and P(supported) returned the second time |

The last line: `server_before` and `server_after` (requests and batches the server had answered, and its busy
seconds, before and after the 500 requests; the server's start time is not kept), `max_batch` (1), `sample` (500) and
`seed` (0).

No paper text is in these files: identifiers, labels, probabilities and counters only.
