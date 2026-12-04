"""Verifying statements against their papers: Supplementary Fig. fig:approach (method.pdf). a, the task: a statement
and its paper, the prompt, the decision model, P(supported) against a threshold, and the benchmark label; b, the three
prompts, each adding to the last (the plain question, the guideline prompt's curation rules, the optimised prompt's
passages and fixes); c, the self-improvement loop (errors on the training set, a fix written by the agent, accuracy on
the validation set, kept if better).

Drawn, not computed: it prints no number. It keeps its own colours (figures/style.py, APPROACH_*): the plain question
grey, the rules blue, the fixes and the loop orange; right and wrong green and red; the threshold a black handle.

    python -m figures.approach
"""

import matplotlib

matplotlib.use("Agg")  # files only, no window: the PDF keeps its exact size

from matplotlib.patches import Circle, Rectangle  # noqa: E402

from figures import style as S  # noqa: E402

NAME = "method"
W, H = S.TEXT_WIDTH, 72  # mm
PLAIN, GUIDE, FIX, GOOD = S.APPROACH_PLAIN, S.APPROACH_GUIDE, S.APPROACH_FIX, S.APPROACH_GOOD
HEAD = {"plain": S.INK_2, "guideline": GUIDE, "optimised": FIX}  # the prompts' names in b
HEAD_Y = 4.6              # baseline of the panel letters and titles
XB, XC = 46.0, 122.0      # brackets (and letters) of panels b and c
BR_TOP = 7.6              # top of the b and c brackets
BTICK, BR_OFF = 1.0, 1.5  # bracket tick length; bracket distance from the box it closes
NAME_Y = 11.6             # row of the prompts' names in b and of the label above the agent in c
CARD_TOP = 14.2           # top of the cards in b and of the agent's box in c
PAD = 1.3                 # inside a card, around and between its parts
ROWS = [("input", 7.6), ("question", 9.8), ("rules", 16.2), ("fixes", 16.2)]  # the parts of a prompt, top down
YB = CARD_TOP + sum(h for _, h in ROWS) + PAD * (len(ROWS) + 1)  # shared bottom of panels a-c


def bracket(ax, x, y0, y1, d, tick=BTICK):
    """A square bracket at x from y0 to y1; d=-1 opens left (closes a box on its right), d=1 opens right."""
    ax.plot([x + d * tick, x, x, x + d * tick], [y0, y0, y1, y1], color=S.MUTED, linewidth=0.6,
            solid_joinstyle="miter", solid_capstyle="butt", zorder=1)


def link(ax, x0, x1, y):
    ax.plot([x0, x1], [y, y], color=S.MUTED, linewidth=0.6, solid_capstyle="butt", zorder=1)


def panel_a(ax):
    S.schematic_heading(ax, 0.4, HEAD_Y, "a", "Verifying a statement")
    cx = 22.0  # the column prompt -> decision model -> P -> benchmark label
    ny, nr = 15.6, 4.4
    S.node(ax, 6.6, ny, "PIM1", r=nr)
    S.node(ax, 28.4, ny, "SKP2", r=nr)
    S.arrow(ax, (6.6 + nr + 0.3, ny), (28.4 - nr - 0.3, ny), color=S.INK_2, lw=0.9)
    S.text(ax, 17.5, ny - nr - 1.7, "phosphorylates", color=S.INK_2, style="italic")
    S.page(ax, 35.6, 9.6, w=8.6, h=11.4)
    S.text(ax, 17.5, 24.4, "statement", color=S.INK_2)
    S.text(ax, 39.9, 24.4, "paper", color=S.INK_2)
    pw, py, ph = 16, 29.4, 4.8  # the prompt that carries statement and paper; panel b expands it
    S.arrow(ax, (17.5, 26.0), (cx - 3.6, py - 0.2))
    S.arrow(ax, (39.9, 26.0), (cx + 3.6, py - 0.2))
    S.rounded_box(ax, cx - pw / 2, py, pw, ph, face="white", edge=S.INK_2, lw=0.6, r=1.0)
    S.text(ax, cx, py + ph / 2, "prompt", size=S.LABEL, color=S.INK_2, room=pw - 1)
    xbr = cx + pw / 2 + BR_OFF
    bracket(ax, xbr, py, py + ph, -1)
    link(ax, xbr, XB, py + ph / 2)
    gy, gh = py + ph + 3.6, 8.4
    S.arrow(ax, (cx, py + ph + 0.3), (cx, gy - 0.2))
    S.decision_model_box(ax, cx - 12.5, gy, w=25, h=gh)
    by = gy + gh + 5.2
    S.arrow(ax, (cx - 5.0, gy + gh + 0.3), (cx - 5.0, by - 0.2))  # left of the threshold, which sits at the middle
    S.probability_bar(ax, cx - 15, by, 30, 0.9)
    S.text(ax, cx, by + 4.9, "P(supported)", size=S.LABEL, weight="bold")
    S.threshold_handle(ax, cx, by, 2.4)
    S.text(ax, cx + 1.5, by - 2.0, "threshold", ha="left", room=15 - 1.5)
    ky, kx0, kx1 = YB - 8.4, 1.0, 43.6  # the label the verdict is compared with, and where the benchmarks come from
    km = ky + (YB - ky) / 2
    S.rounded_box(ax, kx0, ky, kx1 - kx0, YB - ky, face="#fbf3e9", edge=FIX, r=1.4)
    S.check(ax, kx0 + 3.8, km + 0.1)
    kc = (kx0 + 7.0 + kx1) / 2
    S.text(ax, kc, km - 1.7, "benchmark label", size=S.LABEL, color=S.INK, room=kx1 - kx0 - 8)
    S.text(ax, kc, km + 1.9, "SIGNOR, connectomeDB2025", color=S.INK_2, room=kx1 - kx0 - 8)
    S.arrow(ax, (cx, ky - 0.2), (cx, by + 6.9), color=FIX, ls=(0, (2, 1.4)), head=False)


def blocks(ax, x, y, s=2.8, gap=0.4):
    """The 'fix' icon: three building blocks, the new one filled; (x, y) is the top-left corner."""
    for dx, dy in ((0, 0), (s + gap, 0), (0, s + gap)):
        ax.add_patch(Rectangle((x + dx, y + dy), s, s, facecolor=FIX if (dx, dy) == (s + gap, 0) else "white",
                               edgecolor=FIX, linewidth=0.7, zorder=4))


def part(ax, x, y, w, h, kind, labelled=True):
    """One part of a prompt, as a tinted block with an icon, a name and a short note; a repeated part
    (labelled=False) keeps only its block and colour."""
    color, name, note = {"question": (PLAIN, "question", "supported?"),
                         "rules": (GUIDE, "curation\nrules", "one sentence\nper rule"),
                         "fixes": (FIX, "fixes from\nerrors", "e.g. reading\nof binding")}[kind]
    S.rounded_box(ax, x, y, w, h, face=S.APPROACH_TINT[color], edge=color, lw=0.7, r=1.0, z=2)
    if not labelled:
        return
    ix, tx, ym = x + 3.2, x + 6.4, y + h / 2  # icon centre, text left, middle
    if kind == "question":
        ax.add_patch(Circle((ix, ym), 2.0, facecolor="white", edgecolor=PLAIN, linewidth=0.7, zorder=3))
        S.text(ax, ix, ym + 0.1, "?", size=S.LABEL, weight="bold", color=S.INK_2, zorder=4)
        S.text(ax, tx, ym - 1.7, name, size=S.LABEL, weight="bold", ha="left", room=x + w - tx - 0.5)
        S.text(ax, tx, ym + 1.9, note, ha="left", color=S.INK_2, room=x + w - tx - 0.5)
        return
    top = y + 1.6
    if kind == "rules":
        for k in range(4):
            yy = top + 0.7 + k * 1.6
            ax.add_patch(Circle((x + 1.9, yy), 0.45, facecolor=GUIDE, edgecolor="none", zorder=4))
            ax.plot([x + 2.9, x + 5.2], [yy, yy], color=GUIDE, linewidth=0.7, zorder=4, solid_capstyle="round")
    else:
        blocks(ax, x + 1.3, top + 0.2, s=1.8, gap=0.35)
    S.text(ax, tx, top, name, size=S.LABEL, weight="bold", ha="left", va="top", room=x + w - tx - 0.5)
    S.text(ax, x + 1.4, y + h - 1.4, note, ha="left", va="bottom", color=S.INK_2, room=w - 2)


def panel_b(ax):
    """Three versions of the prompt, side by side; each keeps the parts of the one before and adds one."""
    S.schematic_heading(ax, XB, HEAD_Y, "b", "Three prompts, each adding to the last")
    w, gap = 22.2, 2.1
    x0 = XB + BTICK + 1.3
    xs = [x0 + i * (w + gap) for i in range(3)]
    names = ["plain", "guideline", "optimised"]
    rows, y = [], CARD_TOP + PAD
    for kind, h in ROWS:
        rows.append((kind, y, h))
        y += h + PAD
    for i, name in enumerate(names):
        cxm = xs[i] + w / 2
        S.text(ax, cxm, NAME_Y, name, size=S.LABEL, weight="bold", color=HEAD[name], room=w)
        if i:  # each version builds on the one before
            xa = xs[i - 1] + w / 2 + S.text_width(names[i - 1], S.LABEL, "bold") / 2 + 0.9
            xb = cxm - S.text_width(name, S.LABEL, "bold") / 2 - 0.9
            S.arrow(ax, (xa, NAME_Y), (xb, NAME_Y), lw=0.7)
            S.text(ax, (xa + xb) / 2, NAME_Y - 2.9, "+ rules" if i == 1 else "+ passages, fixes", color=HEAD[name])
        last = rows[i + 1]
        S.rounded_box(ax, xs[i], CARD_TOP, w, last[1] + last[2] + PAD - CARD_TOP, face="white", edge=S.LINE, lw=0.6,
                      r=1.4, z=1)
        for k, (kind, y, h) in enumerate(rows[: i + 2]):
            first = k == i + 1 or i == 0  # text only where a part first appears
            if kind == "input" and i == 2:  # the optimised prompt reads MedCPT passages instead of the whole paper
                bx, tx = xs[i] + PAD, xs[i] + PAD + 5.7
                S.rounded_box(ax, bx, y, w - 2 * PAD, h, face=S.PAPER, edge=FIX, lw=0.7, r=0.8, z=2)
                S.passages_page(ax, bx + 1.1, y + h / 2 - 2.7)
                S.text(ax, tx, y + h / 2 - 1.6, "passages", size=S.LABEL, weight="bold", ha="left",
                       room=bx + w - 2 * PAD - tx - 0.8)
                S.text(ax, tx, y + h / 2 + 1.8, "by MedCPT", ha="left", color=S.INK_2, room=bx + w - 2 * PAD - tx - 0.8)
            elif kind == "input":
                S.rounded_box(ax, xs[i] + PAD, y, w - 2 * PAD, h, face=S.PAPER, edge=S.LINE, lw=0.5, r=0.8, z=2)
                if first:
                    S.text(ax, cxm, y + h / 2, "statement\n+ paper", color=S.INK_2, room=w - 2 * PAD - 1)
            else:
                part(ax, xs[i] + PAD, y, w - 2 * PAD, h, kind, labelled=first)
    bracket(ax, XB, BR_TOP, YB, 1)  # joined to the prompt in a
    _, yf0, hf = rows[-1]  # the fixes, bracketed and joined to panel c, which is how they are found
    xf = xs[-1] + w + BR_OFF
    bracket(ax, xf, yf0, yf0 + hf, -1)
    link(ax, xf, XC, yf0 + hf / 2)
    bracket(ax, XC, BR_TOP, YB, 1)


def panel_c(ax):
    """The loop, clockwise: errors (lower left) -> agent writes a fix (top) -> accuracy measured (lower right) ->
    back."""
    S.schematic_heading(ax, XC, HEAD_Y, "c", "Self-improvement")
    bw, bh = 13.0, 10.6
    cx, rx = 142.2, 12.0                  # horizontal centre and half spread of the two lower boxes
    agent = (cx, CARD_TOP + bh / 2)
    yl = YB - 6.4 - 1.4 - bh / 2          # lower boxes, so that their two-line labels end at YB
    err, test = (cx - rx, yl), (cx + rx, yl)
    S.arrow(ax, (err[0] - 1.0, err[1] - bh / 2 - 0.4), (agent[0] - bw / 2 - 0.4, agent[1] + 1.5), rad=-0.3, lw=0.9)
    S.arrow(ax, (agent[0] + bw / 2 + 0.4, agent[1] + 1.5), (test[0] + 1.0, test[1] - bh / 2 - 0.4), rad=-0.3, lw=0.9)
    S.arrow(ax, (test[0] - bw / 2 - 0.4, test[1] + 2.6), (err[0] + bw / 2 + 0.4, err[1] + 2.6), rad=-0.3, color=GOOD,
            lw=1.1)
    S.rounded_box(ax, err[0] - bw / 2, err[1] - bh / 2, bw, bh, face="white", edge=S.LINE)  # errors: crossed lines
    for k in range(3):
        yy = err[1] - 2.8 + k * 2.8
        S.cross(ax, err[0] - 3.7, yy, s=0.8, lw=0.8)
        ax.plot([err[0] - 1.7, err[0] + 4.5], [yy, yy], color=S.LINE, linewidth=0.7)
    S.text(ax, err[0], err[1] + bh / 2 + 1.4, "errors on\ntraining set", color=S.INK_2, va="top",
           room=2 * (err[0] - XC - 0.5))
    S.rounded_box(ax, agent[0] - bw / 2, agent[1] - bh / 2, bw, bh, face=S.APPROACH_TINT[FIX], edge=FIX, lw=0.8)
    blocks(ax, agent[0] - 3.4, agent[1] - 3.4, s=3.2, gap=0.4)
    S.text(ax, agent[0], NAME_Y, "agent writes a fix", size=S.LABEL, color=S.INK_2, room=2 * (W - agent[0]))
    S.rounded_box(ax, test[0] - bw / 2, test[1] - bh / 2, bw, bh, face="white", edge=S.LINE)  # a gain right of zero
    tx, ty = test
    ax.plot([tx - 4.6, tx - 4.6], [ty - 3.6, ty + 3.6], color=S.MUTED, linewidth=0.6)
    ax.plot([tx - 2.0, tx + 4.4], [ty, ty], color=GOOD, linewidth=1.1)
    ax.add_patch(Circle((tx + 1.2, ty), 0.95, facecolor=GOOD, edgecolor="none", zorder=5))
    S.text(ax, test[0], test[1] + bh / 2 + 1.4, "accuracy on\nvalidation set", color=S.INK_2, va="top",
           room=2 * (W - test[0]))
    S.text(ax, cx, yl - 1.2, "keep if\nbetter", size=S.LABEL, color=GOOD, weight="bold", room=2 * rx - bw - 1)


def main():
    S.apply()
    fig = S.figure(W, H)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W)
    ax.set_ylim(H, 0)  # y down, in mm
    ax.set_aspect("equal")
    ax.axis("off")
    panel_a(ax)
    panel_b(ax)
    panel_c(ax)
    assert YB <= H - 0.5, f"the panels end at {YB:.1f} mm, below the figure ({H} mm)"
    S.save(fig, NAME, numbers={})
    for warning in S.WARN:
        print("WARNING", warning)


if __name__ == "__main__":
    main()
