"""The decision model extends the curated partners of phospholamban, PLN: Supplementary Fig. fig:pln (pln.pdf).

a, a schematic of the check: the literature, the readers that extract interactions, PLN's text-mined partners (many
   false), the decision model with a threshold, the partners kept (networks schematic);
b, PLN's partners, curated or not: all that INDRA text-mined, those with an interaction of belief at or above the
   cut, those with a sentence the decision model accepts at or above it;
c, the partners the decision model keeps around PLN, and the curated partners it does not keep.

Draws outputs/results/pln.json (analysis/pln.py); computes only layout.

    python -m figures.pln_partners
"""

import json
import math
import random

import numpy as np
from matplotlib.lines import Line2D
from matplotlib.patches import Circle, Patch

from analysis.ledger import printed
from figures import style as S
from verifier import paths

NAME = "pln"
CURATED, NEW = S.TRUE, S.GLIDE  # curated partners dark grey; the others, the decision model's finds, blue
NET_COLOR = {"curated": CURATED, "curated, missed": CURATED, "new": NEW}
DISPLAY = {"PPP2": "PP2A", "PPP1": "PP1", "PPP1C": "PP1C", "PPP3": "calcineurin", "p14_3_3": "14-3-3",
           "CAMK2_complex": "CaMKII complex", "CAMK2_family": "CaMKII family", "CAMK": "CaMK", "PKA": "PKA",
           "PRKG": "PKG", "SERCA": "SERCA", "AMPK": "AMPK", "PKC": "PKC", "SGC": "sGC", "PLC": "PLC",
           "Phosphatase": "phosphatase", "CALM": "calmodulin"}  # FamPlex names as the text writes them


def shown(numbers, key, value, fmt):
    """The text a figure prints for a ledger value, noted for the sidecar."""
    numbers[key] = printed(value, fmt)
    return numbers[key]


def sketch_xy(cx, cy, n, r, seed):
    """Positions of n schematic partners around a centre, slightly irregular."""
    rng = random.Random(seed)
    out = []
    for i in range(n):
        a = 2 * math.pi * i / n + rng.uniform(-0.12, 0.12)
        rr = r * rng.uniform(0.75, 1.0)
        out.append((cx + rr * math.cos(a), cy + rr * math.sin(a) * 0.82))
    return out


def sketch_network(ax, cx, cy, n, r, colors, seed=0, crossed=()):
    """A schematic PLN network: one node per partner, coloured, some links crossed out."""
    for i, (x, y) in enumerate(sketch_xy(cx, cy, n, r, seed)):
        ax.plot([cx, x], [cy, y], color=colors[i] if colors[i] != "white" else S.LINE, linewidth=0.5, zorder=2)
        ax.add_patch(Circle((x, y), 0.95, facecolor=colors[i],
                            edgecolor=S.MUTED if colors[i] == "white" else colors[i], linewidth=0.4, zorder=3))
        if i in crossed:
            S.cross(ax, (cx + x) / 2, (cy + y) / 2, s=0.6, color=S.WRONG, lw=0.65)
    S.node(ax, cx, cy, "PLN", r=3.4, face="white", edge=S.INK, size=S.TICK)


def sketch_extent(n, r, seed):
    """Left and right reach of a schematic network's nodes from its centre (node radius included)."""
    xs = [x for x, _ in sketch_xy(0, 0, n, r, seed)]
    return -min(xs) + 0.95, max(xs) + 0.95


def filtering(ax, y0, width, partners, r=11.0):
    """a: the schematic, in mm with y down; y0 is the row's centre. Returns the bottom of the labels."""
    L, c = 5.6, 1.0  # arrow length; clearance between arrow and element
    n = 30
    colors = [CURATED if i % 3 == 0 else (NEW if i % 3 == 1 and i < 26 else None) for i in range(n)]
    keep = [k for k in colors if k]
    yl = y0 + r * 0.82 + 1.7  # top of the labels under every element
    note = dict(color=S.INK_2, va="top")

    def step(x):  # an arrow from x; returns where the next element starts
        S.arrow(ax, (x + c, y0), (x + c + L, y0))
        return x + 2 * c + L

    x = 1.6
    for i in range(3):
        S.page(ax, x + i * 2.2, y0 - 6.6 + (2 - i) * 1.6, w=8, h=10, z=3 + i)
    S.text(ax, x + 6.2, yl, "literature", **note)
    x = step(x + 12.4)
    bw = 15.4  # several readers, each extracting interactions from the text on its own
    for k, name in enumerate(("REACH", "Sparser", "RLIMS-P")):
        yy = y0 - 2.3 + (k - 1) * 5.4
        S.rounded_box(ax, x, yy, bw, 4.6, face=S.PAPER, edge=S.LINE)
        S.text(ax, x + bw / 2, yy + 2.3, name, color=S.INK_2, weight="bold", room=bw - 1)
    S.text(ax, x + bw / 2, yl, "NLP systems\nextract interactions", **note)
    x_nlp = x + bw / 2
    x = step(x + bw)
    left, right = sketch_extent(n, r, 3)
    sketch_network(ax, x + left, y0, n, r, ["white"] * n, seed=3, crossed=(1, 4, 6, 9, 13, 15, 18, 21, 24, 27))
    label = f"{partners} text-mined partners,"
    S.text(ax, x + left, yl, f"{label}\nmany false", **note)
    gap = (x + left - x_nlp) - (S.text_width("extract interactions", S.TICK) + S.text_width(label, S.TICK)) / 2
    if gap < 1.5:
        S.WARN.append(f"labels under the NLP systems and the text-mined network {gap:.1f} mm apart")
    x = step(x + left + right)
    gw = 24.0
    S.decision_model_box(ax, x, y0 - 4.6, w=gw, h=9.2)
    sx, sw, sy, cut = x + 3.0, gw - 6.0, y0 + 9.0, 0.55  # every interaction gets a P; those above the threshold kept
    ax.plot([sx, sx + sw], [sy, sy], color=S.LINE, linewidth=0.6, zorder=2)
    for p in (0.05, 0.14, 0.3, 0.43, 0.66, 0.78, 0.88, 0.96):
        kept = p >= cut
        ax.add_patch(Circle((sx + sw * p, sy), 0.75, facecolor=NEW if kept else "white",
                            edgecolor=NEW if kept else S.MUTED, linewidth=0.5, zorder=3))
    S.threshold_handle(ax, sx + sw * cut, sy - 1.0, 2.0, s=0.8)
    S.text(ax, x + gw / 2, yl, "P ≥ threshold", room=gw + 8, **note)
    x = step(x + gw)
    left, right = sketch_extent(len(keep), r, 7)
    sketch_network(ax, x + left, y0, len(keep), r, keep, seed=7)
    S.text(ax, x + left, yl, "partners kept", **note)
    x += left + right + 3.6  # legend
    for i, (k, lab) in enumerate(((CURATED, "curated from a\nsmall-scale study"), (NEW, "not curated"))):
        yy = y0 + (i - 0.5) * 5.4
        ax.add_patch(Circle((x + 1.2, yy), 1.2, facecolor=k, edgecolor=k, zorder=3))
        S.text(ax, x + 3.8, yy, lab, size=S.LABEL, color=S.INK_2, ha="left", room=width - x - 3.8)
    return yl + 6.4


def network(ax, rows, cut, half):
    """c: the kept partners on a circle around PLN; half is the axes' half-width in data units (circle radius 1)."""
    kept = lambda r: r["p"] >= cut
    curated = lambda r: r["status"] == "curated"
    groups = [("curated", sorted(r["partner"] for r in rows if curated(r) and kept(r))),
              ("curated, missed", sorted(r["partner"] for r in rows if curated(r) and not kept(r))),
              ("new", sorted(r["partner"] for r in rows if not curated(r) and kept(r)))]
    nodes = [(g, n) for g, ns in groups for n in ns]
    gap = 1.0  # extra angular slots between groups
    slots = len(nodes) + gap * len(groups)
    theta, k, last = [], 0.0, None
    for g, n in nodes:
        if g != last:
            k += gap
            last = g
        theta.append(np.pi / 2 + 2 * np.pi * k / slots)
        k += 1
    for (g, n), t in zip(nodes, theta):
        x, y = np.cos(t), np.sin(t)
        col = NET_COLOR[g]
        missed = g == "curated, missed"
        ax.plot([0, x * 0.95], [0, y * 0.95], color=col, lw=0.6 if g.startswith("curated") else 0.8,
                alpha=0.55, ls=(0, (2, 2)) if missed else "-", zorder=1)
        ax.scatter([x], [y], s=22, color="white" if missed else col, edgecolor=col, linewidth=0.9, zorder=3)
        deg = np.degrees(t) % 360
        flip = 90 < deg < 270
        ax.text(1.07 * x, 1.07 * y, DISPLAY.get(n, n), rotation=deg - 180 if flip else deg, rotation_mode="anchor",
                ha="right" if flip else "left", va="center", fontsize=S.TICK, color=S.INK)
    ax.scatter([0], [0], s=520, color=S.INK, zorder=4)
    ax.text(0, 0, "PLN", ha="center", va="center", fontsize=S.LABEL, color="white", fontweight="bold", zorder=5)
    ax.set_xlim(-half, half), ax.set_ylim(-half, half)
    ax.set_aspect("equal")
    ax.axis("off")
    return groups


def kept_bars(fig, R, numbers):
    """b: the partners INDRA text-mined, those belief keeps and those the decision model keeps, curated or not."""
    rows, cut = R["partners"], R["cut"]
    a = S.axes(fig, 24, 47, 30, 37)
    cut_text = printed(cut, "s2")
    bars = [("INDRA text\nmining", rows, "pln.partners"),
            (f"INDRA belief\n≥ {cut_text}", [r for r in rows if r["belief"] >= cut], "pln.kept.belief"),
            (f"decision model\nP ≥ {cut_text}", [r for r in rows if r["p"] >= cut], "pln.kept.glide")]
    cats = [(True, CURATED, "curated from a small-scale study", "curated"), (False, NEW, "not curated", "not_curated")]
    xmax = 80
    for i, (_, rs, key) in enumerate(bars):
        left = 0
        for is_curated, col, _, part in cats:
            v = sum((r["status"] == "curated") == is_curated for r in rs)
            w = min(v, xmax - 4 - left)
            a.barh(i, w, left=left, color=col, height=0.6, edgecolor="white", linewidth=1)
            if w < v:  # a bar cut short, its count written inside
                a.text(left + w / 2, i, shown(numbers, f"{key}.{part}", v, "int"), ha="center", va="center",
                       fontsize=S.TICK, color="white")
                a.plot([left + w - 1.5, left + w + 0.5], [i - 0.38, i + 0.38], color="white", lw=2.5)
            left += v
        a.text(min(left, xmax - 4) + 2, i, shown(numbers, key, left, "int"), va="center", fontsize=S.TICK, color=S.INK)
    a.set_xlim(0, xmax + 4)
    a.set_yticks(range(len(bars)), [b[0] for b in bars])
    a.set_ylim(len(bars) - 0.5, -0.5)
    a.set_xticks([0, 25, 50, 75])
    a.set_xlabel("PLN partners")
    S.style(a, grid="x", ticks=False)
    a.tick_params(axis="x", length=2)
    return cats


def main():
    S.apply()
    R = json.load(open(paths.OUTPUT_RESULTS / "pln.json"))
    numbers = {}
    base, add = 97, 37  # mm: panels b and c below, the schematic a above
    height = base + add
    fig = S.figure(S.TEXT_WIDTH, height)
    top = fig.add_axes([0, base / height, 1, add / height])
    top.set_xlim(0, S.TEXT_WIDTH), top.set_ylim(add, 0)
    top.axis("off")
    S.heading(fig, 5, base + add - 7, "a", "Filtering text-mined partners of phospholamban (PLN)")
    partners = shown(numbers, "pln.partners", len(R["partners"]), "int")
    bottom = filtering(top, 7 + 12.5, S.TEXT_WIDTH, partners)
    if bottom > add:
        S.WARN.append(f"panel a ends at {bottom:.1f} mm, below its {add} mm")
    cats = kept_bars(fig, R, numbers)
    S.heading(fig, 5, base - 7, "b", "Partners kept")
    lax = S.axes(fig, 3, -1, 52, 36)  # the legend of b and c, below b
    lax.axis("off")
    c = S.axes(fig, 66, -3, 90, 90)
    groups = network(c, R["partners"], R["cut"], half=1.72)
    names = {"curated": ("curated from a small-scale study, kept", "pln.kept.glide.curated"),
             "curated, missed": ("curated from a small-scale study, not kept", "pln.not_kept.glide.curated"),
             "new": ("not curated, kept", "pln.kept.glide.not_curated")}
    opts = dict(frameon=False, loc="upper left", labelcolor=S.INK_2, handletextpad=0.5, handlelength=1.2,
                borderaxespad=0, labelspacing=0.45, alignment="left", title_fontproperties={"weight": "bold"})
    first = lax.legend(handles=[Patch(color=col, label=lab) for _, col, lab, _ in cats], title="b, bars",
                       bbox_to_anchor=(0, 1), **opts)
    lax.add_artist(first)
    lax.legend(handles=[Line2D([], [], marker="o", ls="", markersize=4.2,
                               markerfacecolor="white" if g == "curated, missed" else NET_COLOR[g],
                               markeredgecolor=NET_COLOR[g],
                               label=f"{names[g][0]} ({shown(numbers, names[g][1], len(ns), 'int')})")
                        for g, ns in groups],
               title="c, partners", bbox_to_anchor=(0, 0.66), **opts)
    S.heading(fig, 63, base - 7, "c", "PLN partners the decision model keeps")
    S.save(fig, NAME, numbers=numbers, dpi=300)
    for w in S.WARN:
        print("WARNING", w)


if __name__ == "__main__":
    main()
