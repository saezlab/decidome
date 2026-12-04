"""INDRA's interactions for a gene, their papers and the papers' similar papers: the data the INDRA analyses use.

For each gene (PLN and the ten sampled genes; verifier/indra/genes.py), in this order:

  fetch       INDRA Discovery API: every statement (mechanistic interaction) with the gene as an agent, with up to
              100 pieces of evidence each -> work/indra/<GENE>/statements.json
  items       one item per statement and piece of evidence, in the order INDRA returns them, repeats of the same
              evidence (same source hash) dropped -> work/indra/<GENE>/items.jsonl. An item holds the sentence, the
              statement's fields and agents (with INDRA's written form of each), and the statement written out in
              English, as the review sheets show it. Every answer's `input` is a fingerprint of its item, so the
              fields and their order are kept as the paper's run had them
  tables      the text-free tables: statements.jsonl (matches_hash, type, fields, partners, agent_namespaces,
              belief) and evidence.tsv (item_id, matches_hash, order, pmid, source_api, from_database, has_text,
              verified)
  pubmed      title, abstract, MeSH headings and substances of every paper with evidence -> work/.../pubmed.jsonl
  embed       each paper embedded from title, abstract and MeSH headings (NeuML/pubmedbert-base-embeddings at a
              fixed revision, first 512 tokens, mean pooling, unit length) -> work/.../embeddings.npz
  neighbours  each paper's 20 most similar papers (highest cosine similarity), and the abbreviation definitions of
              each title and abstract ("long form (SHORT)") per paper and over all the gene's papers ->
              neighbours.json (PMIDs, positions and long forms; no abstract text)
  check       a test without labels: for each paper that defines one of the gene's own abbreviations, its definition
              hidden, is the meaning (the gene, or something else) told right by its similar papers, against the
              commonest meaning over all the papers -> neighbours_check.json (only for a gene whose papers define
              one of its abbreviations)
  map         the papers on a 2-D map (UMAP of the embeddings, for display only) -> paper_map.tsv

and once, for the sample:

  draw        the ten genes: the eligible genes of pool.tsv (build/omnipath.py `pool`), sorted, shuffled with
              seed 0 -> order.tsv; the first ten rows are the sample

    python -m build.indra --gene HOXA1 fetch items tables pubmed embed neighbours check
    python -m build.indra --all-genes items tables neighbours check
    python -m build.indra draw

What a step makes for the release (the tables, neighbours.json, neighbours_check.json, paper_map.tsv, order.tsv and
sources.json, a record of what was retrieved) goes to work/indra/<GENE>/tables/ (work/indra/ for the sample), so that
a rebuild never overwrites the shipped files and build/drift.py can compare the two; with --install it goes to
data/indra/genes/<GENE>/ (data/indra/), which is how the shipped files were made, from the paper's downloads.

`fetch`, `pubmed` and `embed` need the network (and `embed` torch and transformers); the other steps run offline on
what they made. INDRA's content changes with every update of its database, so a new fetch differs from the paper's
(PLN fetched on 29 October 2026, the sampled genes on 11 November 2026).
"""

import argparse
import csv
import hashlib
import html
import json
import random
import re
import time
import urllib.request
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

import numpy as np

from verifier import paths
from verifier.indra.facts import best_long_form, hgnc, names_entity
from verifier.indra.genes import (CASE_STUDY_GENE, SAMPLE, SAMPLE_SIZE, data_dir, genes, verified, work_dir)

INDRA_URL = "https://discovery.indra.bio/api/get_statements"
STATEMENT_LIMIT = 10000  # statements per gene (no gene reached it)
EVIDENCE_LIMIT = 100     # pieces of evidence per statement
PUBMED_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
READERS = {"reach", "sparser", "rlimsp", "eidos", "isi", "trips", "medscan", "tees", "geneways", "mti", "semrep"}
EMBEDDING_MODEL = "NeuML/pubmedbert-base-embeddings"
EMBEDDING_REVISION = "b79526d6ef3645e0df4530322e266f24c829f5ef"
SIMILAR = 20             # similar papers per paper
MAP_SEED = 42
DRAW_SEED = 0


def get(url, body=None, timeout=600):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"} if data else {})
    return urllib.request.urlopen(req, timeout=timeout).read()


def indra_dir(work=None, install=False):
    """Where the files of the whole INDRA part go: data/indra/ with install, else work/indra/."""
    return paths.DATA / "indra" if install else (work or paths.WORK) / "indra"


def tables_dir(gene, work=None, install=False):
    """Where a gene's text-free tables go: data/indra/genes/<GENE>/ with install, else work/indra/<GENE>/tables/."""
    return data_dir(gene) if install else work_dir(gene, work) / "tables"


def record_source(gene, work=None, install=False, **fields):
    """Add what was retrieved for a gene to sources.json, with the settings of the retrieval."""
    path = indra_dir(work, install) / "sources.json"
    sources = json.load(open(path)) if path.exists() else {}
    sources.update({"indra_url": INDRA_URL, "statement_limit": STATEMENT_LIMIT, "evidence_limit": EVIDENCE_LIMIT,
                    "pubmed_url": PUBMED_URL, "embedding_model": EMBEDDING_MODEL,
                    "embedding_revision": EMBEDDING_REVISION})
    sources.setdefault("genes", {}).setdefault(gene, {}).update(fields)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(sources, indent=1) + "\n")


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def fetch(gene, work=None, install=False):
    """INDRA's statements with the gene as an agent, as the Discovery API returns them."""
    folder = work_dir(gene, work)
    folder.mkdir(parents=True, exist_ok=True)
    data = get(INDRA_URL, {"agent": gene, "limit": STATEMENT_LIMIT, "evidence_limit": EVIDENCE_LIMIT})
    (folder / "statements.json").write_bytes(data)
    n = len(json.loads(data))
    record_source(gene, work, install, retrieved=date.today().isoformat(), statements=n,
                  statements_sha256=hashlib.sha256(data).hexdigest())
    print(f"{gene}: {n} statements" + (" (statement limit reached)" if n >= STATEMENT_LIMIT else ""))


# Items

VERBS = {"Phosphorylation": "phosphorylates", "Dephosphorylation": "dephosphorylates", "Ubiquitination": "ubiquitinates",
         "Deubiquitination": "deubiquitinates", "Sumoylation": "sumoylates", "Methylation": "methylates",
         "Demethylation": "demethylates", "Acetylation": "acetylates", "Deacetylation": "deacetylates"}
KINDS = [("HGNC", "a human gene/protein"), ("UP", "a protein"), ("FPLX", "a protein family or complex"),
         ("CHEBI", "a chemical"), ("PUBCHEM", "a chemical"), ("GO", "a biological process, function or location"),
         ("MESH", "a MeSH term"), ("HMDB", "a metabolite")]


def agents(s):
    """(role, agent) pairs of a statement."""
    out = [(role, s[role]) for role in ("enz", "sub", "subj", "obj") if s.get(role)]
    out += [("member", m) for m in s.get("members") or [] if m]
    return out


def describe(agent, sentence):
    """An agent in words: its name, its kind, how the sentence writes it, and its state."""
    refs = agent.get("db_refs", {})
    kind = next((k for ns, k in KINDS if ns in refs), "an entity")
    written = refs.get("TEXT")
    text = f"{agent['name']} ({kind}"
    if written and written.lower() != agent["name"].lower():
        if written in (sentence or ""):
            text += f", written \"{written}\" in the evidence"
        else:
            text += f", from the text \"{written}\""
    text += ")"
    mods = []
    for m in agent.get("mods") or []:
        site = (m.get("residue") or "") + (m.get("position") or "")
        mods.append(f"{m.get('mod_type', 'modified')}{' at ' + site if site else ''}")
    if agent.get("mutations"):
        mods.append("mutated")
    if mods:
        text += " in the state: " + ", ".join(mods)
    return text


def written_out(s, sentence):
    """The statement as an English sentence, each agent described (the review sheets show it)."""
    t = s["type"]
    d = lambda role: describe(s[role], sentence) if s.get(role) else "something"
    if t in VERBS:
        site = f" at {s.get('residue') or ''}{s.get('position') or ''}" if s.get("residue") or s.get("position") else ""
        return f"{d('enz')} {VERBS[t]} {d('sub')}{site}."
    if t in ("Activation", "Inhibition"):
        verb = "increases" if t == "Activation" else "decreases"
        act = s.get("obj_activity") or "activity"
        return f"{d('subj')} {'activates' if t == 'Activation' else 'inhibits'} {d('obj')}" + \
               (f" ({verb} its {act} activity)" if act != "activity" else "") + "."
    if t in ("IncreaseAmount", "DecreaseAmount"):
        return f"{d('subj')} {'increases' if t == 'IncreaseAmount' else 'decreases'} the amount of {d('obj')}."
    if t == "Complex":
        ms = [describe(m, sentence) for m in s.get("members") or [] if m]
        return f"{' and '.join(ms)} bind each other (form a complex)."
    return f"{t} statement involving " + ", ".join(describe(a, sentence) for _, a in agents(s)) + "."


def fields(s):
    """The statement's fields as the request states them: its type and the names of its agents, no identifiers."""
    name = lambda role: (s.get(role) or {}).get("name")
    return {"type": s["type"], "subj_name": name("subj"), "obj_name": name("obj"), "enz_name": name("enz"),
            "sub_name": name("sub"), "members": [m.get("name") for m in s.get("members") or [] if m] or None,
            "obj_activity": s.get("obj_activity"), "position": s.get("position"), "residue": s.get("residue")}


def make_items(gene, statements):
    """One item per statement and piece of evidence, in INDRA's order; a repeat of the same evidence dropped."""
    out = {}
    for s in statements:
        partners = sorted({a["name"] for _, a in agents(s) if a["name"] != gene})
        for i, e in enumerate(s.get("evidence") or []):
            item_id = f"{s['matches_hash']}:{e.get('source_hash', i)}"
            out.setdefault(item_id, {
                "item_id": item_id, "matches_hash": s["matches_hash"], "type": s["type"], "partners": partners,
                "belief": s.get("belief"), "source_api": e.get("source_api"),
                "from_database": e.get("source_api") not in READERS, "pmid": e.get("pmid"),
                "text": (e.get("text") or "").strip(), "statement": written_out(s, e.get("text")), "fields": fields(s),
                "agent_namespaces": {a["name"]: sorted(a.get("db_refs", {})) for _, a in agents(s)},
                "agents": [{"role": r, "name": a["name"], "db_refs": a.get("db_refs", {})} for r, a in agents(s)]})
    return list(out.values())


def items(gene, work=None, install=False):
    """The gene's items, from INDRA's reply. They hold the sentences, so they stay in work/ (`install` does not apply)."""
    folder = work_dir(gene, work)
    statements = json.load(open(folder / "statements.json"))
    its = make_items(gene, statements)
    with open(folder / "items.jsonl", "w") as f:
        for it in its:
            f.write(json.dumps(it) + "\n")
    print(f"{gene}: {len(statements)} statements, {len(its)} items ({sum(bool(i['text']) for i in its)} with text, "
          f"{sum(i['from_database'] for i in its)} from databases, {len(verified(its))} checked)")


def tables(gene, work=None, install=False):
    """statements.jsonl and evidence.tsv: everything the analyses need from INDRA, without sentences."""
    folder = work_dir(gene, work)
    statements = json.load(open(folder / "statements.json"))
    its = [json.loads(line) for line in open(folder / "items.jsonl")]
    checked = {it["item_id"] for it in verified(its)}
    out = tables_dir(gene, work, install)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "statements.jsonl", "w") as f:
        for s in statements:
            f.write(json.dumps({"matches_hash": s["matches_hash"], "type": s["type"], "fields": fields(s),
                                "partners": sorted({a["name"] for _, a in agents(s) if a["name"] != gene}),
                                "agent_namespaces": {a["name"]: sorted(a.get("db_refs", {})) for _, a in agents(s)},
                                "belief": s.get("belief")}) + "\n")
    order = Counter()
    with open(out / "evidence.tsv", "w", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(["item_id", "matches_hash", "order", "pmid", "source_api", "from_database", "has_text", "verified"])
        for it in its:
            order[it["matches_hash"]] += 1
            w.writerow([it["item_id"], it["matches_hash"], order[it["matches_hash"]], it["pmid"] or "",
                        it["source_api"] or "", int(it["from_database"]), int(bool(it["text"])),
                        int(it["item_id"] in checked)])
    print(f"{gene}: {len(statements)} statements, {len(its)} pieces of evidence, {len(checked)} checked -> {out}")


# Papers

def pubmed(gene, work=None, install=False):
    """Title, abstract, MeSH headings and MeSH substances of every paper with evidence for the gene."""
    folder = work_dir(gene, work)
    pmids = sorted({json.loads(line)["pmid"] for line in open(folder / "items.jsonl")} - {None})
    strip = lambda x: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", x))).strip()
    part = folder / "pubmed.jsonl.part"  # renamed when complete, so a failed fetch leaves no partial file
    with open(part, "w") as f:
        for i in range(0, len(pmids), 200):
            body = ("db=pubmed&retmode=xml&id=" + ",".join(pmids[i:i + 200])).encode()
            xml = urllib.request.urlopen(urllib.request.Request(PUBMED_URL, data=body), timeout=120).read().decode()
            for art in xml.split("<PubmedArticle>")[1:]:
                title = re.search(r"<ArticleTitle[^>]*>(.*?)</ArticleTitle>", art, re.S)
                f.write(json.dumps({
                    "pmid": re.search(r"<PMID[^>]*>(\d+)</PMID>", art).group(1),
                    "title": strip(title.group(1)) if title else "",
                    "abstract": " ".join(strip(a) for a in
                                         re.findall(r"<AbstractText[^>]*>(.*?)</AbstractText>", art, re.S)),
                    "mesh": [strip(d) for d in re.findall(r"<DescriptorName[^>]*>(.*?)</DescriptorName>", art)],
                    "substances": [strip(s) for s in re.findall(r"<NameOfSubstance[^>]*>(.*?)</NameOfSubstance>", art)],
                }) + "\n")
            time.sleep(0.4)  # NCBI's limit without a key: three requests a second
    part.replace(folder / "pubmed.jsonl")
    papers = sum(1 for _ in open(folder / "pubmed.jsonl"))
    record_source(gene, work, install, pubmed_retrieved=date.today().isoformat(), papers=papers,
                  pubmed_sha256=sha256(folder / "pubmed.jsonl"))
    print(f"{gene}: {papers} of {len(pmids)} papers returned by PubMed")


def read_papers(gene, work=None):
    return {p["pmid"]: p for p in map(json.loads, open(work_dir(gene, work) / "pubmed.jsonl"))}


def paper_text(p):
    """What each paper is embedded from: title, abstract and MeSH headings."""
    return f"{p['title']}. {p['abstract']} MeSH: {'; '.join(p.get('mesh', []))}"


def embed(texts):
    """Unit-length mean-pooled embeddings of the texts (first 512 tokens), batches of 32."""
    import torch
    from transformers import AutoModel, AutoTokenizer
    device = "mps" if torch.backends.mps.is_available() else "cuda" if torch.cuda.is_available() else "cpu"
    tok = AutoTokenizer.from_pretrained(EMBEDDING_MODEL, revision=EMBEDDING_REVISION)
    model = AutoModel.from_pretrained(EMBEDDING_MODEL, revision=EMBEDDING_REVISION).to(device).eval()
    out = []
    with torch.no_grad():
        for i in range(0, len(texts), 32):
            batch = tok(texts[i:i + 32], padding=True, truncation=True, max_length=512, return_tensors="pt").to(device)
            hidden = model(**batch).last_hidden_state
            mask = batch["attention_mask"].unsqueeze(-1).float()
            vec = (hidden * mask).sum(1) / mask.sum(1)
            out.append(torch.nn.functional.normalize(vec, dim=1).cpu().numpy())
    return np.vstack(out)


def embeddings(gene, work=None, make=False):
    """(PMIDs in sorted order, their embeddings) from work/.../embeddings.npz; made first if `make` and the file is
    missing or holds other papers."""
    P = read_papers(gene, work)
    pmids = sorted(P)
    cache = work_dir(gene, work) / "embeddings.npz"
    if cache.exists() and list(np.load(cache)["pmids"]) == pmids:
        return pmids, np.load(cache)["X"]
    if not make:
        raise SystemExit(f"{cache} is missing or outdated: python -m build.indra --gene {gene} embed")
    X = embed([paper_text(P[p]) for p in pmids])
    np.savez(cache, X=X, pmids=np.array(pmids))
    return pmids, X


# Similar papers

def norm_long(lf):
    return re.sub(r"\s+", " ", lf.lower().replace("-", " ")).strip(" .,;:")


def all_definitions(text):
    """Every (short form, long form) pair the text defines as "long form (SHORT)", long forms in lower case."""
    pairs = []
    for m in re.finditer(r"\(\s*([A-Za-z0-9][\w\-/+α-ωΑ-Ω]{0,9})\s*[\);,]", text):
        short = m.group(1)
        if not any(c.isalpha() for c in short) or short.lower() == short and len(short) > 4:
            continue
        window = min(len(short) + 5, 2 * len(short))
        before = re.split(r"[.;:\(\)\[\]]\s", text[:m.start()])[-1].split()[-window:]
        lf = best_long_form(short, " ".join(before))
        if lf and len(lf) > len(short) and lf.lower() != short.lower():
            pairs.append((short, norm_long(lf)))
    return pairs


def nearest(X, k=SIMILAR):
    """For each row, the k other rows with the highest cosine similarity, nearest first (rows are unit vectors)."""
    S = X @ X.T
    np.fill_diagonal(S, -np.inf)
    return np.argsort(-S, axis=1, kind="stable")[:, :k]


def neighbours(gene, work=None, install=False):
    P = read_papers(gene, work)
    pmids, X = embeddings(gene, work)
    near = nearest(X)
    defs, defs_all = {}, defaultdict(Counter)
    for pm in pmids:
        mine = defaultdict(list)
        for short, lf in sorted(set(all_definitions(P[pm]["title"] + ". " + P[pm]["abstract"]))):
            mine[short].append(lf)
            defs_all[short][lf] += 1
        if mine:
            defs[pm] = dict(mine)
    out = {"model": EMBEDDING_MODEL, "papers": len(pmids), "k": min(SIMILAR, len(pmids) - 1), "pmids": pmids,
           "nearest": near.tolist(), "definitions": defs, "definitions_all": {s: dict(c) for s, c in defs_all.items()}}
    path = tables_dir(gene, work, install) / "neighbours.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:  # one key per line
        f.write("{\n" + ",\n".join(f"{json.dumps(k)}: {json.dumps(v)}" for k, v in out.items()) + "\n}\n")
    print(f"{gene}: {len(pmids)} papers, each with its {out['k']} most similar; {len(defs)} define an abbreviation")


def gene_names(gene):
    """The gene's names (HGNC symbol, full name, aliases, previous symbols and names) and, of them, the short ones
    a paper may define as an abbreviation."""
    rec = hgnc().get(gene, {"name": "", "aliases": [], "previous": []})
    names = {n for n in [gene, rec["name"], *rec["aliases"], *rec["previous"]] if n}
    return names, [n for n in dict.fromkeys([gene, *rec["aliases"], *rec["previous"]]) if len(n) <= 10 and " " not in n]


def misspells(term, names):
    """Whether a long form is one of the gene's names of at least 10 letters with one letter left out, added or
    changed: papers misspell long names ("phospholaban" for phospholamban), and such a definition still means the gene."""
    t = re.sub(r"[^a-z0-9]", "", term.lower())
    for k in (re.sub(r"[^a-z0-9]", "", n.lower()) for n in names):
        if len(k) < 10 or abs(len(t) - len(k)) > 1:
            continue
        a, b = sorted((t, k), key=len)
        i = next((j for j in range(len(a)) if a[j] != b[j]), len(a))
        if a[i + 1:] == b[i + 1:] if len(a) == len(b) else a[i:] == b[i + 1:]:
            return True
    return False


def check(gene, work=None, install=False):
    """Each defining paper's meaning, with its own definition hidden, told by its similar papers (majority of their
    definitions; with none or a tie, the form's majority over the other defining papers) and by the corpus majority."""
    folder = tables_dir(gene, work, install)
    N = json.load(open(folder / "neighbours.json"))
    pmids, near, defs = N["pmids"], N["nearest"], N["definitions"]
    names, shorts = gene_names(gene)
    is_gene = lambda lfs: any(names_entity(lf, names) or misspells(lf, names) for lf in lfs)
    cases = [(i, s, is_gene(defs[pm][s])) for i, pm in enumerate(pmids) for s in shorts if s in defs.get(pm, {})]
    if not cases:
        print(f"{gene}: no paper defines {', '.join(shorts)}; no check")
        return
    by_form = {s: Counter(t for _, f, t in cases if f == s) for s in shorts}

    def vote(votes, form, truth):
        c = Counter(votes)
        if c[True] != c[False]:
            return c[True] > c[False]
        rest = by_form[form] - Counter([truth])
        return rest[True] >= rest[False]

    def score(pred):
        t, p = np.array([c[2] for c in cases]), np.array(pred)
        return {"accuracy": round(float((t == p).mean()), 4), "gene_found": int((p & t).sum()), "gene": int(t.sum()),
                "other_found": int((~p & ~t).sum()), "other": int((~t).sum())}

    out = {"gene": gene, "short_names": {s: sum(by_form[s].values()) for s in shorts if by_form[s]}, "k": N["k"],
           "cases": len(cases), "methods": {"corpus": score([vote([], s, t) for _, s, t in cases])}}
    local, pred = 0, []
    for i, s, t in cases:
        votes = [is_gene(defs[pmids[j]][s]) for j in near[i] if s in defs.get(pmids[j], {})]
        local += bool(votes)
        pred.append(vote(votes, s, t))
    out["methods"]["nearest"] = score(pred) | {"with_local_definitions": local}
    json.dump(out, open(folder / "neighbours_check.json", "w"), indent=1)
    r = out["methods"]["nearest"]
    print(f"{gene}: {len(cases)} definitions; similar papers right for {r['gene_found']}/{r['gene']} meaning the gene "
          f"and {r['other_found']}/{r['other']} meaning something else")


def paper_map(gene, work=None, install=False):
    """2-D coordinates of the gene's papers (UMAP: 15 neighbours, minimum distance 0.1, cosine, seed 42), for the
    map of the figure ed_grounding; the method itself uses the embeddings, not this projection."""
    import umap
    pmids, X = embeddings(gene, work)
    Z = umap.UMAP(n_neighbors=15, n_components=2, min_dist=0.1, metric="cosine", random_state=MAP_SEED).fit_transform(X)
    path = tables_dir(gene, work, install) / "paper_map.tsv"
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        f.write("pmid\tx\ty\n")
        for pm, (x, y) in zip(pmids, Z):
            f.write(f"{pm}\t{x:.4f}\t{y:.4f}\n")
    print(f"{gene}: {len(pmids)} papers mapped -> {path}")


# The sample

def draw(work=None, install=False):
    """Shuffle the eligible genes (sorted) with seed 0; the first SAMPLE_SIZE are the sample."""
    folder = SAMPLE if install else indra_dir(work) / "sample"
    rows = {r["gene"]: r for r in csv.DictReader(open(folder / "pool.tsv"), delimiter="\t") if r["eligible"] == "1"}
    order = sorted(rows)
    random.Random(DRAW_SEED).shuffle(order)
    with open(folder / "order.tsv", "w") as f:
        f.write("order\tsampled\tgene\tcurated_partners\tgene_groups\n")
        for i, g in enumerate(order):
            f.write(f"{i + 1}\t{int(i < SAMPLE_SIZE)}\t{g}\t{rows[g]['curated_partners']}\t{rows[g]['gene_groups']}\n")
    print(f"seed {DRAW_SEED}: {', '.join(order[:SAMPLE_SIZE])} of {len(order)} eligible genes")


STEPS = {"fetch": fetch, "items": items, "tables": tables, "pubmed": pubmed,
         "embed": lambda gene, work=None, install=False: embeddings(gene, work, make=True),
         "neighbours": neighbours, "check": check, "map": paper_map}


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("steps", nargs="+", choices=[*STEPS, "draw"])
    which = parser.add_mutually_exclusive_group()
    which.add_argument("--gene", action="append", help="a gene (repeatable); default PLN")
    which.add_argument("--all-genes", action="store_true", help="PLN and the ten sampled genes")
    parser.add_argument("--work", type=Path, help="the work folder (default: work/)")
    parser.add_argument("--install", action="store_true",
                        help="write what ships into data/, replacing the shipped files, instead of work/")
    args = parser.parse_args()
    if "draw" in args.steps:
        draw(args.work, args.install)
    todo = genes() if args.all_genes else args.gene or [CASE_STUDY_GENE]
    for gene in todo:
        for step in (s for s in args.steps if s != "draw"):
            STEPS[step](gene, args.work, args.install)


if __name__ == "__main__":
    main()
