"""The SIGNOR records the benchmark's construction set aside, as statements (Methods m:excluded).

The excluded records are every relation the evidence check rejected outside the test papers (it found a conflict with
the text: 87; did not find the curator's evidence: 358; or did not find one of the two proteins named: 380), every
training record whose true statement the decoy writer flagged as unsupported (61), and, as a control, the relations
rejected only because the text named fewer than two other SIGNOR proteins (68): 886 records plus 68 controls. None is
sampled. They are shipped without paper text in data/signor/excluded.jsonl (`id` "ex-<SIGNOR id>", `group`,
`reason`, `pmid`, `claim`, `a`, `b`; the reason of 4 flagged records is withheld there because it quotes the paper).

  records      (needs the construction's records: `python -m build.signor.papers` and `decoys`, replayed or run)
               the records again from work/signor/: the evidence check's per-relation records, the training
               positives and statements, and the flagged papers -> work/signor/excluded.jsonl, compared with the
               shipped file record by record
  statements   each shipped record as a benchmark statement: its SIGNOR statement as the benchmark writes it, the
               frozen paper's title, abstract and full text (`python -m build.texts signor_excluded`), `groups`,
               `evidence` -> work/statements/signor_excluded.jsonl, which `verifier.statements.built("signor_excluded")`
               reads; MedCPT passages: `python -m build.passages segment|score|install signor_excluded`

What can make a rebuild differ: `records` is code over the construction's records (no drift given them); `statements`
as the texts do (`build/texts.py`): a statement whose paper differs from the snapshot's gets another fingerprint.

Usage: python -m build.excluded records | statements
"""

import argparse
import json
from collections import Counter

from build.signor import EVIDENCE_CHECK, WORK
from verifier import paths, statements

SHIPPED = paths.DATA / "signor" / "excluded.jsonl"
GROUP = {"evidence not in the text": "evidence not found", "A not named": "protein not named",
         "B not named": "protein not named", "conflict: different protein": "conflict", "conflict: contradicted": "conflict",
         "conflict: reversed": "conflict", "fewer than 2 other SIGNOR proteins named": "control"}


def records(construction=WORK):
    """Every relation the evidence check excluded outside the test papers, and the training records the decoy writer
    flagged, in the order of the evidence check's records (by SIGNOR id), then the flagged papers."""
    checks = construction / EVIDENCE_CHECK.relative_to(WORK) / "out"
    gate = [json.load(open(p)) for p in sorted(checks.glob("*.json"), key=lambda p: p.name)]
    claims = [json.loads(line) for line in open(construction / "train.jsonl")]
    positives = {p["signor_id"]: p for p in map(json.loads, open(construction / "positives_train.jsonl"))}
    train = {c["pmid"] for c in claims} | {p["pmid"] for p in positives.values()}
    test = {r["pmid"] for r in gate if r["passed"] is True or r["passed"] == "True"} - train
    out = []
    for r in gate:
        if str(r["passed"]) == "True" or r["pmid"] in test or r["outcome"] not in GROUP:
            continue
        out.append({"id": f"ex-{r['signor_id']}", "group": GROUP[r["outcome"]], "reason": r["outcome"], "pmid": r["pmid"],
                    "claim": r["claim"], "a": r["a"], "b": r["b"]})
    for q in map(json.loads, open(construction / "flagged.jsonl")):
        if q["split"] != "train":
            continue
        p = positives[q["signor_id"]]
        out.append({"id": f"ex-{q['signor_id']}", "group": "decoy writer flagged", "reason": q["reason"], "pmid": q["pmid"],
                    "claim": q["statement"], "a": p["a"], "b": p["b"]})
    assert len({o["id"] for o in out}) == len(out), "an excluded relation appears twice"
    return out


def shipped():
    return [json.loads(line) for line in open(SHIPPED)]


def statement(item, paper, fulltext):
    """The record as a benchmark statement: what a method receives for a training statement. paper: {title,
    abstract}; fulltext: the paper's full-text record, or None."""
    c = {"claim_id": item["id"], "pmid": item["pmid"], "a": item["a"], "b": item["b"], "claim": item["claim"],
         "title": paper["title"], "abstract": paper["abstract"],
         "groups": {"paper": item["pmid"], "pair": statements.pair(item["a"], item["b"])}, "evidence": True}
    return statements.with_fulltext(c, fulltext)


def cmd_records():
    out = records()
    path = WORK / "excluded.jsonl"
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in out))
    print(f"{len(out)} records -> {path.relative_to(paths.ROOT)}: {dict(Counter(r['group'] for r in out))}")
    ship = shipped()
    same = sum(a == b for a, b in zip(out, ship))
    withheld = sum(a != b and b["reason"] is None and {**a, "reason": None} == b for a, b in zip(out, ship))
    print(f"against data/signor/excluded.jsonl ({len(ship)} records): {same} identical, {withheld} identical but for a "
          f"reason the shipped file withholds, {len(ship) - same - withheld} differ"
          + ("" if len(out) == len(ship) else f"; {len(out)} rebuilt against {len(ship)} shipped"))


def cmd_statements():
    items = shipped()
    folder = statements.texts_dir("signor_excluded")
    papers = json.load(open(folder / "papers.json"))
    fulltexts = json.load(open(folder / "fulltext.json"))
    missing = sorted({i["pmid"] for i in items} - set(papers))
    if missing:
        raise SystemExit(f"no title or abstract for {len(missing)} papers in {folder}: {', '.join(missing[:10])}")
    rows = [statement(i, papers[i["pmid"]], fulltexts.get(i["pmid"])) for i in items]
    path = paths.WORK / "statements" / "signor_excluded.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    print(f"{len(rows)} statements ({dict(Counter(i['group'] for i in items))}; "
          f"{sum(r['has_fulltext'] for r in rows)} with a full text) -> {path.relative_to(paths.ROOT)}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("command", choices=["records", "statements"])
    a = ap.parse_args(argv)
    cmd_records() if a.command == "records" else cmd_statements()


if __name__ == "__main__":
    main()
