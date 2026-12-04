"""ProClaim-eval's SIGNOR statements, their labels and the statements a method receives (Methods, "ProClaim-eval").

ProClaim-eval's SIGNOR subset has 101 statements "A directly activates (inhibits) B" from 65 SIGNOR records and 59
papers: each record as SIGNOR states it, labelled SUPPORT when ProClaim's experts judged the record true (35) and
REFUTE when they judged it false (30), by majority vote after a literature search, and for 36 records a second
statement with the opposite sign, labelled the other way. Statements whose paper or protein pair is in our SIGNOR training half are left out (6), leaving 95; the 9
whose paper or pair is in our test half stay and are marked (`in_test_half`).

ProClaim's authors distribute the dataset as a password-protected zip, publish the password, and ask that the unpacked
files not be redistributed in plain text; the repository ships only the zip (data/proclaim/proclaim_eval.zip,
data/proclaim/SOURCE.md). This module unpacks it in memory and writes everything derived from it to work/ only:

  labels       (offline) work/proclaim/items.jsonl: the 95 statements (opaque id "pc-" + 10 hex of the SHA-1 of
               ProClaim's record id and sign; the statement as ProClaim writes it, with the one no-break space in
               "SOS 1" removed; A, B, paper, label, kind) and work/proclaim/labels.json: {id: {label, kind, paper,
               in_test_half}}, the file the analyses read (`verifier.answers.proclaim_statements`); its SHA-256 is
               compared with the paper's (LABELS_SHA256). Also work/proclaim/counts.json, the subset's counts the
               Methods give (statements, records, papers, records supported and not, statements of opposite sign,
               statements left out). When the papers' texts are in work/texts/proclaim/, the statements are also
               written (as `statements` does).
  aliases      (offline) work/proclaim/aliases.json: the other names of each protein, for the MedCPT query, as the
               paper used them (data/proclaim/aliases.json: SIGNOR's UniProt names, and for the 28 genes outside
               SIGNOR's list the reviewed human UniProt entry's protein names and gene synonyms). With --fetch
               (network) the 28 are asked from UniProt's REST API again, and the genes whose names changed are listed
  statements   work/statements/proclaim.jsonl: each statement as a method receives it, as for a benchmark statement
               (title, abstract, `groups`, `evidence`, `has_fulltext` and, for the 2 papers with an open-access full
               text, `fulltext` and `captions`), from the texts `python -m build.texts proclaim` writes (the SIGNOR
               snapshot for papers in it, PubMed and Europe PMC for the other 8). `verifier.statements.built("proclaim")`
               reads it; MedCPT passages: `python -m build.passages segment|score|install proclaim`.

What can make a rebuild differ: the labels cannot (the zip is shipped and checked by its SHA-256 in SOURCE.md); the
texts as for any paper (`build/texts.py`); with `aliases --fetch`, UniProt's names, which change between releases and
with them the MedCPT query and so, possibly, the passages of the 4 statements whose paper has a full text.

Usage: python -m build.proclaim labels | aliases [--fetch] | statements
"""

import argparse
import csv
import hashlib
import io
import json
import urllib.parse
import urllib.request
import zipfile

from verifier import paths, statements

ZIP = paths.DATA / "proclaim" / "proclaim_eval.zip"
PASSWORD = b"proclaim-eval"  # published by ProClaim's authors in their repository's datasets/README.md
SUBSET = "signor.csv"
OUT = paths.WORK / "proclaim"
LABELS_SHA256 = "dec87d58d77d90401bbf8a2be92991696e1b197b7e019ff4cac7fba290032c6a"  # the paper's labels.json
KIND = {("FALSE", "SUPPORT"): "SIGNOR entry, supported", ("FALSE", "REFUTE"): "SIGNOR entry, wrong",
        ("TRUE", "REFUTE"): "opposite sign, wrong", ("TRUE", "SUPPORT"): "opposite sign, supported"}
UNIPROT = "https://rest.uniprot.org/uniprotkb/search"


def csv_rows(name=SUBSET):
    """The rows of one of ProClaim-eval's CSV files, read from the shipped zip without writing it out."""
    data = zipfile.ZipFile(ZIP).read(name, pwd=PASSWORD).decode("utf-8")
    return list(csv.DictReader(io.StringIO(data)))


def clean(s):
    return s.replace("\xa01", "1").replace("\xa0", " ").strip()


def benchmark(split):
    """(papers, protein pairs) of the SIGNOR benchmark's half."""
    rows = statements.records("signor", split)
    return {r["pmid"] for r in rows}, {statements.pair(r["a"], r["b"]) for r in rows}


def items(all_=False):
    """ProClaim's SIGNOR statements with an opaque id and the kind of statement, without those whose paper or protein
    pair is in the SIGNOR training half (all_: with them)."""
    out, (papers, pairs) = [], benchmark("train")
    for r in csv_rows():
        if not all_ and (r["evidence"] in papers or statements.pair(clean(r["entity_a"]), clean(r["entity_b"])) in pairs):
            continue
        out.append({"id": "pc-" + hashlib.sha1(f"{r['id']}|{r['flip']}".encode()).hexdigest()[:10], "pmid": r["evidence"],
                    "claim": clean(r["claim"]), "a": clean(r["entity_a"]), "b": clean(r["entity_b"]), "label": r["label"],
                    "kind": KIND[r["flip"], r["label"]]})
    assert len({i["id"] for i in out}) == len(out)
    return out


def labels_of(its):
    """{id: {label, kind, paper, in_test_half}}: in_test_half when the statement's paper or protein pair is in the
    SIGNOR test half."""
    papers, pairs = benchmark("test")
    return {i["id"]: {"label": i["label"], "kind": i["kind"], "paper": i["pmid"],
                      "in_test_half": i["pmid"] in papers or statements.pair(i["a"], i["b"]) in pairs} for i in its}


def statement(item, paper, fulltext):
    """The statement as a method receives a benchmark statement. paper: {title, abstract}; fulltext: the paper's full
    text record, or None."""
    c = {"claim_id": item["id"], "pmid": item["pmid"], "a": item["a"], "b": item["b"], "claim": item["claim"],
         "title": paper["title"], "abstract": paper["abstract"],
         "groups": {"paper": item["pmid"], "pair": statements.pair(item["a"], item["b"])}, "evidence": True}
    return statements.with_fulltext(c, fulltext)


def write_statements(its, texts=None):
    """work/statements/proclaim.jsonl from the texts in `texts` (default work/texts/proclaim/)."""
    folder = texts or statements.texts_dir("proclaim")
    papers = json.load(open(folder / "papers.json"))
    fulltexts = json.load(open(folder / "fulltext.json"))
    missing = sorted({i["pmid"] for i in its} - set(papers))
    if missing:
        raise SystemExit(f"no title or abstract for {len(missing)} papers in {folder}: {', '.join(missing)}")
    rows = [statement(i, papers[i["pmid"]], fulltexts.get(i["pmid"])) for i in its]
    path = paths.WORK / "statements" / "proclaim.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    print(f"{len(rows)} statements ({sum(r['has_fulltext'] for r in rows)} with a full text) -> "
          f"{path.relative_to(paths.ROOT)}")


def counts(left_out):
    """The SIGNOR subset's counts (Methods, "ProClaim-eval"), from the shipped zip."""
    rows = csv_rows()
    return {"statements": len(rows), "records": len({r["id"] for r in rows}), "papers": len({r["evidence"] for r in rows}),
            "records_supported": sum(r["flip"] == "FALSE" and r["label"] == "SUPPORT" for r in rows),
            "records_not_supported": sum(r["flip"] == "FALSE" and r["label"] == "REFUTE" for r in rows),
            "opposite_sign": sum(r["flip"] == "TRUE" for r in rows), "left_out": left_out}


def cmd_labels():
    its = items()
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "items.jsonl").write_text("".join(json.dumps(i, ensure_ascii=False) + "\n" for i in its))
    text = json.dumps(labels_of(its), indent=0, sort_keys=True)
    (OUT / "labels.json").write_text(text)
    digest = hashlib.sha256(text.encode()).hexdigest()
    left_out = len(items(all_=True)) - len(its)
    (OUT / "counts.json").write_text(json.dumps(counts(left_out), indent=1) + "\n")
    print(f"{len(its)} statements ({left_out} left out: paper or pair in the SIGNOR training half), "
          f"{len({i['pmid'] for i in its})} papers -> {(OUT / 'labels.json').relative_to(paths.ROOT)}")
    print(f"labels.json SHA-256 {digest}: " + ("the paper's labels" if digest == LABELS_SHA256 else
                                               f"DIFFERS from the paper's ({LABELS_SHA256})"))
    if (statements.texts_dir("proclaim") / "papers.json").exists():
        write_statements(its)
    else:
        print("labels only: the ProClaim-eval statements need the papers' texts, which only level b fetches "
              "(make paper does not need them)")
    if digest != LABELS_SHA256:
        raise SystemExit(1)


def uniprot_names(symbol):
    """[symbol, UniProt protein names and gene synonyms] for the reviewed human entry, as data/signor/aliases.json
    lists them."""
    q = urllib.parse.quote(f"gene_exact:{symbol} AND organism_id:9606 AND reviewed:true")
    url = f"{UNIPROT}?query={q}&fields=gene_names,protein_name&format=json&size=1"
    res = json.load(urllib.request.urlopen(url, timeout=60))["results"]
    if not res:
        return [symbol]
    e, names = res[0], [symbol]
    d = e.get("proteinDescription", {})
    for block in [d.get("recommendedName", {})] + d.get("alternativeNames", []):
        names += [block.get("fullName", {}).get("value")] + [s.get("value") for s in block.get("shortNames", [])]
    for g in e.get("genes", []):
        names += [s.get("value") for s in g.get("synonyms", [])]
    return list(dict.fromkeys(n for n in names if n))


def cmd_aliases(fetch=False):
    its = [json.loads(line) for line in open(OUT / "items.jsonl")]
    genes = sorted({g for i in its for g in (i["a"], i["b"])})
    paper = json.load(open(paths.DATA / "proclaim" / "aliases.json"))
    if fetch:
        signor = json.load(open(paths.DATA / "signor" / "aliases.json"))
        names = {g: signor.get(g) or uniprot_names(g) for g in genes}
        changed = [g for g in genes if names[g] != paper.get(g)]
        how = (f"{sum(not signor.get(g) for g in genes)} from UniProt; names differ from the paper's for "
               f"{len(changed)}" + (f": {', '.join(changed)}" if changed else ""))
    else:
        names, how = {g: paper[g] for g in genes}, "as the paper used them (data/proclaim/aliases.json)"
    (OUT / "aliases.json").write_text(json.dumps(names, ensure_ascii=False, indent=0))
    print(f"{len(genes)} genes, {how} -> {(OUT / 'aliases.json').relative_to(paths.ROOT)}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("command", choices=["labels", "aliases", "statements"])
    ap.add_argument("--fetch", action="store_true", help="aliases: ask UniProt again instead of using the paper's names")
    a = ap.parse_args(argv)
    if a.command == "labels":
        cmd_labels()
    elif a.command == "aliases":
        cmd_aliases(a.fetch)
    else:
        write_statements([json.loads(line) for line in open(OUT / "items.jsonl")])


if __name__ == "__main__":
    main()
