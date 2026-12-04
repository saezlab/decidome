"""Put a figure together from panels of figures already drawn: `compose(spec)`. The two display items of the main
text (Figs. fig:one and fig:two) and Supplementary Fig. fig:fulltext are made so.

Nothing is redrawn. A panel is a rectangle cut from the first page of a source PDF (a figure of outputs/figures/, or a
panel under outputs/figures/panels/) and placed on the figure's page as a vector copy, at the source's size. Before it
is placed, the text and line art that lie wholly outside the rectangle are removed from the copy, so that the figure
holds no text that cannot be seen (the text extracted from it is the text of its panels). The panel's own letter is
covered and the figure's letter is set in its place, in the bold face of the figures' font (style.bold_font_file). The
figure's numbers are those its source wrote for the panels it shows (<source>.panels.json, by the source's panel
letter).

A spec (figures/brief_fig1.json, brief_fig2.json, brief_abstract_vs_paper.json) is JSON:

    {"out": "brief_fig1",                       the file written: outputs/figures/<out>.pdf, .png, .numbers.json
     "width_mm": 162, "height_mm": 145.9,       the figure's page
     "panels": [
       {"source": "panels/cost_accuracy_proclaim.pdf",   under outputs/figures/
        "clip": [2.3, 12.0, 231.9, 229.4],      the rectangle of the source page: points from its top-left corner
        "at_mm": [1.85, 0],                     where the rectangle's top-left corner goes, mm from the page's top-left
        "panel": "a",                           the source's letter of this panel: covered, and its numbers taken
        "letter": "a"}]}                        the figure's letter, set where the source's letter was

A rectangle without "panel" and "letter" (a legend, a note) is placed as it is and brings no numbers. A rectangle that
holds part of a source panel without its letter names the numbers it shows and where the figure's letter goes instead:

       {"numbers": "a, right",                  its key in <source>.panels.json
        "letter": "a", "letter_at_mm": [1.0, 5.0]}   the start of the letter's baseline, mm from the page's top-left
"""

import json
from pathlib import Path

import fitz

from figures import style as S
from verifier import paths

HERE = Path(__file__).resolve().parent
PT_PER_MM = 72 / 25.4
LETTER_SIZE = S.LETTER  # points
PNG_DPI = 300


def spans(page):
    """The pieces of text on a page, as PyMuPDF reads them."""
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                if span["text"].strip():
                    yield span


def letters(page):
    """The panel letters of a source page, {letter: (box, baseline origin)}: single bold lower-case letters at the
    letter size."""
    found = {}
    for span in spans(page):
        t = span["text"].strip()
        if len(t) == 1 and t.islower() and "Bold" in span["font"] and abs(span["size"] - LETTER_SIZE) < 0.6:
            found[t] = (fitz.Rect(span["bbox"]), fitz.Point(span["origin"]))
    return found


def only_clip(path, clip, letter=None, pad=1.0):
    """The source document with its panel letter `letter` and the text and line art outside `clip` removed from its
    first page; only what lies wholly more than `pad` points outside the clip goes, so nothing that shows is touched."""
    doc = fitz.open(path)
    page = doc[0]
    if letter is not None:
        page.add_redact_annot(letters(page)[letter][0], fill=False, cross_out=False)
        page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_NONE,
                              text=fitz.PDF_REDACT_TEXT_REMOVE)
    r = page.rect
    outside = [fitz.Rect(r.x0, r.y0, r.x1, clip.y0 - pad), fitz.Rect(r.x0, clip.y1 + pad, r.x1, r.y1),
               fitz.Rect(r.x0, clip.y0 - pad, clip.x0 - pad, clip.y1 + pad),
               fitz.Rect(clip.x1 + pad, clip.y0 - pad, r.x1, clip.y1 + pad)]
    boxes = [b for b in outside if b.width > 0 and b.height > 0]
    for b in boxes:
        page.add_redact_annot(b, fill=False, cross_out=False)
    if boxes:
        page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED,
                              text=fitz.PDF_REDACT_TEXT_REMOVE)
    return doc


def place(page, panel, font):
    """Paste one panel of a spec on the page, with its letter; returns the source's numbers of what it shows."""
    path = paths.OUTPUT_FIGURES / panel["source"]
    if not path.exists():
        raise SystemExit(f"{path} not found: draw the figures a composed figure takes its panels from first")
    clip = fitz.Rect(*panel["clip"])
    x, y = (v * PT_PER_MM for v in panel["at_mm"])
    target = fitz.Rect(x, y, x + clip.width, y + clip.height)
    if not page.rect.contains(target + (0.5, 0.5, -0.5, -0.5)):
        raise SystemExit(f"{panel['source']} {panel['clip']}: the panel runs off the page")
    source = panel.get("panel")
    if source is not None:
        found = letters(fitz.open(path)[0])
        if source not in found:
            raise SystemExit(f"{panel['source']}: no panel letter {source!r}")
    elif "letter" in panel and "letter_at_mm" not in panel:
        raise SystemExit(f"{panel['source']} {panel['clip']}: a letter needs \"panel\" or \"letter_at_mm\"")
    page.show_pdf_page(target, only_clip(path, clip, source), 0, clip=clip)

    def on_page(p):
        return fitz.Point(x + p.x - clip.x0, y + p.y - clip.y0)

    if source is not None:
        box, origin = found[source]
        a, b = on_page(box.tl), on_page(box.br)
        page.draw_rect(fitz.Rect(a.x - 0.6, a.y - 0.3, b.x + 0.6, b.y + 0.3), color=None, fill=(1, 1, 1), width=0)
        origin = on_page(origin)
    else:
        origin = fitz.Point(*(v * PT_PER_MM for v in panel.get("letter_at_mm", (0, 0))))
    if "letter" in panel:
        page.insert_text(origin, panel["letter"], fontsize=LETTER_SIZE, fontname="PanelLetter", fontfile=font,
                         color=(0, 0, 0))
    key = panel.get("numbers", source)
    return {} if key is None else json.loads(path.with_suffix(".panels.json").read_text())[key]


def compose(spec):
    """Write the figure of a spec (a path, or a file name in figures/) to outputs/figures/<out>.pdf, a PNG preview and
    <out>.numbers.json."""
    spec = json.loads((HERE / spec if not Path(spec).exists() else Path(spec)).read_text())
    doc = fitz.open()
    page = doc.new_page(width=spec["width_mm"] * PT_PER_MM, height=spec["height_mm"] * PT_PER_MM)
    font = S.bold_font_file()
    numbers = {}
    for panel in spec["panels"]:
        numbers.update(place(page, panel, font))
    doc.save(S.out(spec["out"], "pdf"), garbage=4, deflate=True)  # 4: what the copies share is kept once
    page.get_pixmap(dpi=PNG_DPI).save(S.out(spec["out"], "png"))
    S.out(spec["out"], "numbers.json").write_text(json.dumps(numbers, indent=1) + "\n")
