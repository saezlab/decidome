"""How INDRA's data are structured, for one gene: Supplementary Fig. sf:indra (supp_indra.pdf).

A gene (PLN) has partners (PKA, one of PLN's partners), each partner has interactions (INDRA's statements), each
interaction has the papers whose sentences readers extracted it from and any records from curated databases; a paper
can give several sentences, and a sentence can be read by more than one reader. Drawn with Graphviz.

The counts, beliefs, PMIDs, readers and database come from outputs/results/indra.json (analysis/indra.py
`structure_example`). The three sentences are shown shortened; their words are quoted from the papers, as the
manuscript's figure prints them, and stay here as text: SENTENCES lists them in the order of the example's sentence
groups (analysis/indra.py STRUCTURE), whose item ids identify them.

    python -m figures.indra_structure
"""

import json

from analysis.ledger import printed
from figures import style as S
from verifier import paths

NAME = "supp_indra"
READERS = {"reach": "REACH", "sparser": "Sparser", "rlimsp": "RLIMS-P", "trips": "TRIPS", "isi": "ISI",
           "eidos": "Eidos"}
DATABASES = {"phosphoelm": "Phospho.ELM", "signor": "SIGNOR", "biogrid": "BioGRID", "hprd": "HPRD"}
SECOND_PARTNER = "CAMK2"  # a second partner, named for illustration
SENTENCES = [  # shortened; PMID 21345340, then two sentences of PMID 20421423
    "&#8220;PLB is phosphorylated<br/>by PKA on Ser16 ...&#8221;",
    "&#8220;... PKA phosphorylates<br/>PLB at Ser16.&#8221;",
    "&#8220;... PLB phosphorylation<br/>at Ser16 (PKA site) ...&#8221;",
]

TEMPLATE = r"""
digraph I {
  rankdir=TB; bgcolor="white"; fontname="Arial"; nodesep=0.12; ranksep=0.26; pad=0.02; margin=0; splines=line;
  size="%(width).3f,10";  // only scaled down: printed at its own size, fonts at 7 pt
  node [fontname="Arial", fontsize=%(font).2f, shape=box, style="rounded", color="%(line)s", fontcolor="%(ink)s",
        penwidth=0.8, margin="0.06,0.03", height=0.2];
  edge [color="%(muted)s", arrowhead=none, penwidth=0.8];

  node [shape=plaintext, style="", fontcolor="%(ink2)s", group=L];
  L1 [label=<<b>gene</b>>]; L2 [label=<<b>partner</b>>]; L3 [label=<<b>interaction</b>>]; L4 [label=<<b>paper</b>>];
  L5 [label=<<b>sentence</b>>];
  L1 -> L2 -> L3 -> L4 -> L5 [style=invis];

  node [shape=box, style="rounded", fontcolor="%(ink)s", group=""];
  g [label="%(gene)s", color="%(ink)s", penwidth=1.0];
  p1 [label="%(partner)s", color="%(ink)s"]; p2 [label="%(second)s"];
  p3 [label="... %(more_partners)s more", shape=plaintext, style=""];
  s1 [label=<%(s1)s<br/><font color="%(ink2)s">belief %(b1)s</font>>, color="%(ink)s"];
  s2 [label=<%(s2)s<br/><font color="%(ink2)s">belief %(b2)s</font>>];
  s3 [label=<%(s3)s<br/><font color="%(ink2)s">belief %(b3)s</font>>];
  s4 [label="... %(more_interactions)s more", shape=plaintext, style=""];
  a1 [label="PMID %(pmid1)s", color="%(ink)s"]; a2 [label="PMID %(pmid2)s", color="%(ink)s"];
  a3 [label="... more papers", shape=plaintext, style=""];
  d [label=<database record<br/><font color="%(ink2)s">%(database)s</font>>, style="rounded,dashed"];
  e1 [label=<%(e1)s<br/><font color="%(ink2)s">%(r1)s</font>>];
  e2 [label=<%(e2)s<br/><font color="%(ink2)s">%(r2)s</font>>];
  e3 [label=<%(e3)s<br/><font color="%(ink2)s">%(r3)s</font>>];

  g -> p1; g -> p2; g -> p3;
  p1 -> s1; p1 -> s2; p1 -> s3; p1 -> s4;
  s1 -> a1; s1 -> a2; s1 -> a3; s1 -> d;
  a1 -> e1; a2 -> e2; a2 -> e3;
  {rank=same; L1; g;} {rank=same; L2; p1; p2; p3;} {rank=same; L3; s1; s2; s3; s4;}
  {rank=same; L4; a1; a2; a3; d;} {rank=same; L5; e1; e2; e3;}
  edge [style=invis];
  L1 -> g; L2 -> p1; L3 -> s1; L4 -> a1; L5 -> e1;
}
"""


def interaction_words(s):
    """An interaction as the figure names it: its relation and, for a modification, the site."""
    if s["type"] == "Complex":
        return "binds"
    site = f" {s['residue'] or ''}{s['position'] or ''}" if s["residue"] or s["position"] else ""
    return {"Phosphorylation": "phosphorylates"}.get(s["type"], s["type"]) + site


def main():
    ex = json.load(open(paths.OUTPUT_RESULTS / "indra.json"))["structure"]
    numbers = {}

    def shown(key, value, fmt):
        numbers[key] = printed(value, fmt)
        return numbers[key]

    pmids = [s["pmid"] for s in ex["sentences"]]
    assert pmids[1] == pmids[2], "the second and third sentences come from one paper"
    fill = {"width": S.TEXT_WIDTH / 25.4, "font": 7.0, "ink": S.INK, "ink2": S.INK_2, "muted": S.MUTED,
            "line": S.LINE, "gene": ex["gene"], "partner": ex["partner"], "second": SECOND_PARTNER,
            "more_partners": shown("indra.structure.more_partners", ex["partners"] - 2, "int"),
            "more_interactions": shown("indra.structure.more_interactions",
                                       ex["partner_interactions"] - len(ex["interactions"]), "int"),
            "pmid1": pmids[0], "pmid2": pmids[1], "database": ", ".join(DATABASES[d] for d in ex["databases"])}
    for i, s in enumerate(ex["interactions"], 1):
        fill[f"s{i}"] = interaction_words(s)
        fill[f"b{i}"] = shown(f"indra.structure.interaction{i}.belief", s["belief"], "dec2")
    for i, (s, text) in enumerate(zip(ex["sentences"], SENTENCES), 1):
        fill[f"e{i}"] = text
        fill[f"r{i}"] = ", ".join(READERS[r] for r in s["readers"])
    S.graphviz(TEMPLATE % fill, NAME, numbers=numbers)


if __name__ == "__main__":
    main()
