"""Accuracy against cost (a) and against time (b): panels a and b of Fig. fig:one, the display item that sets the
decision model against three language models (brief_fig1.pdf, figures/display_language_models.py).

One colour per model: the decision model with the optimised prompt, and the three language models, each with the
prompt the analysis chose for it on each benchmark (its more accurate one). Each model has one cost and one time,
measured with the optimised prompt over both test halves together, and two accuracies drawn side by side at the
model's value: SIGNOR (filled marker) on the 95 ProClaim-eval statements and connectomeDB2025 (hollow marker) on its
test half. Accuracy with its 95% interval; unanswered statements count as wrong (the asterisk on Claude Opus 5.5 and
the note at the foot). Cost: US$ per million statements at list prices; time: median seconds per statement, one
request at a time; both on log scales. A dashed line marks the decision model's accuracy on each benchmark; the blue
arrow in the headroom is the gap from the cheapest or fastest language model to the decision model. No label sits
beside a point (the language models' points are too close for that): each panel names the models in a table under the
points, with each one's cost or time and its multiple of the decision model's (style.key), and one legend under the
panels says what the marks mean.

Writes outputs/figures/panels/cost_accuracy_proclaim.pdf and its numbers by panel, from which the display item takes
panels a and b, the legend and the note.

Draws outputs/results/comparison.json (`re_curations`, analysis/comparison.py) and cost_time.json
(analysis/cost_time.py); computes only layout.

    python -m figures.cost_accuracy
"""

import matplotlib

matplotlib.use("Agg")  # files only, no window: the PDF keeps its exact size

import json  # noqa: E402

import matplotlib.ticker  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.transforms import ScaledTranslation  # noqa: E402

from analysis.comparison import BENCHMARK, LANGUAGE_MODELS, MODEL, NAME as MODEL_NAME  # noqa: E402
from analysis.ledger import printed  # noqa: E402
from figures import style as S  # noqa: E402
from verifier import answers, paths  # noqa: E402

PANEL = f"{S.PANELS}/cost_accuracy_proclaim"  # the display item's panels a and b, with their legend and note
LEGEND_SPACE = 5.5  # mm under the axis titles for the legend of the marks, above the note on Claude Opus 5.5
W, H = S.TEXT_WIDTH, 84 + LEGEND_SPACE + S.NOTE_SPACE
YLIM, YSTEP = (55, 96), 5
GAP_Y = 92.6  # the gap arrow's height, in the headroom above the points
DODGE = 2.6  # points: SIGNOR to the left of the model's value, connectomeDB2025 to the right
SIZE = {True: 7.5, False: 5.5}  # marker size: the decision model, a language model
EDGE, HOLLOW = 0.8, 1.2  # a filled marker's white edge; a hollow marker's coloured edge (points)
# each panel's table of the models: its top left (axes fractions) and the right edges of its columns (points), the
# value and its multiple of the decision model's
TABLE, COLUMNS = (0.07, 0.30), (99, 124)
SIGNOR = "SIGNOR (ProClaim-eval)"  # SIGNOR's name in the legend of the marks
MODELS = ("glide",) + LANGUAGE_MODELS


def money_tick(v):
    return f"${v:,.0f}" if v < 1000 else f"${v / 1000:,.0f}k"


# the two x axes: the value plotted, its range and ticks, the arrow's wording, its ledger key and format
KINDS = {
    "cost": {"xlim": (30, 9e4), "ticks": [100, 1e3, 1e4], "tick": money_tick, "gap": "cheaper", "title": "cost",
             "xlabel": "Cost per million statements (US$, log scale)", "key": "usd_per_million", "fmt": "usd_k",
             "unit": ("$", "")},
    "time": {"xlim": (0.12, 16), "ticks": [0.2, 0.5, 1, 2, 5, 10], "tick": lambda v: f"{v:g}", "gap": "faster",
             "title": "time", "xlabel": "Seconds per statement (log scale)", "key": "median_s", "fmt": "s2",
             "unit": ("", " s")},
}


def shown(numbers, key, value, fmt):
    """The text a figure prints for a ledger value, noted for the sidecar."""
    numbers[key] = printed(value, fmt)
    return numbers[key]


def costs_times():
    """{"cost": {model: US$ per million statements}, "time": {model: median seconds per statement}}, with the
    optimised prompt over both test halves together."""
    t = json.load(open(paths.OUTPUT_RESULTS / "cost_time.json"))
    cost = {m: t["cost"]["runs"][m]["both"]["optimized"]["usd"] for m in MODELS}
    seconds = {d["model"]: d["median_s"] for d in t["latency"]
               if d["benchmark"] == "both" and d["method"] == "optimized"}
    return {"cost": cost, "time": {m: seconds[m] for m in MODELS}}


def re_curations(drawn):
    """{benchmark: {model: (accuracy, (low, high))}} in % on the two re-curations, SIGNOR's place holding its 95
    ProClaim-eval statements and connectomeDB2025's its test half, each model with the prompt it is shown with there
    (comparison.json, `re_curations`). The accuracies are drawn, not printed: noted in `drawn`."""
    r = json.load(open(paths.OUTPUT_RESULTS / "comparison.json"))["re_curations"]
    out = {}
    for bench, statements in (("signor", "proclaim"), ("cdb", "cdb")):
        out[bench] = {}
        for m in MODELS:
            method = r[statements][m]["shown"]
            s = r[statements][m]["methods"][method]
            word = "optimized" if method == answers.optimized(bench) else method  # the prompt's word in ledger keys
            out[bench][m] = (100 * s["accuracy"], tuple(100 * v for v in s["accuracy_ci"]))
            drawn[f"models.{statements}.{MODEL[m]}.{word}.accuracy"] = printed(s["accuracy"], "pct1")
    return out


def mark(color, filled, big=False, **kw):
    """Line2D properties of a filled (SIGNOR) or hollow (connectomeDB2025) marker of the same visible size."""
    size = SIZE[big]
    style = ({"markersize": size, "color": color, "markeredgecolor": "white", "markeredgewidth": EDGE} if filled else
             {"markersize": size - 0.3 - HOLLOW, "color": "white", "markeredgecolor": color, "markeredgewidth": HOLLOW})
    return {"marker": "o", "linestyle": "none", **style, **kw}


def marker(ax, x, y, color, filled, big, transform=None, **kw):
    if transform is not None:
        kw["transform"] = transform
    ax.plot([x], [y], **mark(color, filled, big, **kw))


def panel(ax, fig, kind, accuracy, x, numbers):
    """One panel: each model's accuracies at its cost or time, the gap to the nearest language model, the models'
    table; the numbers it prints go to `numbers`."""
    K = KINDS[kind]
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.set_xscale("log")
    ax.set_xlim(*K["xlim"])
    ax.set_ylim(*YLIM)
    ax.xaxis.set_major_locator(matplotlib.ticker.FixedLocator(K["ticks"]))
    ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: K["tick"](v)))
    ax.xaxis.set_minor_locator(matplotlib.ticker.NullLocator())
    ax.yaxis.set_major_locator(matplotlib.ticker.MultipleLocator(YSTEP))
    ax.grid(axis="y", color=S.GRID, linewidth=0.4)
    ax.set_axisbelow(True)
    shift = {b: ax.transData + ScaledTranslation(s * DODGE / 72, 0, fig.dpi_scale_trans)
             for b, s in zip(BENCHMARK, (-1, 1))}
    first = next(iter(BENCHMARK))  # SIGNOR: the filled markers
    for b in BENCHMARK:  # the decision model's accuracy on each benchmark, as a dashed line across the panel
        ax.axhline(accuracy[b]["glide"][0], color=S.GLIDE, linewidth=0.6, linestyle=(0, (3, 2)), alpha=0.6, zorder=1)
    nearest = min((m for m in MODELS if m != "glide"), key=lambda m: x[m])  # the gap to the nearest language model
    for m in ("glide", nearest):
        ax.plot([x[m], x[m]], [accuracy[first][m][1][1] + 0.4, GAP_Y], color=S.MUTED, linewidth=0.4,
                linestyle=(0, (1, 2)), zorder=1)
    ax.annotate("", xy=(x["glide"], GAP_Y), xytext=(x[nearest], GAP_Y),
                arrowprops={"arrowstyle": "-|>", "color": S.GLIDE, "linewidth": 0.8, "mutation_scale": 7,
                            "shrinkA": 0, "shrinkB": 0})
    gap = shown(numbers, f"{kind}.both.{MODEL[nearest]}.optimized.multiple_of_glide", x[nearest] / x["glide"], "times0")
    ax.annotate(f"{gap}× {K['gap']}", xy=((x["glide"] * x[nearest]) ** 0.5, GAP_Y), xytext=(0, 2.5),
                textcoords="offset points", ha="center", va="bottom", fontsize=S.LABEL, fontweight="bold",
                color=S.GLIDE)
    for b in BENCHMARK:
        for m in MODELS:
            acc, (lo, hi) = accuracy[b][m]
            color, big = S.MODEL[m], m == "glide"
            ax.plot([x[m], x[m]], [lo, hi], color=color, linewidth=1.5 if big else 0.9, solid_capstyle="butt",
                    transform=shift[b], zorder=3 if big else 2)
            marker(ax, x[m], acc, color, b == first, big, transform=shift[b], zorder=4 if big else 3)
    rows = []
    for m in MODELS:
        before, after = K["unit"]
        value = before + shown(numbers, f"{kind}.both.{MODEL[m]}.optimized.{K['key']}", x[m], K["fmt"]) + after
        times = "" if m == "glide" else \
            f"({shown(numbers, f'{kind}.both.{MODEL[m]}.optimized.multiple_of_glide', x[m] / x['glide'], 'times0')}×)"
        name = MODEL_NAME[m] + (S.CLAUDE_MARK if m == "claude-opus-5-5" else "")
        rows.append((mark(S.MODEL[m], True), name, [value, times],
                     {"color": S.GLIDE, "fontweight": "bold"} if m == "glide" else {}))
    S.key(ax, *TABLE, rows, columns=COLUMNS, handle=7, gap=3.5, value_colors=(S.INK, S.INK_2))


def legend(fig, x, y, names):
    """What the marks mean, in one row for both panels, its left at (x, y) mm; `names`: SIGNOR's and
    connectomeDB2025's."""
    handles = [Line2D([], [], **mark(S.INK_2, True)), Line2D([], [], **mark(S.INK_2, False)),
               Line2D([], [], color=S.GLIDE, linewidth=0.6, linestyle=(0, (3, 2)), alpha=0.6)]
    fig.legend(handles, [*names, "Decision model's accuracy"], loc="lower left", bbox_to_anchor=(x / W, y / H),
               ncol=len(handles), frameon=False, handletextpad=0.4, columnspacing=1.8, handlelength=1.6,
               borderaxespad=0, borderpad=0)


def draw(accuracy, drawn, names):
    """The figure with these accuracies ({benchmark: {model: (accuracy, (low, high))}} in %); returns it and the
    numbers of each panel ({"a": ..., "b": ...}), each with the accuracies `drawn`."""
    S.apply()
    values = costs_times()
    panels = {"a": dict(drawn), "b": dict(drawn)}
    fig = S.figure(W, H)
    left, gap, right, height, bottom = 12, 9, 3, 60, 13 + LEGEND_SPACE + S.NOTE_SPACE
    w = (W - left - gap - right) / 2
    for i, kind in enumerate(("cost", "time")):
        x = left + i * (w + gap)
        ax = S.axes(fig, x, bottom, w, height)
        panel(ax, fig, kind, accuracy, values[kind], panels["ab"[i]])
        S.heading(fig, x - 7.5, bottom + height + 2.5, "ab"[i], f"Accuracy against {KINDS[kind]['title']}", gap=3.5,
                  letter_align="left")
        fig.text((x + w / 2) / W, (bottom - 8.3) / H, KINDS[kind]["xlabel"], fontsize=S.LABEL, color=S.INK,
                 ha="center", va="baseline")
    fig.text(3.6 / W, (bottom + height / 2) / H, "Accuracy (%)", fontsize=S.LABEL, color=S.INK, rotation=90,
             ha="center", va="center")
    legend(fig, left - 7.5, S.NOTE_SPACE + 1.6, names)
    S.claude_note(fig, left - 7.5, 1.8)
    return fig, panels


def main():
    """Panels a and b with their legend and note: outputs/figures/panels/cost_accuracy_proclaim.pdf and its numbers by
    panel."""
    drawn = {}
    fig, panels = draw(re_curations(drawn), drawn, (SIGNOR, BENCHMARK["cdb"]))
    S.save(fig, PANEL, panels=panels)


if __name__ == "__main__":
    main()
