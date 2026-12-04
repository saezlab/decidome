"""Accuracy on the test statements that Claude Opus 5.5 answered: Supplementary Fig. sf:answered (answered_subset.pdf).

Claude Opus 5.5 declined many test statements, and everywhere else a statement without a verdict counts as wrong. Here
the four models are compared on the same statements, those of each test half that Claude Opus 5.5 answered, each with
the optimised prompt (on connectomeDB2025 the guideline prompt on passages); the statements GLM-5.3 left unanswered
among them still count as wrong. One panel per benchmark (a, SIGNOR; b, connectomeDB2025), one row per model: accuracy
with its 95% interval over the papers of these statements, the value written beside it. Marks as in Fig. fig:one a,b
(figures/cost_accuracy.py): a model's colour, filled for SIGNOR and hollow for connectomeDB2025, the decision model
larger and in bold, and a dashed line at its accuracy.

Draws outputs/results/comparison.json (`claude_answered`, analysis/comparison.py); computes only layout.

    python -m figures.answered_subset
"""

import json

import matplotlib.ticker

from analysis.comparison import BENCHMARK, LANGUAGE_MODELS, MODEL, NAME as MODEL_NAME
from analysis.ledger import printed
from figures import style as S
from figures.cost_accuracy import mark
from verifier import paths

NAME = "answered_subset"
W, H = S.TEXT_WIDTH, 50  # mm
MODELS = ("glide",) + LANGUAGE_MODELS
XLIM, XSTEP = (78, 100), 5
LEFT, WIDTH, GAP, BOTTOM, HEIGHT = 31, 58, 9, 11, 29  # mm: the first panel's left, a panel, between panels


def shown(numbers, key, value, fmt):
    """The text a figure prints for a ledger value, noted for the sidecar."""
    numbers[key] = printed(value, fmt)
    return numbers[key]


def panel(ax, bench, rows, numbers, filled, names):
    """One benchmark: a row per model, its accuracy with the interval and the value."""
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.set_xlim(*XLIM)
    ax.set_ylim(len(MODELS) - 0.4, -0.6)
    ax.xaxis.set_major_locator(matplotlib.ticker.MultipleLocator(XSTEP))
    ax.grid(axis="x", color=S.GRID, linewidth=0.4)
    ax.set_axisbelow(True)
    ax.tick_params(axis="y", length=0)
    ax.set_yticks(range(len(MODELS)), [MODEL_NAME[m] for m in MODELS] if names else [""] * len(MODELS))
    for label in ax.get_yticklabels():
        if label.get_text() == MODEL_NAME["glide"]:
            label.set_fontweight("bold")
    ax.set_xlabel("Accuracy (%)")
    ax.axvline(100 * rows["glide"]["accuracy"], color=S.GLIDE, linewidth=0.6, linestyle=(0, (3, 2)), alpha=0.6,
               zorder=1)
    method = "optimized"  # the word of each benchmark's optimised prompt in the ledger keys
    for y, m in enumerate(MODELS):
        r, color, big = rows[m], S.MODEL[m], m == "glide"
        a, (lo, hi) = 100 * r["accuracy"], (100 * v for v in r["accuracy_ci"])
        ax.plot([lo, hi], [y, y], color=color, linewidth=1.5 if big else 0.9, solid_capstyle="butt", zorder=2)
        ax.plot([a], [y], zorder=3, **mark(color, filled, big))
        text = shown(numbers, f"models.{bench}.{MODEL[m]}.{method}.accuracy_claude_answered", r["accuracy"], "pct1")
        ax.annotate(text, (hi, y), xytext=(3, 0), textcoords="offset points", ha="left", va="center_baseline",
                    fontsize=S.TICK, color=S.INK, fontweight="bold" if big else "normal")


def main():
    S.apply()
    results = json.load(open(paths.OUTPUT_RESULTS / "comparison.json"))["claude_answered"]
    numbers = {}
    fig = S.figure(W, H)
    for i, (bench, title) in enumerate(BENCHMARK.items()):
        r = results[bench]
        x = LEFT + i * (WIDTH + GAP)
        panel(S.axes(fig, x, BOTTOM, WIDTH, HEIGHT), bench, r["models"], numbers, filled=i == 0, names=i == 0)
        n = shown(numbers, f"models.{bench}.claude.optimized.n_answered", r["n"], "int")
        of = shown(numbers, f"benchmark.{bench}.test_half.statements", r["of"], "int")
        left = 3 if i == 0 else x - 4  # the first heading starts at the figure's edge, over the model names
        S.heading(fig, left, BOTTOM + HEIGHT + 4, "ab"[i], f"{title} ({n} of {of} statements)", gap=4,
                  letter_align="left")
    S.save(fig, NAME, numbers=numbers)


if __name__ == "__main__":
    main()
