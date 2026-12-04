"""Recovery of curated PLN partners along each ranking: Supplementary Fig. ed:recovery (ed_recovery.pdf).

Curated partners among INDRA's PLN partners as they are ranked by best decision-model probability, best belief or
number of papers (band: the range over orderings of tied paper counts). Ties are broken by name.

Draws outputs/results/pln.json (analysis/pln.py `curves`); computes only layout.

    python -m figures.recovery
"""

import json

import numpy as np

from analysis.ledger import printed
from figures import style as S
from verifier import paths

NAME = "ed_recovery"
SHOWN = 300  # the first partners of each ranking drawn


def main():
    S.apply()
    R = json.load(open(paths.OUTPUT_RESULTS / "pln.json"))
    C = R["curves"]
    numbers = {}
    fig = S.figure(S.TEXT_WIDTH, 52)
    c = S.axes(fig, 15, 11, 143, 34)
    k = np.arange(1, SHOWN + 1)
    c.fill_between(k, C["papers_worst"][:SHOWN], C["papers_best"][:SHOWN], color=S.MUTED, alpha=0.2, lw=0)
    for key, label, colour, ls in [("glide", "decision model, best sentence", S.PLN_NEW, "-"),
                                   ("belief", "INDRA belief, best interaction", S.INK_2, "-"),
                                   ("papers", "number of papers (band: ties)", S.MUTED, (0, (3, 2)))]:
        c.plot(k, C[key][:SHOWN], color=colour, lw=1.5, ls=ls, label=label)
    total = C["glide"][-1]
    numbers["pln.partners.curated"] = printed(total, "int")
    c.axhline(total, color=S.MUTED, lw=0.7, ls=(0, (1, 2)))
    c.text(SHOWN, total + 0.4, f"curated partners INDRA mentions ({numbers['pln.partners.curated']})", ha="right",
           va="bottom", fontsize=S.TICK, color=S.INK_2)
    c.set_xlim(0, SHOWN), c.set_ylim(0, total + 3)
    c.set_yticks(range(0, total + 3, 5))
    c.set_xlabel("INDRA partners, ranked by score")
    c.set_ylabel("Curated partners among them")
    c.legend(frameon=False, loc="lower right", labelcolor=S.INK_2)
    S.style(c, grid="y")
    S.heading(fig, 5, 47, "", "Recovery of curated PLN partners", gap=0)
    S.save(fig, NAME, numbers=numbers, dpi=300)


if __name__ == "__main__":
    main()
