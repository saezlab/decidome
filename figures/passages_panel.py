"""All available text against passages, over the test statements: panel b of Fig. fig:two, the display item on
raising the decision model's accuracy and checking text-mined interactions (brief_fig2.pdf,
figures/display_accuracy_interactions.py).

Two charts with the same two rows, one per benchmark. Left: the mean tokens the decision model read per statement with
all available text (the title, the abstract and, where the paper has an open-access one, the full text and legends)
and with passages (the full text cut to the passages MedCPT ranks highest), a bar each. Right: the change in accuracy
with passages, accuracy with passages minus accuracy with all available text on the same statements, a point with its
95% interval over papers against a line at no change. Each benchmark is read with its final prompt: SIGNOR with the
optimised prompt (on all available text, asked on the test half in a run of its own, against the passages asked again
in the same run), connectomeDB2025 with the guideline prompt, since no fix was kept there (its full text against its
passages, both from the evaluation). The statements are those of the test halves, whether or not their paper has a
full text (without one the two requests are the same); SIGNOR's synthetic false statements are left out, so SIGNOR is
its 421 curated relations, and connectomeDB2025 is every accepted and rejected pair.

Draws outputs/results/later_runs.json (SIGNOR, `signor.true`, analysis/later_runs.py), cost_time.json (tokens) and
comparison.json (the passages step, analysis/comparison.py); computes only layout. Writes
outputs/figures/panels/passages.pdf, at the size of its place in the display item, and its numbers by panel.

    python -m figures.passages_panel
"""

import json

from matplotlib.patches import Patch

from analysis.ledger import printed
from figures import style as S
from verifier import paths

NAME = f"{S.PANELS}/passages"
W, H = 205.7 * 25.4 / 72, 128.0 * 25.4 / 72  # mm: the panel's place in the display item
BOTTOM, HEIGHT = 9.3, 21.0  # mm: both charts
TOKENS, CHANGE = (18.0, 18.5), (47.0, 19.5)  # mm: each chart's left edge and width
READINGS = [("all available text", S.GUIDELINE), ("passages", S.GUIDELINE_PASSAGES)]
ROWS = [0.0, 1.2]  # the two benchmarks
OFF = 0.21  # the two readings within a row


def shown(numbers, key, value, fmt):
    """The text a figure prints for a ledger value, noted for the sidecar."""
    numbers[key] = printed(value, fmt)
    return numbers[key]


def thousands(numbers, key, tokens):
    """Tokens in thousands as the panel prints them, noted for the sidecar."""
    numbers[key] = f"{tokens / 1000:.1f}"
    return tokens / 1000, numbers[key]


def change(numbers, key, value, ci):
    """A change in accuracy in points, as printed beside its interval; no change is written ±0.0."""
    text = shown(numbers, key, value, "pts1")
    return (100 * value, *(100 * v for v in ci)), ("±0.0" if text in ("+0.0", "-0.0") else text.replace("-", "−"))


def signor(numbers):
    """(tokens with all available text, with passages), the change in accuracy, on SIGNOR's curated relations."""
    r = json.load(open(paths.OUTPUT_RESULTS / "later_runs.json"))["signor"]["true"]
    tokens = [thousands(numbers, f"cost.signor.glide.{m}.input_tokens.true", r["input_tokens"][m])
              for m in ("optimized_fulltext", "optimized")]
    d = r["diff"]
    return tokens, change(numbers, f"steps.signor.glide.{d['a']}.diff.true", d["value"], d["ci"])


def cdb(numbers):
    """The same on the connectomeDB2025 test half, with the guideline prompt (its final prompt) on the full text and
    on passages."""
    runs = json.load(open(paths.OUTPUT_RESULTS / "cost_time.json"))["cost"]["runs"]["glide"]["cdb"]
    tokens = [thousands(numbers, f"cost.cdb.glide.{key}.input_tokens", runs[m]["input_tokens"])
              for m, key in (("guideline", "guideline"), ("guideline_passages", "optimized"))]
    d = json.load(open(paths.OUTPUT_RESULTS / "comparison.json"))["steps"]["test"]["cdb"]["glide"]["passages"]
    return tokens, change(numbers, "steps.cdb.glide.passages.diff", d["accuracy_diff"], d["accuracy_diff_ci"])


def axes(fig, left, width):
    ax = S.axes(fig, left, BOTTOM, width, HEIGHT)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.grid(axis="x", color=S.GRID, linewidth=0.5)
    ax.set_axisbelow(True)
    ax.tick_params(axis="y", length=0)
    ax.set_ylim(ROWS[-1] + 0.55, ROWS[0] - 0.55)
    return ax


def main():
    S.apply()
    numbers = {}
    data = [("SIGNOR", *signor(numbers)), ("connectome-\nDB2025", *cdb(numbers))]
    fig = S.figure(W, H)
    # left: tokens read per statement, a bar for each reading
    a1 = axes(fig, *TOKENS)
    for y, (_, tokens, _) in zip(ROWS, data):
        for off, (v, text), (_, color) in zip((-OFF, OFF), tokens, READINGS):
            a1.barh(y + off, v, height=0.40, color=color, edgecolor="white", linewidth=0.6, zorder=2)
            a1.text(v + 0.2, y + off, text, ha="left", va="center", fontsize=S.TICK, color=S.INK)
    a1.set_yticks(ROWS, [name for name, _, _ in data])
    for label in a1.get_yticklabels():
        label.set_linespacing(1.15)
    a1.set_xlim(0, 9)
    a1.set_xticks([0, 4, 8])
    a1.set_xlabel("Tokens (thousands)")
    # right: the change in accuracy with passages, against no change
    a2 = axes(fig, *CHANGE)
    a2.axvline(0, color=S.INK_2, linewidth=0.7, zorder=2)
    for y, (_, _, ((v, lo, hi), text)) in zip(ROWS, data):
        a2.plot([lo, hi], [y, y], color=S.INK, linewidth=0.7, solid_capstyle="butt", zorder=3)
        a2.plot(v, y, "o", markersize=4.6, markerfacecolor=READINGS[1][1], markeredgecolor="white",
                markeredgewidth=0.6, zorder=4)
        a2.text(hi + 0.25, y, text, ha="left", va="center", fontsize=S.TICK, color=S.INK)
    a2.set_yticks(ROWS, ["", ""])
    a2.set_xlim(-2, 3.2)
    a2.set_xticks([-1, 0, 1], ["−1", "0", "+1"])
    a2.set_xlabel("Accuracy change (points)")
    fig.legend([Patch(facecolor=c, edgecolor="none") for _, c in READINGS], [name for name, _ in READINGS],
               loc="lower left", bbox_to_anchor=(TOKENS[0] / W, 32.4 / H), ncol=2, frameon=False, fontsize=S.TICK,
               handlelength=1.0, handleheight=0.8, handletextpad=0.45, columnspacing=1.4, borderaxespad=0, borderpad=0)
    # which statements: those of the test halves here, against those with a full text in the next panel
    fig.text(1 / W, 36.6 / H, "Test statements, by benchmark", ha="left", va="baseline", fontsize=S.TICK,
             fontweight="bold", color=S.INK)
    fig.text(1 / W, 41.3 / H, "b", fontsize=S.LETTER, fontweight="bold", va="baseline", ha="left")
    fig.text(4.2 / W, 41.3 / H, "All available text against passages", fontsize=S.TITLE, fontweight="bold",
             va="baseline", ha="left")
    S.save(fig, NAME, panels={"b": numbers})


if __name__ == "__main__":
    main()
