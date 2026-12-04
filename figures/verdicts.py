"""The decision model's verdicts on written decoys, curators' rejections and unsupported curated records: Supplementary
Fig. fig:verdicts (brief_verdicts.pdf).

a, b, the verdicts with the optimised prompt on the SIGNOR and connectomeDB2025 test halves: count and share of each
row (the curators' label), shaded by that share; c, histograms (bins of 0.05) of P(supported) with the optimised prompt
for the SIGNOR test half's true statements and decoys and for the excluded SIGNOR records, each with its mean (solid
line), its mean and share accepted beside it, and the threshold (dotted), drawn across the row.

Draws outputs/results/errors.json (analysis/errors.py) and the accuracies of comparison.json; computes only bins and
layout.

    python -m figures.verdicts
"""

import matplotlib

matplotlib.use("Agg")  # files only, no window: the PDF keeps its exact size

import json  # noqa: E402

import numpy as np  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap, to_rgb  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402

from analysis.ledger import printed  # noqa: E402
from figures import style as S  # noqa: E402
from verifier import answers, paths  # noqa: E402

NAME = "brief_verdicts"
W, H = S.TEXT_WIDTH, 108  # mm
BENCHES = [("signor", "SIGNOR", "Decoys"), ("cdb", "connectomeDB2025", "False statements")]
# sequential blue (GLiDE's hue) for the share of a row
SEQUENTIAL = LinearSegmentedColormap.from_list(
    "blue", ["#eef4fd", "#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95"])
ROWS = [("true", "True statements", S.TRUE), ("excluded", "Excluded records", S.EXCLUDED), ("decoy", "Decoys", S.FALSE)]


def shown(numbers, key, value, fmt):
    """The text a figure prints for a ledger value, noted for the sidecar."""
    numbers[key] = printed(value, fmt)
    return numbers[key]


def ink_on(rgb):
    """Ink or white, whichever reads on a fill."""
    r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb)
    return "white" if 0.2126 * r + 0.7152 * g + 0.0722 * b < 0.25 else S.INK


def matrix(ax, bench, m, false_label, numbers):
    """a, b: a 2 x 2 confusion matrix: rows the curators' label, columns the verdict; count and row share per cell."""
    cells = [["true_accepted", "true_rejected"], ["false_accepted", "false_rejected"]]
    gap = 0.03
    for i in range(2):
        n = m[cells[i][0]] + m[cells[i][1]]
        for j in range(2):
            key = f"errors.{bench}.glide.optimized.confusion.{cells[i][j]}"
            count, share = m[cells[i][j]], m[cells[i][j]] / n
            fill = SEQUENTIAL(share)
            ax.add_patch(FancyBboxPatch((j + gap, i + gap), 1 - 2 * gap, 1 - 2 * gap,
                                        boxstyle="round,pad=0,rounding_size=0.04", facecolor=fill, edgecolor="none"))
            ink = ink_on(to_rgb(fill))
            ax.text(j + 0.5, i + 0.44, shown(numbers, key, count, "int"), ha="center", va="center", fontsize=11,
                    fontweight="bold", color=ink)
            ax.text(j + 0.5, i + 0.68, shown(numbers, key + ".share", share, "pct1") + "%", ha="center",
                    va="center", fontsize=S.LABEL, color=ink)
    ax.set_xlim(0, 2)
    ax.set_ylim(2, 0)
    ax.set_xticks([0.5, 1.5], ["Accepted", "Rejected"])
    n_true, n_false = (m[c[0]] + m[c[1]] for c in cells)
    ax.set_yticks([0.5, 1.5], [f"True statements\n({n_true})", f"{false_label}\n({n_false})"])
    ax.tick_params(length=0, pad=3)
    ax.xaxis.tick_top()
    ax.xaxis.set_label_position("top")
    ax.set_xlabel("Decision model's verdict", labelpad=4)
    for side in ax.spines.values():
        side.set_visible(False)


def histograms(fig, groups, x, y, w, h, gap, numbers):
    """c: one histogram per group, with its mean (solid line) and the threshold (dotted); its mean and share accepted
    to the right."""
    bins = np.linspace(0, 1, 21)
    hh = (h - gap * (len(ROWS) - 1)) / len(ROWS)
    for r, (key, label, color) in enumerate(ROWS):
        g = groups[key]
        ax = S.axes(fig, x, y + (len(ROWS) - 1 - r) * (hh + gap), w, hh)
        S.style(ax, "y")
        p = np.asarray(g["p"])
        ax.hist(p, bins=bins, color=color, edgecolor="white", linewidth=0.4, zorder=2)
        ax.axvline(0.5, color=S.MUTED, linewidth=0.5, linestyle=(0, (1, 1.5)), zorder=3)
        ax.axvline(g["mean_p"], color=S.INK, linewidth=1.0, zorder=4)
        prefix = f"errors.excluded.glide.optimized.histogram.{key}"
        ax.text(1.04, 0.5, f"{label} ({shown(numbers, prefix + '.n', g['n'], 'int')})", transform=ax.transAxes,
                ha="left", va="bottom", fontsize=S.TICK, color=S.INK, fontweight="bold")
        mean = shown(numbers, prefix + ".mean_p", g["mean_p"], "dec2")
        accepted = shown(numbers, prefix + ".accepted", g["accepted"]["value"], "pct0")
        ax.text(1.04, 0.47, f"mean {mean}\n{accepted}% accepted", transform=ax.transAxes, ha="left", va="top",
                fontsize=S.TICK, color=S.INK_2, linespacing=1.2)
        ax.set_xlim(0, 1)
        ax.set_xticks([0, 0.5, 1], ["0.0", "0.5", "1.0"])
        ax.set_ylabel("Count")
        ax.yaxis.set_label_coords(-9 / w, 0.5)
        if r < len(ROWS) - 1:
            ax.tick_params(axis="x", labelbottom=False)
        else:
            ax.set_xlabel("P(supported)")


def main():
    S.apply()
    e = json.load(open(paths.OUTPUT_RESULTS / "errors.json"))
    c = json.load(open(paths.OUTPUT_RESULTS / "comparison.json"))
    numbers = {}
    fig = S.figure(W, H)
    for (bench, title, false_label), x, lx, letter in zip(BENCHES, (31, 112), (6, 86), "ab"):
        matrix(S.axes(fig, x, 62, 41, 30), bench, e["confusion"][bench], false_label, numbers)
        accuracy = c["test"][bench]["glide"][answers.optimized(bench)]["accept"]["accuracy"]
        S.heading(fig, lx, 104, letter,
                  f"{title}: accuracy {shown(numbers, f'models.{bench}.glide.optimized.accuracy', accuracy, 'pct1')}%")
    groups = {g["group"]: g for g in e["excluded"]["optimized"]}
    histograms(fig, groups, 31, 10, 84, 37, 3.5, numbers)
    S.heading(fig, 6, 55.5, "c", "SIGNOR: test half and excluded records")
    S.save(fig, NAME, numbers=numbers)


if __name__ == "__main__":
    main()
