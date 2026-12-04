"""Step 2 of the SIGNOR benchmark: the relations whose paper the benchmark can give a method, by code only (Methods,
"SIGNOR", first paragraph: 25,014 relations from 10,885 papers; 22,856 relations from 10,206 papers after keeping
primary research).

Reads SIGNOR's causal export (`export`) and the frozen snapshot's papers (`freeze`, after checking every file against
the snapshot's manifest); no network. A usable SIGNOR relation (human protein A up- or down-regulates human protein
B, not marked indirect, with a PubMed id and a curator comment) is a candidate when
  1. its paper is frozen (Europe PMC has it), and
  2. its paper is primary research: none of its publication types is Review, Retracted Publication, Comment,
     Editorial, Letter, Erratum or Retraction of Publication.
Whether the text holds the curator's evidence is decided in step 3 by the evidence check, in the order `papers.py`
ranks the candidates. For that order each candidate carries the SIGNOR proteins the name matcher (`names.py`) finds in
the text a method is given (title, abstract and full text with legends when there is one).

Writes, in work/signor/:
  candidates.jsonl   every candidate, with the proteins the matcher finds (it carries the curator comments, which
                     quote the papers: never shipped)
  funnel.md, funnel.json   how many relations and papers pass each step, and the snapshot's fingerprint

Given the same export and snapshot, the output is the same byte for byte; the paper's counts are in
data/signor/construction/construction.json (`funnel`).

Usage: python -m build.signor.candidates
"""

import json
from collections import Counter

from build.signor import FROZEN, WORK, export
from build.signor import names as signor_names

NOT_PRIMARY = {"Review", "Retracted Publication", "Comment", "Editorial", "Letter", "Erratum", "Retraction of Publication"}
FIELDS = ("signor_id", "pmid", "a", "b", "a_acc", "b_acc", "sign", "effect", "type", "mechanism", "comment",
          "has_fulltext", "others_named")


def fulltext_of(paper):
    return "\n".join(p for s in paper["sections"] for p in s["paragraphs"]) + "\n" + "\n".join(paper["captions"])


def seen_text(paper):
    """Everything a method is given about a paper, as one string: title, abstract, full text and legends."""
    return paper["title"] + ". " + paper["abstract"] + ("\n" + fulltext_of(paper["fulltext"]) if paper["fulltext"] else "")


def candidates(frozen=FROZEN):
    """(the candidate relations, the funnel as (step, relations, papers) rows) from the snapshot in `frozen`."""
    all_recs = export.signor_records()
    recs = export.usable(all_recs)
    count = lambda rs: (len(rs), len({r["pmid"] for r in rs}))
    funnel = [("SIGNOR human protein relations, not indirect, with a PubMed ID and a comment", *count(recs))]
    papers = {p.stem: json.load(open(p)) for p in sorted((frozen / "papers").glob("*.json"))}
    recs = [r for r in recs if r["pmid"] in papers]
    funnel.append(("paper in Europe PMC (frozen)", *count(recs)))
    recs = [r for r in recs if not NOT_PRIMARY & set(papers[r["pmid"]]["pub_types"])]
    funnel.append(("primary research (not a review, retraction, comment, editorial, letter)", *count(recs)))

    index = signor_names.name_index({x for r in all_recs for x in (r["a"], r["b"])})
    named = {p: signor_names.named(seen_text(papers[p]), index) for p in sorted({r["pmid"] for r in recs})}
    for r in recs:
        r["others_named"] = sorted(named[r["pmid"]] - {r["a"], r["b"]})
        r["has_fulltext"] = bool(papers[r["pmid"]]["fulltext"])
    return recs, funnel


def main(argv=None):
    import argparse
    argparse.ArgumentParser(prog="python -m build.signor.candidates", description=__doc__.split("\n\n")[0],
                            epilog="Needs the snapshot of step 1 (python -m build.signor.freeze freeze) and SIGNOR's "
                                   "export (SIGNOR_EXPORT).",
                            formatter_class=argparse.RawDescriptionHelpFormatter).parse_args(argv)
    from build.signor.freeze import check_snapshot
    fingerprint = check_snapshot(FROZEN)
    recs, funnel = candidates(FROZEN)
    WORK.mkdir(parents=True, exist_ok=True)
    with open(WORK / "candidates.jsonl", "w") as f:
        for r in recs:
            f.write(json.dumps({k: r[k] for k in FIELDS}) + "\n")
    types = Counter(r["type"] for r in recs).most_common()
    lines = ["| step | relations | papers |", "|---|---|---|"] + [f"| {s} | {n:,} | {p:,} |" for s, n, p in funnel]
    lines += ["", "Interaction types of the candidates: " + ", ".join(f"{t} {n}" for t, n in types)]
    lines += ["", "Whether the text holds the curator's evidence is decided in step 3 (the evidence check, papers.py)."]
    lines += ["", f"From the frozen snapshot (MANIFEST.json inputs_sha256 {fingerprint})."]
    (WORK / "funnel.md").write_text("# SIGNOR candidate funnel\n\n" + "\n".join(lines) + "\n")
    (WORK / "funnel.json").write_text(json.dumps(
        {"funnel": [{"step": s, "relations": n, "papers": p} for s, n, p in funnel], "types": dict(types),
         "snapshot_inputs_sha256": fingerprint}, indent=1) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
