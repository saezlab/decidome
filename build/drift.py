"""A rebuild in work/ against the files the repository ships: what changed since the paper, statement by statement.

The sources the paper read have changed since (papers corrected or retracted, full texts added or withdrawn, database
releases), so a rebuild is not expected to equal the paper's inputs; this report says where it does not. It never
writes into data/ or results/; it prints a readable report and writes it as JSON to work/drift/<set>.json.

  signor, cdb        the texts of `build/texts.py` (work/texts/<benchmark>/): each statement rebuilt through the
                     statement loader and fingerprinted (`verifier.runner.fingerprint`) against the `input` every
                     shipped answer to it carries; per paper, whether all its statements kept their fingerprint, and
                     whether it gained or lost its full text (`has_fulltext` of the shipped statements)
  proclaim           the labels' SHA-256 against the paper's, the statement ids against the shipped answers', and the
                     statements' fingerprints (work/statements/proclaim.jsonl)
  signor_excluded    the records (work/signor/excluded.jsonl, from `build.excluded records`) against the shipped ones,
                     and the statements' fingerprints (work/statements/signor_excluded.jsonl)
  passages           per benchmark, the digest of the training statements' passages against the paper's
                     (prompts/methods.yaml) and, per training statement, the fingerprint of the statement with its
                     passages against the self-improvement loop's answers (results/self_improvement/); and the share
                     of requests on passages found in GLiDE's recorded replies (results/replies/glide/; a request
                     found was sent byte for byte by the paper's run, passages included)
  signor_construction   the snapshot against the paper's manifest, and every output of the SIGNOR construction
                     (funnel, positives, conflicts, statements, flagged papers, excluded records, counts) against
                     data/signor/ and data/signor/construction/
  hgnc               work/hgnc/names.json against data/hgnc/names.json
  indra              the INDRA tables, sample, OmniPath tables, FamPlex relations and retrieval record of build/indra.py,
                     build/omnipath.py and build/famplex.py in work/ against data/; with work/indra/<GENE>/items.jsonl,
                     each checked item's fingerprint against the shipped answers' `input`
  cdb_source         work/cdb/source_stats.json against data/cdb/source_stats.json
  all                every set whose rebuild is in work/

Usage: python -m build.drift <set> [--quiet]
"""

import argparse
import csv
import glob
import json
from collections import Counter

from verifier import evidence, paths, statements
from verifier.runner import fingerprint

SETS = ("signor", "cdb", "proclaim", "signor_excluded", "passages", "signor_construction", "hgnc", "indra", "cdb_source")
FIRST = 20  # ids listed per difference


def jsonl(path):
    return [json.loads(line) for line in open(path)]


def first(xs):
    xs = sorted(xs, key=lambda x: (len(str(x)), str(x)))
    return xs[:FIRST] + ([f"... {len(xs) - FIRST} more"] if len(xs) > FIRST else [])


def shipped_inputs(pattern):
    """{statement id: input} over the shipped answer files matching a glob under results/ (one input per statement)."""
    out = {}
    for path in sorted(glob.glob(str(paths.RESULTS / pattern))):
        for r in jsonl(path):
            out[r["claim_id"]] = r["input"]
    return out


def compare_fingerprints(rebuilt, shipped):
    """{rebuilt: n, same, different, not_rebuilt, different_ids}: rebuilt {id: fingerprint} against shipped inputs."""
    same = [k for k in rebuilt if shipped.get(k) == rebuilt[k]]
    diff = [k for k in rebuilt if k in shipped and shipped[k] != rebuilt[k]]
    return {"shipped": len(shipped), "rebuilt": len(rebuilt), "same": len(same), "different": len(diff),
            "not_rebuilt": len(set(shipped) - set(rebuilt)), "only_rebuilt": len(set(rebuilt) - set(shipped)),
            "different_ids": first(diff)}


# ------------------------------------------------------------------------------------------------------ benchmarks
def rebuilt_statements(bench, split):
    """[(shipped record, statement as a method receives it)] for the statements whose paper the rebuilt texts hold
    (all of them after a full rebuild, a few after `build.texts --pmids`), as `statements.load` builds them."""
    folder = statements.texts_dir(bench)
    if not (folder / "papers.json").exists():
        return []
    papers, fulltexts = json.load(open(folder / "papers.json")), json.load(open(folder / "fulltext.json"))
    out = []
    for r in statements.records(bench, split):
        if r["pmid"] not in papers:
            continue
        s = statements.from_record(bench, r, papers[r["pmid"]], fulltexts.get(r["pmid"]))
        if split == "test":
            s.pop("label", None)
            s.pop("fold", None)
        out.append((r, s))
    return out


def benchmark(bench):
    folder = statements.texts_dir(bench)
    if not (folder / "papers.json").exists():
        return None
    out = {"texts": str(folder.relative_to(paths.ROOT))}
    for split in statements.SPLITS:
        shipped = shipped_inputs(f"answers/*/{bench}/*_{split}.jsonl")
        rebuilt, paper_of, gained, lost = {}, {}, [], []
        for r, s in rebuilt_statements(bench, split):
            rebuilt[s["claim_id"]], paper_of[s["claim_id"]] = fingerprint(s), r["pmid"]
            if s["has_fulltext"] != r["has_fulltext"]:
                (gained if s["has_fulltext"] else lost).append(r["pmid"])
        result = compare_fingerprints(rebuilt, shipped)
        differ = {paper_of[k] for k in rebuilt if shipped.get(k) != rebuilt[k]}
        result["papers"] = {"rebuilt": len(set(paper_of.values())), "every statement same": len(set(paper_of.values()) - differ),
                            "a statement differs": len(differ), "differing papers": first(differ),
                            "full text gained": first(set(gained)), "full text lost": first(set(lost))}
        out[split] = result
    return out


# ------------------------------------------------------------------------------------------------------ built sets
def built(name):
    path = paths.WORK / "statements" / f"{name}.jsonl"
    out = {}
    if name == "proclaim":
        from build import proclaim
        labels = paths.WORK / "proclaim" / "labels.json"
        if labels.exists():
            import hashlib
            digest = hashlib.sha256(labels.read_bytes()).hexdigest()
            ids = set(json.load(open(labels)))
            answered = set(shipped_inputs("answers/glide/proclaim/*.jsonl"))
            out["labels"] = {"sha256": digest, "the paper's": digest == proclaim.LABELS_SHA256,
                             "statements": len(ids), "same ids as the shipped answers": ids == answered}
    if name == "signor_excluded":
        rec = paths.WORK / "signor" / "excluded.jsonl"
        if rec.exists():
            a, b = jsonl(rec), jsonl(paths.DATA / "signor" / "excluded.jsonl")
            withheld = sum(x != y and y["reason"] is None and {**x, "reason": None} == y for x, y in zip(a, b))
            out["records"] = {"rebuilt": len(a), "shipped": len(b), "identical": sum(x == y for x, y in zip(a, b)),
                              "identical but for a withheld reason": withheld,
                              "groups": dict(Counter(r["group"] for r in a))}
    if path.exists():
        rebuilt = {s["claim_id"]: fingerprint(s) for s in jsonl(path)}
        out["statements"] = compare_fingerprints(rebuilt, shipped_inputs(f"answers/glide/{name}/*.jsonl"))
    return out or None


# -------------------------------------------------------------------------------------------------------- passages
def recorded_replies():
    """GLiDE's recorded replies (results/replies/glide/, without the INDRA genes') as one read-only cache."""
    from verifier.cache import RequestCache
    folder = paths.REPLIES / "glide"
    files = sorted(p for p in folder.rglob("*") if p.suffix in (".jsonl", ".sqlite")
                   and "indra" not in p.relative_to(folder).parts) if folder.exists() else []
    return RequestCache(None, replies=files) if files else None, len(files)


def passages():
    import yaml
    from verifier import cache as cache_module, decision_models, methods
    manifest = yaml.safe_load(open(paths.PROMPTS / "methods.yaml"))["benchmarks"]
    recorded, n_files = recorded_replies()
    out = {}
    for name in ("signor", "cdb", "proclaim", "signor_excluded"):
        file = evidence.passages_file(name)
        if not file.exists():
            continue
        picked = json.load(open(file))
        result = {"statements with passages": len(picked)}
        if name in statements.BENCHMARKS:
            train = {statements.statement_id(name, r["claim_id"]) for r in statements.records(name, "train")}
            digest = evidence.passages_digest({k: v for k, v in picked.items() if k in train})
            result["training digest"] = {"rebuilt": digest, "paper": manifest[name]["passages"]["medcpt"],
                                         "same": digest == manifest[name]["passages"]["medcpt"]}
            train_rows = [s for _, s in rebuilt_statements(name, "train") if s["has_fulltext"]]
            if train_rows:
                loop = shipped_inputs(f"self_improvement/{name}/results/*.jsonl")
                rebuilt = {s["claim_id"]: fingerprint(evidence.prepare(evidence.with_passages(s, picked)))
                           for s in train_rows if s["claim_id"] in picked}
                result["loop answers (statement with its passages)"] = compare_fingerprints(
                    rebuilt, {k: v for k, v in loop.items() if k in rebuilt})
        if recorded:
            bench = name if name in statements.BENCHMARKS else "signor"
            method = methods.load(benchmarks=[bench])[bench]["guideline_passages"]
            method.passages = picked
            if name in statements.BENCHMARKS:
                rows = [s for split in statements.SPLITS for _, s in rebuilt_statements(name, split)]
            else:
                rows = statements.built(name) if (paths.WORK / "statements" / f"{name}.jsonl").exists() else []
            no_passages = [s["claim_id"] for s in rows if s.get("has_fulltext") and s["claim_id"] not in picked]
            rows = [s for s in rows if s.get("has_fulltext") and s["claim_id"] in picked]
            found = [s["claim_id"] for s in rows if recorded.find(cache_module.key(
                decision_models.GLIDE_BACKEND, decision_models.GLIDE_MODEL, *method.request(s))) is not None]
            result["guideline_passages requests in the recorded replies"] = {
                "statements with a full text and passages": len(rows), "found": len(found),
                "not found": first({s["claim_id"] for s in rows} - set(found)),
                "with a full text but no passages": first(no_passages)}
        out[name] = result
    if out and not recorded:
        out["note"] = "no recorded replies in results/replies/glide/: request keys not checked"
    return out or None


# ------------------------------------------------------------------------------------------------- SIGNOR construction
def tree_diff(a, b, path=""):
    """Lines naming every value that differs between two JSON trees."""
    if isinstance(a, dict) and isinstance(b, dict):
        out = []
        for k in sorted(set(a) | set(b), key=str):
            if k not in a:
                out.append(f"{path}/{k}: only shipped")
            elif k not in b:
                out.append(f"{path}/{k}: only rebuilt ({json.dumps(a[k])})")
            else:
                out += tree_diff(a[k], b[k], f"{path}/{k}")
        return out
    return [] if a == b else [f"{path}: rebuilt {json.dumps(a)}, shipped {json.dumps(b)}"]


def rows_diff(a, b, ignore=()):
    """{rebuilt, shipped, identical}: two lists of records compared in order, the fields in `ignore` aside."""
    strip = lambda r: {k: v for k, v in r.items() if k not in ignore}
    return {"rebuilt": len(a), "shipped": len(b), "identical": sum(strip(x) == strip(y) for x, y in zip(a, b))}


def signor_construction():
    from build.signor import FROZEN, SHIPPED, WORK, freeze
    out = {}
    if (FROZEN / "papers").exists():
        differences = freeze.against_paper(FROZEN)
        out["snapshot"] = differences or "every file, inputs_sha256, counts and notes equal the paper's manifest"
    if (WORK / "funnel.json").exists():
        shipped = json.load(open(SHIPPED / "construction.json"))["funnel"]
        out["funnel"] = tree_diff(json.load(open(WORK / "funnel.json"))["funnel"], shipped) or "equal"
    for split in ("train", "test"):
        p = WORK / f"positives_{split}.jsonl"
        if p.exists():
            out[f"positives_{split}"] = "byte-identical" if p.read_bytes() == (SHIPPED / p.name).read_bytes() else \
                rows_diff(jsonl(p), jsonl(SHIPPED / p.name))
        p = WORK / f"{split}.jsonl"
        if p.exists():
            out[f"statements_{split}"] = rows_diff(jsonl(p), statements.records("signor", split),
                                                   ignore=("why_false", "has_fulltext"))
    p = WORK / "evidence_check" / "conflicts.jsonl"
    if p.exists():
        out["conflicts"] = "byte-identical" if p.read_bytes() == (SHIPPED / "gate" / "conflicts.jsonl").read_bytes() else \
            rows_diff(jsonl(p), jsonl(SHIPPED / "gate" / "conflicts.jsonl"))
    p = WORK / "flagged.jsonl"
    if p.exists():
        a, b = jsonl(p), jsonl(paths.DATA / "signor" / "flagged.jsonl")
        out["flagged"] = rows_diff(a, b) | {"identical but for a withheld reason": sum(
            x != y and y["reason"] is None and {**x, "reason": None} == y for x, y in zip(a, b))}
    if (WORK / "construction.json").exists():
        out["counts (construction.json)"] = tree_diff(json.load(open(WORK / "construction.json")),
                                                      json.load(open(SHIPPED / "construction.json"))) or "equal"
    excluded = built("signor_excluded")
    if excluded and "records" in excluded:
        out["excluded records"] = excluded["records"]
    return out or None


# ------------------------------------------------------------------------------------------------------------- HGNC
def hgnc():
    path = paths.WORK / "hgnc" / "names.json"
    if not path.exists():
        return None
    a, b = json.load(open(path)), json.load(open(paths.DATA / "hgnc" / "names.json"))
    changed = Counter(f for g in set(a) & set(b) for f in set(a[g]) | set(b[g]) if a[g].get(f) != b[g].get(f))
    return {"genes rebuilt": len(a), "genes shipped": len(b), "only rebuilt": first(set(a) - set(b)),
            "only shipped": first(set(b) - set(a)),
            "genes whose entry changed": sum(a[g] != b[g] for g in set(a) & set(b)), "changed fields": dict(changed)}


# ------------------------------------------------------------------------------------------------------------ INDRA
def table_rows(path):
    if path.suffix == ".tsv":
        return list(csv.reader(open(path), delimiter="\t"))
    if path.suffix == ".jsonl":
        return [line.rstrip("\n") for line in open(path)]
    return None


def file_diff(rebuilt, shipped):
    """'identical', or what differs: for tables the rows only in one of them, keyed by their first field."""
    if not rebuilt.exists():
        return None
    if not shipped.exists():
        return "not shipped"
    if rebuilt.read_bytes() == shipped.read_bytes():
        return "identical"
    a, b = table_rows(rebuilt), table_rows(shipped)
    if a is None:
        if rebuilt.suffix == ".json":
            return tree_diff(json.load(open(rebuilt)), json.load(open(shipped)))[:FIRST] or "same values, other bytes"
        return "different bytes"
    key = (lambda r: r[0]) if rebuilt.suffix == ".tsv" else (lambda r: str(json.loads(r).get("matches_hash")))
    ka, kb = Counter(map(key, a)), Counter(map(key, b))
    return {"rows rebuilt": len(a), "rows shipped": len(b), "rows identical": len(set(map(str, a)) & set(map(str, b))),
            "keys only rebuilt": first(set(ka) - set(kb)), "keys only shipped": first(set(kb) - set(ka))}


def indra():
    from verifier.indra import genes as indra_genes
    out = {}
    for gene in indra_genes.genes():
        tables = paths.WORK / "indra" / gene / "tables"
        result = {}
        if tables.exists():
            for f in sorted(tables.iterdir()):
                result[f.name] = file_diff(f, paths.indra_dir(gene) / f.name)
        items = paths.WORK / "indra" / gene / "items.jsonl"
        if items.exists():
            answers = {r["claim_id"]: r["input"] for r in jsonl(paths.RESULTS / "indra" / gene / "answers.jsonl")}
            rebuilt = {it["item_id"]: fingerprint(dict(it, claim_id=it["item_id"]))
                       for it in indra_genes.verified(jsonl(items))}
            result["answers (item fingerprints)"] = compare_fingerprints(rebuilt, answers)
        if result:
            out[gene] = result
    pairs = [(paths.WORK / "indra" / "sample" / f, paths.DATA / "indra" / "sample" / f) for f in ("pool.tsv", "order.tsv")]
    pairs += [(paths.WORK / "indra" / "sources.json", paths.DATA / "indra" / "sources.json"),
              (paths.WORK / "famplex" / "relations.csv", paths.DATA / "famplex" / "relations.csv")]
    pairs += [(paths.WORK / "omnipath" / "tables" / f, paths.DATA / "omnipath" / f)
              for f in ("partner_status.tsv", "summary.json", "sources.json")]
    for a, b in pairs:
        d = file_diff(a, b)
        if d is not None:
            out[str(b.relative_to(paths.DATA))] = d
    return out or None


def cdb_source():
    a, b = paths.WORK / "cdb" / "source_stats.json", paths.DATA / "cdb" / "source_stats.json"
    if not a.exists():
        return None
    if not b.exists():
        return "data/cdb/source_stats.json is not shipped"
    return tree_diff(json.load(open(a)), json.load(open(b))) or "equal"


CHECKS = {"signor": lambda: benchmark("signor"), "cdb": lambda: benchmark("cdb"), "proclaim": lambda: built("proclaim"),
          "signor_excluded": lambda: built("signor_excluded"), "passages": passages,
          "signor_construction": signor_construction, "hgnc": hgnc, "indra": indra, "cdb_source": cdb_source}


def show(value, indent=2):
    pad = " " * indent
    if isinstance(value, dict):
        for k, v in value.items():
            if isinstance(v, (dict, list)) and v:
                print(f"{pad}{k}:")
                show(v, indent + 2)
            else:
                print(f"{pad}{k}: {v}")
    elif isinstance(value, list):
        for v in value:
            print(f"{pad}- {v}")
    else:
        print(f"{pad}{value}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("set", choices=[*SETS, "all"])
    ap.add_argument("--quiet", action="store_true", help="write the JSON only")
    a = ap.parse_args(argv)
    folder = paths.WORK / "drift"
    folder.mkdir(parents=True, exist_ok=True)
    for name in (SETS if a.set == "all" else [a.set]):
        result = CHECKS[name]()
        if result is None:
            if a.set != "all":
                print(f"{name}: nothing rebuilt in work/ to compare")
            continue
        (folder / f"{name}.json").write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n")
        if not a.quiet:
            print(f"{name} (work/drift/{name}.json)")
            show(result)


if __name__ == "__main__":
    main()
