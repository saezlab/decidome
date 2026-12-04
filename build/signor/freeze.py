"""Step 1 of the SIGNOR benchmark: freeze the text of every paper it could use, from Europe PMC's REST API (Methods,
"SIGNOR": "We took each paper's title, abstract, publication type, and open-access full text ... once from a local
mirror of Europe PMC and kept them unchanged for the whole study").

The papers: every PubMed id of a usable SIGNOR relation (`export.usable`). Every later step reads them from the
snapshot folder (default work/signor/frozen/) and nothing else:

  epmc/search_<sha>.json   Europe PMC's search replies, 100 papers each (resultType core: title, abstract,
                           publication types, open-access status, PMCID), byte for byte
  epmc/<PMCID>.xml.gz      the full-text XML (fullTextXML) of each open-access paper, byte for byte
  papers/<pmid>.json       the paper as the later steps read it (`paper_record`): title and abstract as plain text,
                           PubMed's publication types, open access, and the full text with figure and table legends
                           (`build.texts.parse`); the full text is null unless the paper is open access and its body
                           has 500+ words. A mirror serving PMC's XML and Europe PMC serving its rendering of it give
                           the same records
  MANIFEST.json            where and when the replies came from (and the `version` the API reports), the code, counts,
                           the papers frozen without a full text and why, and the SHA-256 of every frozen file and of
                           the SIGNOR export; `inputs_sha256` fingerprints them all

Commands:
  freeze    query Europe PMC (EUROPEPMC_BASE, default the public API) and write a snapshot, whole or not at all (built
            in <out>.partial/, moved into place when every reply is in; a search that keeps failing stops the run; a
            full text the API keeps refusing with a server error is left out and noted). An existing snapshot is
            replaced only with --replace.
  rebuild   papers/ and MANIFEST.json again from the replies in epmc/, without the network. The manifest's record of
            when and from where the replies came is taken from the snapshot's MANIFEST.json, else from the paper's
            (data/signor/construction/frozen_manifest.json).
  verify    the snapshot's files against its own MANIFEST.json and against the paper's manifest: equal files,
            inputs_sha256, counts and notes. With the paper's replies (epmc/) and SIGNOR export, `rebuild` then
            `verify` give the paper's manifest file for file (only `code` and the rebuild time differ).
  diff      two snapshots compared paper by paper on what the later steps read (for example the paper's against one
            frozen from Europe PMC today).

What makes a snapshot frozen today differ from the paper's: the paper's came from a local mirror of Europe PMC (API
version local-build-20261104-153345) that keeps no history; Europe PMC corrects records, adds and withdraws open-access
full texts, renders its XML differently from PMC's (the parse removes the differences it knows of), and refuses a few
full texts on a given day. The SHA-256 of every file in data/signor/construction/frozen_manifest.json says which papers
differ.

Usage:
  python -m build.signor.freeze freeze [--out DIR] [--replace] [--pmids 1,2] [--workers N]
  python -m build.signor.freeze rebuild [--out DIR]
  python -m build.signor.freeze verify [--out DIR]
  python -m build.signor.freeze diff DIR_A DIR_B
"""

import argparse
import datetime
import gzip
import hashlib
import html
import json
import os
import platform
import re
import shutil
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from build import texts
from build.signor import FROZEN, SHIPPED, export, export_path
from verifier import paths

MIN_WORDS = texts.MIN_WORDS
BATCH = 100
NOT_HASHED = ("MANIFEST.json",)
EXPORT_KEY = "data/signor/signor_causalTab.txt.gz"  # the name under which the paper's manifest records the export
EXPORT_CONTENT_SHA256 = "ebb54582832d07440aedd7472269e4b8785b39f9c5ce823f6f1c3205c51b5022"  # the paper's, uncompressed
PAPER_MANIFEST = SHIPPED / "frozen_manifest.json"
CODE = [Path(__file__), Path(texts.__file__), Path(export.__file__)]


def sha256(data):
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode()).hexdigest()


def canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def write_json(path, obj):
    """Write whole or not at all: a run killed mid-write leaves no cut-off file (a cut-off cache entry would replay)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(json.dumps(obj, indent=1, ensure_ascii=False) + "\n")
    os.replace(tmp, path)


def utc_now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def get(url, tries=5):
    """The reply's bytes, or None for a 404 (no full text). Retries other failures with backoff."""
    for attempt in range(tries):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": texts.USER_AGENT}),
                                          timeout=120).read()
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return None
            if attempt == tries - 1 or error.code == 400:
                raise
        except Exception:
            if attempt == tries - 1:
                raise
        time.sleep(2 ** attempt)


INLINE = re.compile(r"</?(?:i|b|u|em|strong|sup|sub|sc|span|small)(?:\s[^>]*)?>", re.I)


def plain(text):
    """Europe PMC's title or abstract as plain text: a section heading (<h4>) starts a line as "Heading: ", line
    breaks and paragraphs become newlines, inline HTML tags (<i>, <sup>, ...) are dropped, entities are unescaped,
    and any run of spaces (thin and no-break ones too, which a mirror and Europe PMC keep differently) is one space.
    Anything else in angle brackets is text (a genotype such as "Prop-1 <df-/->") and stays."""
    text = re.sub(r"\s*<h4>(.*?)</h4>\s*", lambda m: f"\n{m.group(1).strip()}: ", text or "", flags=re.I)
    text = re.sub(r"<br\s*/?>|</?p>", "\n", text, flags=re.I)
    text = INLINE.sub("", text)
    return re.sub(r"[^\S\n]+", " ", html.unescape(text)).strip()  # thin and no-break spaces too


def papers_to_freeze():
    """The PubMed ids of the usable SIGNOR relations, and the ids that are not PubMed ids (left out)."""
    ids = {r["pmid"] for r in export.usable(export.signor_records())}
    return sorted(p for p in ids if p.isdigit()), sorted(p for p in ids if not p.isdigit())


def paper_record(pmid, r, search_file, xml=None, xml_file=None, refused=""):
    """(the paper as the later steps read it, a note when it has no full text) from its search record and, for an
    open-access paper, its full-text XML. What only the source decides is left out, so that a mirror and Europe PMC
    give the same record: the publication types are PubMed's (Europe PMC adds PMC's article types, lowercase), sorted;
    the PMCID is kept for open-access papers, the only ones whose full text is fetched."""
    open_access = r.get("isOpenAccess") == "Y"
    paper = {"pmid": pmid, "title": plain(r.get("title", "")), "abstract": plain(r.get("abstractText", "")),
             "pub_types": sorted(t for t in r.get("pubTypeList", {}).get("pubType", []) if t[:1].isupper()),
             "pmcid": r.get("pmcid") if open_access else None, "open_access": open_access, "fulltext": None,
             "source": {"search": search_file}}
    if not (open_access and paper["pmcid"]):
        return paper, ""
    if refused:
        return paper, refused
    if xml is None:
        return paper, "open access, but no full text"
    paper["source"]["fulltext"] = xml_file
    try:
        parsed = texts.parse(xml)
    except Exception as error:
        return paper, f"full text not parsed: {error}"
    words = texts.words(parsed)
    if words >= MIN_WORDS:
        paper["fulltext"] = {"pmcid": paper["pmcid"], **parsed, "words": words}
        return paper, ""
    return paper, f"full text of {words} words"


def install(work, out):
    if out.exists():
        shutil.rmtree(out)
    work.rename(out)
    print(f"snapshot in {out}")


def freeze(base, pmids, workers, out, replace, from_export=True):
    """A new snapshot from Europe PMC (or a mirror at `base`) in `out`. pmids: only these of the export's papers
    (default every one); with from_export False, exactly these papers, without reading the export."""
    if (out / "MANIFEST.json").exists() and not replace:
        raise SystemExit(f"{out} already holds a snapshot; pass --replace to freeze a new one in its place")
    work = out.with_name(out.name + ".partial")
    shutil.rmtree(work, ignore_errors=True)
    (work / "epmc").mkdir(parents=True)
    (work / "papers").mkdir()
    todo, not_pubmed = papers_to_freeze() if from_export else (sorted(pmids), [])
    if pmids:
        todo = [p for p in todo if p in pmids]
    print(f"{len(todo)} papers from {base} ({len(not_pubmed)} SIGNOR ids are not PubMed ids)")

    hits, versions = {}, Counter()

    def search(batch):
        query = "(" + " OR ".join(f"EXT_ID:{p}" for p in batch) + ") AND SRC:MED"
        raw = get(f"{base}/search?" + urllib.parse.urlencode({"query": query, "resultType": "core", "pageSize": 1000,
                                                                "format": "json"}))
        reply = json.loads(raw)
        if int(reply.get("hitCount", 0)) != len(reply["resultList"]["result"]):
            raise RuntimeError(f"search for {batch[0]}..{batch[-1]}: {reply.get('hitCount')} hits, "
                               f"{len(reply['resultList']['result'])} returned")
        name = f"epmc/search_{sha256(raw)[:16]}.json"
        (work / name).write_bytes(raw)
        return batch, name, reply

    batches = [todo[i:i + BATCH] for i in range(0, len(todo), BATCH)]
    with ThreadPoolExecutor(workers) as pool:
        for k, (batch, name, reply) in enumerate(pool.map(search, batches), 1):
            versions[reply.get("version", "")] += 1
            for r in reply["resultList"]["result"]:
                if r.get("source") == "MED" and r.get("pmid") in batch:
                    hits[r["pmid"]] = (r, name)
            print(f"  searches {k}/{len(batches)}", end="\r")
    print()

    def one(pmid):
        if pmid not in hits:
            return pmid, None, "not in Europe PMC"
        r, search_file = hits[pmid]
        pmcid = r.get("pmcid")
        if not (r.get("isOpenAccess") == "Y" and pmcid):
            return pmid, *paper_record(pmid, r, search_file)
        try:
            xml = get(f"{base}/{pmcid}/fullTextXML")
        except urllib.error.HTTPError as error:  # a server error on this record after every retry
            if error.code < 500:
                raise
            return pmid, *paper_record(pmid, r, search_file, refused=f"full text not served (HTTP {error.code})")
        name = f"epmc/{pmcid}.xml.gz"
        if xml is not None:
            (work / name).write_bytes(gzip.compress(xml, mtime=0))
        return pmid, *paper_record(pmid, r, search_file, xml, name)

    notes = {}
    with ThreadPoolExecutor(workers) as pool:
        for k, (pmid, paper, note) in enumerate(pool.map(one, todo), 1):
            if paper:
                write_json(work / "papers" / f"{pmid}.json", paper)
            if note:
                notes[pmid] = note
            print(f"  papers {k}/{len(todo)}", end="\r")
    print()
    meta = {"frozen": utc_now(), "source": base if base == texts.EUROPE_PMC else "a mirror of Europe PMC's REST API",
            "api_versions": dict(versions), "papers listed": len(todo), "not_pubmed_ids": not_pubmed}
    write_manifest(work, meta, notes)
    install(work, out)


def old_manifest(out):
    """The manifest a rebuild keeps the provenance of: the snapshot's own, else the paper's."""
    path = out / "MANIFEST.json" if (out / "MANIFEST.json").exists() else PAPER_MANIFEST
    return json.load(open(path))


def rebuild(out):
    """papers/ and MANIFEST.json again from the replies the snapshot holds (epmc/, byte for byte), without the network,
    after a change to how a paper is read. MANIFEST.json keeps when and from where the replies were frozen."""
    if not (out / "epmc").is_dir():
        raise SystemExit(f"{out} has no epmc/ folder of Europe PMC replies to rebuild from")
    old = old_manifest(out)
    work = out.with_name(out.name + ".partial")
    shutil.rmtree(work, ignore_errors=True)
    (work / "papers").mkdir(parents=True)
    shutil.copytree(out / "epmc", work / "epmc", copy_function=os.link)  # the same files, not copies
    hits = {}
    for f in sorted((work / "epmc").glob("search_*.json")):
        for r in json.load(open(f))["resultList"]["result"]:
            if r.get("source") == "MED" and r.get("pmid"):
                hits[r["pmid"]] = (r, f"epmc/{f.name}")
    notes = {p: n for p, n in old["notes"].items() if n == "not in Europe PMC"}
    for pmid, (r, search_file) in sorted(hits.items()):
        refused = old["notes"].get(pmid, "") if old["notes"].get(pmid, "").startswith("full text not served") else ""
        name = f"epmc/{r.get('pmcid')}.xml.gz"
        xml = gzip.decompress((work / name).read_bytes()) if r.get("pmcid") and (work / name).exists() else None
        paper, note = paper_record(pmid, r, search_file, xml, name, refused)
        write_json(work / "papers" / f"{pmid}.json", paper)
        if note:
            notes[pmid] = note
    meta = {k: old[k] for k in ("frozen", "source", "api_versions")} | {
        "papers listed": old["counts"]["papers listed"], "not_pubmed_ids": old["not_pubmed_ids"], "papers rebuilt": utc_now()}
    write_manifest(work, meta, notes)
    install(work, out)


def file_hashes(root):
    """{path: SHA-256} of the snapshot's files (relative to it) and of the SIGNOR export (under EXPORT_KEY)."""
    files = {str(p.relative_to(root)): sha256(p.read_bytes()) for p in sorted(root.rglob("*"))
             if p.is_file() and p.name not in NOT_HASHED}
    files[EXPORT_KEY] = sha256(export_path().read_bytes()) if export_path().exists() else "export not found"
    return files


def export_content_sha256():
    """The SHA-256 of the export's uncompressed content, or None when there is no export."""
    path = export_path()
    if not path.exists():
        return None
    return sha256(gzip.decompress(path.read_bytes()) if path.suffix == ".gz" else path.read_bytes())


def write_manifest(root, meta, notes):
    """MANIFEST.json: when and from where (meta), the code, counts, the papers without a full text and why (notes),
    and the SHA-256 of every frozen file and of the SIGNOR export; `inputs_sha256` is the fingerprint of them all."""
    papers = [json.load(open(p)) for p in sorted((root / "papers").glob("*.json"))]
    counts = {"papers listed": meta["papers listed"], "in Europe PMC": len(papers),
              "open access": sum(p["open_access"] and bool(p["pmcid"]) for p in papers),
              "with a full text of 500+ words": sum(bool(p["fulltext"]) for p in papers)}
    files = file_hashes(root)
    write_json(root / "MANIFEST.json", {
        **{k: v for k, v in meta.items() if k not in ("papers listed", "not_pubmed_ids")},
        "code": {"python": platform.python_version(),
                 **{str(p.relative_to(paths.ROOT)): sha256(p.read_bytes()) for p in CODE}},
        "counts": counts, "not_pubmed_ids": meta["not_pubmed_ids"],
        "notes": dict(sorted(notes.items())),
        "inputs_sha256": sha256(canonical(files)), "files": files})
    print(json.dumps(counts))


def compare_files(want, have):
    """Lines naming the files missing, extra or changed between two {path: SHA-256} maps."""
    problems = [f"missing: {f}" for f in sorted(set(want) - set(have))]
    problems += [f"not in the manifest: {f}" for f in sorted(set(have) - set(want))]
    problems += [f"changed: {f}" for f in sorted(set(want) & set(have)) if want[f] != have[f]]
    return problems


def verify(root=FROZEN):
    """(inputs_sha256, the differences between the snapshot's files and its MANIFEST.json, as lines)."""
    path = root / "MANIFEST.json"
    if not path.exists():
        return None, [f"{root} has no MANIFEST.json: freeze first"]
    manifest = json.load(open(path))
    want, have = manifest["files"], file_hashes(root)
    problems = compare_files(want, have)
    if not problems and sha256(canonical(want)) != manifest["inputs_sha256"]:
        problems.append("inputs_sha256 does not match the files listed")
    return manifest["inputs_sha256"], problems


def against_paper(root=FROZEN):
    """The snapshot compared with the paper's manifest: {key: what differs}, empty when it is the paper's snapshot."""
    paper = json.load(open(PAPER_MANIFEST))
    have = file_hashes(root)
    out = {}
    problems = compare_files(paper["files"], have)
    if f"changed: {EXPORT_KEY}" in problems and export_content_sha256() == EXPORT_CONTENT_SHA256:
        problems.remove(f"changed: {EXPORT_KEY}")
        out["export"] = "the paper's export, compressed differently (the manifest hashes the gzipped file)"
    if problems:
        out["files"] = {"same": len(set(paper["files"]) & set(have)) - sum(p.startswith("changed") for p in problems),
                        "differences": len(problems), "first": problems[:10]}
    if sha256(canonical(have)) != paper["inputs_sha256"]:
        out["inputs_sha256"] = {"paper": paper["inputs_sha256"], "this": sha256(canonical(have))}
    own = json.load(open(root / "MANIFEST.json")) if (root / "MANIFEST.json").exists() else {}
    for key in ("frozen", "source", "api_versions", "counts", "not_pubmed_ids", "notes"):
        if own.get(key) != paper[key]:
            out[key] = {"paper": paper[key], "this": own.get(key)}
    return out


def check_snapshot(root=FROZEN):
    """The snapshot's inputs_sha256, after checking every file against its MANIFEST.json; stops the run if any differs."""
    fingerprint, problems = verify(root)
    if problems:
        raise SystemExit(f"the frozen snapshot does not match its manifest ({len(problems)} problems): "
                         + "; ".join(problems[:5]) + ("; ..." if len(problems) > 5 else ""))
    return fingerprint


def diff(a, b):
    """Lines comparing two snapshots paper by paper on what the later steps read."""
    load = lambda root: {p.stem: json.load(open(p)) for p in sorted((root / "papers").glob("*.json"))}
    pa, pb = load(a), load(b)
    fields = {"title": lambda p: p["title"], "abstract": lambda p: p["abstract"],
              "publication types": lambda p: p["pub_types"], "open access": lambda p: (p["open_access"], p["pmcid"]),
              "full text kept (500+ words)": lambda p: bool(p["fulltext"]),
              "full text and legends": lambda p: p["fulltext"] and (p["fulltext"]["sections"], p["fulltext"]["captions"]),
              "licence": lambda p: p["fulltext"] and p["fulltext"]["license"]}
    both = sorted(set(pa) & set(pb))
    lines = [f"# {a} against {b}", "", f"papers: {len(pa)} and {len(pb)}; in both {len(both)}; only in the first "
             f"{len(set(pa) - set(pb))}, only in the second {len(set(pb) - set(pa))}", "",
             "| what | same | different | papers that differ (first 10) |", "|---|---|---|---|"]
    for name, field in fields.items():
        texts_only = name in ("full text and legends", "licence")  # papers with a full text in both
        ks = [k for k in both if not texts_only or (pa[k]["fulltext"] and pb[k]["fulltext"])]
        differ = [k for k in ks if field(pa[k]) != field(pb[k])]
        lines.append(f"| {name} | {len(ks) - len(differ)} | {len(differ)} | {', '.join(differ[:10])} |")
    return lines


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("stage", choices=["freeze", "rebuild", "verify", "diff"])
    ap.add_argument("dirs", nargs="*", help="diff: the two snapshots' folders")
    ap.add_argument("--pmids", default="", help="comma-separated PubMed ids (default: every paper)")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", default=str(FROZEN), help="the snapshot's folder (default work/signor/frozen)")
    ap.add_argument("--replace", action="store_true", help="replace the snapshot already in --out")
    a = ap.parse_args(argv)
    out = Path(a.out).resolve()
    if a.stage == "freeze":
        freeze(texts.europe_pmc(), {p.strip() for p in a.pmids.split(",") if p.strip()}, a.workers, out, a.replace)
    elif a.stage == "rebuild":
        rebuild(out)
    elif a.stage == "verify":
        fingerprint, problems = verify(out)
        print("\n".join(problems) if problems else f"{out}: every file matches its MANIFEST.json (inputs_sha256 {fingerprint})")
        differences = against_paper(out)
        if differences:
            print("against the paper's snapshot (data/signor/construction/frozen_manifest.json):")
            print(json.dumps(differences, indent=1, ensure_ascii=False))
        else:
            print("the paper's snapshot: every file, inputs_sha256, counts and notes equal "
                  "data/signor/construction/frozen_manifest.json")
        raise SystemExit(1 if problems or differences else 0)
    else:
        if len(a.dirs) != 2:
            raise SystemExit("diff takes two snapshot folders")
        print("\n".join(diff(*(Path(d).resolve() for d in a.dirs))))


if __name__ == "__main__":
    main()
