"""The graphical abstract: the paper in one row, read left to right. Databases give statements with their papers; the
decision model, helped by curation rules, full text and fixes from its errors, returns P(supported) for each; a
threshold rejects some; what is left is verified knowledge, in which curated links are kept, new ones added and
unsupported ones removed. Three tiles under the row name what was measured, without numbers.

Drawn, not computed: it prints no number. Colours by meaning (figures/style.py): the decision model blue; statements
not yet checked white; curated links dark grey; accepted and new green; rejected and removed red, always with a cross.

    python -m figures.graphical_abstract
"""

import matplotlib

matplotlib.use("Agg")  # files only, no window: the PDF keeps its exact size

import math  # noqa: E402

from matplotlib.patches import Circle, Ellipse, FancyArrowPatch, Polygon, Rectangle  # noqa: E402

from figures import style as S  # noqa: E402

NAME = "graphical_abstract"
W, H = S.TEXT_WIDTH, 67  # mm
MODEL, CURATED, NEW, GONE = S.GLIDE, S.TRUE, S.PLN_NEW, S.WRONG
Y0 = 26.0                   # centre of the row of stages
NAME_Y, SUB_Y = 42.0, 45.6  # stage names and the line under them
TILE_Y, TILE_H = 51.0, 14.0


def arrow(ax, a, b, color=S.MUTED, lw=0.8, ms=6.5, z=2):
    """A straight arrow with a head of size ms."""
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=ms, color=color, linewidth=lw, shrinkA=0,
                                 shrinkB=0, zorder=z))


def half_ellipse(ax, cx, cy, rx, ry, **kw):
    """The lower half of an ellipse (y runs down)."""
    a = [math.pi * i / 40 for i in range(41)]
    ax.plot([cx + rx * math.cos(v) for v in a], [cy + ry * math.sin(v) for v in a], **kw)


def cylinder(ax, cx, top, rx=4.4, ry=1.5, h=7.0):
    """A database: a cylinder with one band."""
    line = dict(color=S.INK_2, linewidth=0.6, solid_capstyle="round", zorder=3)
    ax.add_patch(Rectangle((cx - rx, top), 2 * rx, h, facecolor=S.PAPER, edgecolor="none", zorder=2))
    ax.add_patch(Ellipse((cx, top + h), 2 * rx, 2 * ry, facecolor=S.PAPER, edgecolor="none", zorder=2))
    for x in (cx - rx, cx + rx):
        ax.plot([x, x], [top, top + h], **line)
    half_ellipse(ax, cx, top + h, rx, ry, **line)
    half_ellipse(ax, cx, top + h / 2, rx, ry, **line)
    ax.add_patch(Ellipse((cx, top), 2 * rx, 2 * ry, facecolor="white", edgecolor=S.INK_2, linewidth=0.6, zorder=3))


def page(ax, x, y, w=3.0, h=3.9, f=0.95, z=3):
    """A small page with a folded corner and three lines; (x, y) is the top-left corner."""
    ax.add_patch(Polygon([(x, y), (x + w - f, y), (x + w, y + f), (x + w, y + h), (x, y + h)], closed=True,
                         facecolor="white", edgecolor=S.INK_2, linewidth=0.5, zorder=z))
    ax.plot([x + w - f, x + w - f, x + w], [y, y + f, y + f], color=S.INK_2, linewidth=0.5, zorder=z + 0.1)
    for i, frac in enumerate((0.55, 1.0, 0.8)):
        yy = y + 1.5 + i * (h - 2.2) / 2
        ax.plot([x + 0.6, x + 0.6 + (w - 1.2) * frac], [yy, yy], color=S.MUTED, linewidth=0.5, zorder=z + 0.1,
                solid_capstyle="round")


def dot(ax, x, y, r, face, edge=None, z=4):
    ax.add_patch(Circle((x, y), r, facecolor=face, edgecolor=edge or face, linewidth=0.5, zorder=z))


def stage(ax, x, name, sub=None, room=None):
    S.text(ax, x, NAME_Y, name, size=S.TITLE, weight="bold", room=room)
    if sub:
        S.text(ax, x, SUB_Y, sub, color=S.INK_2, room=room)


def databases(ax):
    cylinder(ax, 6.5, 16.5)
    cylinder(ax, 17.5, 16.5)
    cylinder(ax, 12.0, 28.0)
    stage(ax, 12.0, "Databases", "curated, text-mined", room=24)
    return 22.6  # right edge


def statements(ax, x):
    """Four statements, each a relation between two entities with the paper cited for it."""
    for y in (18.5, 23.5, 28.5, 33.5):
        dot(ax, x + 1.5, y, 1.5, "white", S.INK_2)
        dot(ax, x + 10.5, y, 1.5, "white", S.INK_2)
        arrow(ax, (x + 3.4, y), (x + 8.7, y), color=S.INK_2, lw=0.7, ms=5)
        page(ax, x + 14.0, y - 1.95)
    stage(ax, x + 8.5, "Statements", "and their papers", room=24)
    return x + 17.0


def helps(ax, cx, top, to_y):
    """What improves the decision model, as three pills above it, each with an icon and an arrow to the model."""
    h, pad, gap = 5.4, 2.0, 3.0
    items = [("rules", "Curation rules", 3.6), ("page", "Full text", 3.0), ("fix", "Fixes from errors", 5.2)]
    ws = [pad + icon + 1.3 + S.text_width(name, S.TICK) + pad for _, name, icon in items]
    xs = [cx - ws[1] / 2 - gap - ws[0], cx - ws[1] / 2, cx + ws[1] / 2 + gap]
    ym = top + h / 2
    for (kind, name, icon), x, w, aim in zip(items, xs, ws, (-9.0, 0.0, 9.0)):
        S.rounded_box(ax, x, top, w, h, face=S.PAPER, edge=S.LINE, r=h / 2 - 0.05)
        ix = x + pad
        if kind == "rules":
            for k in (-1, 0, 1):
                dot(ax, ix + 0.35, ym + 1.25 * k, 0.33, S.INK_2)
                ax.plot([ix + 1.3, ix + 3.6], [ym + 1.25 * k] * 2, color=S.INK_2, linewidth=0.7,
                        solid_capstyle="round", zorder=4)
        elif kind == "page":
            page(ax, ix, ym - 1.95)
        else:
            S.cross(ax, ix + 0.9, ym, s=0.8, color=GONE, lw=0.9)
            S.check(ax, ix + 3.9, ym + 0.1, s=1.1, color=S.RIGHT, lw=1.0)
        S.text(ax, ix + icon + 1.3, ym, name, color=S.INK_2, ha="left")
        arrow(ax, (x + w / 2, top + h + 0.5), (cx + aim, to_y - 0.5), lw=0.7, ms=5.5)


def model(ax, x):
    w, h = 34.0, 12.0
    S.rounded_box(ax, x, Y0 - h / 2, w, h, face=MODEL, edge=MODEL, r=1.4, z=3)
    S.text(ax, x + w / 2, Y0 - 1.9, "Decision model", size=S.LABEL, weight="bold", color="white", zorder=4, room=w - 2)
    S.text(ax, x + w / 2, Y0 + 2.1, "P(supported)", color="white", zorder=4, room=w - 2)
    helps(ax, x + w / 2, 2.0, Y0 - h / 2)
    return x + w


def threshold(ax, x):
    """Statements along P(supported): below the threshold rejected, at or above it accepted."""
    w, base = 24.0, Y0 + 3.6
    cut = x + w / 2
    ax.plot([x, x + w], [base, base], color=S.MUTED, linewidth=0.6, zorder=2, solid_capstyle="butt")
    for dx, dy in ((-8.0, -2.5), (-4.0, -2.5), (-6.0, -5.9)):
        S.cross(ax, cut + dx, base + dy, s=1.1, color=GONE, lw=1.0)
    for dx, dy in ((4.0, -2.4), (8.0, -2.4), (6.0, -5.8)):
        dot(ax, cut + dx, base + dy, 1.4, NEW)
    S.threshold_handle(ax, cut, Y0 - 5.4, base - Y0 + 5.4)
    S.text(ax, cut, Y0 - 9.6, "threshold", color=S.INK_2)
    arrow(ax, (cut - 6.0, base + 1.2), (cut - 6.0, base + 7.4), lw=0.7, ms=5.5)
    S.text(ax, cut - 6.0, base + 9.6, "rejected", color=S.INK_2)
    return x + w


def knowledge(ax, x):
    """What is left: curated links kept, new links added, unsupported links removed (dashed, crossed)."""
    def xy(px, py):  # from the sketch's coordinates
        return x + 1.9 + (px - 531) * 0.27, Y0 + (py - 150) * 0.25

    cur = {k: xy(*p) for k, p in dict(g1=(560, 128), g2=(596, 116), g3=(610, 150), g4=(572, 160),
                                      g5=(538, 102)).items()}
    new = {k: xy(*p) for k, p in dict(t1=(540, 160), t2=(622, 122), t3=(600, 186), t4=(560, 192),
                                      t5=(630, 176)).items()}
    p = {**cur, **new}
    for a, b in (("g1", "g3"), ("g5", "g2")):  # removed
        (xa, ya), (xb, yb) = p[a], p[b]
        ax.plot([xa, xb], [ya, yb], color=GONE, linewidth=0.7, linestyle=(0, (2, 1.4)), zorder=2)
        S.cross(ax, (xa + xb) / 2, (ya + yb) / 2, s=1.0, color=GONE, lw=1.0)
    for a, b in (("g1", "g2"), ("g2", "g3"), ("g3", "g4"), ("g4", "g1"), ("g5", "g1")):  # kept
        ax.plot([p[a][0], p[b][0]], [p[a][1], p[b][1]], color=CURATED, linewidth=0.7, zorder=2)
    for a, b in (("t1", "g4"), ("t1", "g1"), ("t2", "g2"), ("t2", "g3"), ("t3", "g3"), ("t3", "g4"), ("t4", "g4"),
                 ("t4", "t3"), ("t5", "g3")):  # new
        ax.plot([p[a][0], p[b][0]], [p[a][1], p[b][1]], color=NEW, linewidth=0.9, zorder=2)
    for q in cur.values():
        dot(ax, *q, 1.7, CURATED)
    for q in new.values():
        dot(ax, *q, 1.7, NEW)
    right = max(q[0] for q in p.values()) + 1.7
    cx = (x + right) / 2
    stage(ax, cx, "Verified knowledge", None, room=2 * (W - cx))
    items = [("curated", CURATED), ("new", NEW), ("removed", GONE)]  # the legend, ending at the network's right edge
    total = sum(2.2 + 1.0 + S.text_width(s, S.TICK) for s, _ in items) + 2.6 * (len(items) - 1)
    lx = min(cx - total / 2, W - 0.4 - total)
    for s, c in items:
        if c == GONE:
            S.cross(ax, lx + 1.1, SUB_Y, s=0.9, color=GONE, lw=1.0)
        else:
            dot(ax, lx + 1.1, SUB_Y, 1.1, c)
        S.text(ax, lx + 3.2, SUB_Y, s, color=S.INK_2, ha="left")
        lx += 2.2 + 1.0 + S.text_width(s, S.TICK) + 2.6
    return right


def tiles(ax):
    """What was measured, as a pictogram and a few words: no numbers."""
    gap = 4.0
    w = (W - 0.8 - 2 * gap) / 3
    ym = TILE_Y + TILE_H / 2
    texts = [("Accuracy", "comparable to frontier LLMs"), ("Cost and time", "less per statement"),
             ("Confidence", "tracks accuracy")]
    for i, (name, note) in enumerate(texts):
        x = 0.4 + i * (w + gap)
        S.rounded_box(ax, x, TILE_Y, w, TILE_H, face="white", edge=S.LINE, r=1.4)
        ix, tx = x + 3.4, x + 16.6
        if i == 0:  # two bars of one height
            for k, c in enumerate((MODEL, S.MUTED)):
                ax.add_patch(Rectangle((ix + 0.8 + k * 4.0, ym - 4.4), 3.0, 8.8, facecolor=c, edgecolor="none",
                                       zorder=3))
        elif i == 1:  # one square beside many
            s, pitch = 1.15, 1.45
            ax.add_patch(Rectangle((ix - 0.6, ym + 4.2 - s), s, s, facecolor=MODEL, edgecolor="none", zorder=3))
            for r in range(6):
                for c in range(6):
                    ax.add_patch(Rectangle((ix + 1.6 + c * pitch, ym - 4.2 + r * pitch), s, s, facecolor=S.MUTED,
                                           edgecolor="none", zorder=3))
        else:  # points on the diagonal of a calibration plot
            a = 8.8
            ax.plot([ix, ix, ix + a + 0.6], [ym - a / 2 - 0.6, ym + a / 2, ym + a / 2], color=S.INK_2, linewidth=0.6,
                    solid_joinstyle="miter", zorder=3)
            ax.plot([ix, ix + a], [ym + a / 2, ym - a / 2], color=S.MUTED, linewidth=0.6, linestyle=(0, (2, 1.4)),
                    zorder=3)
            for f, off in ((0.2, -0.3), (0.45, 0.4), (0.68, -0.2), (0.9, 0.3)):
                dot(ax, ix + a * f, ym + a / 2 - a * f + off, 0.8, MODEL)
        lines = note.count("\n") + 1
        S.text(ax, tx, ym - 0.4 - 1.5 * lines, name, size=S.LABEL, weight="bold", ha="left", room=x + w - tx - 1)
        S.text(ax, tx, ym + 2.3 - 0.4 * lines, note, color=S.INK_2, ha="left", room=x + w - tx - 1)


def main():
    S.apply()
    fig = S.figure(W, H)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W)
    ax.set_ylim(H, 0)  # y down, in mm
    ax.set_aspect("equal")
    ax.axis("off")

    def step(x, length):  # an arrow from x, returns where the next stage starts
        arrow(ax, (x + 1.0, Y0), (x + 1.0 + length, Y0))
        return x + 2.0 + length

    x = step(databases(ax), 6.5)
    x = step(statements(ax, x), 6.1)
    x = step(model(ax, x), 6.1)
    x = step(threshold(ax, x), 5.9)
    right = knowledge(ax, x)
    assert right <= W - 0.3, f"the network ends at {right:.1f} mm, beyond the figure ({W} mm)"
    tiles(ax)
    S.save(fig, NAME, numbers={})
    for warning in S.WARN:
        print("WARNING", warning)


if __name__ == "__main__":
    main()
