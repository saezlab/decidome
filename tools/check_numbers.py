"""Check the manuscript's numbers against the ledger: every number in reference/text_numbers.tsv must be what the
ledger (outputs/numbers.json, written by `python -m analysis`) prints in the format the manuscript uses.

reference/text_numbers.tsv has one row per number of the manuscript's text, captions and Supplementary Notes, in the
order they appear (the Supplementary Tables are compared whole by tools/check_tables.py). Columns:

  where     the label of the section, caption or note the number is in (`abstract` for the abstract)
  printed   the number as the manuscript writes it (a date as "29 October 2026")
  key       the ledger key it comes from; empty for a number that is not a result (see `note`)
  part      which part of the entry: value, or lo / hi of a range, or ci_lo / ci_hi of its interval
  fmt       how the manuscript prints it: a ledger format (analysis/ledger.py) or one of TEXT_FORMATS below; a value
            can be printed at two precisions (24.9% in a figure, 25% in the text), so the format is per row
  tolerance for a value that comes from Markov chain Monte Carlo, how many units of the last printed digit it may
            differ by (the draws differ between platforms): 1, or 5 for the upper end of the mixed model's two
            intervals, whose Monte Carlo standard error is one unit; empty otherwise
  note      for a row without a key, why it has none (a model's version number, a prompt's text, a count spelled
            in a label, a number with no file in this repository behind it, ...)
  context   the words around the number, to find it

    python tools/check_numbers.py                        every keyed row against outputs/numbers.json
    python tools/check_numbers.py --manuscript FILE.tex  also: the manuscript's numbers are the table's rows, in order

Exit status 1 when a row differs, a key is missing from the ledger, or (with --manuscript) the manuscript has a
number the table does not list or lacks one it lists.
"""

import argparse
import csv
import json
import math
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from analysis.ledger import FORMATS  # noqa: E402

TABLE = ROOT / "reference" / "text_numbers.tsv"
LEDGER = ROOT / "outputs" / "numbers.json"
COLUMNS = ["where", "printed", "key", "part", "fmt", "tolerance", "note", "context"]
MONTHS = ("January February March April May June July August September October November December").split()


def _round_to(step):
    return lambda x: f"{round(x / step) * step:,.0f}"


TEXT_FORMATS = {  # formats the text uses beyond the ledger's own
    "dec1": lambda x: f"{x:.1f}",                      # one decimal (odds ratios, days, multiples)
    "sdec2": lambda x: f"{x:+.2f}",
    "pct2": lambda x: f"{100 * x:.2f}",
    "pct0_abs": lambda x: f"{100 * abs(x):.0f}",
    "pct1_abs": lambda x: f"{100 * abs(x):.1f}",       # a difference printed without its sign ("3.4 points")
    "dec2_abs": lambda x: f"{abs(x):.2f}",
    "dec3_abs": lambda x: f"{abs(x):.3f}",
    "int_100": _round_to(100),                         # "about 13,600"
    "int_1000": _round_to(1000),                       # "about 13,000", "74,000"
    "int_10000": _round_to(10000),                     # "about 350,000"
    "usd2": lambda x: f"{x:.2f}",                      # US$0.04
    "usd_100": _round_to(100),                         # "US$34,300"
    "s1": lambda x: f"{x:.1f}",
    "s0": lambda x: f"{x:.0f}",
    "sci_mantissa": lambda x: f"{x:.0e}".split("e")[0],  # 6 of "6 x 10^-7"
    "sci_exponent": lambda x: str(int(f"{x:.0e}".split("e")[1])),  # -7 of "6 x 10^-7"
    "date_text": lambda x: (lambda d: f"{d.day} {MONTHS[d.month - 1]} {d.year}")(date.fromisoformat(str(x))),
}


def formatted(value, fmt):
    """A value as the manuscript prints it in `fmt` (without a sign the text writes as words)."""
    if fmt in TEXT_FORMATS:
        return TEXT_FORMATS[fmt](value)
    return FORMATS[fmt](value)


# ------------------------------------------------------------------------------------------- the manuscript's numbers

NUMBER = re.compile(r"(?<![\w.\\])(\$-|-)?\d+(?:,\d{3})*(?:\.\d+)?(?![\w])")
DEFINITION = re.compile(r"\s*\\(newcommand|renewcommand|newenvironment|renewenvironment|newcounter|setcounter|"
                        r"makeatletter|makeatother|def)\b")
DATE = re.compile(r"\b\d{1,2} (?:%s) \d{4}\b" % "|".join(MONTHS))
DROP = [  # LaTeX that holds no number of the text: references, citations, layout
    r"(?<!\\)%.*$",
    r"\\(label|ref|eqref|cite|citep|citet|Methods|input|includegraphics|bibliographystyle|bibliography|url|href)"
    r"(\[[^\]]*\])?\{[^}]*\}",
    r"\\(vspace|hspace|enlargethispage|setlength|addtocounter|setcounter|stepcounter|resizebox|rule|fcolorbox|"
    r"textcolor|color)\*?"
    r"(\{[^}]*\})+",
    r"\\(renewcommand|newcommand)\{[^}]*\}(\[\d\])?\{[^}]*\}",
    r"\\begin\{[a-z*]+\}(\[[^\]]*\])?(\{[^}]*\})?", r"\\end\{[a-z*]+\}", r"\\\\(\[[^\]]*\])?",
    r"\\(arraystretch|linewidth|textwidth)",
]


def clean(line):
    for pattern in DROP:
        line = re.sub(pattern, " ", line)
    return line.replace("~", " ").replace("--", " -- ")


def places(lines):
    """For each line of the document, the label of the section, caption or note it belongs to."""
    where, out, i = "front", [], 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("\\begin{abstract}"):
            where = "abstract"
        m = re.match(r"\\(section\*?|subsection\*?|subsubsection|suppnote|paragraph)\{(.*?)\}\s*(\\label\{([^}]+)\})?",
                     line)
        if m:
            where = m.group(4) or (re.sub(r"\W+", "_", m.group(2).lower()).strip("_") if m.group(1) in
                                   ("section*", "subsection*") else where)
        float_ = re.match(r"\\begin\{(figure|table|edfigure|edtable|suppfigure|supptable)\*?\}", line)
        if float_:  # a float's lines belong to its label
            j = i
            while j < len(lines) and not re.match(r"\\end\{%s" % float_.group(1), lines[j]):
                j += 1
            labels = [re.search(r"\\label\{([^}]+)\}", x).group(1) for x in lines[i:j + 1] if "\\label{" in x]
            label = labels[0] if labels else where
            out.extend([label] * (j - i + 1))
            i = j + 1
            continue
        out.append(where)
        i += 1
    return out


def numbers(path):
    """Every number of the manuscript from the abstract on: (where, printed, context), in order."""
    lines = Path(path).read_text().splitlines()
    start = next(i for i, x in enumerate(lines) if x.startswith("\\begin{abstract}"))
    where = places(lines)
    found = []
    for i in range(start, len(lines)):
        if DEFINITION.match(lines[i]):
            continue
        text = clean(lines[i])
        spans = [(m.start(), m.end(), m.group(0)) for m in DATE.finditer(text)]
        for m in NUMBER.finditer(text):
            if any(a <= m.start() < b for a, b, _ in spans):
                continue
            token = m.group(0)
            if token.startswith("-") and m.start() > 0 and text[m.start() - 1].isalnum():
                token = token[1:]  # a name such as GPT-6.1: the hyphen is not a sign
                if token in ("", None):
                    continue
            spans.append((m.start(), m.end(), token))
        for a, b, token in sorted(spans):
            context = re.sub(r"\s+", " ", text[max(0, a - 60):b + 40]).strip()
            found.append((where[i], token, context))
    return found


def plain(token):
    """The digits of a printed number: no $, the sign kept."""
    return token.replace("$", "").strip()


# ------------------------------------------------------------------------------------------- the check

def part_of(entry, part):
    if part in ("", "value"):
        value = entry["value"]
    elif part in ("lo", "hi"):
        value = entry["value"][0 if part == "lo" else 1]
    elif part in ("ci_lo", "ci_hi"):
        value = entry["ci"][0 if part == "ci_lo" else 1]
    else:
        raise ValueError(f"unknown part {part!r}")
    return value


def within_units(got, want, units=1):
    """Whether two printed numbers differ by at most `units` of the last printed digit."""
    try:
        g, w = float(got.replace(",", "")), float(want.replace(",", ""))
    except ValueError:
        return False
    decimals = len(want.split(".")[1]) if "." in want else 0
    return abs(g - w) <= units * 10 ** -decimals + 1e-12


def check_rows(rows, ledger):
    """The keyed rows that differ from the ledger: (row number, row, what the ledger prints or why)."""
    bad = []
    for n, row in enumerate(rows, 2):
        if not row["key"]:
            if not row["note"]:
                bad.append((n, row, "no key and no note"))
            continue
        entry = ledger.get(row["key"])
        if entry is None:
            bad.append((n, row, "key not in the ledger"))
            continue
        try:
            value = part_of(entry, row["part"])
            got = formatted(value, row["fmt"])
        except (KeyError, TypeError, ValueError, IndexError) as error:
            bad.append((n, row, f"cannot format: {error}"))
            continue
        want = plain(row["printed"])
        if want.startswith("+") and not got.startswith("+"):
            want = want[1:] if not got.startswith("-") else want
        if got == want or (row["tolerance"] and within_units(got, want, int(row["tolerance"]))):
            continue
        if isinstance(value, float) and math.isnan(value):
            got = "NaN"
        bad.append((n, row, f"ledger prints {got}"))
    return bad


def read_table(path=TABLE):
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    for row in rows:
        for c in COLUMNS:
            row.setdefault(c, "")
            row[c] = row[c] or ""
    return rows


def compare_manuscript(rows, path):
    """Differences between the manuscript's numbers and the table's rows, by section, in order."""
    found = numbers(path)
    have = [(r["where"], r["printed"]) for r in rows]
    seen = [(w, t) for w, t, _ in found]
    problems = []
    import difflib
    for op, a1, a2, b1, b2 in difflib.SequenceMatcher(a=have, b=seen, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        for w, t in have[a1:a2]:
            problems.append(f"in the table, not in the manuscript: {w}: {t}")
        for k in range(b1, b2):
            w, t, c = found[k]
            problems.append(f"in the manuscript, not in the table: {w}: {t}   ({c})")
    return problems


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--ledger", default=str(LEDGER), help="the ledger (default outputs/numbers.json)")
    parser.add_argument("--table", default=str(TABLE), help="the table (default reference/text_numbers.tsv)")
    parser.add_argument("--manuscript", help="the manuscript's .tex file: also check that its numbers are the table's")
    args = parser.parse_args(argv)
    if not Path(args.ledger).exists():
        sys.exit(f"{args.ledger} not found: run `python -m analysis` (make numbers) first")
    ledger = {e["key"]: e for e in json.load(open(args.ledger))}
    rows = read_table(args.table)
    bad = check_rows(rows, ledger)
    keyed = sum(bool(r["key"]) for r in rows)
    for n, row, why in bad:
        print(f"line {n}: {row['where']}: {row['printed']} [{row['key']} {row['part'] or 'value'} {row['fmt']}]: "
              f"{why}   ({row['context']})")
    notes = {}
    for r in rows:
        if not r["key"]:
            notes[r["note"].split(":")[0]] = notes.get(r["note"].split(":")[0], 0) + 1
    print(f"{len(rows)} numbers in the manuscript's text; {keyed} keyed to the ledger, {keyed - len([b for b in bad if b[1]['key']])}"
          f" of them equal; {len(rows) - keyed} not results: " + ", ".join(f"{v} {k}" for k, v in sorted(notes.items())))
    problems = compare_manuscript(rows, args.manuscript) if args.manuscript else []
    for p in problems:
        print(p)
    if args.manuscript:
        print(f"manuscript {args.manuscript}: {len(problems)} differences between its numbers and the table")
    return 1 if bad or problems else 0


if __name__ == "__main__":
    sys.exit(main())
