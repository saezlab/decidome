"""The papers' texts that a method reads: titles, abstracts and open-access full texts (Methods, "Statements and
evidence").

The evidence for a statement is the title and abstract of its paper and, when the paper has an open-access full text
in Europe PMC whose body has at least MIN_WORDS words, that body and the legends of its figures and tables. The texts
are not in the repository (publishers' and authors' copyright); this module fetches them again, or takes them from a
local snapshot, and writes for one set of statements:

  work/texts/<set>/papers.json     {pmid: {title, abstract, ...}}
  work/texts/<set>/fulltext.json   {pmid: {pmcid, license, sections: [{title, paragraphs}], captions, words}}

which `verifier.statements.load(bench, split, texts=work/texts/<bench>)` reads for a benchmark and `build/proclaim.py`
and `build/excluded.py` read for the sets they build. `license` is the article's licence as its XML states it.

Where each set's texts come from, as in the paper:
  signor            the frozen snapshot of Europe PMC (`build/signor/freeze.py`, work/signor/frozen/papers/), offline;
                    with --fetch, the benchmark's papers fetched anew from Europe PMC, as a snapshot of their own, into
                    work/texts/signor/snapshot/
  signor_excluded   the frozen snapshot, offline
  cdb               PubMed (NCBI E-utilities efetch: title, abstract, retraction) and Europe PMC (open-access status,
                    full-text XML); network
  proclaim          the frozen snapshot for papers in it, else PubMed and Europe PMC as for cdb; needs
                    work/proclaim/items.jsonl (`python -m build.proclaim labels`)

The full text is read by `parse` from the article's JATS XML: the body's paragraphs by section, without back matter
(acknowledgements, funding, data availability, notes and the like), figures, tables or citation markers, and the
figure and table legends ordered by their IDs. PMC's XML and Europe PMC's rendering of it give the same text
(`verifier.evidence.EVIDENCE_VERSION` names this parse; it is part of every method's hash).

What can make a rebuild differ from the paper's texts: NCBI corrects titles and abstracts and marks retractions;
Europe PMC adds or withdraws open-access full texts, changes licences and its XML rendering, and refuses a few
full texts on a given day; the SIGNOR snapshot came from a local mirror of Europe PMC (5 November 2026) that keeps no
history. `python -m build.drift <set>` reports, statement by statement, whether a rebuilt statement still has the
fingerprint (`input`) of the shipped answers.

Usage:
  python -m build.texts signor [--snapshot DIR] [--fetch]
  python -m build.texts signor_excluded [--snapshot DIR]
  python -m build.texts cdb [--pmids 1,2 | --sample N]
  python -m build.texts proclaim [--snapshot DIR]
  python -m build.texts all
The Europe PMC base URL is the setting EUROPEPMC_BASE (default: Europe PMC's public REST API; a mirror serving the
same search and full-text API may replace it). Calls that only the public service answers (a paper's supplementary
files, `supplementary_files`) always go to the public API, whatever EUROPEPMC_BASE says.
"""

import argparse
import copy
import json
import random
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from verifier import paths, settings, statements

EUROPE_PMC = "https://www.ebi.ac.uk/europepmc/webservices/rest"
EFETCH = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
USER_AGENT = "benchmark-rebuild (python-urllib)"
MIN_WORDS = 500    # a full text whose body is shorter is a stub, and the paper counts as having none
PUBMED_BATCH = 150
SETS = ("signor", "signor_excluded", "cdb", "proclaim")


def europe_pmc():
    """The Europe PMC REST base URL: the setting EUROPEPMC_BASE, else the public API."""
    return settings.get("EUROPEPMC_BASE", EUROPE_PMC).rstrip("/")


def snapshot_dir():
    """The SIGNOR snapshot of Europe PMC (`build/signor/freeze.py`)."""
    return paths.WORK / "signor" / "frozen"


def get(url, tries=4):
    """The reply's bytes; retries with backoff, then raises."""
    for attempt in range(tries):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            return urllib.request.urlopen(request, timeout=120).read()
        except urllib.error.HTTPError as error:
            if attempt == tries - 1 or error.code in (400, 404):
                raise
        except Exception:
            if attempt == tries - 1:
                raise
        time.sleep(2 ** attempt)


# ------------------------------------------------------------------------------------------------------- PubMed
def pubmed(pmids):
    """{pmid: {title, abstract, retracted}} from PubMed's records (E-utilities efetch, PUBMED_BATCH at a time).
    A structured abstract keeps its section labels ("Label: text", one section per line); `retracted` is true when
    PubMed lists the article as a Retracted Publication."""
    pmids, papers = sorted(set(pmids)), {}
    for i in range(0, len(pmids), PUBMED_BATCH):
        root = ET.fromstring(get(f"{EFETCH}?db=pubmed&retmode=xml&id={','.join(pmids[i:i + PUBMED_BATCH])}"))
        for article in root.iter("PubmedArticle"):
            pmid = article.findtext(".//MedlineCitation/PMID")
            title = "".join(article.find(".//ArticleTitle").itertext()).strip()
            parts = []
            for node in article.iterfind(".//Abstract/AbstractText"):
                text = "".join(node.itertext()).strip()
                label = node.get("Label")
                parts.append(f"{label}: {text}" if label else text)
            types = {t.text for t in article.iterfind(".//PublicationType")}
            papers[pmid] = {"title": title, "abstract": "\n".join(parts), "retracted": "Retracted Publication" in types}
    return papers


# --------------------------------------------------------------------------------------------------- Europe PMC
def open_access(pmids):
    """{pmid: pmcid} for the papers in Europe PMC's open-access subset (its search, 100 PubMed IDs a query)."""
    pmids, found = sorted(set(pmids)), {}
    for i in range(0, len(pmids), 100):
        batch = pmids[i:i + 100]
        query = "(" + " OR ".join(f"EXT_ID:{p}" for p in batch) + ") AND SRC:MED"
        params = urllib.parse.urlencode({"query": query, "resultType": "lite", "pageSize": 1000, "format": "json"})
        for r in json.loads(get(f"{europe_pmc()}/search?{params}"))["resultList"]["result"]:
            if r.get("isOpenAccess") == "Y" and r.get("pmcid") and r.get("pmid") in batch:
                found[r["pmid"]] = r["pmcid"]
    return found


def fulltext_xml(pmcid):
    """The article's full-text XML (JATS) from Europe PMC."""
    return get(f"{europe_pmc()}/{pmcid}/fullTextXML")


def supplementary_files(pmcid):
    """The article's supplementary files (a zip) from Europe PMC's public API. A mirror of the search and full-text
    API does not serve them, so this call never uses EUROPEPMC_BASE."""
    return get(f"{EUROPE_PMC}/{pmcid}/supplementaryFiles")


def words(parsed):
    return sum(len(p.split()) for s in parsed["sections"] for p in s["paragraphs"])


def fulltext_record(pmcid, xml):
    """(the full text as the methods read it, or None when its body has fewer than MIN_WORDS words; the word count)."""
    parsed = parse(xml)
    n = words(parsed)
    return ({"pmcid": pmcid, **parsed, "words": n} if n >= MIN_WORDS else None), n


def fetch_fulltexts(pmids, workers=4):
    """{pmid: full text} for the open-access papers among pmids whose body has MIN_WORDS words or more, and
    {pmid: why not} for the open-access papers left without one."""
    oa = open_access(pmids)

    def one(pmid):
        try:
            return pmid, *fulltext_record(oa[pmid], fulltext_xml(oa[pmid]))
        except Exception as error:
            return pmid, None, f"{type(error).__name__}: {error}"

    texts, notes = {}, {}
    with ThreadPoolExecutor(workers) as pool:
        for pmid, text, n in pool.map(one, sorted(oa)):
            if text:
                texts[pmid] = text
            else:
                notes[pmid] = n if isinstance(n, str) else f"full text of {n} words"
    return texts, notes


# ------------------------------------------------------------------------------------------------------ the parse
SPACES = re.compile(r"[\s  -​  　]+")  # any run of spaces, thin or no-break ones too
# Sections that are not the paper's account of its work: Europe PMC's rendering moves them into the body, PMC's XML
# keeps them in <back> or <front>, so they are dropped wherever they are.
BACK_MATTER = re.compile(r"acknowledg|funding|financial support|grant support|author.? contribution|author information|"
                         r"contributor information|competing interest|conflicts? of interest|declaration of interest|"
                         r"disclosure|data availability|data accessibility|accession numbers|major datasets|"
                         r"supplementary (information|material|data)|abbreviations", re.I)
BACK_TAGS = {"ack", "fn-group", "ref-list", "glossary", "notes"}
FLOATS = {"fig", "fig-group", "table-wrap", "table-wrap-group", "supplementary-material"}  # legends are kept apart
CITATION_TYPES = {"bibr", "bib", "ref"}  # an <xref> to the reference list, as PMC's and Europe PMC's XML name it
SEPARATOR = re.compile(r"[\s,;–—-]*")


def clean(element):
    return SPACES.sub(" ", "".join(element.itertext())).strip()


def _remove(parent, child):
    """Remove child from parent, keeping the text that follows it."""
    kids = list(parent)
    i = kids.index(child)
    if child.tail:
        if i:
            kids[i - 1].tail = (kids[i - 1].tail or "") + child.tail
        else:
            parent.text = (parent.text or "") + child.tail
    parent.remove(child)


def _is_back(e):
    title = e.find("title")
    return e.tag in BACK_TAGS or bool(BACK_MATTER.search((e.get("sec-type") or "").replace("-", " "))) \
        or (e.tag == "sec" and (bool(title is not None and BACK_MATTER.search(clean(title)))
                                or bool(re.fullmatch(r"notes\d*", e.get("id") or ""))))  # Europe PMC's rendered notes


def _is_citation(e):
    """A citation marker: an <xref> to the reference list, or a <sup>/<sub> holding only such markers."""
    if e.tag == "xref":
        return e.get("ref-type") in CITATION_TYPES
    return e.tag in ("sup", "sub") and len(e) > 0 and all(_is_citation(g) for g in e) \
        and SEPARATOR.fullmatch(e.text or "") and all(SEPARATOR.fullmatch(g.tail or "") for g in e)


def _drop_citations(root):
    """Empty every citation marker, and the separators between adjacent ones (a tail, or a <sup>, </sup> between
    them, as Europe PMC renders them): "motif [2], [3]." and "motif [2][3]." both read "motif ."."""
    for parent in list(root.iter()):
        kids = list(parent)
        for i, c in enumerate(kids):
            if not _is_citation(c):
                continue
            j = i + 1
            while j < len(kids) and kids[j].tag in ("sup", "sub") and len(kids[j]) == 0 \
                    and SEPARATOR.fullmatch(kids[j].text or "") and SEPARATOR.fullmatch(kids[j - 1].tail or ""):
                j += 1
            follows = j < len(kids) and _is_citation(kids[j]) and SEPARATOR.fullmatch(kids[j - 1].tail or "")
            for k in range(i + 1, j if follows else i + 1):
                kids[k].text = kids[k].tail = ""
            for g in list(c):
                c.remove(g)
            c.text = ""
            if follows:
                c.tail = ""


def _caption(caption):
    caption = copy.deepcopy(caption)
    for parent in list(caption.iter()):
        for g in list(parent):
            if g.tag == "object-id":  # a figure's DOI, placed differently by PMC and Europe PMC
                _remove(parent, g)
    return clean(caption)


def _section(title, ps):
    paragraphs = [p for p in (clean(p) for p in ps) if len(p.split()) >= 8]
    return [{"title": title, "paragraphs": paragraphs}] if paragraphs else []


def parse(xml):
    """The text a method is given from a JATS article, the same from PMC's XML and Europe PMC's rendering of it: the
    body's paragraphs by section (paragraphs of fewer than 8 words dropped), without back matter, figures, tables or
    citation markers; and the figure and table legends (of 5 words or more), ordered by their IDs."""
    root = ET.fromstring(xml)
    natural = lambda f: (f.tag, [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", f.get("id") or "")])
    floats = sorted((f for f in root.iter() if f.tag in ("fig", "table-wrap")), key=natural)
    captions = [c for c in (_caption(c) for f in floats for c in f.iter("caption")) if len(c.split()) >= 5]
    body = root.find(".//body")
    sections = []
    if body is not None:
        body = copy.deepcopy(body)
        for parent in list(body.iter()):
            for child in list(parent):
                if child.tag in FLOATS or _is_back(child):
                    _remove(parent, child)
        _drop_citations(body)
    if body is not None and body.find(".//sec") is not None:
        loose = []  # paragraphs directly under <body>, outside any <sec> (often an unheaded introduction)
        for child in body:
            if child.tag == "p":
                loose.append(child)
                continue
            sections += _section("", loose)
            loose = []
            for sec in child.iter("sec"):  # child itself when it is a <sec>, then its subsections
                sections += _section(clean(sec.find("title")) if sec.find("title") is not None else "", sec.findall("p"))
        sections += _section("", loose)
    if body is not None and not sections:  # bodies without <sec>, or whose sections hold no paragraphs
        sections = _section("", body.iter("p"))
    return {"license": _licence(root), "sections": sections, "captions": captions}


def _licence(root):
    """The article's licence: its Creative Commons URL wherever the <license> element gives it (an attribute, a
    licence reference, a link or the text), as https://creativecommons.org/...; else its text (first 200 characters)."""
    licence = root.find(".//license")
    if licence is None:
        return ""
    places = [licence.get("{http://www.w3.org/1999/xlink}href") or ""]
    places += [e.get("{http://www.w3.org/1999/xlink}href") or "" for e in licence.iter()] + ["".join(licence.itertext())]
    for place in places:
        m = re.search(r"creativecommons\.org/(?:licenses|publicdomain)/[a-z-]+(?:/\d(?:\.\d)?)?", place, re.I)
        if m:
            return "https://" + m.group(0).lower().rstrip("/") + "/"
    return clean(licence)[:200]


# ---------------------------------------------------------------------------------------------- the sets' papers
def pmids_of(name):
    """The papers behind a set of statements, in a fixed order."""
    if name in statements.BENCHMARKS:
        rows = statements.records(name, "train") + statements.records(name, "test")
    elif name == "signor_excluded":
        rows = [json.loads(line) for line in open(paths.DATA / "signor" / "excluded.jsonl")]
    elif name == "proclaim":
        items = paths.WORK / "proclaim" / "items.jsonl"
        if not items.exists():
            raise SystemExit(f"{items.relative_to(paths.ROOT)} is missing: run `python -m build.proclaim labels` first")
        rows = [json.loads(line) for line in open(items)]
    else:
        raise SystemExit(f"unknown set {name!r}: one of {', '.join(SETS)}")
    return sorted({r["pmid"] for r in rows}, key=lambda p: (len(p), p))


def frozen_paper(pmid, snapshot=None):
    """A paper as the SIGNOR snapshot holds it ({pmid, title, abstract, pub_types, pmcid, open_access, fulltext,
    source}), or None when the snapshot does not have it."""
    path = Path(snapshot or snapshot_dir()) / "papers" / f"{pmid}.json"
    return json.load(open(path)) if path.exists() else None


def _need_snapshot(snapshot):
    folder = Path(snapshot or snapshot_dir())
    if not (folder / "papers").is_dir():
        hint = (" (its replies are there: `python -m build.signor.freeze rebuild` derives the papers)"
                if (folder / "epmc").is_dir() else " (`python -m build.signor.freeze` makes one)")
        raise SystemExit(f"no frozen papers in {folder}{hint}")
    return folder


def from_snapshot(pmids, snapshot=None):
    """(papers, full texts, PMIDs the snapshot lacks) for these papers, as the SIGNOR benchmark gave them to a method:
    the snapshot's title and abstract (Europe PMC's rendering as plain text) and its full text."""
    folder = _need_snapshot(snapshot)
    papers, texts, missing = {}, {}, []
    for pmid in pmids:
        p = frozen_paper(pmid, folder)
        if p is None:
            missing.append(pmid)
            continue
        papers[pmid] = {"title": p["title"], "abstract": p["abstract"],
                        **({"fulltext_pmcid": p["pmcid"]} if p["fulltext"] else {})}
        if p["fulltext"]:
            texts[pmid] = p["fulltext"]
    return papers, texts, missing


def from_network(pmids):
    """(papers, full texts, notes) from PubMed and Europe PMC."""
    papers = pubmed(pmids)
    texts, notes = fetch_fulltexts(list(papers))
    notes |= {p: "not in PubMed" for p in pmids if p not in papers}
    return papers, texts, notes


def build_set(name, snapshot=None, fetch=False, pmids=None):
    """(papers, full texts, notes) of one set."""
    wanted = pmids or pmids_of(name)
    if name in ("signor", "signor_excluded"):
        if fetch:
            from build.signor import freeze
            folder = paths.WORK / "texts" / name / "snapshot"
            freeze.freeze(europe_pmc(), set(wanted), 4, folder, replace=True, from_export=False)
            snapshot = folder
        papers, texts, missing = from_snapshot(wanted, snapshot)
        return papers, texts, {p: "not in the snapshot" for p in missing}
    if name == "cdb":
        return from_network(wanted)
    if name == "proclaim":
        papers, texts, missing = from_snapshot(wanted, snapshot)
        if missing:  # papers SIGNOR did not freeze: from PubMed and Europe PMC, as the paper fetched them
            more, more_texts, notes = from_network(missing)
            papers |= more
            texts |= more_texts
            return papers, texts, notes
        return papers, texts, {}
    raise SystemExit(f"unknown set {name!r}: one of {', '.join(SETS)}")


def write(name, papers, texts, notes=None):
    folder = statements.texts_dir(name)
    folder.mkdir(parents=True, exist_ok=True)
    order = lambda d: dict(sorted(d.items(), key=lambda kv: (len(kv[0]), kv[0])))
    (folder / "papers.json").write_text(json.dumps(order(papers), ensure_ascii=False))
    (folder / "fulltext.json").write_text(json.dumps(order(texts), ensure_ascii=False))
    if notes:
        (folder / "notes.json").write_text(json.dumps(order(notes), ensure_ascii=False, indent=1))
    print(f"{name}: {len(papers)} papers, {len(texts)} with a full text of {MIN_WORDS}+ words"
          + (f", {len(notes)} notes (notes.json)" if notes else "") + f" -> {folder.relative_to(paths.ROOT)}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("set", choices=[*SETS, "all"])
    ap.add_argument("--snapshot", help="the SIGNOR snapshot's folder (default work/signor/frozen)")
    ap.add_argument("--fetch", action="store_true", help="signor: freeze the benchmark's papers anew from Europe PMC")
    ap.add_argument("--pmids", default="", help="only these papers (comma-separated), e.g. to measure drift on a few")
    ap.add_argument("--sample", type=int, help="only a seeded random sample of this many papers")
    a = ap.parse_args(argv)
    for name in (SETS if a.set == "all" else [a.set]):
        pmids = [p.strip() for p in a.pmids.split(",") if p.strip()] or None
        if a.sample:
            pmids = sorted(random.Random(0).sample(pmids_of(name), a.sample), key=lambda p: (len(p), p))
        write(name, *build_set(name, a.snapshot, a.fetch, pmids))


if __name__ == "__main__":
    main(sys.argv[1:])
