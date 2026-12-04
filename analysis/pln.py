"""The PLN case study: which of phospholamban's text-mined partners the decision model keeps, against belief and the
partners curated in OmniPath, and what PLN's papers say its abbreviations mean.

Paper items: Supplementary Note r:pln (604 partners, 17 of them curated, 12 of PLN's 13 curated partners; what PLB
and PLN mean in the 576 papers that define them, and what their 20 most similar papers give; the partners the decision
model and belief keep at 0.8, and the curated partners among the first 66 and 20 of each ranking); Supplementary Figs.
fig:pln (PLN's partners), ed:example (a worked example), ed:grounding (what PLB and PLN mean across PLN's papers),
ed:recovery (recovery of curated partners) and sf:indra (PLN's 604 partners); Methods m:facts and Supplementary Note
sn:names (the 20 most similar papers).

A partner (analysis/indra.py `partners`) is kept when its best checked sentence reaches CUT; belief keeps it when its
best interaction's belief does. Rankings break ties by name; for the number of papers, the range over the orders of
tied partners is given as well. Families merged: a FamPlex family and the partners that share a member gene with it
(PP1, PP1C and PPP1CA) count as one group, its status the best of theirs.

The papers: each of the 2,294 papers with INDRA evidence for PLN either defines PLB or PLN in its title or abstract,
or is told a meaning by its 20 most similar papers (the commonest meaning they define), or neither; meanings are
grouped for display (`meaning`). The label-free check (data/indra/genes/PLN/neighbours_check.json, build/indra.py)
hides each defining paper's own definition and asks its similar papers.

Inputs (shipped): data/indra/genes/PLN/{statements.jsonl, evidence.tsv, neighbours.json, neighbours_check.json,
paper_map.tsv}, data/omnipath/partner_status.tsv, data/famplex/relations.csv, results/indra/PLN/answers.jsonl,
results/indra/PLN/example_paper_alone.jsonl. Writes outputs/results/pln.json, which Supplementary Figs. fig:pln,
ed:example, ed:grounding and ed:recovery draw.

    python -m analysis.pln
"""

import csv
import json
import re
from collections import Counter, defaultdict

from analysis import ledger
from analysis.indra import CUT, STATUS, omnipath_status, partners
from verifier import answers, paths
from verifier.indra.facts import DEFINITIONS_LISTED
from verifier.indra.genes import CASE_STUDY_GENE, data_dir, evidence, results_dir, statements

SOURCE = "analysis.pln"
GENE = CASE_STUDY_GENE
FORMS = ("PLB", "PLN")  # PLN's abbreviations that its papers define
FIRST = 20              # the top of each ranking quoted in the text
MEANINGS = ("phospholamban", "plumbagin", "lymph node", "bacterial enzyme / toxin", "nanoparticle",
            "pursed-lip breathing", "other")
# The figure ed_example: a sentence in which REACH read "PLB" as PLN where the paper means palbociclib (its full text,
# PMC10930692, defines PLB as palbociclib; its title and abstract do not define PLB)
EXAMPLE = {"item": "-30790518241670458:5455782608495791045", "form": "PLB", "meaning": "palbociclib"}


def record(key, value, fmt, function, **kw):
    return ledger.record(key, value, fmt=fmt, source=f"{SOURCE}:{function}", **kw)


def meaning(long_form):
    """The meaning a long form of PLB or PLN belongs to, for display."""
    lf = long_form.lower()
    if "phospholamban" in lf or "phospholaban" in lf:
        return "phospholamban"
    if "plumbagin" in lf:
        return "plumbagin"
    if "lymph" in lf or lf.endswith(" ln"):
        return "lymph node"
    if "breathing" in lf:
        return "pursed-lip breathing"
    if "phospholipase" in lf or "pseudolysin" in lf or "pneumolysin" in lf:
        return "bacterial enzyme / toxin"
    if "nano" in lf:
        return "nanoparticle"
    return "other"


def meaning_key(name):
    """A meaning as a ledger word: "lymph node" -> "lymph_node"."""
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


# ------------------------------------------------------------------------------------- partners (the figure pln)

def kept_counts(part):
    """Partners kept at CUT by the decision model and by belief, curated or not (Supplementary Fig. fig:pln b,c)."""
    f = "kept_counts"
    curated = {n for n, d in part.items() if d["status"] == "curated"}
    record("pln.partners", len(part), "int", f)
    record("pln.partners.curated", len(curated), "int", f)
    record("pln.partners.not_curated", len(part) - len(curated), "int", f)
    out = {}
    for name, key in (("glide", "p"), ("belief", "belief")):
        kept = {n for n, d in part.items() if d[key] >= CUT}
        out[name] = {"kept": len(kept), "curated": len(kept & curated), "not_curated": len(kept - curated)}
        for k, v in out[name].items():
            record(f"pln.kept.{name}" + ("" if k == "kept" else f".{k}"), v, "int", f)
    missed = sorted(curated - {n for n, d in part.items() if d["p"] >= CUT})
    record("pln.not_kept.glide.curated", len(missed), "int", f)
    out["glide"]["curated_not_kept"] = missed
    out["by_status"] = {name: dict(Counter(d["status"] for n, d in part.items() if d[key] >= CUT))
                        for name, key in (("glide", "p"), ("belief", "belief"))}
    return out


def omnipath_partners(part, status):
    """PLN's curated partners in OmniPath, and how many of them INDRA's partners name (a family naming its members)."""
    f = "omnipath_partners"
    curated = {p for p, s in status[GENE].items() if s == "curated"}
    named = set().union(*(d["genes"] for d in part.values()))
    record("pln.omnipath.curated", len(curated), "int", f, inputs=[paths.DATA / "omnipath" / "partner_status.tsv"])
    record("pln.omnipath.curated_in_indra", len(curated & named), "int", f)
    return {"curated": sorted(curated), "not_in_indra": sorted(curated - named)}


def curves(part):
    """Curated partners among the first k partners of each ranking (Supplementary Fig. ed:recovery), and at k = FIRST
    and at k = the number the decision model keeps (Supplementary Note r:pln)."""
    f = "curves"
    rows = [(n, d["p"], d["belief"], len(d["papers"]), d["status"] == "curated") for n, d in sorted(part.items())]
    out = {}
    for key, i in (("glide", 1), ("belief", 2), ("papers", 3)):
        orders = {"": lambda r: r[0]}
        if key == "papers":  # ties: by name, curated first, curated last
            orders |= {"_best": lambda r: (not r[4], r[0]), "_worst": lambda r: (r[4], r[0])}
        for suffix, tie in orders.items():
            ranked = sorted(rows, key=lambda r: (-r[i], tie(r)))
            total, curve = 0, []
            for r in ranked:
                total += r[4]
                curve.append(total)
            out[key + suffix] = curve
    kept = sum(d["p"] >= CUT for d in part.values())
    for name in ("glide", "belief"):
        record(f"pln.first20.curated.{name}", out[name][FIRST - 1], "int", f)
        record(f"pln.first_kept.curated.{name}", out[name][kept - 1], "int", f)
    record("pln.first_kept", kept, "int", f)
    return out


def families_merged(part):
    """Partners kept with each FamPlex family merged with the partners that share a member gene with it."""
    f = "families_merged"
    names = sorted(part)
    parent = {n: n for n in names}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            if (part[a]["family"] or part[b]["family"]) and part[a]["genes"] & part[b]["genes"]:
                parent[find(a)] = find(b)
    groups = defaultdict(list)
    for n in names:
        groups[find(n)].append(n)
    rank = {s: i for i, s in enumerate(STATUS)}
    merged = [{"members": g, "status": min((part[n]["status"] for n in g), key=rank.get),
               "p": max(part[n]["p"] for n in g)} for g in groups.values()]
    kept = [m for m in merged if m["p"] >= CUT]
    curated = sum(m["status"] == "curated" for m in kept)
    record("pln.families_merged.groups", len(merged), "int", f)
    record("pln.families_merged.kept", len(kept), "int", f)
    record("pln.families_merged.kept.curated", curated, "int", f)
    record("pln.families_merged.kept.not_curated", len(kept) - curated, "int", f)
    record("pln.families_merged.curated", sum(m["status"] == "curated" for m in merged), "int", f)
    return {"groups": len(merged), "kept": len(kept), "kept_curated": curated,
            "merged": [m for m in merged if len(m["members"]) > 1]}


# ---------------------------------------------------------------------------- papers (the figure ed_grounding)

def similar_papers():
    """What PLB and PLN mean across PLN's papers: each paper's own meaning, or the one its 20 most similar papers
    define most often; the definitions by meaning; and the label-free check (Supplementary Fig. ed:grounding;
    Supplementary Note r:pln)."""
    f = "similar_papers"
    folder = data_dir(GENE)
    N = json.load(open(folder / "neighbours.json"))
    check = json.load(open(folder / "neighbours_check.json"))
    xy = {r["pmid"]: (float(r["x"]), float(r["y"])) for r in csv.DictReader(open(folder / "paper_map.tsv"), delimiter="\t")}
    pmids, defs, near = N["pmids"], N["definitions"], N["nearest"]
    assert set(xy) == set(pmids), "paper_map.tsv and neighbours.json hold different papers"
    own = [Counter(meaning(lf) for form in FORMS for lf in defs.get(pm, {}).get(form, [])) for pm in pmids]
    papers = []
    for i, pm in enumerate(pmids):
        around = sum((own[j] for j in near[i]), Counter())
        c = own[i] or around
        kind = "own" if own[i] else "near" if around else "none"
        told = max(MEANINGS, key=lambda s: (c[s], -MEANINGS.index(s))) if c else None
        papers.append({"pmid": pm, "x": xy[pm][0], "y": xy[pm][1], "kind": kind, "meaning": told})
    kinds = Counter(p["kind"] for p in papers)
    told_by_similar = Counter(p["meaning"] for p in papers if p["kind"] == "near")
    by_form = {form: dict(sum((Counter({meaning(lf): n}) for lf, n in N["definitions_all"][form].items()), Counter()))
               for form in FORMS}
    inputs = [folder / "neighbours.json"]
    record("pln.papers", N["papers"], "int", f, inputs=inputs)
    record("settings.indra.similar_papers", N["k"], "int", f, inputs=inputs)
    record("settings.indra.definitions_listed", DEFINITIONS_LISTED, "int", f)
    record("pln.papers.defining", kinds["own"], "int", f, inputs=inputs)
    record("pln.papers.told_by_similar", kinds["near"], "int", f, inputs=inputs)
    record("pln.papers.no_similar_definition", kinds["none"], "int", f, inputs=inputs)
    for form in FORMS:
        record(f"pln.definitions.{form.lower()}", sum(by_form[form].values()), "int", f, inputs=inputs)
        for name in MEANINGS:
            if by_form[form].get(name):
                record(f"pln.definitions.{form.lower()}.{meaning_key(name)}", by_form[form][name], "int", f,
                       inputs=inputs)
    cinputs, level = [folder / "neighbours_check.json"], "b"
    record("pln.check.definitions", check["cases"], "int", f, inputs=cinputs, level=level)
    for method, name in (("nearest", "similar"), ("corpus", "corpus")):
        m = check["methods"][method]
        record(f"pln.check.{name}.gene", m["gene_found"], "int", f, inputs=cinputs, level=level)
        record(f"pln.check.{name}.other", m["other_found"], "int", f, inputs=cinputs, level=level)
    record("pln.check.gene", check["methods"]["nearest"]["gene"], "int", f, inputs=cinputs, level=level)
    record("pln.check.other", check["methods"]["nearest"]["other"], "int", f, inputs=cinputs, level=level)
    return {"papers": papers, "kinds": dict(kinds), "told_by_similar": dict(told_by_similar),
            "definitions_by_form": by_form, "check": check, "k": N["k"]}


# ----------------------------------------------------------------------------- example (the figure ed_example)

def example():
    """The worked example: the interaction, the paper, how its 20 most similar papers define "PLB" (how many papers
    give each long form), and the decision model's probability given facts from the paper's title and abstract alone
    and given the similar papers as well (Supplementary Fig. ed:example)."""
    f = "example"
    item = EXAMPLE["item"]
    row = next(e for e in evidence(GENE) if e["item_id"] == item)
    s = statements(GENE)[row["matches_hash"]]
    N = json.load(open(data_dir(GENE) / "neighbours.json"))
    i = N["pmids"].index(row["pmid"])
    near = [N["pmids"][j] for j in N["nearest"][i]]
    defining = [q for q in near if EXAMPLE["form"] in N["definitions"].get(q, {})]
    as_long_form = Counter(lf for q in defining for lf in {x.lower() for x in N["definitions"][q][EXAMPLE["form"]]})
    as_long_form = sorted(as_long_form.items(), key=lambda kv: (-kv[1], kv[0]))
    assert EXAMPLE["form"] not in N["definitions"].get(row["pmid"], {}), "the example's paper defines the form itself"
    alone_file = results_dir(GENE) / "example_paper_alone.jsonl"
    alone = json.loads(open(alone_file).readline())
    assert alone["claim_id"] == item
    with_similar = answers.indra(GENE)[item]
    record("pln.example.similar_papers", len(near), "int", f)
    record("pln.example.similar_define", len(defining), "int", f)
    for lf, n in as_long_form:
        record(f"pln.example.similar_define_as.{lf.replace(' ', '_')}", n, "int", f)
    record("pln.example.p_paper_alone", alone["p_accept"], "dec2", f, inputs=[alone_file])
    record("pln.example.p_similar_papers", with_similar["p_accept"], "dec2", f,
           inputs=[results_dir(GENE) / "answers.jsonl"])
    return {"item": item, "gene": GENE, "pmid": row["pmid"], "reader": row["source_api"], "type": s["type"],
            "fields": s["fields"],
            "form": EXAMPLE["form"], "meaning": EXAMPLE["meaning"], "similar_papers": len(near),
            "similar_define": len(defining), "similar_define_as": as_long_form,
            "paper_alone": {k: alone[k] for k in ("decision", "p_accept")},
            "similar": {k: with_similar[k] for k in ("decision", "p_accept")}}


# ---------------------------------------------------------------------------------------------- main

def main():
    status = omnipath_status()
    part = partners(GENE, status)
    table = [{"partner": n, "status": d["status"], "family": d["family"], "p": d["p"], "belief": d["belief"],
              "papers": len(d["papers"])} for n, d in sorted(part.items())]
    results = {
        "cut": CUT,
        "partners": table,
        "kept": kept_counts(part),
        "omnipath": omnipath_partners(part, status),
        "curves": curves(part),
        "families_merged": families_merged(part),
        "similar_papers": similar_papers(),
        "example": example(),
    }
    ledger.save("pln", results)
    return [e for e in ledger.entries() if e["source"].startswith(SOURCE + ":")]


if __name__ == "__main__":
    for entry in main():
        print(entry["key"], entry["printed"])
