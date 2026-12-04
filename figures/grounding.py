"""A gene's literature tells what its abbreviations mean: Supplementary Fig. ed:grounding (ed_grounding.pdf).

a, the papers with INDRA evidence for PLN on a 2-D map of their similarity (UMAP, for display only; the method uses the
   embeddings themselves). Filled, the papers whose title or abstract defines PLB or PLN, coloured by the meaning
   defined; pale, the papers that define neither, coloured by the meaning their 20 most similar papers define most
   often, which is what the decision model is told; open, those for which none of the 20 defines either.
b, the titles and abstracts that define "PLB" and "PLN", by meaning.
c, the defining papers with their own definition hidden: how often the meaning is told right by the commonest
   definition over all the papers and by the 20 most similar papers, for papers in which the abbreviation means
   phospholamban and something else.

Draws outputs/results/pln.json (analysis/pln.py `similar_papers`); computes only layout.

    python -m figures.grounding
"""

import json

import matplotlib.pyplot as plt
import numpy as np

from analysis.ledger import printed
from analysis.pln import meaning_key
from figures import style as S
from verifier import paths

NAME = "ed_grounding"
FORMS = ["PLB", "PLN"]
GENE_C, OTHER_C = "#b9b8b1", S.INK_2  # the gene's own meaning recedes; other meanings dark grey
ORDER = ["phospholamban", "plumbagin", "lymph node", "bacterial enzyme / toxin", "nanoparticle", "pursed-lip breathing",
         "other"]
LABEL = {"phospholamban": "phospholamban", "plumbagin": "plumbagin", "lymph node": "lymph nodes",
         "bacterial enzyme / toxin": "bacterial enzymes / toxins", "nanoparticle": "nanoparticles",
         "pursed-lip breathing": "pursed-lip breathing", "other": "other meanings"}
COLOR = {"phospholamban": GENE_C, **S.TOPIC, "other": OTHER_C}


def bare(ax):
    ax.set_xticks([]), ax.set_yticks([])
    for side in ax.spines.values():
        side.set_visible(False)


def main():
    S.apply()
    G = json.load(open(paths.OUTPUT_RESULTS / "pln.json"))["similar_papers"]
    numbers = {}

    def shown(key, value, fmt):
        numbers[key] = printed(value, fmt)
        return numbers[key]

    papers = G["papers"]
    Z = np.array([[p["x"], p["y"]] for p in papers])
    kind = np.array([p["kind"] for p in papers])
    meaning = np.array([p["meaning"] for p in papers], dtype=object)
    fig = S.figure(S.TEXT_WIDTH, 100)

    a = S.axes(fig, 2, 30, 88, 62)
    m = kind == "none"
    a.scatter(Z[m, 0], Z[m, 1], s=3.2, facecolors="none", edgecolors=S.MUTED, linewidths=0.3)
    for pale in (True, False):
        for s in ORDER:  # the gene's meaning first, so the other meanings lie on top
            m = (kind == ("near" if pale else "own")) & (meaning == s)
            a.scatter(Z[m, 0], Z[m, 1], s=3.2 if pale else 6, color=COLOR[s], alpha=0.38 if pale else 1, linewidths=0)
    bare(a)
    handles = [plt.Line2D([], [], marker="o", linestyle="", markersize=3.6, color=COLOR[s], label=LABEL[s])
               for s in ORDER]
    leg = a.legend(handles=handles, frameon=False, loc="upper left", bbox_to_anchor=(0.0, -0.02), ncol=3,
                   labelcolor=S.INK_2, columnspacing=1.0, handletextpad=0.2, borderaxespad=0, fontsize=S.TICK)
    a.add_artist(leg)
    k = shown("settings.indra.similar_papers", G["k"], "int")
    own = shown("pln.papers.defining", G["kinds"]["own"], "int")
    near = shown("pln.papers.told_by_similar", G["kinds"]["near"], "int")
    none = shown("pln.papers.no_similar_definition", G["kinds"]["none"], "int")
    marks = [plt.Line2D([], [], marker="o", linestyle="", markersize=3.6, color=S.INK_2,
                        label=f"defines PLB or PLN ({own})"),
             plt.Line2D([], [], marker="o", linestyle="", markersize=3.0, color=S.INK_2, alpha=0.38,
                        label=f"does not; meaning from its {k} most similar papers ({near})"),
             plt.Line2D([], [], marker="o", linestyle="", markersize=3.0, markerfacecolor="none",
                        markeredgecolor=S.MUTED, markeredgewidth=0.4, label=f"none of the {k} defines either ({none})")]
    a.legend(handles=marks, frameon=False, loc="upper left", bbox_to_anchor=(0.0, -0.215), ncol=1, labelcolor=S.INK_2,
             handletextpad=0.2, borderaxespad=0, fontsize=S.TICK, labelspacing=0.25)
    S.heading(fig, 5, 95, "a", f"{shown('pln.papers', len(papers), 'int')} PLN papers, by what PLB / PLN means")

    b = S.axes(fig, 107, 64, 50, 24)
    ink = {"phospholamban": S.INK, "lymph node": S.INK, "nanoparticle": S.INK}
    for i, form in enumerate(FORMS):
        cnt = G["definitions_by_form"][form]
        left = 0
        for s in ORDER:
            if cnt.get(s):
                b.barh(i, cnt[s], left=left, color=COLOR[s], height=0.58, edgecolor="white", linewidth=1)
                if cnt[s] >= 30 and s != "other":
                    text = shown(f"pln.definitions.{form.lower()}.{meaning_key(s)}", cnt[s], "int")
                    b.text(left + cnt[s] / 2, i, text, ha="center", va="center", fontsize=S.TICK,
                           color=ink.get(s, "white"))
                left += cnt[s]
        b.text(left + 5, i, shown(f"pln.definitions.{form.lower()}", sum(cnt.values()), "int"), va="center",
               fontsize=S.TICK, color=S.INK)
    b.set_yticks(range(len(FORMS)), [f'"{f}"' for f in FORMS], fontsize=S.LABEL)
    b.set_ylim(1.5, -0.5)
    b.set_xlim(0, 360)
    b.set_xlabel("Abstracts defining it")
    S.style(b, grid="x", ticks=False)
    b.tick_params(axis="x", length=2)
    S.heading(fig, 93, 95, "b", "Defined meanings")

    c = S.axes(fig, 107, 19, 50, 26)
    check = G["check"]
    rows = [("corpus", "Whole corpus", S.CONTROL, "corpus"),
            ("nearest", f"{k} most similar papers", S.PLN_NEW, "similar")]
    groups = [("gene", "means\nphospholamban"), ("other", "means\nsomething else")]
    for g, (key, _) in enumerate(groups):
        for r, (method, _, colour, name) in enumerate(rows):
            d = check["methods"][method]
            share = d[f"{key}_found"] / d[key]
            x = g + (r - 0.5) * 0.36
            c.bar(x, share, width=0.32, color=colour)
            found = shown(f"pln.check.{name}.{key}", d[f"{key}_found"], "int")
            total = shown(f"pln.check.{key}", d[key], "int")
            c.text(x, share + 0.02, f"{found}/{total}", ha="center", va="bottom", fontsize=S.TICK, color=S.INK)
    c.set_xticks(range(len(groups)), [g[1] for g in groups], fontsize=S.TICK)
    c.set_ylim(0, 1.18)
    c.set_yticks([0, 0.5, 1], ["0", "50%", "100%"])
    c.set_ylabel("Meaning predicted correctly")
    S.style(c, grid="y", ticks=False)
    c.legend(handles=[plt.Rectangle((0, 0), 1, 1, color=colour, label=label) for _, label, colour, _ in rows],
             frameon=False, loc="upper left", bbox_to_anchor=(0.0, -0.36), ncol=2, columnspacing=1.0, handlelength=0.9,
             handletextpad=0.4, borderaxespad=0, fontsize=S.TICK, labelcolor=S.INK_2)
    S.heading(fig, 93, 50, "c", "Own definition hidden")
    S.save(fig, NAME, numbers=numbers, dpi=300)


if __name__ == "__main__":
    main()
