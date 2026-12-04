# Results

[Back to the README](../README.md) · what each file feeds: [docs/paper-items.md](../docs/paper-items.md)

What every model answered for every statement, with the token counts, timings and self-improvement runs the paper
reports. These files are the inputs of `make paper` (`python -m analysis`), which computes every number, table and
figure from them and from `data/`. They hold no text from the papers.

Names used throughout:

| Name | Method (`prompts/methods.yaml`) |
|---|---|
| `plain` | the plain question on the title, abstract and full text |
| `guideline` | the resource's guideline prompt on the same text |
| `guideline_passages` | the guideline prompt on MedCPT passages in place of the full text; on connectomeDB2025 this is the optimised prompt (the self-improvement loop kept no fix there) |
| `optimized` | SIGNOR only: the guideline prompt with the loop's fix X1, on MedCPT passages |
| `optimized_abstract`, `guideline_abstract` | the optimised prompt (SIGNOR) or the guideline prompt (connectomeDB2025) on the title and abstract alone |
| `optimized_fulltext` | SIGNOR only, asked on the test half in a run of its own: the optimised prompt on all available text (the abstract and any open-access full text) in place of the passages |
| `tested_fix` | connectomeDB2025 only, asked on the test half in a run of its own: the guideline prompt on MedCPT passages with fix X2, the fix with the largest validation gain among those the loop tested and did not keep |
| `<method>_again` | a method of the evaluation asked again in the run of a later method, as its reference: `optimized_again` (with `optimized_fulltext`) and `guideline_passages_again` (with `tested_fix`). These runs used other GPUs (NVIDIA A100, against the evaluation's H200) and GLiDE batches requests, so many probabilities differ slightly from the evaluation's (370 of 842 and 385 of 874, none by more than 0.07) and a few verdicts change (2 and 4) |

Splits: `train` is the training half (all five folds: the training set, folds 1-3, and the validation set, folds 4-5),
`test` the test half (`data/<benchmark>/{train,test}.jsonl`).
Models: `glide` (GLiDE v1.2, "the decision model"), `mammoth-1`, `pplx-decider-v1.1` (the two other decision models),
`claude-opus-5-5`, `gpt-6.1-sol`, `glm-5.3` (language models), and `glm-5.3-ebi`, GLM-5.3's second run on the test
halves, whose tokens give GLM-5.3's cost (below).

## `methods.json`

For each benchmark and method: `hash` (the identifier of the method in the paper's runs: a hash of everything that
reaches the model), `kind` (`plain` or `spec`), `prompt` (its file), `prompt_hash` (the content hash of a spec prompt,
as `verifier/prompts.py` computes it), `evidence` (`fulltext` or `abstract`), `passages` (`medcpt` or null);
`optimized_prompt` names the benchmark's optimised prompt, and `later_methods` holds the same fields for the two
further methods. Also `max_evidence` (characters of title, abstract, full text
and legends kept before the full text is cut), `evidence_version`, `passages_sha1_10` (the first 10 hexadecimal digits
of the SHA-1 of the MedCPT passage files of each half; the passages themselves quote the papers and are rebuilt by
`make passages`) and `self_improvement` (the hash of each prompt the loop ran, by the names used in
`self_improvement/`).

## `answers/<model>/<benchmark>/<method>_<split>.jsonl`

One line per statement and request, in the order the run wrote them (not the statement order: take the order from
`data/`).

| Field | Meaning |
|---|---|
| `claim_id` | the statement (`data/`); for SIGNOR, `sha1(claim_id)[:10]` of the id in `data/signor/` |
| `input` | fingerprint of the statement as it was passed to the method: the first 12 hexadecimal digits of the SHA-1 of all its fields, texts included (`verifier/runner.py`). A rebuilt statement with the same fingerprint is the one that was answered |
| `label` | the model's verdict: `SUPPORT`, `REFUTE`, or `NO_ANSWER` when it gave none. It is not the gold label, which is in `data/` |
| `p` | the probability that the paper supports the statement; null exactly when `label` is `NO_ANSWER`. A decision model's verdict is `SUPPORT` when `p` >= 0.5; a language model's is the verdict it stated, which some GLM-5.3 answers give against their `p` (7 on the test halves, 6 on ProClaim-eval, 5 in its second run) |
| `calls` | requests sent for the statement (1 for every method) |
| `no_answer` | language models only, on unanswered statements: why, as `refused: ... declined the request (category None)` (Claude Opus 5.5; Amazon Bedrock gave no category), `output cap reached: ...` with the output tokens and the reasoning characters (GLM-5.3; in its second run also the input tokens), or `no valid answer in the reply: ...` (one Claude Opus 5.5 answer; the start of the reply it kept is not shipped) |
| `kept` | mammoth-1 and pplx-decider-v1.1 only, when a request was cut to fit the model's input limit: `{"fulltext": [characters kept, characters available]}`, and `"captions"` in the same form where the figure legends were cut too |

Unanswered statements count as wrong in every comparison of the paper. GLM-5.3's second run (`glm-5.3-ebi`) asked the
test halves again with the same prompt and settings, on a server that counts the reasoning in the output tokens; its
verdicts enter no comparison and serve only to compare its accuracy with the scored run's (Supplementary Note on
cost).

| Model | SIGNOR | connectomeDB2025 | Splits |
|---|---|---|---|
| `glide` | plain, guideline, guideline_passages, optimized, optimized_abstract | plain, guideline, guideline_passages, guideline_abstract | train, test |
| `mammoth-1`, `pplx-decider-v1.1` | as GLiDE | as GLiDE | test |
| `claude-opus-5-5`, `gpt-6.1-sol` | plain, optimized | plain, guideline_passages | test |
| `glm-5.3` | optimized | guideline_passages | test |
| `glm-5.3-ebi`, GLM-5.3's second run | optimized | guideline_passages | test |
| `glide`, further runs | optimized_fulltext, optimized_again | tested_fix, guideline_passages_again | test |

Also:

- `answers/glide/proclaim/<method>.jsonl` (plain, guideline, guideline_passages, optimized; 95 lines each): GLiDE on
  ProClaim-eval's SIGNOR statements. `claim_id` is `pc-` and the first 10 hexadecimal digits of the SHA-1 of the
  ProClaim record id and sign; ProClaim's labels are not shipped (`data/proclaim/SOURCE.md`) and are derived offline
  by `make paper`.
- `answers/<language model>/proclaim/<method>.jsonl` (plain, optimized; 95 lines each): Claude Opus 5.5, GPT-6.1 sol
  and GLM-5.3 on the same statements, with the plain question and with SIGNOR's optimised prompt. The paper shows each
  language model with the more accurate of the two.
- `answers/glide/signor_excluded/<method>.jsonl` (plain, guideline_passages, optimized; 954 lines each): GLiDE on the
  SIGNOR records left out while building the benchmark (`data/signor/excluded.jsonl`; `claim_id` is its `id`).
- `answers/claude-opus-5-5/refusal_categories.jsonl` (283 lines): the 283 test statements Claude Opus 5.5 declined
  with the optimised prompt (66 SIGNOR, 217 connectomeDB2025), sent once more to read the reason for the refusal:
  `benchmark`, `method`, `claim_id`, `stop_reason` (`refusal` again, or `end_turn` when it answered this time),
  `refusal_category` (`bio` for all 234 refused again), `refusal_explanation` (always null), `input_tokens`,
  `output_tokens`. These answers are not scored: the paper counts the 283 as unanswered.

## `replies/<model>/`

The model's reply to every request behind the shipped answers, and to nothing else: one line per distinct request,
each request in one file only, in the order the run asked them: `key`, the SHA-1 of the request
(`verifier/cache.py`; the request itself quotes the papers, so it is not shipped and a replay rebuilds it), and
`response`, the reply as the model's server or API returned it (the answers with their probabilities, the tokens
counted, the time taken). No reply holds paper text: GLM-5.3's thinking text is left out, its length and token count
stay. `make replay` answers the rebuilt requests from these files
([docs/level-c-models.md](../docs/level-c-models.md)); `tokens/` is read from them.

| File | The replies of |
|---|---|
| `<model>/benchmarks.jsonl` | the model's runs on the benchmarks; for GLiDE also on ProClaim-eval and the excluded SIGNOR records |
| `<model>/proclaim.jsonl` | the three language models' runs on ProClaim-eval |
| `glm-5.3-ebi/benchmarks.jsonl` | GLM-5.3's second run on the test halves |
| `glide/abstract_arm.jsonl` | GLiDE's run of the methods on the title and abstract alone (`optimized_abstract`, `guideline_abstract`), the requests not already in `benchmarks.jsonl` |
| `glide/cdb_tested_fix.jsonl`, `glide/signor_fulltext.jsonl` | GLiDE's two further runs on the test halves (`tested_fix`, `optimized_fulltext`), each with its reference method, the requests not already in `benchmarks.jsonl` |
| `glide/self_improvement/<benchmark>.jsonl` | the self-improvement loop's runs |
| `glide/indra/<GENE>.jsonl` | the decision model on the gene's INDRA sentences |

## `tokens/<model>/<benchmark>/<method>_test.jsonl`

Tokens of each test request, read from the recorded replies (`replies/`, above): one line per
statement, in the order of `data/<benchmark>/test.jsonl`, for the runs whose cost the paper reports, and for GLiDE's
`optimized_fulltext` on the SIGNOR test half, whose tokens the paper compares with those of the passages. GLM-5.3's
cost is that of its second run (`tokens/glm-5.3-ebi/`), whose server counted every token.

| Field | Meaning |
|---|---|
| `claim_id`, `paper` | the statement (as in `answers/`) and its PubMed ID |
| `request_chars` | characters of the request (the JSON of the text fields sent) |
| `input_tokens`, `output_tokens` | as the model or its API reported them; null when the request has no recorded reply (an unanswered statement) |
| `reasoning_chars` | characters of reasoning the API streamed apart from the reply (GLM-5.3; 0 for GPT-6.1 sol); null where the reply records none |
| `reasoning_tokens` | `glm-5.3-ebi` only: the reasoning tokens the server counted, within `output_tokens`; null for an unanswered statement |
| `answered` | whether a reply is recorded |

`analysis/cost_time.py` estimates the tokens of unanswered requests (from `request_chars`, the `no_answer` reason and
the run's other requests) and prices them; every unanswered statement of `glm-5.3-ebi` states its tokens in
`no_answer`, and the analysis stops if one does not.

## `timing/`

The controlled latency and throughput runs: 100 statements per benchmark drawn once (`timing/sample.json`, with the 3
warm-up statements), each model answering one request at a time, repeated three times at other times of day.

- `timing/<model>/<benchmark>_<method>_r<repeat>.jsonl`: one line per statement: `claim_id`, `paper`, `hash` (the
  method's hash), `repeat`, `at` (start time), `hardware` (where the model ran), `settings` (`model` as the request
  named it), `s` (seconds from request to reply), `capped` (the reply reached the output limit or was declined),
  `attempts` (HTTP attempts, retries included), `input_tokens`, `output_tokens`, `reasoning_chars`, and `note` for a
  capped or declined reply.
- `timing/<model>/throughput_<benchmark>_<method>_r<repeat>.json`: 16 requests kept in flight for 10 minutes: `meta`
  (the setting, `window_s`, `elapsed_s`, `exhausted` (the half ran out first), `counted` (replies within the window),
  `per_hour`, `retried`, `capped`, `failed`) and `rows` (per request: `sent_s`, `done_s`, `s` and the fields above).
  GLM-5.3 has no throughput runs, GPT-6.1 sol two repeats.

## `self_improvement/<benchmark>/`

The self-improvement loop's run on each benchmark (the agent's transcripts are not shipped: they quote the papers).

| File | What |
|---|---|
| `log.jsonl` | in order: each round's error count on the training set, folds 1-3 (`errors`: the prompt whose errors the agent read, `accuracy_discovery`: its accuracy on the training set, `n_errors`), each fix tested (`id`, `cluster`: the kind of error it addresses, `kind`: `rule` or `facts`, `against`: the prompt it was added to, `validation`: `n`, accuracy before and after on the validation set, folds 4-5, `gain`, `lower_one_sided_95`: the one-sided 95% lower bound of the gain, `kept`), and the final checks |
| `calls.jsonl` | the agent's call: `seconds`, `turns`, `input` and `output` tokens, `cost_equiv_usd`, the tools it used and was denied |
| `fixes/X<n>.yaml` | each fix the agent wrote: the errors it addresses, their cause, the rule (or facts code) added, what it expected |
| `facts/*.py` | the code of the fixes of kind `facts` |
| `specs/<benchmark>_X<n>[+X<m>].yaml` | the prompt tested: the guideline prompt with the fixes named |
| `results/<prompt>_folds1-3.jsonl`, `results/<prompt>_folds4-5.jsonl` | GLiDE's answers on the training set (folds 1-3) and the validation set (folds 4-5) (`claim_id`, `input`, `label`, `p`, `calls`, as in `answers/`; here `input` fingerprints the statement with its passages in place of the full text). `guideline_passages` is the prompt the loop started from |

SIGNOR kept fix X1 (the `optimized` prompt); connectomeDB2025 kept none.

## `batching/`

GLiDE with one request per batch against the paper's batched answers, and 500 requests asked twice (Methods,
"Decision model and serving"); fields in `batching/README.md`.

## `indra/`

The INDRA case study's answers and the expert review (described in that folder).

## Licence

See `DATA_LICENSES.md`. Answers, tokens and timings about SIGNOR or connectomeDB2025 statements, and all
recorded replies (`replies/`), carry non-commercial terms (CC BY-NC 4.0).
