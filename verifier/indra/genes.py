"""The genes of the INDRA part of the study, where each gene's files are, and which of its sentences are checked.

PLN (phospholamban) is the case study; the paper facts were developed on its interactions. Ten more genes were drawn
at random to see whether PLN is representative (build/indra.py `draw`; the order is data/indra/sample/order.tsv, its
first ten rows the sample).

Each gene has three folders:
  data/indra/genes/<GENE>/   shipped, text-free: statements.jsonl (one line per INDRA statement, no sentences),
                             evidence.tsv (one row per piece of evidence, no sentences), neighbours.json (each paper's
                             20 most similar papers and the abbreviation definitions of each paper),
                             neighbours_check.json, and for PLN paper_map.tsv (the papers on a 2-D map, for display)
  results/indra/<GENE>/      shipped: answers.jsonl, the decision model's answer for each checked sentence
                             (read with verifier.answers.indra)
  work/indra/<GENE>/         made by a rebuild (build/indra.py) and never shipped, since it holds the sentences and
                             abstracts: statements.json (INDRA's reply), items.jsonl (one item per statement and
                             evidence), pubmed.jsonl (titles, abstracts, MeSH), embeddings.npz, requests.sqlite

An item is one interaction with one of its pieces of evidence. Of each interaction's text-mined sentences (evidence
from a machine reader, with text), the first MAX_SENTENCES that INDRA lists are checked (`verified`); evidence INDRA
imported from databases is not checked.
"""

import csv
import json
from functools import lru_cache

from verifier import paths

CASE_STUDY_GENE = "PLN"
SAMPLE_SIZE = 10      # genes drawn
MAX_SENTENCES = 10    # text-mined sentences checked per interaction, the first ones INDRA lists
SAMPLE = paths.DATA / "indra" / "sample"


def sampled():
    """The ten sampled genes, in the order they were drawn (data/indra/sample/order.tsv)."""
    rows = csv.DictReader(open(SAMPLE / "order.tsv"), delimiter="\t")
    return [r["gene"] for r in rows if r["sampled"] == "1"]


def genes():
    """PLN, then the sampled genes in the order drawn: the order of every table and figure."""
    return [CASE_STUDY_GENE] + sampled()


def data_dir(gene):
    return paths.DATA / "indra" / "genes" / gene


def results_dir(gene):
    return paths.RESULTS / "indra" / gene


def work_dir(gene, work=None):
    """The gene's rebuild folder; `work` replaces the repository's work/ (for example to point at another copy)."""
    return (work or paths.WORK) / "indra" / gene


def verified(items, n=MAX_SENTENCES):
    """The items whose sentence is checked: text-mined (not from a database), with text, and among the first n such
    items of their statement in INDRA's order, which items.jsonl keeps."""
    seen, out = {}, []
    for it in items:
        if it["from_database"] or not it["text"]:
            continue
        if seen.get(it["matches_hash"], 0) < n:
            out.append(it)
        seen[it["matches_hash"]] = seen.get(it["matches_hash"], 0) + 1
    return out


# The shipped, text-free tables (level a)

@lru_cache(maxsize=None)
def statements(gene):
    """{INDRA hash: statement} from statements.jsonl, in INDRA's order: type, fields (the names the request states),
    partners (the other entities' names), agent_namespaces (each entity's database namespaces), belief."""
    return {s["matches_hash"]: s for s in map(json.loads, open(data_dir(gene) / "statements.jsonl"))}


@lru_cache(maxsize=None)
def evidence(gene):
    """The rows of evidence.tsv in INDRA's order, typed: order (position within the statement), pmid (None when
    INDRA gives none), source_api (the reader or database), from_database, has_text, verified (checked)."""
    rows = []
    for r in csv.DictReader(open(data_dir(gene) / "evidence.tsv"), delimiter="\t"):
        rows.append({"item_id": r["item_id"], "matches_hash": r["matches_hash"], "order": int(r["order"]),
                     "pmid": r["pmid"] or None, "source_api": r["source_api"],
                     "from_database": r["from_database"] == "1", "has_text": r["has_text"] == "1",
                     "verified": r["verified"] == "1"})
    return rows


def checked_items(gene):
    """The checked sentences as items without their text: each evidence row marked verified, with its statement's
    type, partners, namespaces and belief. The fields the partner and belief analyses need, in INDRA's order."""
    st = statements(gene)
    out = []
    for e in evidence(gene):
        if e["verified"]:
            s = st[e["matches_hash"]]
            out.append({**e, "type": s["type"], "partners": s["partners"], "agent_namespaces": s["agent_namespaces"],
                        "belief": s["belief"]})
    return out


# The rebuilt items, with their sentences (levels b and c)

def items(gene, work=None):
    """The gene's items from work/indra/<GENE>/items.jsonl (build/indra.py `items`)."""
    return [json.loads(line) for line in open(work_dir(gene, work) / "items.jsonl")]
