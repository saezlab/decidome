"""INDRA belief favours curated pairs, and most new interactions rest on a single sentence: Supplementary Fig.
fig:belief (brief_indra_belief.pdf), and the panels of Fig. fig:two on the expert-reviewed interactions.

a, the belief of the interactions whose pair is curated and of the new ones, PLN and the ten sampled genes (kernel
   density estimates, each of area 1; the part at or above the share cut shaded and its share written);
b, the new interactions by their number of checked sentences.

`review_panels` draws panels d and e of Fig. fig:two, the display item on raising the decision model's accuracy and
checking text-mined interactions (brief_fig2.pdf, figures/display_accuracy_interactions.py), into
outputs/figures/panels/indra_review.pdf, with their numbers by panel:
d, the 60 interactions the expert reviewed: belief against the decision model's probability, filled if supported;
e, ROC curves of both for the expert's verdict, each interaction weighted by the inverse of its sampling fraction.
They share a's and b's columns and are lettered as the panels that follow a and b, c and d; figures/compose.py covers
each letter and sets the display item's at the same origin.

Draws outputs/results/indra.json (analysis/indra.py); computes only densities, curve points and layout.

    python -m figures.indra_belief
"""

import json

import matplotlib.transforms as mtransforms
import numpy as np
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from scipy.stats import gaussian_kde

from analysis.ledger import printed
from figures import style as S
from verifier import paths

NAME = "brief_indra_belief"  # a and b
PANEL = f"{S.PANELS}/indra_review"  # Fig. fig:two d and e
LEFT, RIGHT = (15, 90), (122, 38)  # x and width in mm: a and Fig. 2d share the belief axis; b and Fig. 2e the right
CURATED, NEW = S.TRUE, S.GLIDE  # curated pairs dark grey; new interactions, the decision model's finds, blue
BELIEF_MIN, BELIEF_TICKS = 0.33, [0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0]  # the belief axis of a and c
SENTENCE_LABELS = {"4-9": "4–9"}


def shown(numbers, key, value, fmt):
    """The text a figure prints for a ledger value, noted for the sidecar."""
    numbers[key] = printed(value, fmt)
    return numbers[key]


def belief_status(fig, x, y, R, numbers, w, h=29):
    """a: belief by OmniPath status."""
    st = R["status"]
    cut = st["share_cut"]
    groups = [(np.array(st["belief"]["new"]), NEW), (np.array(st["belief"]["curated"]), CURATED)]
    a = S.axes(fig, x, y, w, h)
    xs = np.linspace(BELIEF_MIN, 1.0, 671)
    top = 0
    for z, (v, col) in enumerate(groups):
        dens = gaussian_kde(v, bw_method=st["kde_bandwidth"] / v.std(ddof=1))(xs)
        top = max(top, dens.max())
        a.fill_between(xs, dens, color=col, alpha=0.2, lw=0, zorder=2 + z)
        m = xs >= cut
        a.fill_between(xs[m], dens[m], color=col, alpha=0.55, lw=0, zorder=2 + z)
        a.plot(xs, dens, color=col, lw=1.1, zorder=2 + z)
    a.axvline(cut, color=S.MUTED, lw=0.6, ls=(0, (2, 2)), zorder=1)
    t = a.get_xaxis_transform()
    a.text(cut + 0.02, 0.82, f"belief ≥ {shown(numbers, 'settings.indra.belief_share_cut', cut, 's2')}:", transform=t,
           fontsize=S.TICK, color=S.INK_2)
    curated = shown(numbers, "indra.status.curated.share_at_cut", st["share_at_cut"]["curated"], "pct0")
    new = shown(numbers, "indra.status.new.share_at_cut", st["share_at_cut"]["new"], "pct0")
    a.text(cut + 0.02, 0.68, f"{curated}% of curated", transform=t, fontsize=S.TICK, color=CURATED, fontweight="bold")
    a.text(cut + 0.02, 0.54, f"{new}% of new", transform=t, fontsize=S.TICK, color=NEW, fontweight="bold")
    a.set_xlim(BELIEF_MIN, 1.0)
    a.set_ylim(0, top * 1.08)
    a.set_xticks(BELIEF_TICKS)
    a.set_xlabel("INDRA belief")
    a.set_ylabel("Density")
    S.style(a, grid="y")
    n_cur = shown(numbers, "indra.status.curated", st["counts"]["curated"], "int")
    n_new = shown(numbers, "indra.status.new", st["counts"]["new"], "int")
    a.legend(handles=[Patch(color=CURATED, label=f"pair curated from a small-scale study ({n_cur})"),
                      Patch(color=NEW, label=f"pair not in OmniPath: new ({n_new})")],
             frameon=False, loc="lower left", bbox_to_anchor=(0, 1.03), handlelength=1, handletextpad=0.4,
             borderaxespad=0, labelspacing=0.3, labelcolor=S.INK_2)
    return a


def sentence_bars(fig, x, y, R, numbers, w, h=33):
    """b: the new interactions by number of checked sentences, the single-sentence row with its share."""
    rows = R["status"]["new_sentence_rows"]
    labels = list(rows)
    bars = S.axes(fig, x, y, w, h)
    for i, label in enumerate(labels):
        n = rows[label]
        bars.barh(i, n, color=NEW if i == 0 else S.GUIDELINE, height=0.62)
        count = shown(numbers, f"indra.new.sentences.{label.replace('+', 'plus')}", n, "int")
        if i == 0:  # inside its bar
            share = shown(numbers, "indra.new.one_sentence.share", n / R["status"]["counts"]["new"], "pct0")
            bars.text(n - 120, i, f"{count} ({share}%)", ha="right", va="center", fontsize=S.TICK, color="white",
                      fontweight="bold")
        else:
            bars.text(n + 100, i, count, ha="left", va="center", fontsize=S.TICK, color=S.INK_2)
    bars.set_xlim(0, 4800)
    bars.set_ylim(len(labels) - 0.5, -0.5)
    bars.set_yticks(range(len(labels)), [SENTENCE_LABELS.get(lab, lab) for lab in labels])
    bars.set_xticks([0, 2000, 4000], ["0", "2,000", "4,000"])
    bars.set_xlabel("New interactions")
    bars.set_ylabel("Sentences")
    S.style(bars, grid="x", ticks=False)
    bars.tick_params(axis="x", length=2)
    return bars


def review_scatter(fig, x, y, R, w, h=41):
    """Fig. fig:two d: the reviewed interactions, belief against the decision model's probability, filled if
    supported; tinted, where the decision model accepts."""
    rows = R["review"]["rows"]
    a = S.axes(fig, x, y, w, h)
    a.axhspan(0.5, 1.05, color=S.TINT[S.GUIDELINE], lw=0, zorder=0)
    a.axhline(0.5, color=S.MUTED, lw=0.6, ls=(0, (2, 2)), zorder=1)
    for sup in (False, True):
        b = [r["belief"] for r in rows if r["supported"] == sup]
        p = [r["p"] for r in rows if r["supported"] == sup]
        a.scatter(b, p, s=15, facecolor=S.INK if sup else "white", edgecolor="white" if sup else S.INK_2,
                  lw=0.5 if sup else 0.8, zorder=3 if sup else 2)
    a.text(0.985, 0.555, "decision model accepts", ha="right", va="bottom", fontsize=S.TICK, color=NEW,
           fontweight="bold")
    a.text(0.985, 0.445, "decision model rejects", ha="right", va="top", fontsize=S.TICK, color=S.INK_2,
           fontweight="bold")
    a.set_xlim(BELIEF_MIN, 1.0)
    a.set_ylim(-0.04, 1.04)
    a.set_xticks(BELIEF_TICKS)
    a.set_yticks([0, 0.5, 1], ["0", "0.5", "1"])
    a.set_xlabel("INDRA belief")
    a.set_ylabel("Decision model probability")
    S.style(a, grid=None)
    lead = a.text(0, 1.03, "Expert's verdict:", transform=a.transAxes, fontsize=S.TICK, color=S.INK_2, va="bottom")
    width = lead.get_window_extent(fig.canvas.get_renderer()).width / fig.bbox.width * fig.mm[0] / w
    a.legend(handles=[Line2D([], [], marker="o", ls="", ms=4, mfc=S.INK, mec="white", mew=0.5, label="supported"),
                      Line2D([], [], marker="o", ls="", ms=4, mfc="white", mec=S.INK_2, mew=0.8,
                             label="not supported")],
             frameon=False, loc="lower left", bbox_to_anchor=(width + 0.01, 1.01), ncol=2, handletextpad=0.2,
             columnspacing=1.2, borderaxespad=0, labelcolor=S.INK_2)
    return a


def review_roc(fig, x, y, R, numbers, w=38, h=41):
    """Fig. fig:two e: weighted ROC curves of the decision model's probability and of belief for the expert's
    verdict."""
    rows = R["review"]["rows"]
    a = S.axes(fig, x, y, w, h)
    a.plot([0, 1], [0, 1], color=S.LINE, lw=0.6, ls=(0, (2, 2)), zorder=1)
    pos = sum(r["weight"] for r in rows if r["supported"])
    neg = sum(r["weight"] for r in rows if not r["supported"])
    for col, score in ((S.INK_2, "belief"), (NEW, "p")):
        fpr, tpr = [0.0], [0.0]
        for cut in sorted({r[score] for r in rows}, reverse=True):
            tpr.append(sum(r["weight"] for r in rows if r["supported"] and r[score] >= cut) / pos)
            fpr.append(sum(r["weight"] for r in rows if not r["supported"] and r[score] >= cut) / neg)
        a.plot(fpr, tpr, color=col, lw=1.2, zorder=3)
    auc = R["review"]["auroc"]
    glide = shown(numbers, "indra.review.auroc.glide", auc["glide"]["auroc"], "dec2")
    belief = shown(numbers, "indra.review.auroc.belief", auc["belief"]["auroc"], "dec2")
    a.text(0.15, 0.8, f"decision model\nAUROC {glide}", color=NEW, fontsize=S.TICK, fontweight="bold",
           transform=a.transAxes, va="center", linespacing=1.1)
    a.text(0.55, 0.24, f"belief\nAUROC {belief}", color=S.INK_2, fontsize=S.TICK, fontweight="bold",
           transform=a.transAxes, va="center", linespacing=1.1)
    a.set_xlim(0, 1)
    a.set_ylim(0, 1)
    a.set_xticks([0, 0.5, 1], ["0", "0.5", "1"])
    a.set_yticks([0, 0.5, 1], ["0", "0.5", "1"])
    a.set_xlabel("False positive rate")
    a.set_ylabel("True positive rate")
    S.style(a, grid=None)
    return a


def finish(fig, top, row, left, right):
    """The headings of a row of two panels, `top` mm from the figure's bottom, and the y-axis labels aligned per
    column."""
    S.heading(fig, 5, top, *row[0])
    S.heading(fig, RIGHT[0] - 12, top, *row[1])
    W = fig.mm[0]
    for ax, x in ((left, 7), (right, RIGHT[0] - 10)):
        ax.yaxis.set_label_coords(x / W, 0.5, transform=mtransforms.blended_transform_factory(fig.transFigure,
                                                                                               ax.transAxes))


def belief_figure(R):
    """a and b: brief_indra_belief.pdf and its numbers."""
    panels = {"a": {}, "b": {}}
    fig = S.figure(S.TEXT_WIDTH, 55)
    a = belief_status(fig, LEFT[0], 10, R, panels["a"], w=LEFT[1])
    b = sentence_bars(fig, RIGHT[0], 10, R, panels["b"], w=RIGHT[1])
    finish(fig, 51, (("a", "Belief by OmniPath status"), ("b", "Sentences per new interaction")), a, b)
    S.save(fig, NAME, numbers={**panels["a"], **panels["b"]}, dpi=300)


def review_panels(R):
    """Fig. fig:two d and e: outputs/figures/panels/indra_review.pdf and its numbers by the panel letters drawn there
    (c, Fig. fig:two d, prints none)."""
    panels = {"c": {}, "d": {}}
    fig = S.figure(S.TEXT_WIDTH, 65)
    c = review_scatter(fig, LEFT[0], 10, R, w=LEFT[1])
    d = review_roc(fig, RIGHT[0], 10, R, panels["d"])
    finish(fig, 60, (("c", "Expert-reviewed interactions"), ("d", "Ranking against the expert")), c, d)
    S.save(fig, PANEL, dpi=300, panels=panels)


def main():
    S.apply()
    R = json.load(open(paths.OUTPUT_RESULTS / "indra.json"))
    belief_figure(R)
    review_panels(R)


if __name__ == "__main__":
    main()
