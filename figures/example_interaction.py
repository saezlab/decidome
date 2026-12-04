"""Verifying a text-mined interaction, a selected example: Supplementary Fig. ed:example (ed_example.pdf).

REACH read "PLB" in a sentence as PLN, but the paper means palbociclib, so the interaction is not supported. Given
facts from the paper's title and abstract alone, which do not define PLB, the decision model accepts the interaction;
told how the paper's 20 most similar papers among PLN's papers define PLB, it rejects it. Drawn with Graphviz.

The interaction, the counts and both probabilities come from outputs/results/pln.json (analysis/pln.py `example`).
The sentence is shown shortened; its words are quoted from the paper, as the manuscript's figure prints them, and stay
here as text (SENTENCE; the item is analysis/pln.py EXAMPLE).

    python -m figures.example_interaction
"""

import json

from analysis.ledger import printed
from figures import style as S
from verifier import paths

NAME = "ed_example"
SENTENCE = "&#8220;... <u>PLB</u> treatment decreases ...<br/>pRb and total Rb levels ...&#8221;"
READERS = {"reach": "REACH", "sparser": "Sparser", "rlimsp": "RLIMS-P"}
RELATIONS = {"DecreaseAmount": "decreases the amount<br/>of", "IncreaseAmount": "increases the amount<br/>of",
             "Activation": "activates", "Inhibition": "inhibits"}

TEMPLATE = r"""
digraph E {
  rankdir=LR; bgcolor="white"; fontname="Arial"; nodesep=0.14; ranksep=0.22; pad=0.02; margin=0;
  size="%(width).3f,10";  // only scaled down: printed at its own size, fonts at 7 pt
  node [fontname="Arial", fontsize=%(font).2f, shape=box, style="rounded", color="%(line)s", fontcolor="%(ink)s",
        penwidth=0.8, margin="0.06,0.04"];
  edge [color="%(muted)s", arrowsize=0.5, penwidth=0.8];
  s [label=<<b>sentence</b> (PMID %(pmid)s)<br/>%(sentence)s>];
  t [label=<<b>INDRA interaction</b><br/>%(subject)s %(relation)s %(object)s<br/><font
            color="%(ink2)s">%(reader)s read &#8220;%(form)s&#8221; as %(gene)s</font>>,
     color="%(ink)s"];
  gt [label=<<b>truth: not supported</b><br/><font color="%(ink2)s">&#8220;%(form)s&#8221; here is %(meaning)s</font>>,
      style="rounded,filled", fillcolor="%(paper)s", color="%(paper)s"];
  a [label=<<b>the paper's title and abstract</b><br/><font
            color="%(ink2)s">do not define &#8220;%(form)s&#8221;;</font><br/><font color="%(ink2)s">no MeSH yet</font>>];
  b [label=<<b>+ its %(k)s most similar papers</b><br/><font
            color="%(ink2)s">%(define)s of %(k)s define &#8220;%(form)s&#8221;:</font><br/><font
            color="%(ink2)s">%(as_long_forms)s</font>>];
  pa [label=<P(supported) <b>%(p_alone)s</b><br/>%(verb_alone)s the interaction<br/><font
             color="%(mark_alone)s"><b>%(sign_alone)s</b></font>>];
  pb [label=<P(supported) <b>%(p_similar)s</b><br/>%(verb_similar)s the interaction<br/><font
             color="%(mark_similar)s"><b>%(sign_similar)s</b></font>>];
  s -> t; t -> a; t -> b; a -> pa; b -> pb;
  t -> gt [style=dashed, arrowhead=none, constraint=false];
  {rank=same; t; gt;}
}
"""


def verdict(answer):
    """The decision model's verdict on an unsupported interaction: the verb, and whether it is right."""
    accepts = answer["decision"] == "accepted"
    return ("accepts", S.WRONG, "&#10007; wrong") if accepts else ("rejects", S.RIGHT, "&#10003; correct")


def main():
    ex = json.load(open(paths.OUTPUT_RESULTS / "pln.json"))["example"]
    numbers = {}

    def shown(key, value, fmt):
        numbers[key] = printed(value, fmt)
        return numbers[key]

    f = ex["fields"]
    subject, obj = f["subj_name"] or f["enz_name"], f["obj_name"] or f["sub_name"]
    alone, similar = verdict(ex["paper_alone"]), verdict(ex["similar"])
    fill = {"width": S.TEXT_WIDTH / 25.4, "font": 7.0, "ink": S.INK, "ink2": S.INK_2, "muted": S.MUTED,
            "line": S.LINE, "paper": S.PAPER, "pmid": ex["pmid"], "sentence": SENTENCE, "subject": subject,
            "relation": RELATIONS[ex["type"]], "object": obj, "reader": READERS[ex["reader"]], "form": ex["form"],
            "gene": ex["gene"], "meaning": ex["meaning"],
            "k": shown("pln.example.similar_papers", ex["similar_papers"], "int"),
            "define": shown("pln.example.similar_define", ex["similar_define"], "int"),
            "as_long_forms": ", ".join(
                f"{lf} ({shown('pln.example.similar_define_as.' + lf.replace(' ', '_'), n, 'int')})"
                for lf, n in ex["similar_define_as"]),
            "p_alone": shown("pln.example.p_paper_alone", ex["paper_alone"]["p_accept"], "dec2"),
            "p_similar": shown("pln.example.p_similar_papers", ex["similar"]["p_accept"], "dec2"),
            "verb_alone": alone[0], "mark_alone": alone[1], "sign_alone": alone[2],
            "verb_similar": similar[0], "mark_similar": similar[1], "sign_similar": similar[2]}
    S.graphviz(TEMPLATE % fill, NAME, numbers=numbers)


if __name__ == "__main__":
    main()
