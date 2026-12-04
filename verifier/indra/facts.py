"""Facts computed by code for each INDRA sentence the decision model checks (Methods m:facts; Supplementary Note
sn:names).

The commonest error of text mining on PLN is grounding: a reader maps an abbreviation to a gene when the paper means
something else ("PLB" for plumbagin, "PLN" for a lymph node). The decision model sees only the sentence, so code tells
it what the sentence's paper says about each entity the interaction names (an agent, in INDRA's terms). Code only
matches names, finds abbreviation definitions and looks up indexing; it never searches the sentence or the paper for
relation words.

Paper facts (`paper_facts`), for each agent:
  - its identity: the HGNC full name, the members of a FamPlex family, or the kind of entity (chemical, GO term, ...);
  - how the sentence writes it (INDRA's recorded text for the agent);
  - the long forms the paper's title or abstract defines for that written form (Schwartz and Hearst's algorithm, in the
    patterns "long form (SHORT)" and "SHORT (long form)"), and whether each contains one of the agent's names;
  - whether the paper's MeSH headings or substances name the agent;
then the paper's MeSH indexing itself, and a closing note that facts showing another meaning mean "not supported".
A long form or MeSH term names an agent also when it differs from an HGNC name only in spelling (`names_entity`).

Similar papers (`similar_papers`): for each written form of an agent, how many of the paper's 20 most similar papers
among all the gene's papers define it and how (their five most frequent definitions, with counts), and the five most
frequent definitions over all the gene's papers (data/indra/genes/<GENE>/neighbours.json, built by build/indra.py).

The sentence templates are module constants (IDENTITY, WRITTEN, DEFINES, MESH_NAMES, ...), so that the exact wording
the decision model receives can be printed (prompts/README.md) without running a request.

Data: HGNC names (data/hgnc/names.json), FamPlex (data/famplex/relations.csv), the gene's papers
(work/indra/<GENE>/pubmed.jsonl, rebuilt from PubMed) and similar papers (data/indra/genes/<GENE>/neighbours.json).
"""

import csv
import json
import re
from collections import Counter, defaultdict
from functools import lru_cache

from verifier import paths
from verifier.indra.genes import data_dir, work_dir

# What each agent is (`identity`)
IDENTITY = {
    "gene": "{name} is the human gene {full_name}.",
    "family": "{name} is a protein family or complex{members}.",
    "family_members": " with members {members}{more}",
    "more_members": " and others",
    "chemical": "{name} is a chemical, not a protein.",
    "go": "{name} is a Gene Ontology term (a process, function or cellular location), not a protein.",
    "mesh": "{name} is a MeSH term, not a specific protein.",
    "uniprot": "{name} is a protein grounded only to UniProt (often a protein of another species).",
    "ungrounded": "{name} is not grounded to a database entry.",
}
FAMILY_MEMBERS_SHOWN = 8

# Paper facts (`paper_facts`)
WRITTEN = ' The sentence writes it as "{written}".'
DEFINES = ' The paper defines "{written}" as "{long_form}", which '
DEFINES_NAME = "contains one of its names."
DEFINES_OTHER = "is not one of {name}'s names."
MESH_NAMES = " The paper's MeSH indexing names it: {terms}."
MESH_SILENT = " The paper's MeSH indexing does not name {name}."
SUBSTANCES = "MeSH substances of the paper: {substances}."
HEADINGS = "MeSH headings: {headings}."
PAPER_NOTE = ("These facts come from the paper's title, abstract and MeSH indexing. If they show that the paper uses "
              "a name for something other than the entity given, the statement is not supported.")
DEFINITIONS_SHOWN, MESH_TERMS_SHOWN, SUBSTANCES_SHOWN, HEADINGS_SHOWN = 2, 3, 15, 20
MESH_FACT_NAMESPACES = ("HGNC", "FPLX", "CHEBI", "PUBCHEM")  # agents for which the MeSH indexing is checked
# MeSH terms that describe the study rather than its subject, left out of the headings shown
CHECK_TAGS = {"Humans", "Animals", "Male", "Female", "Mice", "Rats", "Adult", "Middle Aged", "Aged", "Young Adult",
              "Adolescent", "Child", "Infant", "Cells, Cultured", "Cell Line", "Mice, Inbred C57BL", "Rats, Sprague-Dawley"}

# Similar papers (`similar_papers`)
NEAR_FIRST = 'Of the {k} papers most similar to this one among the {papers} with evidence for this gene, '
NEAR_AGAIN = 'Of the same {k} papers, '
NEAR_DEFINE = '{n} define "{written}": {definitions}.'
CORPUS_DEFINE = 'Across all the papers, "{written}" is defined as: {definitions}.'
DEFINITIONS_LISTED = 5
SHORT_FORM_MAX = 10  # a written form longer than this, or with a space, is not looked up as an abbreviation


# Names

@lru_cache(maxsize=None)
def hgnc():
    """HGNC's approved protein-coding genes: symbol -> name, aliases, previous symbols and names, groups."""
    return json.load(open(paths.DATA / "hgnc" / "names.json"))


@lru_cache(maxsize=None)
def _children():
    out = defaultdict(set)
    for row in csv.reader(open(paths.DATA / "famplex" / "relations.csv")):
        if len(row) >= 5 and row[3] == "FPLX" and row[2] in ("isa", "partof"):  # member_ns, member, rel, FPLX, family
            out[row[4]].add((row[0], row[1]))
    return out


def members(family, seen=()):
    """The HGNC genes of a FamPlex family or complex, following its subfamilies."""
    out = set()
    for ns, name in _children().get(family, ()):
        if ns == "HGNC":
            out.add(name)
        elif ns == "FPLX" and name not in seen:
            out |= members(name, seen + (name,))
    return out


def names_of(agent):
    """The agent's own names: HGNC symbol, full name, aliases and previous symbols and names; for a family, those of
    its member genes as well."""
    name, refs = agent["name"], agent["db_refs"]
    if "FPLX" in refs and "HGNC" not in refs:
        symbols = sorted(members(name))
    else:
        symbols = [name] if name in hgnc() else []
    out = {name}
    for s in symbols:
        rec = hgnc().get(s, {"name": "", "aliases": [], "previous": []})
        out |= {s, rec["name"], *rec["aliases"], *rec["previous"]}
    return {n for n in out if n}


def _names_exactly(term, names):
    """A name of at least 3 characters occurs in the term as a word, or one of more than 4 characters as a substring."""
    t = term.lower()
    return any((len(n) > 4 and n.lower() in t) or re.search(r"(?<![\w-])" + re.escape(n.lower()) + r"(?![\w-])", t)
               for n in names if len(n) >= 3)


GENERIC_WORDS = {"protein", "proteins", "gene", "genes"}


def _compact(text):
    """Lower case, letters and digits only, without the words protein and gene: "Aquaporin-4 protein" -> "aquaporin4"."""
    return "".join(w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in GENERIC_WORDS)


def _spellings(name):
    """A name, and the name without a qualifier in brackets or after a comma, each compact."""
    bare = re.sub(r"\s*\(.*?\)", "", name)
    return {_compact(x) for x in (name, bare, name.split(",")[0], bare.split(",")[0])} - {""}


def names_entity(term, names):
    """Whether a long form or MeSH term names the entity whose names are given. HGNC gives one spelling of each
    name; papers write it with hyphens, without spaces, with the word protein, or without the qualifier HGNC adds
    ("matrix metalloproteinase-7" for "matrix metalloproteinase 7 (matrilysin, uterine)"), and define a family or an
    enzyme by the name its members share ("Janus kinase"). So a term names the entity when a name occurs in it as
    written, or when, compared compactly, it contains a name of at least 6 characters, or it has at least 10
    characters and a name starts with it."""
    if _names_exactly(term, names):
        return True
    c, keys = _compact(term), {k for n in names for k in _spellings(n)}
    return any(len(k) >= 6 and k in c for k in keys) or (len(c) >= 10 and any(k.startswith(c) for k in keys))


# Abbreviation definitions

def best_long_form(short, long):
    """Schwartz and Hearst (2003): the shortest end of `long` whose characters spell `short` in order, the first
    character at the start of a word."""
    s, l = len(short) - 1, len(long) - 1
    while s >= 0:
        c = short[s].lower()
        if not c.isalnum():
            s -= 1
            continue
        while l >= 0 and (long[l].lower() != c or (s == 0 and l > 0 and long[l - 1].isalnum())):
            l -= 1
        if l < 0:
            return None
        l -= 1
        s -= 1
    return long[long.rfind(" ", 0, l + 1) + 1:].strip()


def definitions(short, text):
    """The long forms the text defines for `short`, as "long form (SHORT)" or "SHORT (long form)"."""
    if not short or len(short) > SHORT_FORM_MAX or " " in short:
        return []
    out = []
    window = min(len(short) + 5, 2 * len(short))
    for m in re.finditer(r"\(\s*" + re.escape(short) + r"\s*[\);,]", text):
        before = re.split(r"[.;:\(\)\[\]]\s", text[:m.start()])[-1].split()[-window:]
        lf = best_long_form(short, " ".join(before))
        if lf and lf.lower() != short.lower():
            out.append(lf)
    for m in re.finditer(r"(?<![\w-])" + re.escape(short) + r"\s*\(([^()]{3,80})\)", text):
        inside = m.group(1).strip()
        if (len(inside) > len(short) + 2 and not inside.lower().startswith(short.lower())
                and len(inside.split()) <= window and best_long_form(short, inside)):
            out.append(inside)
    return list(dict.fromkeys(out))


# Paper facts

def identity(agent):
    """What the agent is: an HGNC gene with its full name, a FamPlex family with its members, or its kind."""
    name, refs = agent["name"], agent["db_refs"]
    if "HGNC" in refs and name in hgnc():
        return IDENTITY["gene"].format(name=name, full_name=hgnc()[name]["name"])
    if "FPLX" in refs:
        ms = sorted(members(name))
        listed = ""
        if ms:
            more = IDENTITY["more_members"] if len(ms) > FAMILY_MEMBERS_SHOWN else ""
            listed = IDENTITY["family_members"].format(members=", ".join(ms[:FAMILY_MEMBERS_SHOWN]), more=more)
        return IDENTITY["family"].format(name=name, members=listed)
    if "CHEBI" in refs or "PUBCHEM" in refs or "HMDB" in refs:
        return IDENTITY["chemical"].format(name=name)
    if "GO" in refs:
        return IDENTITY["go"].format(name=name)
    if "MESH" in refs:
        return IDENTITY["mesh"].format(name=name)
    if "UP" in refs:
        return IDENTITY["uniprot"].format(name=name)
    return IDENTITY["ungrounded"].format(name=name)


@lru_cache(maxsize=None)
def papers(gene, work=None):
    """The gene's papers from PubMed (work/indra/<GENE>/pubmed.jsonl): pmid -> title, abstract, mesh, substances."""
    path = work_dir(gene, work) / "pubmed.jsonl"
    return {p["pmid"]: p for p in map(json.loads, open(path))} if path.exists() else {}


def paper_facts(item, gene, work=None):
    """The paper facts of one item, as one text field of the request."""
    paper = papers(gene, work).get(item.get("pmid") or "", {})
    text = (paper.get("title", "") + ". " + paper.get("abstract", "")).strip(". ")
    indexing = paper.get("mesh", []) + paper.get("substances", [])
    parts, seen = [], set()
    for agent in item["agents"]:
        written = agent["db_refs"].get("TEXT")
        if (agent["name"], written) in seen:
            continue
        seen.add((agent["name"], written))
        line = identity(agent)
        if written:
            line += WRITTEN.format(written=written)
        names = names_of(agent)
        for lf in definitions(written, text)[:DEFINITIONS_SHOWN]:
            line += (DEFINES.format(written=written, long_form=lf)
                     + (DEFINES_NAME if names_entity(lf, names) else DEFINES_OTHER.format(name=agent["name"])))
        if indexing and any(ns in agent["db_refs"] for ns in MESH_FACT_NAMESPACES):
            hits = list(dict.fromkeys(t for t in indexing if names_entity(t, names)))
            line += (MESH_NAMES.format(terms="; ".join(hits[:MESH_TERMS_SHOWN])) if hits
                     else MESH_SILENT.format(name=agent["name"]))
        parts.append(line)
    if paper.get("mesh") or paper.get("substances"):
        heads = [h for h in paper.get("mesh", []) if h not in CHECK_TAGS]
        subs = (SUBSTANCES.format(substances="; ".join(paper["substances"][:SUBSTANCES_SHOWN]))
                if paper.get("substances") else "")
        mesh = HEADINGS.format(headings="; ".join(heads[:HEADINGS_SHOWN])) if heads else ""
        parts.append(" ".join(x for x in (subs, mesh) if x))
    parts.append(PAPER_NOTE)
    return " ".join(parts)


# Similar papers

@lru_cache(maxsize=None)
def neighbours(gene):
    """The gene's neighbours.json, with each PMID's position in its list of papers."""
    path = data_dir(gene) / "neighbours.json"
    if not path.exists():
        raise SystemExit(f"{path} is missing: python -m build.indra --gene {gene} neighbours")
    N = json.load(open(path))
    N["position"] = {pm: i for i, pm in enumerate(N["pmids"])}
    return N


def most_frequent(counts, top=DEFINITIONS_LISTED):
    """The `top` most frequent definitions with their counts, "long form (n), ..."."""
    return ", ".join(f"{lf} ({n})" for lf, n in sorted(counts.items(), key=lambda x: -x[1])[:top])


def similar_papers(item, gene):
    """How the paper's most similar papers, and all the gene's papers, define each agent's written form, as one text
    field of the request. Nothing is said about the similar papers when none of them defines the form."""
    N = neighbours(gene)
    i = N["position"].get(item.get("pmid") or "")
    near = [N["pmids"][j] for j in N["nearest"][i]] if i is not None else []
    parts, seen, opened = [], set(), False
    for agent in item["agents"]:
        written = agent["db_refs"].get("TEXT")
        if not written or written in seen or len(written) > SHORT_FORM_MAX or " " in written:
            continue
        seen.add(written)
        local = [N["definitions"][q][written] for q in near if written in N["definitions"].get(q, {})]
        if local:
            lead = (NEAR_AGAIN.format(k=len(near)) if opened
                    else NEAR_FIRST.format(k=len(near), papers=N["papers"]))
            parts.append(lead + NEAR_DEFINE.format(n=len(local), written=written,
                                                   definitions=most_frequent(Counter(lf for lfs in local for lf in lfs))))
            opened = True
        everywhere = N["definitions_all"].get(written)
        if everywhere:
            parts.append(CORPUS_DEFINE.format(written=written, definitions=most_frequent(everywhere)))
    return " ".join(parts)
