"""Check the figures: every PDF the manuscript includes was drawn (outputs/figures/, by `python -m figures`), has one
page of the size printed in the manuscript (reference/figures/<name>.pdf), and every number it prints (its sidecar
<name>.numbers.json) is the ledger's value at the figure's precision, as a value, a percentage or in thousands. The
three figures put together from panels (brief_fig1, brief_fig2, brief_abstract_vs_paper) are checked as every other
figure. With poppler's pdffonts and pdftotext on the PATH, it also checks that all fonts are embedded and that the
figure's text equals the manuscript's word for word. A person compares the drawings with reference/figures/ by eye
once per release.

    python tools/check_figures.py           exit status 1 on any failed check
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "reference" / "figures"
OUTPUT = ROOT / "outputs" / "figures"
LEDGER = ROOT / "outputs" / "numbers.json"
SIZE_TOLERANCE = 0.5  # points
SCALES = (1, 100, 1 / 1000)  # a number is printed as it is, as a percentage of a share, or in thousands (tokens)


def page_sizes(pdf):
    """(pages, [(width, height) in points]): from poppler's pdfinfo when installed, else from the PDF's MediaBox
    entries (which a compressed PDF, as Graphviz writes, may hide)."""
    if shutil.which("pdfinfo"):
        info = subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True).stdout
        pages = int(re.search(r"^Pages:\s+(\d+)", info, re.M).group(1))
        w, h = re.search(r"^Page size:\s+([\d.]+) x ([\d.]+)", info, re.M).groups()
        return pages, [(float(w), float(h))]
    data = pdf.read_bytes()
    boxes = re.findall(rb"/MediaBox\s*\[\s*([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s*\]", data)
    pages = len(re.findall(rb"/Type\s*/Page(?![s\w])", data))
    sizes = [(float(c) - float(a), float(d) - float(b)) for a, b, c, d in boxes]
    return pages, sizes


def fonts_embedded(pdf):
    """None if pdffonts is not installed, else whether every font is embedded."""
    if not shutil.which("pdffonts"):
        return None
    out = subprocess.run(["pdffonts", str(pdf)], capture_output=True, text=True).stdout.splitlines()[2:]
    return all(line.split()[-5] == "yes" for line in out if line.strip())


def words(pdf):
    if not shutil.which("pdftotext"):
        return None
    text = subprocess.run(["pdftotext", "-layout", str(pdf), "-"], capture_output=True, text=True).stdout
    return text.split()


def sidecar_problems(name, ledger):
    """Numbers a figure prints that are not its ledger value at the figure's precision."""
    path = OUTPUT / f"{name}.numbers.json"
    if not path.exists():
        return [f"no sidecar {path.name}"], 0
    problems = []
    side = json.load(open(path))
    for key, text in side.items():
        ci = key.endswith(".ci")
        entry = ledger.get(key[:-3] if ci else key)
        if entry is None:
            problems.append(f"{key}: not in the ledger")
            continue
        values = entry["ci"] if ci else (entry["value"] if isinstance(entry["value"], list) else [entry["value"]])
        found = re.findall(r"-?\d[\d,]*\.?\d*", text.replace("–", " ").replace("--", " "))
        shown = [float(x.replace(",", "")) for x in found]
        digits = [len(x.split(".")[1]) if "." in x else 0 for x in found]
        if not any(len(shown) == len(values) and all(round(s * v, d) == w for v, w, d in zip(values, shown, digits))
                   for s in SCALES):
            problems.append(f"{key}: the figure prints {text}, the ledger has {values}")
    return problems, len(side)


def main(argv=None):
    argparse.ArgumentParser(description=__doc__.split("\n\n")[0]).parse_args(argv)
    if not LEDGER.exists():
        sys.exit("outputs/numbers.json not found: run `python -m analysis` first")
    ledger = {e["key"]: e for e in json.load(open(LEDGER))}
    references = sorted(REFERENCE.glob("*.pdf"))
    if not references:
        sys.exit(f"no reference figures in {REFERENCE}")
    failed, numbers = 0, 0
    for ref in references:
        out = OUTPUT / ref.name
        problems = []
        if not out.exists():
            problems.append("not drawn")
        else:
            pages, sizes = page_sizes(out)
            _, ref_sizes = page_sizes(ref)
            if pages != 1 and not (pages == 0 and not shutil.which("pdfinfo")):
                problems.append(f"{pages} pages")
            if sizes and ref_sizes and any(abs(a - b) > SIZE_TOLERANCE for a, b in zip(sizes[0], ref_sizes[0])):
                problems.append(f"size {sizes[0][0]:.1f} x {sizes[0][1]:.1f} pt, the manuscript's "
                                f"{ref_sizes[0][0]:.1f} x {ref_sizes[0][1]:.1f}")
            if fonts_embedded(out) is False:
                problems.append("a font is not embedded")
            mine, theirs = words(out), words(ref)
            if mine is not None and mine != theirs:
                problems.append("its text differs from the manuscript's figure")
            side, n = sidecar_problems(ref.stem, ledger)
            problems += side
            numbers += n
        failed += bool(problems)
        print(f"{ref.name}: " + ("; ".join(problems) if problems else "ok"))
    tools = [t for t in ("pdfinfo", "pdffonts", "pdftotext") if not shutil.which(t)]
    if tools:
        print(f"not checked (install poppler): {', '.join(tools)}")
    print(f"{len(references) - failed} of {len(references)} figures pass; {numbers} printed numbers checked against "
          f"the ledger")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
