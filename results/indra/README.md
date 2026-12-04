# The decision model on INDRA's sentences, and the expert review

| File | One line or row | Fields |
|---|---|---|
| `<GENE>/answers.jsonl` | a checked sentence (the first 10 text-mined sentences of each interaction) of PLN or a sampled gene | `claim_id` (the item id of `data/indra/genes/<GENE>/evidence.tsv`), `input` (fingerprint of the item as the verifier received it, sentence included), `decision` (accepted or rejected), `p_accept` (P(accept), the score), `reason` (the model's answer to the second question, INDRA's error category or none, given for every sentence whatever the decision; the analyses read it only for rejections) |
| `PLN/timing.json` | one timed run | the verifier on PLN's checked sentences, on one GPU with an empty request cache (`serving/jobs/indra_gene.sh`): `started`, `seconds`, `sentences`, `workers` (requests in flight), `gpu`, `servers`; the timing of Supplementary Note 10 (`r:belief`) |
| `PLN/example_paper_alone.jsonl` | one answer | the worked example (the figure `ed_example`) asked without the similar papers (`claim_id`, `decision`, `p_accept`, `reason`); see below |
| `review/{low,high}_confidence_key.csv` | a reviewed interaction | `statement id` (row of the review sheet), `gene`, `indra_hash`, `verifier_p` (the decision model's best probability), `verifier_rank`, `belief`, `belief_rank`, `sentences_verified` (sentences the reviewer saw) |
| `review/{low,high}_confidence_verdicts.csv` | a reviewed interaction | `statement id`, `supported` (the expert's verdict, yes or no) |

The answers were made by GLiDE with paper facts and similar papers (`python -m verifier.indra.verify`); the reply
to every request behind these answers is recorded (`results/replies/glide/indra/<GENE>.jsonl`), so `--offline` replays
them; the paper-alone example (`PLN/example_paper_alone.jsonl`) has no recorded reply. Where two
checked items send the same request (one sentence read by two readers), the run kept both answers here but recorded
one reply, so a replay reproduces those lines only to within batching noise (at most 0.03 in P, same decision; 42 of
29,958 lines).

The review sheets the expert read are not shipped: they quote the papers' sentences. The expert's free-text comments
are not shipped either.

`example_paper_alone.jsonl` holds the verifier's answer to the worked example's request without the
similar papers: the same request as in `<GENE>/answers.jsonl` (statement, paper facts, the sentence) with the field
`similarPapers` left out, asked once of GLiDE v1.2 (`python -m verifier.indra.verify --gene PLN --paper-alone=<item id>`).
It is the "paper alone" probability of the worked example's figure (0.84). That request has no recorded reply, so it
cannot be replayed offline; asking it again needs a GLiDE server.
