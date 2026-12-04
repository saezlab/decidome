"""One style for every figure of the paper: sizes as printed, colours that keep one meaning, and the shared helpers.

Figures are built at the text width (TEXT_WIDTH mm: A4 with 2.4 cm margins) and included at \\linewidth, so the sizes
below are the sizes on the page; nothing is smaller than TICK. Arial everywhere; where Arial is missing, a font with
Arial's letter widths if one is installed (SAME_WIDTHS), else DejaVu Sans, whose letters are wider (`font_found`).
Positions are given in mm from a figure's bottom left (`figure`, `axes`, `heading`); the schematic panels draw on an
axes whose data units are mm with y pointing down (`text`, `rounded_box`, `arrow`, ...). A legend that carries numbers
is set as a table (`key`).

Colours:
- The decision model is blue in the result figures. Its prompts form an ordinal ramp: the plain question grey, then the
  guideline prompt, the guideline prompt on passages and the optimised prompt in three steps of blue.
- Each language model has one hue that means nothing else: Claude Opus 5.5 orange, GPT-6.1 sol green, GLM-5.3 purple.
- Statement classes are neutral: true and curated statements dark grey, false ones light grey, the control mid grey;
  the SIGNOR records excluded while the benchmark was built are the one accent, amber.
- A verdict right or wrong is green or red and always comes with a mark (tick, cross), never colour alone.
- The approach (method.pdf) has colours of its own (APPROACH_*): rules blue, fixes and the self-improvement loop
  orange. Reading the paper rather than its abstract is plum (PAPER_READ); the verifier's partners in the PLN figures
  are green (PLN_NEW).

Every figure is saved as outputs/figures/<name>.pdf and .png (`save`), with the numbers it prints in a sidecar
<name>.numbers.json that tools/check_figures.py compares with the ledger. A figure that a composed figure takes panels
from also writes its numbers by panel (<name>.panels.json); panels that only a composed figure shows are saved under
outputs/figures/panels/ (figures/compose.py).
"""

import json
import subprocess

import matplotlib

matplotlib.use("Agg")  # files only, no window: macOS's default backend writes the PDFs slightly smaller than set
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402
from matplotlib.font_manager import FontProperties  # noqa: E402
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch, Polygon, Rectangle  # noqa: E402
from matplotlib.textpath import TextPath  # noqa: E402

from verifier import paths  # noqa: E402

TEXT_WIDTH = 162  # mm
MM = 1 / 25.4  # inches per mm

FONT = "Arial"
SAME_WIDTHS = ("Liberation Sans", "Arimo")  # letter widths equal to Arial's: a drawing keeps its layout with them
FONTS = [FONT, *SAME_WIDTHS, "DejaVu Sans"]  # in order of preference; DejaVu Sans comes with matplotlib
TICK, LABEL, TITLE, LETTER = 7, 7.5, 8, 10  # pt on the page: ticks, legends and notes; axis labels; titles; letters

# neutrals: text, secondary text, muted marks, grid, box outlines, box fill
INK, INK_2, MUTED, GRID, LINE, PAPER = "#0b0b0b", "#52514e", "#8a8984", "#e6e5e1", "#c9c8c2", "#f4f3ef"

# models, by their folder under results/answers/
GLIDE = "#2a78d6"
CLAUDE, SOL, GLM = "#eb6834", "#1baf7a", "#8b5cf6"
MODEL = {"glide": GLIDE, "claude-opus-5-5": CLAUDE, "gpt-6.1-sol": SOL, "glm-5.3": GLM}

# Claude Opus 5.5 left many statements unanswered: wherever a figure shows its accuracy, its name carries CLAUDE_MARK
# and the figure ends with CLAUDE_NOTE, so that the figure alone says why its score is low
CLAUDE_MARK = "*"
CLAUDE_NOTE = "* Refusals by Claude's bio safeguards counted as wrong."
NOTE_SPACE = 4.5  # mm added under a figure for the note

# the decision model's prompts, by method name
PLAIN, GUIDELINE, GUIDELINE_PASSAGES, OPTIMIZED = "#8a8984", "#b7d3f6", "#6da7ec", GLIDE
TINT = {PLAIN: "#efefec", GUIDELINE: "#eef4fd", OPTIMIZED: "#dce9fa", "neutral": PAPER}  # light fills of boxes

# a figure's own accent
PAPER_READ, PLN_NEW = "#9c2f6b", "#008300"

# statement classes
TRUE, CONTROL, FALSE, FALSE_2, EXCLUDED = "#52514e", "#a3a29c", "#c9c8c2", "#e3e2de", "#eda100"

# status, always with a mark
RIGHT, WRONG = "#0ca30c", "#d03b3b"

# the verdicts of the decision model and GPT-6.1 sol on the same statement: (category, colour, colour of text on it)
AGREE = [("both right", "#d6d5d0", INK), ("both wrong", MUTED, "white"),
         ("Decision model right", GLIDE, "white"), ("GPT-6.1 sol right", SOL, "white")]

# meanings of PLB / PLN in the gene's literature: hues no model uses
TOPIC = {"plumbagin": "#e34948", "lymph node": "#e87ba4", "bacterial enzyme / toxin": "#6250d6",
         "nanoparticle": "#eda100", "pursed-lip breathing": "#00838f"}

# the approach's own colours: the plain question, rules, fixes and the loop, right and wrong marks, their light fills
APPROACH_PLAIN, APPROACH_GUIDE, APPROACH_FIX = "#a3a29c", "#2a78d6", "#eb6834"
APPROACH_GOOD, APPROACH_BAD = "#1f8a5b", "#c4332a"
APPROACH_TINT = {APPROACH_PLAIN: "#efefec", APPROACH_GUIDE: "#e3eefb", APPROACH_FIX: "#fce9e0"}


def apply():
    """The shared rcParams: Arial at the printed sizes, thin dark axes, text kept as text in PDF and SVG."""
    plt.rcParams.update({
        "font.family": "sans-serif", "font.sans-serif": FONTS, "font.size": TICK,
        "axes.labelsize": LABEL, "axes.titlesize": TITLE, "xtick.labelsize": TICK, "ytick.labelsize": TICK,
        "legend.fontsize": TICK, "legend.title_fontsize": TICK,
        "axes.edgecolor": INK_2, "axes.linewidth": 0.5, "axes.labelcolor": INK, "xtick.color": INK,
        "ytick.color": INK, "xtick.major.width": 0.5, "ytick.major.width": 0.5, "xtick.major.size": 2,
        "ytick.major.size": 2, "lines.linewidth": 0.9, "pdf.fonttype": 42, "svg.fonttype": "none",
        "savefig.dpi": 600, "figure.facecolor": "white", "axes.facecolor": "white", "savefig.facecolor": "white",
    })


# ------------------------------------------------------------------------------------------------- layout in mm

def figure(w, h):
    """A figure w x h mm; axes and text are then placed in mm from its bottom left."""
    fig = plt.figure(figsize=(w * MM, h * MM))
    fig.mm = (w, h)
    return fig


def axes(fig, x, y, w, h):
    """An axes at (x, y) mm from the figure's bottom left, w x h mm."""
    fw, fh = fig.mm
    return fig.add_axes([x / fw, y / fh, w / fw, h / fh])


def heading(fig, x, y, letter, title, gap=1.5, letter_align="right"):
    """A panel letter and its bold title on one baseline, y mm from the figure's bottom. With letter_align "right" the
    letter ends at x and the title starts `gap` mm after x; with "left" the letter starts at x. A title with line breaks
    runs down from y, 3.4 mm per line."""
    fw, fh = fig.mm
    if letter:
        fig.text(x / fw, y / fh, letter, fontsize=LETTER, fontweight="bold", va="baseline", ha=letter_align, color=INK)
    for i, line in enumerate(title.split("\n")):
        fig.text((x + gap) / fw, (y - 3.4 * i) / fh, line, fontsize=TITLE, fontweight="bold", va="baseline", color=INK)


def claude_note(fig, x, y):
    """CLAUDE_NOTE at (x, y) mm from the figure's bottom left."""
    fw, fh = fig.mm
    fig.text(x / fw, y / fh, CLAUDE_NOTE, fontsize=TICK, color=INK_2, ha="left", va="baseline")


def key(ax, x, y, rows, columns, header=None, ha="left", handle=13, gap=4, pitch=TICK * 1.25, value_colors=None):
    """A legend set as a table: per row a mark, a name and its values, the values right-aligned so that the numbers
    line up in columns. (x, y): the table's top left, or with ha="right" its top right, in axes fractions; every other
    length in points. rows: (mark, name, values) or (mark, name, values, text). mark: the Line2D properties of the
    row's mark, a line `handle` long with its marker, if it has one, at the centre (linestyle "none": the marker
    alone). values: one string per column. text: properties of the name, with "indent" for a row that belongs to the
    one above. columns: the right edge of each value column, from the table's left. header: one string per column,
    set over it. The axes must be in their final place."""
    fig, box = ax.figure, ax.get_position()
    w, h = box.width * fig.get_figwidth() * 72, box.height * fig.get_figheight() * 72
    if ha == "right":
        x -= columns[-1] / w
    X, Y = (lambda pt: x + pt / w), (lambda row: y - (row + 0.5) * pitch / h)
    at = {"transform": ax.transAxes, "zorder": 6, "clip_on": False}
    words = {"fontsize": TICK, "va": "center_baseline", **at}
    colors = value_colors or [INK] * len(columns)
    first = 0
    if header:
        for label, edge in zip(header, columns):
            ax.text(X(edge), Y(0), label, ha="right", color=INK_2, **words)
        first = 1
    for i, (mark, name, values, *more) in enumerate(rows, first):
        name_style = {"color": INK, **(more[0] if more else {})}
        indent = name_style.pop("indent", 0)
        mark = dict(mark)
        marker = {k: mark.pop(k) for k in list(mark) if k.startswith("marker")}
        if mark.get("linestyle", "-") != "none":
            ax.plot([X(0), X(handle)], [Y(i)] * 2, solid_capstyle="butt", **mark, **at)
        if marker:
            ax.plot([X(handle / 2)], [Y(i)], linestyle="none", color=mark.get("color"), alpha=mark.get("alpha"),
                    **marker, **at)
        ax.text(X(handle + gap + indent), Y(i), name, ha="left", **name_style, **words)
        for value, edge, color in zip(values, columns, colors):
            ax.text(X(edge), Y(i), value, ha="right", color=color, **words)


def style(ax, grid="both", ticks=True):
    """A plot's frame: no top and right spines, a light grid on `grid` ("x", "y", "both" or None) behind the data, and
    with ticks=False no tick marks."""
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    if not ticks:
        ax.tick_params(length=0)
    if grid:
        ax.grid(axis=grid, color=GRID, linewidth=0.5)
    ax.set_axisbelow(True)


def dot(ax, x, y, color, filled=True, size=4.0, z=5):
    """A marker at a data point: filled with a white rim, or open (white inside, coloured rim)."""
    ax.plot([x], [y], marker="o", markersize=size, linestyle="none", zorder=z, color=color,
            markerfacecolor=color if filled else "white", markeredgecolor="white" if filled else color,
            markeredgewidth=0.6 if filled else 0.9)


# ------------------------------------------------------------------------------------------------- output

PANELS = "panels"  # outputs/figures/panels/: the panels that only a composed figure shows (figures/compose.py)


def out(name, ext):
    """Where a figure file goes: outputs/figures/<name>.<ext> (a name may start with PANELS/)."""
    path = paths.OUTPUT_FIGURES / f"{name}.{ext}"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def save(fig, name, numbers=None, dpi=None, panels=None):
    """Save a figure as PDF (the file the manuscript includes) and PNG (a preview), and close it. `numbers`: every
    number the figure prints, {ledger key: printed text}, written to <name>.numbers.json. `panels`: the same numbers
    by panel letter (or part of a panel, as "a, right"), {letter: {ledger key: printed text}}, written to
    <name>.panels.json, for a figure that a composed figure takes panels from (figures/compose.py keeps the numbers of
    the panels it shows). `dpi`: of the PNG and any raster part (default 600)."""
    for ext in ("pdf", "png"):
        fig.savefig(out(name, ext), dpi=dpi or plt.rcParams["savefig.dpi"])
    plt.close(fig)
    if numbers is not None:
        out(name, "numbers.json").write_text(json.dumps(numbers, indent=1) + "\n")
    if panels is not None:
        out(name, "panels.json").write_text(json.dumps(panels, indent=1) + "\n")


def graphviz(source, name, numbers=None):
    """Draw a Graphviz DOT source with `dot` to outputs/figures/<name>.pdf and a 300-dpi PNG, with its numbers as in
    `save`."""
    subprocess.run(["dot", "-Tpdf", "-o", str(out(name, "pdf"))], input=source.encode(), check=True)
    subprocess.run(["dot", "-Tpng", "-Gdpi=300", "-o", str(out(name, "png"))], input=source.encode(), check=True)
    if numbers is not None:
        out(name, "numbers.json").write_text(json.dumps(numbers, indent=1) + "\n")


# ------------------------------------------------------------------------------------------------- schematics
# Drawn on an axes in mm with y pointing down; `WARN` collects every text wider than the room it was given.

WARN = []


def font_found():
    """The font the figures are set in on this machine: the first of FONTS that matplotlib finds."""
    have = {f.name for f in font_manager.fontManager.ttflist}
    return next(f for f in FONTS if f in have)


def bold_font_file():
    """The file of the figures' font in bold, as matplotlib chooses it for a bold text: the panel letters that
    figures/compose.py sets."""
    return font_manager.findfont(FontProperties(family=FONTS, weight="bold"))


def text_width(s, size, weight="normal", style="normal"):
    """Width in mm of a text (its widest line)."""
    prop = FontProperties(family=FONT, weight=weight, style=style)
    return max(TextPath((0, 0), line, size=size, prop=prop).get_extents().width for line in s.split("\n")) * 25.4 / 72


def text(ax, x, y, s, size=TICK, weight="normal", color=INK, ha="center", va="center", style="normal", room=None, **kw):
    """Text at (x, y) mm; `room`: the width it must fit in (checked, see WARN)."""
    if room is not None and text_width(s, size, weight, style) > room:
        WARN.append(f"{s!r}: {text_width(s, size, weight, style):.1f} mm in {room:.1f} mm")
    ax.text(x, y, s, fontsize=size, fontweight=weight, color=color, ha=ha, va=va, fontstyle=style, linespacing=1.15,
            **kw)


def schematic_heading(ax, x, y, letter, title):
    """A panel letter at x and its bold title 3.4 mm after it, on one baseline, in a schematic's mm."""
    text(ax, x, y, letter, size=LETTER, weight="bold", ha="left", va="baseline")
    text(ax, x + 3.4, y, title, size=TITLE, weight="bold", ha="left", va="baseline")


def rounded_box(ax, x, y, w, h, face="white", edge=LINE, lw=0.6, r=1.2, z=1):
    """A box with rounded corners; (x, y) is its top-left corner."""
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={r}", linewidth=lw,
                                edgecolor=edge, facecolor=face, zorder=z))


def arrow(ax, a, b, color=MUTED, lw=0.8, rad=0.0, ls="-", head=True, z=2):
    """An arrow from point a to point b, curved by `rad`."""
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>" if head else "-", mutation_scale=6.5, color=color,
                                 linewidth=lw, linestyle=ls, connectionstyle=f"arc3,rad={rad}", shrinkA=0, shrinkB=0,
                                 zorder=z))


def page(ax, x, y, w=7, h=9, z=3, face="white"):
    """A page with a folded corner and text lines: a paper; (x, y) is the top-left corner."""
    f = 1.9
    ax.add_patch(Polygon([(x, y), (x + w - f, y), (x + w, y + f), (x + w, y + h), (x, y + h)], closed=True,
                         facecolor=face, edgecolor=MUTED, linewidth=0.5, zorder=z))
    ax.add_patch(Polygon([(x + w - f, y), (x + w - f, y + f), (x + w, y + f)], closed=True, facecolor=PAPER,
                         edgecolor=MUTED, linewidth=0.5, zorder=z))
    for i, frac in enumerate((0.55, 0.75, 0.7, 0.6, 0.72)):
        yy = y + 2.7 + i * (h - 3.7) / 5
        ax.plot([x + 1, x + 1 + (w - 2) * frac], [yy, yy], color=LINE, linewidth=0.5, zorder=z + 0.1,
                solid_capstyle="round")


def passages_page(ax, x, y, w=3.8, h=5.4, f=1.2, z=3):
    """A small page with its most relevant lines marked: the passages a retriever picks; (x, y) is the top-left."""
    ax.add_patch(Polygon([(x, y), (x + w - f, y), (x + w, y + f), (x + w, y + h), (x, y + h)], closed=True,
                         facecolor="white", edgecolor=MUTED, linewidth=0.5, zorder=z))
    for i, frac in enumerate((0.5, 1.0, 1.0, 0.7, 1.0)):
        yy = y + 1.0 + i * (h - 1.8) / 4
        marked = i in (1, 2, 4)
        ax.plot([x + 0.7, x + 0.7 + (w - 1.4) * frac], [yy, yy], color=APPROACH_FIX if marked else LINE,
                linewidth=1.1 if marked else 0.5, zorder=z + 0.1, solid_capstyle="butt")


def node(ax, x, y, label, r=3.2, face="white", edge=INK_2, size=LABEL, color=INK, z=3):
    """A circle with a bold label: a protein."""
    ax.add_patch(Circle((x, y), r, facecolor=face, edgecolor=edge, linewidth=0.7, zorder=z))
    if label:
        text(ax, x, y, label, size=size, color=color, weight="bold", zorder=z + 1, room=2 * r - 0.8)


def check(ax, x, y, s=1.7, color=APPROACH_GOOD, lw=1.1):
    """A tick: a right verdict."""
    ax.plot([x - s, x - s * 0.3, x + s], [y, y + s * 0.8, y - s * 0.9], color=color, linewidth=lw,
            solid_capstyle="round", solid_joinstyle="round", zorder=5)


def cross(ax, x, y, s=1.1, color=APPROACH_BAD, lw=1.0):
    """A cross: a wrong verdict."""
    ax.plot([x - s, x + s], [y - s, y + s], color=color, linewidth=lw, solid_capstyle="round", zorder=5)
    ax.plot([x - s, x + s], [y + s, y - s], color=color, linewidth=lw, solid_capstyle="round", zorder=5)


def decision_model_box(ax, x, y, w, h, label="decision model"):
    """The decision model: a dark box with its name."""
    rounded_box(ax, x, y, w, h, face=INK, edge=INK, r=1.4, z=3)
    text(ax, x + w / 2, y + h / 2, label, size=LABEL, weight="bold", color="white", zorder=4, room=w - 1.5)


def probability_bar(ax, x, y, w, p, color=APPROACH_GOOD):
    """A bar from 0 to 1 filled to p: P(supported)."""
    ax.add_patch(Rectangle((x, y), w, 2.4, facecolor="#ecebe7", edgecolor="none", zorder=3))
    ax.add_patch(Rectangle((x, y), w * p, 2.4, facecolor=color, edgecolor="none", zorder=4))
    text(ax, x, y + 4.9, "0", color=INK_2)
    text(ax, x + w, y + 4.9, "1", color=INK_2)


def threshold_handle(ax, x, y, h, s=0.9):
    """The threshold: a tick through a bar whose top is y and height h, with a slider handle above it."""
    ax.plot([x, x], [y - 0.3, y + h + 0.5], color=INK, linewidth=0.9, zorder=6, solid_capstyle="butt")
    ax.add_patch(Polygon([(x - s, y - 0.4 - 1.5 * s), (x + s, y - 0.4 - 1.5 * s), (x, y - 0.3)], closed=True,
                         facecolor=INK, edgecolor=INK, linewidth=0.3, zorder=6))
