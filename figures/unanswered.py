"""Test statements left unanswered, by model and prompt: Supplementary Fig. ed:unanswered (unanswered.pdf).

a, SIGNOR; b, connectomeDB2025: for the plain question and the optimised prompt (on connectomeDB2025 the guideline
prompt on MedCPT passages), the share of the test half each model left without a usable verdict, with the count.
GLM-5.3 ran only the optimised prompt. Unanswered statements count as wrong in every comparison.

Draws outputs/results/comparison.json (analysis/comparison.py); computes only layout.

    python -m figures.unanswered
"""

import matplotlib

matplotlib.use("Agg")  # files only, no window: the PDF keeps its exact size

import json  # noqa: E402

from analysis.comparison import BENCHMARK, MODEL, NAME as MODEL_NAME  # noqa: E402
from analysis.ledger import printed  # noqa: E402
from figures import style as S  # noqa: E402
from verifier import answers, paths  # noqa: E402

NAME = "unanswered"
W, H = S.TEXT_WIDTH, 62  # mm
MODELS = ("glide", "claude-opus-5-5", "gpt-6.1-sol", "glm-5.3")
PROMPTS = [("plain", "Plain question"), ("optimized", "Optimised prompt")]


def shown(numbers, key, value, fmt):
    """The text a figure prints for a ledger value, noted for the sidecar."""
    numbers[key] = printed(value, fmt)
    return numbers[key]


def main():
    S.apply()
    u = json.load(open(paths.OUTPUT_RESULTS / "comparison.json"))["unanswered"]
    numbers = {}
    ys, y = [], 0.0
    for _ in MODELS:
        ys.append((y, y + 1))
        y += 2.6
    fig = S.figure(W, H)
    for k, (bench, x0) in enumerate(zip(BENCHMARK, (50, 106))):
        ax = S.axes(fig, x0, 11, 40, 42)
        S.style(ax, "x")
        ax.set_xlim(0, 50)
        ax.set_xticks([0, 25, 50])
        ax.set_xlabel("Unanswered (% of statements)")
        ax.set_ylim(ys[-1][1] + 0.6, -0.6)
        ax.tick_params(axis="y", length=0)
        ticks, labels = [], []
        for model, rows in zip(MODELS, ys):
            for yy, (prompt, plabel) in zip(rows, PROMPTS):
                ticks.append(yy)
                labels.append(plabel)
                method = "plain" if prompt == "plain" else answers.optimized(bench)
                row = u[bench][model].get(method)
                if row is None:
                    ax.text(0.8, yy, "not run", va="center", fontsize=S.TICK, color=S.MUTED, style="italic")
                    continue
                share = row["unanswered"] / row["n"]
                ax.barh(yy, 100 * share, height=0.72, color=S.MODEL[model], edgecolor="white", linewidth=0.6, zorder=2)
                key = f"models.{bench}.{MODEL[model]}.{prompt}"
                count = shown(numbers, f"{key}.unanswered", row["unanswered"], "int")
                text = f"{count} ({shown(numbers, f'{key}.unanswered_share', share, 'pct1')}%)" if row["unanswered"] \
                    else count
                ax.text(100 * share + 0.8, yy, text, va="center", fontsize=S.TICK, color=S.INK)
        ax.set_yticks(ticks, labels if k == 0 else [""] * len(ticks))
        n = shown(numbers, f"models.{bench}.glide.optimized.n", u[bench]["glide"][answers.optimized(bench)]["n"],
                  "int")
        S.heading(fig, x0 - (44 if k == 0 else 4), 57, "ab"[k], f"{BENCHMARK[bench]} ({n} statements)")
        if k == 0:
            for model, (y0, y1) in zip(MODELS, ys):
                ax.text(-0.62, (y0 + y1) / 2, MODEL_NAME[model], transform=ax.get_yaxis_transform(), ha="right",
                        va="center", fontsize=S.TICK, fontweight="bold", color=S.INK)
    S.save(fig, NAME, numbers=numbers)


if __name__ == "__main__":
    main()
