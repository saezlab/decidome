"""The benchmarks' statements, as a method receives them.

A benchmark (`signor`, SIGNOR; `cdb`, connectomeDB2025) has a training half (`train`, folds 1-5; the paper's training
set is folds 1-3 and its validation set folds 4-5) and a test half (`test`), one JSON line per statement in
`data/<benchmark>/{train,test}.jsonl`. A line holds the statement (`claim`), its two proteins (`a`, `b`), its paper
(`pmid`), the gold label (`label`: SUPPORT for a true statement, REFUTE for a false one) and fields that describe how
it was made.

What a method receives is built from the line as the paper's runs built it, because two checks depend on it: each
answer line carries `input`, a fingerprint of the statement as passed (`runner.fingerprint`), and each request is
cached under a hash of its bytes. So:
- fields that would give the label away (`HIDDEN`: how a false statement was made, curator comments, source sheet,
  SIGNOR's record id) are dropped;
- SIGNOR statement ids are replaced by an opaque 10-character hash (`opaque_id`), since SIGNOR's own ids end in the
  kind of statement; SIGNOR's verb is also given as `relation`;
- `groups` names the paper and the unordered protein pair, which the bootstrap and the folds keep together;
- with the papers' texts (`texts`, a folder with `papers.json` and `fulltext.json`, as `build/texts.py` writes them),
  each statement gets `title` and `abstract`, `evidence` (it has an abstract), `has_fulltext` and, when its paper is in
  the open-access subset, `fulltext` (the body, section by section) and `captions` (the figure and table legends);
- a training statement keeps its `label` and `fold`; a test statement has both removed before a method sees it, as
  the test runs did.

Without texts (the analyses), only the shipped fields are returned; such statements cannot be sent to a model.
"""

import hashlib
import json
from functools import lru_cache
from pathlib import Path

from verifier import paths

BENCHMARKS = ("signor", "cdb")
SPLITS = ("train", "test")
HIDDEN = {"kind", "curator_comment", "source_db", "signor_id", "why_false", "pass"}


def opaque_id(original):
    """The id a method sees for a SIGNOR statement: the first 10 hex digits of the SHA-1 of SIGNOR's own id."""
    return hashlib.sha1(original.encode()).hexdigest()[:10]


def statement_id(bench, original):
    return opaque_id(original) if bench == "signor" else original


def texts_dir(name):
    """Where `build/texts.py` puts the titles, abstracts and full texts of one set of statements (work/, not shipped)."""
    return paths.WORK / "texts" / name


def records(bench, split):
    """The shipped lines of one half, in file order."""
    return [json.loads(line) for line in open(paths.statements_file(bench, split))]


def labels(bench, split):
    """({statement id: gold label}, {statement id: paper}) in file order, with the ids a method sees."""
    rows = records(bench, split)
    gold = {statement_id(bench, r["claim_id"]): r["label"] for r in rows}
    papers = {statement_id(bench, r["claim_id"]): r["pmid"] for r in rows}
    return gold, papers


def pair(a, b):
    """The unordered protein pair, as `groups` names it."""
    return "|".join(sorted((a.upper(), b.upper())))


@lru_cache(maxsize=None)
def _json(path):
    return json.load(open(path)) if Path(path).exists() else {}


def full_text(paper):
    """A paper's body and legends as the methods read them: sections joined by blank lines, each with its title on its
    own line, paragraphs one per line; legends one per line."""
    body = "\n\n".join((f"{s['title']}\n" if s["title"] else "") + "\n".join(s["paragraphs"]) for s in paper["sections"])
    return body, "\n".join(paper["captions"])


def with_fulltext(statement, paper):
    """The statement with `has_fulltext` and, when the paper has a full text, `fulltext` and `captions`."""
    statement["has_fulltext"] = bool(paper)
    if paper:
        statement["fulltext"], statement["captions"] = full_text(paper)
    return statement


def from_record(bench, record, paper=None, fulltext=None):
    """One line as a method receives it: hidden fields dropped, the id made opaque for SIGNOR, `groups` added and, with
    the paper's record ({title, abstract}) and full text, the text fields."""
    record = dict(record)
    if paper is not None:
        record |= {"title": paper["title"], "abstract": paper["abstract"]}
    out = {k: v for k, v in record.items() if k not in HIDDEN}
    if bench == "signor":
        out["claim_id"] = opaque_id(record["claim_id"])
        out["relation"] = record["verb"]
    out["groups"] = {"paper": record["pmid"], "pair": pair(record["a"], record["b"])}
    if paper is not None:
        out["evidence"] = bool(record.get("abstract"))
        out = with_fulltext(out, fulltext)
    return out


def load(bench, split, texts=None):
    """The statements of one half, in file order. `texts`: a folder with papers.json and fulltext.json (None: the shipped
    fields only). A test statement comes without `label` and `fold`."""
    if split not in SPLITS:
        raise ValueError(f"split must be one of {SPLITS}, not {split!r}")
    out = []
    papers = _json(str(Path(texts) / "papers.json")) if texts else None
    fulltexts = _json(str(Path(texts) / "fulltext.json")) if texts else None
    for record in records(bench, split):
        s = (from_record(bench, record, papers[record["pmid"]], fulltexts.get(record["pmid"])) if texts
             else from_record(bench, record))
        if split == "test":
            s.pop("label", None)
            s.pop("fold", None)
        out.append(s)
    return out


def built(name):
    """Statements of a set built outside the benchmarks (`proclaim`, `signor_excluded`): written, with their texts, by
    `build/proclaim.py` and `build/excluded.py` to work/statements/<name>.jsonl, each as a method receives it."""
    return [json.loads(line) for line in open(paths.WORK / "statements" / f"{name}.jsonl")]
