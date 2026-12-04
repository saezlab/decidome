"""The two benchmarks and their sets: Supplementary Fig. ed:benchmarks (benchmarks.pdf).

a, connectomeDB2025: the curators' decisions become the statements; statements per set, by decision; b, SIGNOR: the
curated relations left after each step of the pipeline, and what the last two steps did not keep, by reason (amber,
relations flagged as unsupported by their paper), with the two sets of statements no model wrote; c, SIGNOR's decoys
by kind in each set.

Draws outputs/results/benchmarks.json (analysis/benchmarks.py) and the ProClaim-eval count of errors.json; computes only
layout.

    python -m figures.benchmarks
"""

import matplotlib

matplotlib.use("Agg")  # files only, no window: the PDF keeps its exact size

import json  # noqa: E402

from matplotlib.patches import Circle, Rectangle  # noqa: E402

from analysis.ledger import printed  # noqa: E402
from figures import style as S  # noqa: E402
from verifier import paths  # noqa: E402

NAME = "benchmarks"
W, H = S.TEXT_WIDTH, 118  # mm
SETS = [("training_set", "training set"), ("validation_set", "validation set"), ("test_half", "test half")]
STEP_W = [27, 24, 24, 27, 32]
KINDS = ["contrasted protein", "wrong effect", "wrong actor", "skipped step", "reversed step", "wrong mechanism",
         "alias confusion"]
CDB_KINDS = [("positive", "accepted (true statements)", S.TRUE, "white"),
             ("no_support", "rejected: no primary support (false)", S.FALSE, S.INK),
             ("not_lr_pair", "rejected: not a ligand–receptor pair (false)", S.FALSE_2, S.INK)]
P = "benchmark.signor.construction"


def shown(numbers, key, value, fmt="int"):
    """The text a figure prints for a ledger value, noted for the sidecar."""
    numbers[key] = printed(value, fmt)
    return numbers[key]


def flowbox(ax, x, y, w, h, head, body, edge=S.LINE, lw=0.6):
    S.rounded_box(ax, x, y, w, h, edge=edge, lw=lw)
    S.text(ax, x + w / 2, y + 3.1, head, size=S.LABEL, weight="bold", room=w - 1.5)
    S.text(ax, x + w / 2, y + 5.2 + (h - 6.0) / 2, body, color=S.INK_2, room=w - 1.5)


def dot(ax, x, y, flagged):
    ax.add_patch(Circle((x, y), 0.75, facecolor=S.EXCLUDED if flagged else S.FALSE, edgecolor="none", zorder=3))


def half_bracket(ax, x, y0, y1, label):
    """A bracket at x that opens right, with its label on the left: the two sets of the training half."""
    ax.plot([x + 1, x, x, x + 1], [y0, y0, y1, y1], color=S.MUTED, lw=0.6, solid_capstyle="butt")
    S.text(ax, x - 1.2, (y0 + y1) / 2, label, color=S.INK_2, ha="right")


def half_bracket_top(ax, x0, x1, y, label):
    """A bracket over two column headers, with its label above."""
    ax.plot([x0, x0, x1, x1], [y + 1, y, y, y + 1], color=S.MUTED, lw=0.6, solid_capstyle="butt")
    S.text(ax, (x0 + x1) / 2, y - 1.6, label, color=S.INK_2)


def panel_a(ax, cdb, numbers):
    S.schematic_heading(ax, 2, 4.6, "a", "connectomeDB2025: the curators' decisions are the statements")
    flowbox(ax, 4, 9.5, 29, 18, "connectomeDB2025",
            "ligand–receptor\ninteractions, each\nchecked against its\npaper by a curator")
    flowbox(ax, 39, 8.5, 29, 9, "accepted interaction", "true statement")
    flowbox(ax, 39, 20.5, 29, 9, "rejected interaction", "false statement")
    S.arrow(ax, (33, 18.5), (39, 13))
    S.arrow(ax, (33, 18.5), (39, 25))
    x0, bh = 106, 4.4
    scale = 44 / sum(cdb["test_half"].values())
    ys = [12, 19, 26]
    half_bracket(ax, 80.3, ys[0] - 2.6, ys[1] + 2.6, "training\nhalf")
    for y, (key, name) in zip(ys, SETS):
        c = cdb[key]
        S.text(ax, x0 - 1.5, y, f"{name} ({shown(numbers, f'benchmark.cdb.{key}.statements', sum(c.values()))})",
               ha="right", room=24.5)
        left = x0
        for kind, _, col, ink in CDB_KINDS:
            w = c[kind] * scale
            ax.add_patch(Rectangle((left, y - bh / 2), w, bh, facecolor=col, edgecolor="white", linewidth=0.8))
            n = shown(numbers, f"benchmark.cdb.{key}.{kind}", c[kind])
            if w > 6:
                S.text(ax, left + w / 2, y, n, color=ink)
            else:
                S.text(ax, left + w + 0.8, y, n, ha="left")
            left += w
    for i, (_, lab, col, _) in enumerate(CDB_KINDS):
        y = 32.6 + 3.4 * i
        ax.add_patch(Rectangle((x0, y - 1.1), 3.2, 2.2, facecolor=col, edgecolor=S.LINE if col == S.FALSE_2 else "none",
                               linewidth=0.5))
        S.text(ax, x0 + 4.4, y, lab, color=S.INK_2, ha="left", room=W - x0 - 4.4)


def drop_list(ax, x, y, x1, title, items):
    """What a step did not keep: a title and one line per reason, the count right-aligned at x1."""
    S.text(ax, x, y, title, ha="left", weight="bold")
    for i, (lab, n, flagged) in enumerate(items):
        yy = y + 3.5 + 3.3 * i
        dot(ax, x + 0.9, yy, flagged)
        S.text(ax, x + 2.8, yy, lab, ha="left", color=S.INK_2)
        S.text(ax, x1, yy, n, ha="right")


def panel_b(ax, c, n_excluded, n_proclaim, numbers, y0=47.6):
    S.schematic_heading(ax, 2, y0, "b", "SIGNOR: language models check the curated relations and write the false "
                                        "statements")
    funnel = c["funnel"]
    steps = [(shown(numbers, f"{P}.relations", funnel[0]["relations"]),
              "curated relations\nof human proteins,\neach with one paper"),
             (shown(numbers, f"{P}.primary.relations", funnel[-1]["relations"]),
              "in primary\nresearch papers\nin Europe PMC"),
             (shown(numbers, f"{P}.checked", c["checked"]), "examined in\nrank order"),
             (shown(numbers, f"{P}.passed", c["passed"]), "passed the\nevidence check\n(Claude Sonnet 5.5)"),
             (shown(numbers, f"{P}.with_decoy", sum(c["with_decoy"].values())),
              "with a decoy written by\nClaude Opus 5.5, reviewed\nby Gemini 4 Argon")]
    not_passed = [("evidence not found", "evidence_not_found", True),
                  ("a protein not named", "protein_not_named", True), ("conflict with the text", "conflict", True),
                  ("too few other proteins", "too_few_proteins", False)]
    not_passed = [(lab, shown(numbers, f"{P}.not_passed.{k}", c["not_passed"][k]), flag) for lab, k, flag in not_passed]
    not_kept = [("flagged by the writer", "flagged", True), ("declined by the writer", "refused", False),
                ("no valid decoy", "no false statement", False), ("pair also in training", "pair_in_training", False)]
    not_kept = [(lab, shown(numbers, f"{P}.left_out.{k.replace(' ', '_')}", c["left_out"][k]), flag)
                for lab, k, flag in not_kept]
    top, h, gap = y0 + 4.4, 15, 5
    x, mids = 4, []
    for i, ((head, body), w) in enumerate(zip(steps, STEP_W)):
        flowbox(ax, x, top, w, h, head, body)
        if i < len(steps) - 1:
            S.arrow(ax, (x + w + 0.6, top + h / 2), (x + w + gap - 0.6, top + h / 2))
            mids.append(x + w + gap / 2)
        x += w + gap
    ly = top + h + 5.5  # the two lists hang from the steps that dropped relations
    lost = shown(numbers, f"{P}.not_passed", sum(c["not_passed"].values()))
    left_out = shown(numbers, f"{P}.left_out", sum(c["left_out"].values()))
    for mid, lx, x1, title, items in ((mids[2], 80, 117, f"not passed: {lost}", not_passed),
                                      (mids[3], 124, 158, f"not kept: {left_out}", not_kept)):
        ax.plot([mid, mid], [top + h / 2, ly - 3.2], color=S.MUTED, lw=0.8, solid_capstyle="butt", zorder=0)
        ax.plot([mid, lx + 6], [ly - 3.2, ly - 3.2], color=S.MUTED, lw=0.8, solid_capstyle="butt", zorder=0)
        S.arrow(ax, (lx + 6, ly - 3.2), (lx + 6, ly - 1.6))
        drop_list(ax, lx, ly, x1, title, items)
    ky = ly + 18.2
    dot(ax, 80.9, ky, True)
    S.text(ax, 82.8, ky, "flagged as unsupported by the paper", ha="left", color=S.INK_2)
    by = ky + 7.2
    S.text(ax, 80, by - 2.6, "Also tested: statements that no model wrote", ha="left", weight="bold")
    flowbox(ax, 80, by, 37, 11, f"{shown(numbers, 'benchmark.excluded.all', n_excluded)} flagged relations",
            "outside the test papers", edge=S.EXCLUDED, lw=0.9)
    flowbox(ax, 121, by, 37, 11, "ProClaim-eval",
            f"{shown(numbers, 'errors.proclaim.glide.optimized.right.all.n', n_proclaim)} statements checked by hand")
    return ly, by + 11


def panel_c(ax, signor, y0, numbers):
    S.schematic_heading(ax, 2, y0, "c", "SIGNOR: decoys by kind")
    label_x, col0, pitch, scale = 27, 28.5, 17.0, 9.5 / 0.40  # mm per unit share: 40% of a set is 9.5 mm
    for j, (key, name) in enumerate(SETS):
        n = sum(signor[key].get(k, 0) for k in KINDS)
        x = col0 + j * pitch
        S.text(ax, x, y0 + 9.6, name, ha="left", room=pitch - 0.6)
        S.text(ax, x, y0 + 12.6, f"{n} decoys", ha="left", color=S.INK_2)
        for i, kind in enumerate(KINDS):
            y = y0 + 17.6 + 3.7 * i
            w = signor[key][kind] / n * scale
            ax.add_patch(Rectangle((x, y - 1.1), w, 2.2, facecolor=S.FALSE, edgecolor="none"))
            S.text(ax, x + w + 0.8, y, shown(numbers, f"benchmark.signor.{key}.{kind.replace(' ', '_')}",
                                               signor[key][kind]), ha="left")
    for i, kind in enumerate(KINDS):
        S.text(ax, label_x, y0 + 17.6 + 3.7 * i, kind, ha="right", room=label_x - 2)
    half_bracket_top(ax, col0, col0 + 2 * pitch - 2.5, y0 + 6.4, "training half")
    return y0 + 17.6 + 3.7 * (len(KINDS) - 1) + 2


def main():
    S.apply()
    b = json.load(open(paths.OUTPUT_RESULTS / "benchmarks.json"))
    e = json.load(open(paths.OUTPUT_RESULTS / "errors.json"))
    n_excluded = sum(n for g, n in b["excluded"].items() if g != "control")
    numbers = {}
    fig = S.figure(W, H)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W)
    ax.set_ylim(H, 0)  # y down, in mm
    ax.set_aspect("equal")
    ax.axis("off")
    panel_a(ax, b["sets"]["cdb"], numbers)
    ly, bottom_b = panel_b(ax, b["construction"], n_excluded, e["proclaim"]["subsets"]["all"], numbers)
    bottom_c = panel_c(ax, b["sets"]["signor"], ly + 3.0, numbers)
    assert max(bottom_b, bottom_c) <= H - 0.5, f"the panels end at {max(bottom_b, bottom_c):.1f} mm, below {H} mm"
    S.save(fig, NAME, numbers=numbers, dpi=300)
    for warning in S.WARN:
        print("WARNING", warning)


if __name__ == "__main__":
    main()
