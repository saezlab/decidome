"""The decision model reading the paper rather than its abstract: Supplementary Fig. fig:fulltext
(brief_abstract_vs_paper.pdf), put together from two parts of the chart drawn here.

The chart, outputs/figures/panels/abstract_vs_paper.pdf: on the test statements whose paper has an open-access full
text, each judged twice with the optimised prompt (on the title and abstract alone, and with passages retrieved from
the paper):
a, the share of verdicts right with the abstract alone and with the paper: left, on each benchmark, on a zoomed axis
   with the gain in points (`gains`, which panel c of Fig. fig:two also draws, figures/abstract_paper_panel.py);
   right, on both benchmarks together, as a waterfall through the verdicts the paper fixed (wrong to right) and broke
   (right to wrong);
b, one row per benchmark: the posterior distribution of the odds ratio of a right verdict with the paper against the
   abstract alone (Bayesian conditional logistic model, Supplementary Note r:fulltext), its median and 95% credible
   interval, and the verdicts fixed and broken;
c, one row per benchmark: the share of its test statements whose paper has an open-access full text.
Its numbers are written by part ("a, left", "a, right", "b", "c"). Supplementary Fig. fig:fulltext takes the right of
a, lettered a, and b, as figures/brief_abstract_vs_paper.json lays them out (figures/compose.py).

Draws outputs/results/fulltext.json (analysis/fulltext.py: counts, shares, odds ratios and the posterior draws);
computes only the density of the draws and layout.

    python -m figures.abstract_vs_paper
"""

import matplotlib

matplotlib.use("Agg")  # files only, no window: the PDF keeps its exact size

import json  # noqa: E402

import numpy as np  # noqa: E402
from matplotlib.colors import to_rgb  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from scipy.stats import gaussian_kde  # noqa: E402

from analysis.comparison import BENCHMARK  # noqa: E402
from analysis.ledger import printed  # noqa: E402
from figures import style as S  # noqa: E402
from figures.compose import compose  # noqa: E402
from verifier import paths  # noqa: E402

NAME = f"{S.PANELS}/abstract_vs_paper"  # the chart
SPEC = "brief_abstract_vs_paper.json"  # Supplementary Fig. fig:fulltext, put together from the chart
W, H = S.TEXT_WIDTH, 108  # mm
PREFIX = "fulltext.{}.glide.optimized.paper_vs_abstract"


def shown(numbers, key, value, fmt):
    """The text a figure prints for a ledger value, noted for the sidecar."""
    numbers[key] = printed(value, fmt)
    return numbers[key]


def one_decimal(numbers, key, value, ci=None):
    """An odds ratio as the figure prints it, to one decimal (with its interval), noted for the sidecar."""
    numbers[key] = f"{value:.1f}"
    if ci is not None:
        numbers[key + ".ci"] = f"{ci[0]:.1f}–{ci[1]:.1f}"
    return numbers[key]


def placing(fig):
    """(box, text): an axes w x h mm whose top-left corner is (left, top) mm from the figure's top-left corner, and a
    text whose baseline starts there."""
    fw, fh = fig.mm

    def box(left, top, w, h):
        return fig.add_axes([left / fw, 1 - (top + h) / fh, w / fw, h / fh])

    def text(left, top, s, **kw):
        return fig.text(left / fw, 1 - top / fh, s, **{"va": "baseline", "ha": "left", "color": S.INK} | kw)

    return box, text


def bare(ax, keep=("bottom",)):
    for side in ("top", "right", "left", "bottom"):
        ax.spines[side].set_visible(side in keep)


def gains(ax, rows):
    """The share right with the abstract alone (grey dot) and with the paper (plum dot), an arrow between them with the
    gain on it; one row per group, the first at the top. rows: (label, abstract %, paper %, abstract text, paper text,
    gain text)."""
    for i, (_, a, p, a_text, p_text, gain) in enumerate(rows):
        y = len(rows) - 1 - i
        ax.annotate("", xy=(p - 0.9, y), xytext=(a + 0.9, y), arrowprops=dict(
            arrowstyle="-|>", color=S.PAPER_READ, linewidth=1.6, shrinkA=0, shrinkB=0, mutation_scale=9))
        dot = dict(marker="o", markersize=8, markeredgecolor="white", markeredgewidth=0.8, zorder=3)
        ax.plot(a, y, color=S.PLAIN, **dot)
        ax.plot(p, y, color=S.PAPER_READ, **dot)
        ax.text(a - 1.3, y, f"{a_text}%", ha="right", va="center", fontsize=S.LABEL, color=S.INK_2)
        ax.text(p + 1.3, y, f"{p_text}%", ha="left", va="center", fontsize=S.LABEL, fontweight="bold", color=S.INK)
        ax.text((a + p) / 2, y + 0.19, f"{gain} points", ha="center", va="bottom", fontsize=S.LABEL,
                fontweight="bold", color=S.PAPER_READ)
    ax.set_yticks(range(len(rows)), [label for label, *_ in reversed(rows)])
    ax.set_ylim(-0.55, len(rows) - 0.3)
    ax.set_xlim(68, 98)
    ax.set_xticks(range(70, 96, 5))
    ax.set_xlabel("Correct verdicts (%)")
    ax.grid(axis="x", color=S.GRID, linewidth=0.5)
    ax.set_axisbelow(True)
    ax.tick_params(axis="y", length=0)
    bare(ax)
    handles = [Line2D([], [], marker="o", linestyle="", color=c, markersize=6, markeredgecolor="white")
               for c in (S.PLAIN, S.PAPER_READ)]
    ax.legend(handles, ["abstract alone", "paper"], loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=2,
              frameon=False, fontsize=S.TICK, handletextpad=0.2, columnspacing=1.2, borderaxespad=0.1)


def by_benchmark(box, text, R, numbers):
    """a, left: each benchmark's statements with a full text, from the abstract alone to the paper."""
    text(4, 12, "Statements with a full text, by benchmark", fontsize=S.LABEL, fontweight="bold")
    rows = []
    for bench, name in BENCHMARK.items():
        r, prefix = R[bench], PREFIX.format(bench)
        n = shown(numbers, f"{prefix}.n", r["n"], "int")
        rows.append((f"{name}\n({n} statements)", 100 * r["accuracy_abstract"], 100 * r["accuracy_paper"],
                     shown(numbers, f"{prefix}.accuracy_abstract", r["accuracy_abstract"], "pct1"),
                     shown(numbers, f"{prefix}.accuracy_paper", r["accuracy_paper"], "pct1"),
                     shown(numbers, f"{prefix}.diff", r["bootstrap"]["diff"], "pts1")))
    gains(box(28.44, 18.24, 49, 21.5), rows)


def waterfall(box, text, both, numbers):
    """a, right: both benchmarks together, abstract alone -> + fixed -> - broken -> paper."""
    prefix = PREFIX.format("both")
    n = shown(numbers, f"{prefix}.n", both["n"], "int")
    text(89.44, 12, f"Both benchmarks: {n} statements", fontsize=S.LABEL, fontweight="bold")
    ax = box(100.44, 16, 54, 28)
    a, p = 100 * both["accuracy_abstract"], 100 * both["accuracy_paper"]
    top, w = a + 100 * both["fixed"] / both["n"], 0.62
    ax.bar(0, a, width=w, color=S.PLAIN)
    ax.bar(1, top - a, bottom=a, width=w, color=(*to_rgb(S.PAPER_READ), 0.45))
    ax.bar(2, top - p, bottom=p, width=w, color=S.INK_2)
    ax.bar(3, p, width=w, color=S.PAPER_READ)
    for x0, level in ((0, a), (1, top), (2, p)):
        ax.plot([x0 + w / 2, x0 + 1 - w / 2], [level, level], color=S.INK_2, linewidth=0.6, linestyle=(0, (1.5, 1.5)))
    lab = dict(ha="center", va="bottom", color=S.INK, fontsize=S.LABEL, fontweight="bold")
    ax.text(0, a + 2, shown(numbers, f"{prefix}.accuracy_abstract", both["accuracy_abstract"], "pct1") + "%", **lab)
    ax.text(1, top + 2, "+" + shown(numbers, f"{prefix}.fixed", both["fixed"], "int"), **lab)
    ax.text(2, top + 2, "−" + shown(numbers, f"{prefix}.broke", both["broken"], "int"), **lab)
    ax.text(3, p + 2, shown(numbers, f"{prefix}.accuracy_paper", both["accuracy_paper"], "pct1") + "%", **lab)
    ax.set_xticks(range(4), ["Abstract\nalone", "Fixed by\nthe paper", "Broken by\nthe paper", "Paper"])
    ax.tick_params(length=0)
    ax.set_xlim(-0.5, 3.5)
    ax.set_ylim(0, 112)
    ax.set_yticks([0, 25, 50, 75, 100])
    ax.set_ylabel("Correct verdicts (%)")
    ax.grid(axis="y", color=S.GRID, linewidth=0.5)
    ax.set_axisbelow(True)
    bare(ax)


def odds_ratio(box, text, i, bench, r, numbers, last):
    """b, one benchmark's row: the posterior of the odds ratio, its median and 95% credible interval, the counts."""
    top, h = 65 + 18 * i, 15
    prefix = PREFIX.format(bench)
    text(31, top + h / 2 + 1, BENCHMARK[bench], ha="right", fontsize=S.LABEL, fontweight="bold")
    ax = box(33, top, 44, h)
    ors = np.asarray(r["posterior_odds_ratio"])
    xs = np.geomspace(0.25, 40, 400)
    dens = gaussian_kde(np.log(ors))(np.log(xs))
    med, (lo, hi) = r["primary"]["or"], r["primary"]["ci"]
    inside = (xs >= lo) & (xs <= hi)
    ax.fill_between(xs[inside], dens[inside], color=S.PAPER_READ, alpha=0.25, linewidth=0)
    ax.plot(xs, dens, color=S.PAPER_READ, linewidth=1.2)
    ax.axvline(1, color=S.INK_2, linewidth=0.8, linestyle=(0, (2, 2)))
    ax.plot([med, med], [0, dens[np.abs(xs - med).argmin()]], color=S.PAPER_READ, linewidth=0.8)
    ax.set_xscale("log")
    ax.set_xlim(0.25, 40)
    ax.set_xticks([0.5, 1, 2, 4, 8, 16], ["0.5", "1", "2", "4", "8", "16"] if last else [""] * 6)
    ax.minorticks_off()
    ax.set_yticks([])
    ax.set_ylim(0, dens.max() * 1.12)
    bare(ax)
    if last:
        ax.set_xlabel("Odds ratio (1 = no difference; band = 95% credible interval)")
    value = one_decimal(numbers, f"{prefix}.or", med, (lo, hi))
    text(79, top + 4.6, f"odds ratio {value}", fontsize=S.TICK, fontweight="bold")
    text(79, top + 8.0, f"(95% CrI {numbers[prefix + '.or.ci']})", fontsize=S.TICK, fontweight="bold")
    fixed, broke = (shown(numbers, f"{prefix}.{k}", r[k], "int") for k in ("fixed", "broke"))
    text(79, top + 11.4, f"{fixed} fixed, {broke} broken", fontsize=S.TICK, color=S.INK_2)


def coverage(box, text, i, bench, r, numbers):
    """c, one benchmark's row: the share of its test statements whose paper has an open-access full text."""
    top = 65 + 18 * i
    ax = box(111, top + 0.5, 14, 14)
    ax.pie([r["n"], r["n_all"] - r["n"]], colors=[S.PAPER_READ, S.GRID], startangle=90, counterclock=False,
           wedgeprops={"edgecolor": "white", "linewidth": 1.0})
    ax.set_aspect("equal")
    share = shown(numbers, f"fulltext.{bench}.test.with_fulltext.share", r["n"] / r["n_all"], "pct0")
    n = shown(numbers, f"fulltext.{bench}.test.with_fulltext", r["n"], "int")
    n_all = shown(numbers, f"benchmark.{bench}.test_half.statements", r["n_all"], "int")
    text(127.5, top + 4.6, BENCHMARK[bench], fontsize=S.TICK, fontweight="bold")
    text(127.5, top + 8.0, f"{share}% with a full text", fontsize=S.TICK)
    text(127.5, top + 11.4, f"({n} of {n_all})", fontsize=S.TICK)


def main():
    S.apply()
    results = json.load(open(paths.OUTPUT_RESULTS / "fulltext.json"))
    R = results["abstract_against_paper"]
    parts = {"a, left": {}, "a, right": {}, "b": {}, "c": {}}  # the numbers of each part of the chart
    fig = S.figure(W, H)
    box, text = placing(fig)
    by_benchmark(box, text, R, parts["a, left"])
    waterfall(box, text, results["abstract_against_paper_both"], parts["a, right"])
    for i, bench in enumerate(BENCHMARK):
        odds_ratio(box, text, i, bench, R[bench], parts["b"], last=i == len(BENCHMARK) - 1)
        coverage(box, text, i, bench, R[bench], parts["c"])
    for x, y, letter, title in ((4, 5, "a", "Decision model: abstract alone against paper"),
                                (4, 60, "b", "Odds ratio of a correct verdict"), (108, 60, "c", "Open-access full text")):
        text(x, y, letter, fontsize=S.LETTER, fontweight="bold")
        text(x + 4, y, title, fontsize=S.TITLE, fontweight="bold")
    S.save(fig, NAME, panels=parts)
    compose(SPEC)


if __name__ == "__main__":
    main()
