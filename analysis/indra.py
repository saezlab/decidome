"""INDRA's interactions for PLN and the ten sampled genes: what belief favours, how belief and the decision model rank
the interactions an expert reviewed, the error categories the decision model named, and the counts of the Methods.

Paper items: the main text's paragraph on text-mined interactions (50 new interactions per gene, 550 in all, 60
judged; AUROC 0.95 against 0.57) and Fig. fig:two d,e; Supplementary Note r:belief (belief by OmniPath status, the
single-sentence interactions and their few belief values, the AUROCs' intervals, each review sample by gene, and the
timed run: PLN's 4,725 sentences in 17 minutes, 360 GPU-hours for INDRA's extracted interactions) and r:pln (the
cut-off of 0.8); the Supplementary Discussion sd:discussion (OmniPath's 74,000 curated pairs, 350,000 checks);
Supplementary Figs. fig:belief (belief by OmniPath status, sentences per new interaction), sf:indra (INDRA's data
structure) and sf:beliefvalues (belief values); Supplementary Table st:indracat (indra_categories); Methods m:sample
(2,945 eligible genes, at least 10 curated partners), m:indra (retrieval of 29 October 2026 for PLN, up to 100 pieces
of evidence, the first 10 sentences), m:partners (158 to 823 partners per gene; OmniPath of 11 November 2026, at most
20 pairs per paper, 74,416 curated pairs with 352,326 citations) and m:review (180 and 370, 30 from each; 2,000
resamples).

Definitions (Methods):
  partner      another entity of a gene's interaction, if it is an HGNC gene or a FamPlex family; a family's status
               is the best of its member genes' statuses with the gene in OmniPath (build/omnipath.py)
  checked      a sentence the decision model checked: the first 10 text-mined sentences of an interaction
  interaction  counted here when it has a checked sentence and all its partners are genes or families; its status is
               "curated" if any partner is curated with the gene, "new" if no partner is listed with the gene in
               OmniPath at all, "other" otherwise. Its probability is the best over its checked sentences
  review       each gene's 50 new interactions of highest belief (ties broken by INDRA's hash), split at a best
               probability of 0.5 into two pools; 30 drawn from each with seed 0 and judged by an expert

Inputs (shipped, text-free): data/indra/genes/<GENE>/{statements.jsonl, evidence.tsv}, data/omnipath/{partner_status.tsv,
summary.json}, data/famplex/relations.csv, data/indra/sample/{pool.tsv, order.tsv}, data/indra/sources.json,
results/indra/<GENE>/answers.jsonl, results/indra/review/{low,high}_confidence_{key,verdicts}.csv.
Writes outputs/results/indra.json (what Fig. fig:two d,e and Supplementary Figs. fig:belief, sf:indra and
sf:beliefvalues draw) and outputs/tables/indra_categories.tex.

    python -m analysis.indra
"""

import csv
import json
import random
import statistics
from collections import Counter

from analysis import ledger
from verifier import answers, paths, scoring
from verifier.indra.facts import members
from verifier.indra.genes import (CASE_STUDY_GENE, MAX_SENTENCES, SAMPLE, checked_items, data_dir, evidence, genes,
                                  statements)

SOURCE = "analysis.indra"
PARTNER_NAMESPACES = ("HGNC", "FPLX")  # genes and FamPlex families
STATUS = ("curated", "uncurated", "text mining", "none")  # of a pair in OmniPath, best first
CUT = 0.8              # a partner or interaction is kept at this probability or belief
SHARE_CUT = 0.6        # indra_belief, panel a: the share of each group with at least this belief
KDE_BANDWIDTH = 0.02   # indra_belief, panel a: kernel bandwidth, in belief units
SENTENCE_ROWS = (("1", 1, 1), ("2", 2, 2), ("3", 3, 3), ("4-9", 4, 9), ("10+", 10, None))  # indra_belief, panel b
ACCEPT = 0.5           # the decision model accepts a sentence at P(accept) of at least this
TOP = 50               # new interactions per gene, by belief, from which the review was drawn
REVIEW = {"low": 30, "high": 30}  # interactions drawn from each pool
REVIEW_SEED = 0
DRAW_SEED = 0          # the shuffle of the eligible genes
RESAMPLES = 2000
REVIEW_DIR = paths.RESULTS / "indra" / "review"
CATEGORIES = {"Grounding": "Grounding", "No Relation": "No relation", "Polarity": "Polarity",
              "Activity vs. Amount": "Activity vs.\\ amount", "Wrong Relation": "Wrong relation",
              "Hypothesis": "Hypothesis", "Negative Result": "Negative result", "Agent Conditions": "Agent conditions",
              "Modification Site": "Modification site", "Entity Boundaries": "Entity boundaries", "Other": "Other",
              "none": "None named"}  # INDRA's curation error categories as the question names them, and as the table
# The figure supp_indra: PLN, its partner PKA, three of PKA's interactions (phosphorylation at S16, at T17, binding),
# and three sentences of the first, each a list of the items in which readers extracted it (the figure shows the
# sentences, shortened)
STRUCTURE = {"partner": "PKA", "interactions": ["-11659788441956227", "-28349118221973433", "32406815930847680"],
             "sentences": [["-11659788441956227:7652433749075024569", "-11659788441956227:8262998443358675007"],
                           ["-11659788441956227:3417249072308692385", "-11659788441956227:-3944529436685900555"],
                           ["-11659788441956227:3402844742483220558"]]}


def record(key, value, fmt, function, **kw):
    return ledger.record(key, value, fmt=fmt, source=f"{SOURCE}:{function}", **kw)


# ---------------------------------------------------------------------------------------------- partners and status

def omnipath_status():
    """{gene: {OmniPath partner: status}} for PLN and the sampled genes (data/omnipath/partner_status.tsv)."""
    out = {}
    for r in csv.DictReader(open(paths.DATA / "omnipath" / "partner_status.tsv"), delimiter="\t"):
        out.setdefault(r["gene"], {})[r["partner"]] = r["status"]
    return out


def best(statuses):
    return next((s for s in STATUS if s in statuses), "none")


def partners(gene, status=None):
    """The gene's partners among its checked sentences: {name: status, family, genes (a family's member genes),
    p (best probability), belief (best), papers (the PMIDs of its checked sentences; None counts as one paper)}."""
    omni = (status or omnipath_status())[gene]
    P = {k: a["p_accept"] for k, a in answers.indra(gene).items()}
    out = {}
    for it in checked_items(gene):
        for name in it["partners"]:
            ns = it["agent_namespaces"].get(name, [])
            if not any(n in ns for n in PARTNER_NAMESPACES):
                continue
            family = "FPLX" in ns and "HGNC" not in ns
            genes_of = members(name) if family else {name}
            d = out.setdefault(name, {"status": best({omni[g] for g in genes_of if g in omni}), "family": family,
                                      "genes": genes_of, "p": 0.0, "belief": 0.0, "papers": set()})
            d["p"] = max(d["p"], P.get(it["item_id"], 0.0))
            d["belief"] = max(d["belief"], it["belief"] or 0.0)
            d["papers"].add(it["pmid"])
    return out


def interactions(gene, status=None):
    """{INDRA hash: belief, status, p, sentences (checked), type, readers (Counter of the checked sentences'
    readers, in INDRA's order)} for the interactions with a checked sentence whose partners are all genes or
    families."""
    part = partners(gene, status)
    P = {k: a["p_accept"] for k, a in answers.indra(gene).items()}
    out = {}
    for it in checked_items(gene):
        if not it["partners"] or any(n not in part for n in it["partners"]):
            continue
        statuses = [part[n]["status"] for n in it["partners"]]
        kind = "new" if all(s == "none" for s in statuses) else "curated" if "curated" in statuses else "other"
        d = out.setdefault(it["matches_hash"], {"belief": it["belief"] or 0.0, "status": kind, "p": 0.0,
                                                "sentences": 0, "type": it["type"], "readers": Counter()})
        d["p"] = max(d["p"], P.get(it["item_id"], 0.0))
        d["sentences"] += 1
        d["readers"][it["source_api"]] += 1
    return out


def ranked(st, key):
    """INDRA hashes by `key` ("belief" or "p"), highest first, ties broken by the hash (as text)."""
    return sorted(st, key=lambda h: (-st[h][key], h))


# ---------------------------------------------------------------------------------------------- Methods counts

def retrieval():
    """PLN's interactions, checked sentences, papers and readers, and the dates and settings of the retrieval (Methods
    m:indra; PLN's checked sentences in Supplementary Note r:belief)."""
    gene, f = CASE_STUDY_GENE, "retrieval"
    ev, st = evidence(gene), statements(gene)
    checked = [e for e in ev if e["verified"]]
    mined = Counter(e["matches_hash"] for e in ev if not e["from_database"] and e["has_text"])
    inputs = (data_dir(gene) / "statements.jsonl", data_dir(gene) / "evidence.tsv")
    record("indra.retrieval.pln.interactions", len(st), "int", f, inputs=inputs)
    record("indra.retrieval.pln.interactions_with_sentences", len(mined), "int", f, inputs=inputs)
    record("indra.retrieval.pln.interactions_over_cap", sum(n > MAX_SENTENCES for n in mined.values()), "int", f,
           inputs=inputs)
    record("indra.retrieval.pln.items", len(checked), "int", f, inputs=inputs)
    record("indra.retrieval.pln.papers", len({e["pmid"] for e in checked} - {None}), "int", f, inputs=inputs)
    record("indra.retrieval.pln.items_without_pmid", sum(e["pmid"] is None for e in checked), "int", f, inputs=inputs)
    readers = Counter(e["source_api"] for e in checked)
    for reader, n in readers.items():
        record(f"indra.retrieval.pln.reader.{reader}", n, "int", f, inputs=inputs)
    sources = json.load(open(paths.DATA / "indra" / "sources.json"))
    record("dates.indra.pln", sources["genes"][gene]["retrieved"], "date", f,
           inputs=[paths.DATA / "indra" / "sources.json"])
    record("dates.indra.sampled_genes", sources["genes"][genes()[1]]["retrieved"], "date", f)
    record("settings.indra.evidence_limit", sources["evidence_limit"], "int", f)
    record("settings.indra.max_sentences", MAX_SENTENCES, "int", f)
    return {"interactions": len(st), "items": len(checked), "readers": dict(readers.most_common())}


def omnipath_network():
    """The network's curated pairs and references (Methods m:partners; the scale estimate of the Supplementary
    Discussion sd:discussion)."""
    f, path = "omnipath_network", paths.DATA / "omnipath" / "summary.json"
    s = json.load(open(path))
    sources = json.load(open(paths.DATA / "omnipath" / "sources.json"))
    record("indra.omnipath.curated_pairs", s["curated_pairs"], "int", f, inputs=[path], level="b")
    record("indra.omnipath.curated_pairs_with_a_complex", s["curated_pairs_with_a_complex"], "int", f, inputs=[path],
           level="b")
    record("indra.omnipath.curated_references", s["curated_references"], "int", f, inputs=[path], level="b")
    record("settings.indra.max_pairs_per_paper", s["max_pairs_per_paper"], "int", f, inputs=[path])
    record("dates.omnipath", sources["interactions"]["retrieved"], "date", f,
           inputs=[paths.DATA / "omnipath" / "sources.json"])
    return s


def sample():
    """The draw: genes eligible, the sample, and its genes' sentences and partners (Methods m:sample). The
    eligibility threshold is read back from the pool and the draw repeated, so both are checked against the files."""
    f = "sample"
    pool = list(csv.DictReader(open(SAMPLE / "pool.tsv"), delimiter="\t"))
    order = [r["gene"] for r in csv.DictReader(open(SAMPLE / "order.tsv"), delimiter="\t")]
    eligible = sorted(r["gene"] for r in pool if r["eligible"] == "1")
    threshold = min(int(r["curated_partners"]) for r in pool if r["eligible"] == "1")
    assert all(int(r["curated_partners"]) < threshold for r in pool
               if r["eligible"] == "0" and r["gene"] != CASE_STUDY_GENE), "pool.tsv: eligibility is not a threshold"
    random.Random(DRAW_SEED).shuffle(eligible)
    assert eligible == order, "order.tsv is not the seed-0 shuffle of the eligible genes"
    record("indra.sample.eligible_genes", len(eligible), "int", f, inputs=[SAMPLE / "pool.tsv"])
    record("settings.indra.min_curated_partners", threshold, "int", f, inputs=[SAMPLE / "pool.tsv"])
    record("settings.indra.draw_seed", DRAW_SEED, "int", f)
    sampled = genes()[1:]
    record("indra.sample.genes", len(sampled), "int", f, inputs=[SAMPLE / "order.tsv"])
    sentences = {g: sum(e["verified"] for e in evidence(g)) for g in sampled}
    counts = {g: len(partners(g)) for g in sampled}
    record("indra.sample.sentences", (min(sentences.values()), max(sentences.values())), "int", f)
    record("indra.sample.partners", (min(counts.values()), max(counts.values())), "int", f)
    return {"genes": sampled, "sentences": sentences, "partners": counts}


def partner_counts(status):
    """Each gene's partners, PLN and the sampled genes, and their range over the eleven genes (Methods m:partners)."""
    f = "partner_counts"
    counts = {g: len(partners(g, status)) for g in genes()}
    record("indra.genes.partners", (min(counts.values()), max(counts.values())), "int", f)
    return counts


# ------------------------------------------------------------------------------- belief (indra_belief, panels a and b)

def belief_by_status(all_st):
    """Counts and belief by OmniPath status, and the new interactions by number of checked sentences."""
    f = "belief_by_status"
    by = {s: [d for d in all_st if d["status"] == s] for s in ("curated", "other", "new")}
    record("indra.status.interactions", len(all_st), "int", f)
    record("indra.status.curated", len(by["curated"]), "int", f)
    record("indra.status.other", len(by["other"]), "int", f)
    record("indra.status.new", len(by["new"]), "int", f)
    record("settings.indra.belief_share_cut", SHARE_CUT, "s2", f)
    record("settings.indra.kde_bandwidth", KDE_BANDWIDTH, "s2", f)
    shares = {}
    for s in ("curated", "new"):
        shares[s] = sum(d["belief"] >= SHARE_CUT for d in by[s]) / len(by[s])
        record(f"indra.status.{s}.share_at_cut", shares[s], "pct0", f)
    new = by["new"]
    rows = {}
    for label, lo, hi in SENTENCE_ROWS:
        rows[label] = sum(lo <= d["sentences"] and (hi is None or d["sentences"] <= hi) for d in new)
        record(f"indra.new.sentences.{label.replace('+', 'plus')}", rows[label], "int", f)
    record("indra.new.one_sentence.share", rows["1"] / len(new), "pct0", f)
    return {"counts": {s: len(v) for s, v in by.items()}, "share_at_cut": shares,
            "belief": {s: [d["belief"] for d in by[s]] for s in ("curated", "new")},
            "new_sentence_rows": rows, "share_cut": SHARE_CUT, "kde_bandwidth": KDE_BANDWIDTH}


def belief_values(all_st):
    """The beliefs of single-sentence new interactions: how few values they take, and that each common value is one
    type of interaction from one reader (the figure supp_belief_values)."""
    f = "belief_values"
    new = [d for d in all_st if d["status"] == "new"]
    one = [d for d in new if d["sentences"] == 1]
    kind = lambda d: (d["type"], next(iter(d["readers"])))
    values = Counter(round(d["belief"], 6) for d in one)
    of_kind = Counter(kind(d) for d in one)
    common = []
    for rank, (value, n) in enumerate(values.most_common(4), 1):
        kinds = Counter(kind(d) for d in one if round(d["belief"], 6) == value)
        assert len(kinds) == 1, f"belief {value} comes from several types or readers: {kinds}"
        (type_, reader), = kinds
        common.append({"belief": value, "interactions": n, "type": type_, "reader": reader,
                       "of_type_and_reader": of_kind[(type_, reader)], "share": n / of_kind[(type_, reader)]})
        record(f"indra.new.one_sentence.value{rank}", value, "dec2", f)
        record(f"indra.new.one_sentence.value{rank}.interactions", n, "int", f)
    record("indra.new.one_sentence.reach_activations", of_kind[("Activation", "reach")], "int", f)
    record("indra.new.one_sentence.four_values_share", sum(c["interactions"] for c in common) / len(one), "pct0", f)
    record("indra.new.one_sentence.value_share_of_type_and_reader",
           (min(c["share"] for c in common), max(c["share"] for c in common)), "pct0", f)
    at_own_value = sum(c.most_common(1)[0][1] for c in
                       (Counter(round(d["belief"], 6) for d in one if kind(d) == k) for k in of_kind))
    record("indra.new.one_sentence.at_type_and_reader_value", at_own_value / len(one), "pct1", f)
    rows = [{"belief": d["belief"], "sentences": d["sentences"]} for d in new]
    return {"one_sentence": len(one), "distinct_values": len(values), "common": common, "new": rows}


# ---------------------------------------------------------------------------------------------- the expert review

def pools(per_gene):
    """Each gene's TOP new interactions by belief, split at ACCEPT: the low and high pools, in gene order and belief
    rank, with each interaction's ranks."""
    out = {"low": [], "high": []}
    for gene in genes():
        st = {h: d for h, d in per_gene[gene].items() if d["status"] == "new"}
        by_belief, by_p = ranked(st, "belief"), ranked(st, "p")
        for h in by_belief[:TOP]:
            side = "low" if st[h]["p"] < ACCEPT else "high"
            out[side].append({"gene": gene, "hash": h, "p": st[h]["p"], "belief": st[h]["belief"],
                              "sentences": st[h]["sentences"], "belief_rank": by_belief.index(h) + 1,
                              "p_rank": by_p.index(h) + 1})
    return out


def review(per_gene):
    """The two review samples redrawn and checked against the shipped keys, and the weighted AUROC of belief and of
    the decision model's probability for the expert's verdict, with the paper's one bootstrap (scoring.bootstrap):
    single statements resampled within each of the two pools, the pools as strata. The scores are the key's, rounded
    to four decimals."""
    f = "review"
    pool = pools(per_gene)
    rows, drawn = [], {}
    for side in ("low", "high"):
        chosen = random.Random(REVIEW_SEED).sample(pool[side], REVIEW[side])
        key = list(csv.DictReader(open(REVIEW_DIR / f"{side}_confidence_key.csv")))
        mine = [[str(i), c["gene"], c["hash"], f"{round(c['p'], 4):g}", str(c["p_rank"]), f"{round(c['belief'], 4):g}",
                 str(c["belief_rank"]), str(c["sentences"])] for i, c in enumerate(chosen, 1)]
        shipped = [[r["statement id"], r["gene"], r["indra_hash"], f"{float(r['verifier_p']):g}", r["verifier_rank"],
                    f"{float(r['belief']):g}", r["belief_rank"], r["sentences_verified"]] for r in key]
        assert mine == shipped, f"the {side} draw does not reproduce {side}_confidence_key.csv"
        verdicts = {r["statement id"]: r["supported"] == "yes"
                    for r in csv.DictReader(open(REVIEW_DIR / f"{side}_confidence_verdicts.csv"))}
        weight = len(pool[side]) / REVIEW[side]
        for c, r in zip(chosen, key):  # the scores as the key records them, to four decimals, as the paper used them
            rows.append({"id": f"{side}:{r['statement id']}", "pool": side, "gene": c["gene"], "hash": c["hash"],
                         "belief": float(r["belief"]), "p": float(r["verifier_p"]),
                         "supported": verdicts[r["statement id"]], "weight": weight, "sentences": c["sentences"]})
        drawn[side] = Counter(c["gene"] for c in chosen)
        record(f"indra.review.pool.{side}", len(pool[side]), "int", f, inputs=[REVIEW_DIR / f"{side}_confidence_key.csv"])
        record(f"indra.review.sentences.{side}", sum(c["sentences"] for c in chosen), "int", f)
        for gene in genes():
            record(f"indra.review.{side}.gene.{gene.lower()}", drawn[side][gene], "int", f)
    record("indra.review.pool.all", len(pool["low"]) + len(pool["high"]), "int", f)
    record("indra.review.top_per_gene", TOP, "int", f)
    record("indra.review.reviewed", len(rows), "int", f)
    record("indra.review.per_pool", REVIEW["low"], "int", f)
    record("indra.review.supported", sum(r["supported"] for r in rows), "int", f,
           inputs=[REVIEW_DIR / "low_confidence_verdicts.csv", REVIEW_DIR / "high_confidence_verdicts.csv"])
    record("settings.indra.review_resamples", RESAMPLES, "int", f)
    record("settings.indra.review_seed", REVIEW_SEED, "int", f)
    by_id = {r["id"]: r for r in rows}
    ids = [r["id"] for r in rows]

    def area(score):
        return lambda picked: scoring.auroc([by_id[k][score] for k in picked], [by_id[k]["supported"] for k in picked],
                                            [by_id[k]["weight"] for k in picked])
    result = {}
    for name, score in (("glide", "p"), ("belief", "belief")):
        value = area(score)(ids)
        ci = scoring.bootstrap(ids, {k: k for k in ids}, area(score), n=RESAMPLES, seed=REVIEW_SEED,
                               strata={k: by_id[k]["pool"] for k in ids})
        result[name] = {"auroc": value, "ci": ci}
        record(f"indra.review.auroc.{name}", value, "dec2", f, ci=ci, n=len(rows))
    disagree = {"rejected_supported": sum(r["p"] < ACCEPT and r["supported"] for r in rows),
                "accepted_unsupported": sum(r["p"] >= ACCEPT and not r["supported"] for r in rows)}
    for k, v in disagree.items():
        record(f"indra.review.disagree.{k}", v, "int", f)
    return {"rows": rows, "pools": {s: len(v) for s, v in pool.items()}, "drawn": {s: dict(c) for s, c in drawn.items()},
            "auroc": result, "disagree": disagree,
            "median_belief": {"supported": statistics.median(r["belief"] for r in rows if r["supported"]),
                              "not_supported": statistics.median(r["belief"] for r in rows if not r["supported"])}}


# ---------------------------------------------------------------------------------------------- error categories

def percent(n, total):
    p = 100 * n / total
    return "$<$1" if 0 < p < 0.5 else f"{p:.0f}"


def categories():
    """The categories the decision model named for the sentences it rejected (Supplementary Table st:indracat), as
    LaTeX."""
    f = "categories"
    counts = {}
    every = []
    for gene in genes():
        rows = list(answers.indra(gene).values())
        every += rows
        counts[gene] = rows
    counts["All"] = every
    table = {}
    for col, rows in counts.items():
        rejected = [a for a in rows if a["decision"] == "rejected"]
        assert all(a["p_accept"] < ACCEPT for a in rejected)
        assert all(a["p_accept"] >= ACCEPT for a in rows if a["decision"] != "rejected")
        cats = Counter(a["reason"] for a in rejected)
        assert set(cats) <= set(CATEGORIES), set(cats) - set(CATEGORIES)
        table[col] = {"sentences": len(rows), "rejected": len(rejected), "categories": {k: cats[k] for k in CATEGORIES}}
        name = col.lower()
        record(f"indra.categories.{name}.sentences", len(rows), "int", f)
        record(f"indra.categories.{name}.rejected", len(rejected), "int", f)
    cols = genes() + ["All"]
    lines = ["% written by analysis/indra.py; do not edit",
             rf"\begin{{tabular}}{{@{{}}l*{{{len(cols)}}}{{r}}@{{}}}}", r"\toprule",
             " & ".join([""] + cols) + r" \\", r"\midrule",
             " & ".join(["Sentences"] + [f"{table[c]['sentences']:,}" for c in cols]) + r" \\",
             " & ".join(["Rejected"] + [f"{table[c]['rejected']:,}" for c in cols]) + r" \\",
             r"\midrule",
             rf"\multicolumn{{{len(cols) + 1}}}{{@{{}}l}}{{\textit{{Share of the rejected sentences (\%)}}}} \\"]
    for k, label in CATEGORIES.items():
        lines.append(" & ".join([label] + [percent(table[c]["categories"][k], table[c]["rejected"]) for c in cols])
                     + r" \\")
    lines += [r"\bottomrule", r"\end{tabular}"]
    paths.OUTPUT_TABLES.mkdir(parents=True, exist_ok=True)
    (paths.OUTPUT_TABLES / "indra_categories.tex").write_text("\n".join(lines) + "\n")
    return table


# ---------------------------------------------------------------------------------------- the figure supp_indra

def structure_example(pln_partners):
    """The numbers of the INDRA structure figure: PLN's partners, PKA's interactions, three of them with their
    belief, and the papers and readers of three sentences of the first."""
    f = "structure_example"
    gene, ex = CASE_STUDY_GENE, STRUCTURE
    st = statements(gene)
    with_evidence = {e["matches_hash"] for e in evidence(gene)}
    by_item = {e["item_id"]: e for e in evidence(gene)}
    of_partner = [h for h, s in st.items() if ex["partner"] in s["partners"] and h in with_evidence]
    record("indra.structure.partner_interactions", len(of_partner), "int", f)
    record("indra.structure.more_partners", len(pln_partners) - 2, "int", f)  # the figure names two partners
    record("indra.structure.more_interactions", len(of_partner) - len(ex["interactions"]), "int", f)
    shown = []
    for i, h in enumerate(ex["interactions"], 1):
        s = st[h]
        shown.append({"hash": h, "type": s["type"], "residue": s["fields"]["residue"],
                      "position": s["fields"]["position"], "belief": s["belief"]})
        record(f"indra.structure.interaction{i}.belief", s["belief"], "dec2", f)
    sentences = []
    for group in ex["sentences"]:
        rows = [by_item[k] for k in group]
        pmids = {r["pmid"] for r in rows}
        assert len(pmids) == 1 and all(r["matches_hash"] == ex["interactions"][0] for r in rows)
        sentences.append({"items": group, "pmid": rows[0]["pmid"], "readers": [r["source_api"] for r in rows]})
    databases = sorted({e["source_api"] for e in evidence(gene)
                        if e["matches_hash"] == ex["interactions"][0] and e["from_database"]})
    return {"gene": gene, "partner": ex["partner"], "partners": len(pln_partners), "partner_interactions": len(of_partner),
            "interactions": shown, "sentences": sentences, "databases": databases}


# ---------------------------------------------------------------------------------------------- timing

def timing():
    """Supplementary Note r:belief: the timed run of the verifier on PLN's checked sentences
    (results/indra/PLN/timing.json, written by serving/jobs/indra_gene.sh) and, at that rate, the time for the
    interactions INDRA's readers extracted (analysis/external.yaml), each from one sentence."""
    import yaml
    file = paths.RESULTS / "indra" / CASE_STUDY_GENE / "timing.json"
    run = json.loads(file.read_text())
    millions = yaml.safe_load(open(paths.ROOT / "analysis" / "external.yaml"))["external.indra.extracted_interactions_million"]["value"]
    per_hour = run["sentences"] / run["seconds"] * 3600
    gpu_hours = millions * 1e6 / per_hour
    kw = {"inputs": [file]}
    record("indra.timing.pln.requests_in_flight", run["workers"], "int", "timing", **kw)
    record("indra.timing.pln.minutes", run["seconds"] / 60, "int", "timing", n=run["sentences"], **kw)
    record("indra.timing.pln.per_hour", per_hour, "int", "timing", n=run["sentences"], **kw)
    record("indra.timing.all_interactions.gpu_hours", gpu_hours, "s2", "timing", **kw)
    record("indra.timing.all_interactions.days", gpu_hours / 24, "int", "timing", **kw)
    return {**run, "per_hour": per_hour, "all_interactions_gpu_hours": gpu_hours, "all_interactions_days": gpu_hours / 24}


# ---------------------------------------------------------------------------------------------- main

def main():
    status = omnipath_status()
    per_gene = {g: interactions(g, status) for g in genes()}
    all_st = [d for g in genes() for d in per_gene[g].values()]
    record("settings.indra.cut", CUT, "s2", "main")
    record("settings.indra.accept", ACCEPT, "s2", "main")
    results = {
        "genes": genes(),
        "retrieval": retrieval(),
        "omnipath": omnipath_network(),
        "sample": sample(),
        "partners": partner_counts(status),
        "status": belief_by_status(all_st),
        "belief_values": belief_values(all_st),
        "review": review(per_gene),
        "categories": categories(),
        "structure": structure_example(partners(CASE_STUDY_GENE, status)),
        "timing": timing(),
    }
    ledger.save("indra", results)
    return [e for e in ledger.entries() if e["source"].startswith(SOURCE + ":")]


if __name__ == "__main__":
    for entry in main():
        print(entry["key"], entry["printed"] + (f" ({entry['printed_ci']})" if entry["printed_ci"] else ""))
