"""The verifier on INDRA's sentences for a gene: one request per checked sentence, P(accept) as the score.

Each request asks INDRA's curation question (prompts/indra/curation_question.json: accept or reject, and for a
rejection which of INDRA's curation error categories applies) about one interaction and one of its sentences. The
request's text fields are, in this order:
  statement        the interaction as INDRA's fields: its type and the names of its agents, residue and position
  grounding        the paper facts (verifier/indra/facts.py `paper_facts`)
  similarPapers    how the paper's 20 most similar papers define each written form (facts.py `similar_papers`)
  primaryEvidence  the sentence
These field names, the question and the model identity are what the paper's run sent, so a request built here is
byte-identical to the one in the request cache, and the cache answers it (exact replay).

The checked sentences are the first 10 text-mined sentences of each interaction (verifier/indra/genes.py `verified`),
from the items build/indra.py rebuilds into work/indra/<GENE>/items.jsonl.

    python -m verifier.indra.verify --gene HOXA1 [--offline] [--replies FILE ...]

writes work/indra/<GENE>/answers.jsonl and compares it with the shipped results/indra/<GENE>/answers.jsonl. With
--offline no model is called: every request must be in the gene's request cache (work/indra/<GENE>/requests.sqlite),
in the gene's recorded replies (results/replies/glide/indra/<GENE>.jsonl, read when --offline is given) or in a file
given with --replies. Without --offline, new requests go to GLiDE at the servers in the setting GLIDE_URLS.

A second request, `paper_alone`, is the same without the similarPapers field: what the decision model concludes from
the paper alone (the worked example, figure ed_example). `--paper-alone=ITEM_ID` asks it for one item (with "=",
since item ids can start with a minus sign).
"""

import argparse
import json
from collections import Counter
from pathlib import Path

from verifier import decision_models, paths
from verifier.cache import RequestCache
from verifier.indra.facts import paper_facts, similar_papers
from verifier.indra.genes import items, results_dir, verified, work_dir
from verifier.runner import run_cached

QUESTION_FILE = paths.PROMPTS / "indra" / "curation_question.json"
ANSWER_FIELDS = ("claim_id", "input", "decision", "p_accept", "reason")


def curation_question():
    """The curation question as the decision model receives it: `decision` (accepted or rejected) and
    `rejectionReason` (INDRA's error categories, or none)."""
    return json.loads(QUESTION_FILE.read_text())


def request(item, gene, work=None):
    """The text fields of the request for one item."""
    return {"statement": json.dumps(item["fields"]), "grounding": paper_facts(item, gene, work),
            "similarPapers": similar_papers(item, gene), "primaryEvidence": item["text"]}


def paper_alone(item, gene, work=None):
    """The request without the similar papers: the paper facts and the sentence only."""
    state = request(item, gene, work)
    del state["similarPapers"]
    return state


def answer(response):
    """The decision, P(accept) and the category named, from the decision model's response."""
    a = response["answers"]
    probabilities = a["decision"].get("probabilities", {})
    return {"decision": a["decision"]["choice"],
            "p_accept": probabilities.get("accepted", float(a["decision"]["choice"] == "accepted")),
            "reason": a["rejectionReason"]["choice"]}


def recorded_replies(gene):
    """The gene's recorded replies (the paper's run), if the release ships them."""
    path = paths.REPLIES / "glide" / "indra" / f"{gene}.jsonl"
    return [path] if path.exists() else []


def cache_for(gene, work=None, offline=False, replies=()):
    """The gene's request cache; offline, the gene's recorded replies are read too."""
    return RequestCache(work_dir(gene, work) / "requests.sqlite", backend=decision_models.GLIDE_BACKEND,
                        model=decision_models.GLIDE_MODEL, offline=offline,
                        replies=[*(recorded_replies(gene) if offline else []), *replies])


def run(gene, work=None, offline=False, replies=()):
    """Ask the decision model about every checked sentence of the gene; answers to work/indra/<GENE>/answers.jsonl."""
    cache = cache_for(gene, work, offline, replies)
    question = curation_question()
    claims = [dict(it, claim_id=it["item_id"]) for it in verified(items(gene, work))]
    out = work_dir(gene, work) / "answers.jsonl"
    done = run_cached(claims, lambda it: answer(cache(request(it, gene, work), question)), out)
    print(f"{gene}: {len(done)} of {len(claims)} sentences answered, "
          f"{sum(a['decision'] == 'accepted' for a in done.values())} accepted; {cache.summary()}")
    return out


def compare(gene, work=None):
    """Whether the rebuilt answers equal the shipped ones, line by line on every field.

    A replay from the cache cannot reproduce every line exactly. Where two checked items send the same request (the
    same sentence read by two readers), the paper's run asked it twice at once and kept both answers in the answer
    file, which batching on the GPU makes differ slightly, while the cache kept one of them. Those lines are reported
    apart and do not count as a failure when their decision is the same."""
    read = lambda path: {a["claim_id"]: {k: a.get(k) for k in ANSWER_FIELDS} for a in map(json.loads, open(path))}
    new, shipped = read(work_dir(gene, work) / "answers.jsonl"), read(results_dir(gene) / "answers.jsonl")
    differ = [k for k in shipped if new.get(k) != shipped[k]]
    extra = set(new) - set(shipped)
    by_id = {it["item_id"]: it for it in verified(items(gene, work))}
    requests = Counter(json.dumps(request(it, gene, work), sort_keys=True) for it in by_id.values())
    shared = [k for k in differ if k in new and k in by_id
              and requests[json.dumps(request(by_id[k], gene, work), sort_keys=True)] > 1
              and new[k]["decision"] == shipped[k]["decision"] and new[k]["input"] == shipped[k]["input"]]
    other = [k for k in differ if k not in shared]
    largest = max((abs(new[k]["p_accept"] - shipped[k]["p_accept"]) for k in shared), default=0.0)
    print(f"{gene}: {len(shipped) - len(differ)} of {len(shipped)} shipped answers reproduced exactly"
          + (f"; {len(shared)} answer a request another item sends too and differ by at most {largest:.4f} in "
             f"P(accept), same decision" if shared else "")
          + (f"; {len(other)} differ or are missing" if other else "") + (f"; {len(extra)} not shipped" if extra else ""))
    return not other and not extra


def ask_paper_alone(gene, item_id, work=None, offline=False, replies=()):
    """The paper-alone answer for one item."""
    item = next(it for it in items(gene, work) if it["item_id"] == item_id)
    cache = cache_for(gene, work, offline, replies)
    result = {"claim_id": item_id, **answer(cache(paper_alone(item, gene, work), curation_question()))}
    print(json.dumps(result))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--gene", required=True)
    parser.add_argument("--offline", action="store_true", help="answer only from the gene's cache and recorded replies; never call a model")
    parser.add_argument("--replies", nargs="*", default=(), help="further read-only files of replies (SQLite or JSON lines)")
    parser.add_argument("--work", type=Path, help="the work folder (default: work/)")
    parser.add_argument("--paper-alone", metavar="ITEM_ID", help="ask the paper-alone request for this item only")
    args = parser.parse_args()
    if args.paper_alone:
        ask_paper_alone(args.gene, args.paper_alone, args.work, args.offline, args.replies)
        return
    run(args.gene, args.work, args.offline, args.replies)
    raise SystemExit(0 if compare(args.gene, args.work) else 1)


if __name__ == "__main__":
    main()
