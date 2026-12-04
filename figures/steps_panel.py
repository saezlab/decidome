"""The decision model's accuracy with each step of its prompt: panel a of Fig. fig:two, the display item on raising
the decision model's accuracy and checking text-mined interactions (brief_fig2.pdf,
figures/display_accuracy_interactions.py).

Two charts side by side, one per benchmark under its name, and three rows that both share, labelled once: the plain
question, the curation rules (the guideline prompt, read with the full text, as the plain question is) and the fix from
errors (the optimised prompt). SIGNOR is the 95 ProClaim-eval statements, a re-curated subset of SIGNOR;
connectomeDB2025 is its test half, where the loop kept no fix: its third row is the fix with the largest validation
gain among those the loop tested, asked on the test half in a run of its own, drawn as an open hatched bar marked "not
kept". Bars start at 50%; each carries its 95% interval over papers and its value. What the passages change is the
next panel (figures/passages_panel.py).

Draws outputs/results/errors.json (ProClaim-eval, analysis/errors.py), comparison.json (the connectomeDB2025 test half,
analysis/comparison.py) and later_runs.json (the tested fix, analysis/later_runs.py); computes only layout. Writes
outputs/figures/panels/steps.pdf, at the size of its place in the display item, and its numbers by panel.

    python -m figures.steps_panel
"""

import json

from analysis.comparison import BENCHMARK
from analysis.ledger import printed
from figures import style as S
from verifier import paths

NAME = f"{S.PANELS}/steps"
W, H = 245.4 * 25.4 / 72, 128.0 * 25.4 / 72  # mm: the panel's place in the display item
LEFT, WIDTH, BOTTOM, HEIGHT = (18.5, 53.5), 27.0, 9.3, 23.0  # mm: the two charts' left edges, and their size
ROWS = [("Plain question", S.PLAIN), ("Curation rules", S.GUIDELINE), ("Fix from errors", S.OPTIMIZED)]
PROCLAIM = ("plain", "guideline", "optimized")  # ProClaim-eval: the methods of the three rows
CDB = ("plain", "guideline")  # connectomeDB2025's first two rows; the third is the tested fix
PROCLAIM_SIGNOR = "SIGNOR (ProClaim-eval)"


def shown(numbers, key, value, fmt):
    """The text a figure prints for a ledger value, noted for the sidecar."""
    numbers[key] = printed(value, fmt)
    return numbers[key]


def bar(numbers, key, accuracy, ci, kept=True):
    """One row: (accuracy, low, high) in %, its printed value, and whether the fix was kept."""
    return (100 * accuracy, *(100 * v for v in ci), shown(numbers, key, accuracy, "pct1"), kept)


def proclaim(numbers):
    """The three rows on the ProClaim-eval statements."""
    methods = json.load(open(paths.OUTPUT_RESULTS / "errors.json"))["proclaim"]["methods"]
    return [bar(numbers, f"errors.proclaim.glide.{m}.accuracy", methods[m]["all"]["value"], methods[m]["all"]["ci"])
            for m in PROCLAIM]


def cdb(numbers):
    """The three rows on the connectomeDB2025 test half: the plain question and the guideline prompt of the evaluation,
    and the tested fix, not kept."""
    test = json.load(open(paths.OUTPUT_RESULTS / "comparison.json"))["test"]["cdb"]["glide"]
    rows = [bar(numbers, f"models.cdb.glide.{m}.accuracy", test[m]["accept"]["accuracy"],
                test[m]["accept"]["accuracy_ci"]) for m in CDB]
    fix = json.load(open(paths.OUTPUT_RESULTS / "later_runs.json"))["cdb"]["all"]["tested_fix"]
    return rows + [bar(numbers, "steps.cdb.glide.tested_fix.accuracy", fix["accuracy"], fix["accuracy_ci"], False)]


def chart(fig, left, title, rows, labels):
    """One benchmark's chart: its name above and a bar per step."""
    ax = S.axes(fig, left, BOTTOM, WIDTH, HEIGHT)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.grid(axis="x", color=S.GRID, linewidth=0.5)
    ax.set_axisbelow(True)
    for y, ((v, lo, hi, text, kept), (_, color)) in enumerate(zip(rows, ROWS)):
        if kept:
            ax.barh(y, v - 50, left=50, height=0.50, color=color, edgecolor="white", linewidth=0.6, zorder=2)
        else:  # open and hatched, inset by half the line so that the outline ends where a filled bar would
            ax.barh(y, v - 50 - 0.25, left=50.12, height=0.40, color="white", edgecolor=color, linewidth=0.9,
                    hatch="////", zorder=2)
        ax.plot([lo, hi], [y, y], color=S.INK, linewidth=0.7, solid_capstyle="butt", zorder=3)
        ax.text(hi + 1.0, y, text, ha="left", va="center", fontsize=S.TICK, color=S.INK)
        if not kept:  # under its value: the chart has no room beside it
            ax.annotate("not kept", xy=(hi + 1.0, y), xytext=(0, -8.2), textcoords="offset points", ha="left",
                        va="center", fontsize=S.TICK, color=S.INK_2)
    ax.set_yticks(range(len(ROWS)), [label for label, _ in ROWS] if labels else [""] * len(ROWS))
    ax.tick_params(axis="y", length=0)
    ax.set_ylim(2.95, -0.7)  # room under the last bar for "not kept"
    ax.set_xlim(50, 100)
    ax.set_xticks(range(50, 101, 10))
    fig.text(left / W, (BOTTOM + HEIGHT + 2.0) / H, title, ha="left", va="center", fontsize=S.TICK, fontweight="bold",
             color=S.INK)
    return ax


def main():
    S.apply()
    numbers = {}
    groups = [(PROCLAIM_SIGNOR, proclaim(numbers)), (BENCHMARK["cdb"], cdb(numbers))]
    fig = S.figure(W, H)
    charts = [chart(fig, left, title, rows, labels=i == 0) for i, (left, (title, rows)) in enumerate(zip(LEFT, groups))]
    # one axis label for both charts, centred under them (in the first chart's coordinates)
    charts[0].set_xlabel("Accuracy (%)", x=((LEFT[0] + LEFT[1] + WIDTH) / 2 - LEFT[0]) / WIDTH)
    fig.text(1 / W, 41.3 / H, "a", fontsize=S.LETTER, fontweight="bold", va="baseline", ha="left")
    fig.text(4.2 / W, 41.3 / H, "Accuracy with each step", fontsize=S.TITLE, fontweight="bold", va="baseline",
             ha="left")
    S.save(fig, NAME, panels={"a": numbers})


if __name__ == "__main__":
    main()
