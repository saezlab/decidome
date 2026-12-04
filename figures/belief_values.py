"""The belief of the new interactions, by number of sentences: Supplementary Fig. sf:beliefvalues
(supp_belief_values.pdf).

For PLN and the ten sampled genes, the belief of the new interactions with 1, 2, 3, 4 to 9 and 10 or more checked
sentences: histograms (bins of HIST_BIN), each bar the share of its row, one scale for all rows. Labelled, the four
most common values among the single-sentence interactions, each with the number of interactions at it, their type
and the reader that extracted them.

Draws outputs/results/indra.json (analysis/indra.py `belief_values`); computes only the histograms and layout.

    python -m figures.belief_values
"""

import json

import numpy as np

from analysis.ledger import printed
from figures import style as S
from verifier import paths

NAME = "supp_belief_values"
NEW = S.GLIDE
HIST_BIN = 0.005
BELIEF_MIN, BELIEF_TICKS = 0.33, [0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0]
ROWS = (("1", 1, 1), ("2", 2, 2), ("3", 3, 3), ("4–9", 4, 9), ("10+", 10, None))
TYPE_WORDS = {"Activation": "activations", "Inhibition": "inhibitions", "IncreaseAmount": "increases in amount",
              "DecreaseAmount": "decreases in amount", "Phosphorylation": "phosphorylations", "Complex": "complexes"}
READERS = {"reach": "REACH", "sparser": "Sparser", "rlimsp": "RLIMS-P", "trips": "TRIPS", "isi": "ISI",
           "eidos": "Eidos"}


def main():
    S.apply()
    V = json.load(open(paths.OUTPUT_RESULTS / "indra.json"))["belief_values"]
    numbers = {}
    fig = S.figure(S.TEXT_WIDTH, 62)
    ax = S.axes(fig, 16, 10, 136, 48)
    rows = [[d["belief"] for d in V["new"] if lo <= d["sentences"] and (hi is None or d["sentences"] <= hi)]
            for _, lo, hi in ROWS]
    edges = np.arange(BELIEF_MIN, 1.0 + HIST_BIN / 2, HIST_BIN)
    shares = [np.histogram(r, bins=edges)[0] / len(r) for r in rows]
    scale = 0.82 / max(s.max() for s in shares)
    for i, s in enumerate(shares):
        base = i + 0.38
        ax.bar(edges[:-1], -s * scale, bottom=base, width=HIST_BIN, align="edge", lw=0,
               color=NEW if i == 0 else S.GUIDELINE_PASSAGES)
        ax.plot([edges[0], edges[-1]], [base, base], color=S.LINE, lw=0.5)
    # the four commonest values, labelled to the right with elbow leaders, the leftmost needle to the top label
    ranked = {c["belief"]: i for i, c in enumerate(V["common"], 1)}
    for c, label_y in zip(sorted(V["common"], key=lambda c: c["belief"]), [-1.68, -1.22, -0.76, -0.3]):
        rank = ranked[c["belief"]]
        value = printed(c["belief"], "dec2")
        count = printed(c["interactions"], "int")
        numbers[f"indra.new.one_sentence.value{rank}"] = value
        numbers[f"indra.new.one_sentence.value{rank}.interactions"] = count
        k = int(np.searchsorted(edges, c["belief"], side="right") - 1)
        tip = (c["belief"] + HIST_BIN / 2, 0.38 - shares[0][k] * scale)
        kind, reader = TYPE_WORDS.get(c["type"], c["type"]), READERS.get(c["reader"], c["reader"])
        ax.annotate(f"{value}: {count} {kind} from {reader}", xy=tip, xytext=(0.535, label_y), fontsize=S.TICK,
                    color=S.INK, va="center", ha="left",
                    arrowprops=dict(arrowstyle="-", color=S.MUTED, lw=0.5, shrinkA=1.5, shrinkB=0.5,
                                    connectionstyle="angle,angleA=0,angleB=90,rad=0"))
    ax.set_ylim(len(ROWS) - 0.5, -1.92)
    ax.set_yticks([i + 0.2 for i in range(len(ROWS))], [r[0] for r in ROWS])
    ax.set_xlim(edges[0], 1.0)
    ax.set_xticks(BELIEF_TICKS)
    ax.set_xlabel("INDRA belief")
    ax.set_ylabel("Sentences")
    S.style(ax, grid="x", ticks=False)
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="x", length=2)
    S.save(fig, NAME, numbers=numbers, dpi=300)


if __name__ == "__main__":
    main()
