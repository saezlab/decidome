"""Rejecting false statements on connectomeDB2025: Supplementary Fig. fig:curves (brief_cdb_curves.pdf), and the
confidence panels of Fig. fig:one.

a, b, precision-recall and ROC curves of rejecting the false statements of the connectomeDB2025 test half, each model
with the optimised prompt (statements ranked by 1 - P(supported); an unanswered statement counts as wrong at every
threshold), the dot on each curve the model's verdicts, dotted lines rejection at random, the models with their AUPRC
and AUROC in a table (style.key), and, dashed, Claude Opus 5.5's curves over the statements it answered alone (a
secondary view: the other models are not restricted to them).

`confidence_panels` draws panels c and d of Fig. fig:one, the display item that sets the decision model against three
language models (brief_fig1.pdf, figures/display_language_models.py), into outputs/figures/panels/confidence.pdf, with
their numbers by panel: Fig. fig:one c, the share of verdicts right in each confidence bin (bins with at least five
verdicts) against the bin's mean confidence, over all 1,811 statements (both test halves and ProClaim-eval, each model
with the optimised prompt), the size of a point the number of verdicts in its bin, with GPT-6.1 sol's share in its
most confident bin and each model's mean confidence; Fig. fig:one d, the confidence of the decision model and GPT-6.1
sol in each verdict on the connectomeDB2025 test half, grouped by whether the two agree and which is right (one point
per statement, jittered, with the median). They are laid out as the second row under a and b (rows 1 : 0.8), so that a
and b keep the height they have above them, and lettered by that place: d under a is lettered c, and c under b is
lettered d. figures/compose.py covers each letter and sets the display item's at the same origin.

Draws outputs/results/thresholds.json (analysis/thresholds.py; `calibration_all` for c); computes only the jitter and
layout.

    python -m figures.rejection_calibration
"""

import matplotlib

matplotlib.use("Agg")  # files only, no window: the PDF keeps its exact size

import json  # noqa: E402

import numpy as np  # noqa: E402
from matplotlib import patheffects  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

from analysis.comparison import LANGUAGE_MODELS, MODEL, NAME as MODEL_NAME  # noqa: E402
from analysis.ledger import printed  # noqa: E402
from figures import style as S  # noqa: E402
from verifier import paths  # noqa: E402

NAME = "brief_cdb_curves"  # a and b
PANEL = f"{S.PANELS}/confidence"  # Fig. fig:one c and d
H = 124  # mm: the height of the two rows, a and b over d and c
TOP, BOTTOM = 0.05 * H, 0.11 * H + S.NOTE_SPACE  # mm over the two rows, and under them with the note
HSPACE = 0.62  # between the rows, a share of the mean row height
ROW = (H - TOP - BOTTOM) / (1 + 0.8 + HSPACE * 0.9)  # mm: the height of a and b
AB_BOTTOM = 11 + S.NOTE_SPACE  # mm under a and b alone, with the note
STATEMENTS = "all"  # the statements of the calibration, by their word in the ledger keys: all 1,811
MODELS = ("glide",) + LANGUAGE_MODELS
AGREEMENT = [("both_right", "#d6d5d0"), ("both_wrong", S.MUTED), ("only_glide_right", S.GLIDE),
             ("only_sol_right", S.SOL)]
GROUP_LABEL = ["Agree,\nboth correct", "Agree,\nboth wrong", "Disagree,\ndecision\nmodel correct",
               "Disagree,\nGPT-6.1 sol\ncorrect"]
SIZE = 0.09  # marker area (pt^2) per verdict in d
HALO = [patheffects.withStroke(linewidth=1.6, foreground="white")]
KEY_WIDTH = 98  # points: the tables of a and b, from the line to the right edge of the numbers
ANSWERED = (0, (3, 1.6))  # dashes of Claude Opus 5.5's curves over the statements it answered alone


def shown(numbers, key, value, fmt):
    """The text a figure prints for a ledger value, noted for the sidecar."""
    numbers[key] = printed(value, fmt)
    return numbers[key]


def frame(ax):
    S.style(ax)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1.02)
    ax.set_xticks(np.linspace(0, 1, 6))
    ax.set_yticks(np.linspace(0, 1, 6))


def heading(fig, ax, letter, title, above):
    """Panel letter and bold title, `above` mm over the axes' top, the letter level with the title's first line."""
    pos = ax.get_position()
    y = pos.y1 + above / fig.mm[1]
    fig.text(pos.x0 - 0.11 * pos.width, y, letter, fontsize=S.LETTER, fontweight="bold", va="top", ha="right")
    fig.text(pos.x0, y, title, fontsize=S.TITLE, fontweight="bold", va="top", linespacing=1.15)


def dot(ax, x, y, color):
    ax.plot([x], [y], marker="o", markersize=4, color=color, markeredgecolor="white", markeredgewidth=0.6, zorder=4,
            linestyle="none")


def curves(a, b, R, numbers):
    """a, b: rejection precision-recall and ROC curves, the verdicts as dots, the models with their AUPRC and AUROC in
    a table under the curves; the numbers of each panel go to numbers["a"] and numbers["b"]."""
    rej, acc = R["rejection"]["cdb"], R["acceptance"]["cdb"]
    base = rej["false_share"]
    a.axhline(base, color=S.MUTED, linewidth=0.5, linestyle=(0, (2, 2)), zorder=1)
    a.text(0.04, base + 0.012, f"{base:.0%} false", color=S.MUTED, fontsize=S.TICK, va="bottom", ha="left")
    b.plot([0, 1], [0, 1], color=S.MUTED, linewidth=0.5, linestyle=(0, (2, 2)), zorder=1)
    pr_rows, roc_rows = [], []
    for m in MODELS:
        r, v, color = rej[m], acc[m]["verdict"], S.MODEL[m]
        recall, precision = r["pr_points"]
        a.plot(recall, precision, color=color, linewidth=1.0, drawstyle="steps-post", zorder=3)
        dot(a, v["false_rejected"], v["rejected_that_are_false"], color)
        fpr, tpr = r["roc_points"]
        b.plot(fpr, tpr, color=color, linewidth=1.0, zorder=3)
        dot(b, v["true_rejected"], v["false_rejected"], color)
        name = MODEL_NAME[m] + (S.CLAUDE_MARK if m == "claude-opus-5-5" else "")
        auprc = shown(numbers["a"], f"thresholds.cdb.{MODEL[m]}.optimized.auprc_rejection", r["auprc"], "dec3")
        auroc = shown(numbers["b"], f"thresholds.cdb.{MODEL[m]}.optimized.auroc", r["auroc"], "dec3")
        mark = {"color": color, "linewidth": 1.0}
        pr_rows.append((mark, name, [auprc]))
        roc_rows.append((mark, name, [auroc]))
        if "answered" in r:  # Claude Opus 5.5 over the statements it answered alone: dashed, a row of its own
            kept = r["answered"]
            a.plot(*kept["pr_points"], color=color, linewidth=1.0, linestyle=ANSWERED, drawstyle="steps-post",
                   zorder=3)
            b.plot(*kept["roc_points"], color=color, linewidth=1.0, linestyle=ANSWERED, zorder=3)
            mark, sub_row = {**mark, "linestyle": ANSWERED}, {"indent": 6, "color": S.INK_2}
            prefix = f"thresholds.cdb.{MODEL[m]}.optimized"
            auprc = shown(numbers["a"], f"{prefix}.auprc_rejection_answered", kept["auprc"], "dec3")
            pr_rows.append((mark, "answered only", [auprc], sub_row))
            roc_rows.append((mark, "answered only",
                             [shown(numbers["b"], f"{prefix}.auroc_answered", kept["auroc"], "dec3")], sub_row))
    for ax, rows, title in ((a, pr_rows, "AUPRC"), (b, roc_rows, "AUROC")):
        S.key(ax, 0.975, 0.465, rows, columns=[KEY_WIDTH], header=[title], ha="right")
    a.set_xlabel("False statements rejected (recall)")
    a.set_ylabel("Rejections that are correct (precision)")
    b.set_xlabel("True statements rejected")
    b.set_ylabel("False statements rejected")


def confidence(ax, R):
    """Fig. fig:one d: in each agreement group, each model's confidence in its verdict, one point per statement, with
    the median."""
    rng = np.random.default_rng(0)
    conf = R["agreement"]["cdb"]["confidence"]
    for i, (group, _) in enumerate(AGREEMENT):
        for dx, m in zip((-0.19, 0.19), ("glide", "gpt-6.1-sol")):
            values = np.array(conf[m]["by_group"][group])
            if not len(values):
                continue
            x = i + dx + rng.uniform(-0.08, 0.08, len(values))
            ax.plot(x, values, "o", markersize=1.9, color=S.MODEL[m], alpha=0.35, markeredgewidth=0, zorder=2)
            median = conf[m][f"median_{group}"]
            ax.plot([i + dx - 0.13, i + dx + 0.13], [median, median], color=S.INK, linewidth=1.0, zorder=3)
    ax.set_xticks(range(len(AGREEMENT)), GROUP_LABEL, fontsize=S.TICK)
    ax.tick_params(axis="x", length=0)
    ax.set_xlim(-0.6, len(AGREEMENT) - 0.4)
    ax.set_ylim(0.49, 1.01)
    ax.set_ylabel("Confidence (probability\nof its own verdict)")
    S.style(ax, "y")
    handles = [Line2D([], [], marker="o", linestyle="none", markersize=3, color=S.GLIDE, label="Decision model"),
               Line2D([], [], marker="o", linestyle="none", markersize=3, color=S.SOL, label="GPT-6.1 sol"),
               Line2D([], [], color=S.INK, linewidth=1.0, label="Median")]
    ax.legend(handles=handles, loc="lower left", bbox_to_anchor=(0.0, 1.02), ncol=3, frameon=False, fontsize=S.TICK,
              handlelength=1.2, columnspacing=1.2, borderaxespad=0)


def calibration(ax, R, numbers):
    """Fig. fig:one c: per confidence bin, the share of verdicts that are right, the decision model against GPT-6.1
    sol, over all 1,811 statements."""
    S.style(ax)
    ax.plot([0.5, 1], [0.5, 1], color=S.MUTED, linewidth=0.6, linestyle=(0, (3, 2)), zorder=1)
    cal = R["calibration_all"]
    for m in ("glide", "gpt-6.1-sol"):
        drawn = [b for b in cal[m]["bins"] if b["drawn"]]
        xs, ys, ns = [b["mean_confidence"] for b in drawn], [b["accuracy"] for b in drawn], [b["n"] for b in drawn]
        ax.plot(xs, ys, color=S.MODEL[m], linewidth=0.8, zorder=2)
        ax.scatter(xs, ys, s=[SIZE * n for n in ns], color=S.MODEL[m], edgecolors="white", linewidths=0.6, zorder=3,
                   clip_on=False)
        if m == "gpt-6.1-sol":  # the one callout: almost all of its verdicts sit in this bin
            share = shown(numbers, f"confidence.{STATEMENTS}.sol.optimized.share_at_least_0_95",
                          sum(b["n"] for b in cal[m]["bins"] if b["bin"][0] >= 0.95) / cal[m]["n_answered"], "pct0")
            ax.annotate(f"{share}% of\nverdicts", (xs[-1], ys[-1]), xytext=(-14, -7), textcoords="offset points",
                        ha="right", va="top", fontsize=S.TICK, color=S.INK, zorder=4, path_effects=HALO)
    # bottom centre, between the curves: the models with their mean confidence, as a table; top left, above the
    # decision model's curve: the bin sizes
    rows = [({"color": S.MODEL[m], "linewidth": 0.8, "marker": "o", "markersize": 4.5, "markeredgecolor": "white",
              "markeredgewidth": 0.6}, MODEL_NAME[m],
             [shown(numbers, f"confidence.{STATEMENTS}.{MODEL[m]}.optimized.mean_confidence",
                    cal[m]["mean_confidence"], "dec2")]) for m in ("glide", "gpt-6.1-sol")]
    S.key(ax, 0.11, 0.29, rows, columns=[94], header=["Mean confidence"], handle=15)
    ax.set_xlim(0.5, 1.0)
    ax.set_ylim(0.4, 1.0)
    ax.set_xticks(np.linspace(0.5, 1, 6))
    ax.set_yticks(np.linspace(0.4, 1, 7))
    ax.set_xlabel("Confidence (probability of its own verdict)")
    ax.set_ylabel("Correct verdicts (accuracy)")
    sizes = [Line2D([], [], marker="o", markersize=np.sqrt(SIZE * n), color=S.MUTED, markeredgecolor="white",
                    markeredgewidth=0.6, linestyle="none", label=f"{n:,}") for n in (50, 250, 1000)]
    sizes_legend = ax.legend(handles=sizes, title="Statements per bin", loc="upper left", ncol=3, frameon=False,
                             handlelength=1.0, handletextpad=0.5, columnspacing=1.3, borderaxespad=0.3)
    sizes_legend._legend_box.align = "left"


def grid(fig, rows):
    """The two columns of panels, in `rows` rows (1: a and b alone; 2: the rows of the display item's panels)."""
    height, bottom = fig.mm[1], AB_BOTTOM if rows == 1 else BOTTOM
    return fig.add_gridspec(rows, 2, height_ratios=[1, 0.8][:rows], left=0.105, right=0.985, bottom=bottom / height,
                            top=1 - TOP / height, wspace=0.26, hspace=HSPACE)


def curves_figure(R):
    """a and b: brief_cdb_curves.pdf and its numbers."""
    panels = {"a": {}, "b": {}}
    fig = S.figure(S.TEXT_WIDTH, TOP + ROW + AB_BOTTOM)
    g = grid(fig, 1)
    a, b = fig.add_subplot(g[0, 0]), fig.add_subplot(g[0, 1])
    frame(a)
    frame(b)
    curves(a, b, R, panels)
    for ax, letter, title in ((a, "a", "connectomeDB2025: precision–recall"), (b, "b", "connectomeDB2025: ROC")):
        heading(fig, ax, letter, title, 4.5)
    S.claude_note(fig, 3.0, 1.8)
    S.save(fig, NAME, numbers={**panels["a"], **panels["b"]})


def confidence_panels(R):
    """Fig. fig:one c and d, in the second row under a and b: outputs/figures/panels/confidence.pdf and its numbers by
    the panel letters drawn there (c, Fig. fig:one d, prints none)."""
    panels = {"c": {}, "d": {}}
    fig = S.figure(S.TEXT_WIDTH, H)
    g = grid(fig, 2)
    c, d = fig.add_subplot(g[1, 0]), fig.add_subplot(g[1, 1])
    confidence(c, R)
    calibration(d, R, panels["d"])
    for ax, letter, title in ((c, "c", "connectomeDB2025: confidence by agreement"),
                              (d, "d", "All statements: confidence and accuracy")):
        heading(fig, ax, letter, title, 9.5)  # the legend of the confidence by agreement sits under its title
    S.save(fig, PANEL, panels=panels)


def main():
    S.apply()
    R = json.load(open(paths.OUTPUT_RESULTS / "thresholds.json"))
    curves_figure(R)
    confidence_panels(R)


if __name__ == "__main__":
    main()
