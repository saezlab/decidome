"""Acceptance thresholds and agreement on the test halves: Supplementary Fig. ed:thresholds (ed_thresholds.pdf).

a, b, the share of accepted statements that are true against the share of true statements kept, as the acceptance
threshold on P(supported) rises, on SIGNOR and connectomeDB2025, each model with the optimised prompt: between two
thresholds the curve is interpolated in counts, as random tie-breaking among statements of equal P would give, and an
unanswered statement is wrong at every threshold. Open circles, the decision model at 0.7, 0.8 and 0.9 and GPT-6.1 sol
at 0.99; dots, each model's verdicts (the decision model's at 0.5). c, the verdicts of the decision model and GPT-6.1
sol on the same statements: all, true and false statements of each test half, by whether both are right, both wrong,
or one only.

Draws outputs/results/thresholds.json (analysis/thresholds.py); computes only layout, including where each threshold's
label can go without touching a line or another label.

    python -m figures.thresholds
"""

import matplotlib

matplotlib.use("Agg")  # files only, no window: the PDF keeps its exact size

import json  # noqa: E402

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib import patheffects  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

from analysis.comparison import BENCHMARK, LANGUAGE_MODELS, NAME as MODEL_NAME  # noqa: E402
from analysis.ledger import printed  # noqa: E402
from analysis.thresholds import AGREEMENT, SOL_THRESHOLD, THRESHOLDS  # noqa: E402
from figures import style as S  # noqa: E402
from verifier import paths  # noqa: E402

NAME = "ed_thresholds"
W, H = S.TEXT_WIDTH, 146 + S.NOTE_SPACE  # mm; the note on Claude Opus 5.5 at the foot
MODELS = ("glide",) + LANGUAGE_MODELS
AGREE_COLOR = {"both_right": ("#d6d5d0", S.INK), "both_wrong": (S.MUTED, "white"),
               "only_glide_right": (S.GLIDE, "white"), "only_sol_right": (S.SOL, "white")}
AGREE_LABEL = ["Agree, both correct", "Agree, both wrong", "Disagree, decision model correct",
               "Disagree, GPT-6.1 sol correct"]
HALO = [patheffects.withStroke(linewidth=1.6, foreground="white")]  # keeps a label legible where it meets a line
# candidate directions for a threshold label, in order of preference: below the mark first, then beside it, then above
ANGLES = [-90, -112.5, -67.5, -135, -45, -157.5, -22.5, 180, 0, 157.5, 22.5, 135, 45, 112.5, 67.5, 90]


def shown(numbers, key, value, fmt):
    """The text a figure prints for a ledger value, noted for the sidecar."""
    numbers[key] = printed(value, fmt)
    return numbers[key]


def obstacles(ax):
    """Display points along every line and around every mark of an axes, densified so a box cannot fall between
    them."""
    pts = []
    for line in ax.get_lines():
        xy = ax.transData.transform(np.column_stack(line.get_data()))
        if line.get_linestyle() not in ("None", "none", ""):
            for p0, p1 in zip(xy, xy[1:]):
                k = max(2, int(np.hypot(*(p1 - p0)) / 0.5) + 1)
                pts.extend(p0 + np.linspace(0, 1, k)[:, None] * (p1 - p0))
        if line.get_marker() not in (None, "None", "none", ""):
            r = line.get_markersize() / 2 * ax.figure.dpi / 72
            ring = np.column_stack([np.cos(np.linspace(0, 2 * np.pi, 16)), np.sin(np.linspace(0, 2 * np.pi, 16))])
            for c in xy:
                pts.extend(c + r * ring)
                pts.append(c)
    return np.array(pts)


def place(ax, xy, text, avoid, taken, others):
    """Label a mark beside it (within 3.5 pt) where its digits (padded by 0.4 pt) touch no line or mark and no earlier
    label, stay inside the axes and sit nearer this mark than any other model's dot; failing that, farther out with a
    thin leader line; the least bad spot if none is free. Returns the number of hits of the spot taken."""
    fig = ax.figure
    renderer = fig.canvas.get_renderer()
    inside = ax.get_window_extent(renderer)
    px = fig.dpi / 72  # pixels per point
    at = ax.transData.transform(xy)
    best = None
    for r in (2.5, 3.5, 9.0, 12.0, 15.0, 19.0):
        leader = r > 5
        for angle in ANGLES:
            c, s = np.cos(np.radians(angle)), np.sin(np.radians(angle))
            ha = "left" if c > 0.3 else "right" if c < -0.3 else "center"
            va = "bottom" if s > 0.3 else "top" if s < -0.3 else "center"
            t = ax.annotate(text, xy, xytext=(r * c, r * s), textcoords="offset points", ha=ha, va=va,
                            fontsize=S.TICK, color=S.INK, zorder=7, path_effects=HALO,
                            arrowprops={"arrowstyle": "-", "color": S.INK_2, "linewidth": 0.4, "shrinkA": 0.5,
                                        "shrinkB": 2.4} if leader else None)
            box = t.get_window_extent(renderer)
            box.y0 += 0.21 * S.TICK * px  # the digits stand on the baseline: no descender
            box = box.padded(0.4 * px)
            hits = int(((avoid[:, 0] > box.x0) & (avoid[:, 0] < box.x1) & (avoid[:, 1] > box.y0)
                        & (avoid[:, 1] < box.y1)).sum())
            hits += 1000 * (sum(box.overlaps(o) for o in taken) + (box.x0 < inside.x0 or box.x1 > inside.x1
                                                                  or box.y0 < inside.y0 or box.y1 > inside.y1))
            centre = np.array([(box.x0 + box.x1) / 2, (box.y0 + box.y1) / 2])
            mine = np.hypot(*(centre - at))
            hits += 300 * sum(np.hypot(*(centre - o)) < mine for o in others)
            if best is None or hits < best[0]:
                if best is not None:
                    best[1].remove()
                best = (hits, t, box)
            else:
                t.remove()
            if hits == 0:
                taken.append(box)
                return 0
    taken.append(best[2])
    return best[0]


def precision_panel(ax, bench, acc, legend):
    """a, b: precision of the accepted statements against the share of true statements kept."""
    S.style(ax)
    ax.set_xlim(0, 1)
    ax.set_ylim(0.5, 1.005)
    ax.set_xticks(np.linspace(0, 1, 6))
    ax.set_yticks(np.linspace(0.5, 1, 6))
    ax.set_xlabel("True statements kept (recall)")
    ax.set_ylabel("Accepted that are true (precision)")
    marks, others = [], []  # the decision model's thresholds; the other models' verdicts and GPT-6.1 sol at 0.99
    for m in MODELS:
        r, color, glide = acc[m], S.MODEL[m], m == "glide"
        ax.plot(r["curve"]["recall"], r["curve"]["precision"], color=color, linewidth=1.2 if glide else 0.9,
                zorder=4 if glide else 3, solid_joinstyle="round")
        if glide:
            for t in THRESHOLDS:
                c = r["thresholds"][str(t)]
                S.dot(ax, c["true_kept"], c["precision"], color, filled=t == 0.5, size=3.6 if t != 0.5 else 4.0, z=6)
                marks.append((t, c["true_kept"], c["precision"]))
        else:
            v = r["verdict"]
            S.dot(ax, v["true_kept"], v["precision"], color)
            others.append((v["true_kept"], v["precision"]))
        if m == "gpt-6.1-sol":
            c = r["thresholds"][str(SOL_THRESHOLD)]
            S.dot(ax, c["true_kept"], c["precision"], color, filled=False, size=3.6, z=6)
            others.append((c["true_kept"], c["precision"]))
    taken = []
    if legend:
        handles = [Line2D([], [], color=S.MODEL[m], linewidth=1.2 if m == "glide" else 0.9,
                          label=MODEL_NAME[m] + (S.CLAUDE_MARK if m == "claude-opus-5-5" else "")) for m in MODELS]
        handles += [Line2D([], [], marker="o", markersize=4.0, color=S.MUTED, markeredgecolor="white",
                           markeredgewidth=0.6, linestyle="none", label="each model's verdict"),
                    Line2D([], [], marker="o", markersize=3.6, color=S.GLIDE, markerfacecolor="white",
                           markeredgewidth=0.9, linestyle="none", label="Decision model at P ≥ 0.7–0.9"),
                    Line2D([], [], marker="o", markersize=3.6, color=S.SOL, markerfacecolor="white",
                           markeredgewidth=0.9, linestyle="none", label=f"GPT-6.1 sol at P ≥ {SOL_THRESHOLD}")]
        leg = ax.legend(handles=handles, loc="lower left", bbox_to_anchor=(0.26, 0.0), frameon=False, handlelength=1.4,
                        borderaxespad=0.3, labelspacing=0.3)
        taken.append(leg.get_window_extent(ax.figure.canvas.get_renderer()))
    avoid = obstacles(ax)
    for t, x, y in marks:
        hits = place(ax, (x, y), f"{t:.1f}", avoid, taken, [ax.transData.transform(o) for o in others])
        if hits:
            print(f"note: {bench} panel, threshold label {t:.1f} crosses a line ({hits} line points under it); it is "
                  "drawn with a white halo, as in the paper's figure")


def agreement(ax, parts, numbers):
    """c: per benchmark, three bars (all, true and false statements): the share of statements by the two verdicts."""
    y, ticks, labels = 0.0, [], []
    for bench, title in BENCHMARK.items():
        ax.text(0, y - 0.1, title, ha="left", va="bottom", fontsize=S.TICK, color=S.INK, fontweight="bold")
        y += 0.5
        for part, label in (("all", "All"), ("true", "True"), ("false", "False")):
            row = parts[bench]["parts"][part]
            left = 0.0
            for c in AGREEMENT:
                share = 100 * row[c] / row["n"]
                color, ink = AGREE_COLOR[c]
                ax.barh(y, share, left=left, height=0.7, color=color, edgecolor="white", linewidth=0.6, zorder=2)
                if share >= 5:  # smaller segments have no room for a label
                    text = shown(numbers, f"confidence.{bench}.both.optimized.agreement.{part}.{c}.share",
                                 row[c] / row["n"], "pct0")
                    ax.text(left + share / 2, y, f"{text}%", ha="center", va="center", fontsize=S.TICK, color=ink,
                            zorder=3)
                left += share
            n = shown(numbers, f"confidence.{bench}.both.optimized.agreement.{part}.n", row["n"], "int")
            ticks.append(y), labels.append(f"{label} ({n})")
            y += 1.0
        y += 0.55
    ax.set_ylim(y - 1.0, -0.75)
    ax.set_yticks(ticks, labels, fontsize=S.TICK)
    ax.tick_params(axis="y", length=0)
    ax.set_xlim(0, 100)
    ax.set_xticks(range(0, 101, 20))
    ax.set_xlabel("Statements (%)")
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    handles = [plt.Rectangle((0, 0), 1, 1, color=AGREE_COLOR[c][0]) for c in AGREEMENT]
    ax.legend(handles, AGREE_LABEL, loc="lower left", bbox_to_anchor=(0.0, 1.0), ncol=2, frameon=False,
              handlelength=1.0, handleheight=0.8, columnspacing=1.2, borderaxespad=0)


def main():
    S.apply()
    R = json.load(open(paths.OUTPUT_RESULTS / "thresholds.json"))
    numbers = {}
    fig = S.figure(W, H)
    left_x, right_x, pw = 13.5, 95.5, 63  # panel columns (mm)
    top_y, top_h, bot_y, bot_h = 83 + S.NOTE_SPACE, 55, 11 + S.NOTE_SPACE, 46
    for i, (bench, title) in enumerate(BENCHMARK.items()):
        ax = S.axes(fig, (left_x, right_x)[i], top_y, pw, top_h)
        precision_panel(ax, bench, R["acceptance"][bench], legend=i == 0)
        S.heading(fig, (left_x, right_x)[i] - 12, top_y + top_h + 4, "ab"[i], f"{title}: precision of accepted "
                  "statements", gap=3.2, letter_align="left")
    agreement(S.axes(fig, left_x + 4.5, bot_y, right_x + pw - left_x - 4.5, 38), R["agreement"], numbers)
    S.heading(fig, left_x - 12, bot_y + bot_h + 4, "c", "Both benchmarks: decision model against GPT-6.1 sol", gap=3.2,
              letter_align="left")
    S.claude_note(fig, left_x - 12, 1.8)
    S.save(fig, NAME, numbers=numbers)


if __name__ == "__main__":
    main()
