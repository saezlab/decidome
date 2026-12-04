"""The numbers ledger: every number the paper prints, under one key, with the module that computed it.

Each analysis module calls `record` for every number it computes that the text, a caption or a table quotes, saves its
full results with `save`, and returns the entries it recorded; `python -m analysis` then calls `write` once, which
writes outputs/numbers.json (every entry) and outputs/numbers.tsv (one row per printed value, an interval as a second
row under key + ".ci"). tools/check_numbers.py compares the printed values with the manuscript.

A key is `<area>.<benchmark>.<model>.<prompt>.<metric>[.<qualifier>]` as far as these apply, in lowercase words
separated by dots, e.g. `models.cdb.glide.optimized.accuracy`. Fixed words: the areas in AREAS; benchmarks signor,
cdb, both (the two test halves), proclaim, all (both test halves and ProClaim-eval), excluded; models glide, claude,
sol, glm, mammoth, pplx, and language_models or all for a number taken over several; prompts plain, guideline,
guideline_passages, optimized, abstract, shown (each language model with the prompt the paper shows it with), and the
two further methods asked on the test halves by their names (tested_fix, optimized_fulltext, and
guideline_passages_again and optimized_again, the reference methods asked again in the same run); halves test,
validation.

A value is kept at full precision; `printed` is how the paper shows it, by its format:
  pct1, pct0   a share as a percentage, one or no decimal (0.8461 -> 84.6, 85)
  pts1         a difference of shares in points, signed, one decimal (0.027 -> +2.7)
  dec3, dec2   three or two decimals (0.9174 -> 0.917)
  sdec3        three decimals, signed (0.0103 -> +0.010)
  int          a count, with a thousands comma (8616 -> 8,616)
  usd0, usd_k  US dollars without decimals (78), or with a thousands comma (6722 -> 6,722)
  times0       a ratio, no decimal (87.2 -> 87)
  s2           seconds to two significant digits (0.2238 -> 0.22, 3.71 -> 3.7)
  date         an ISO date, printed as given
A range (lo, hi) is printed as "lo--hi" in its format. An interval `ci` is printed the same way, its ends unsigned
for a signed format (pts1 -> "1.0--4.5", sdec3 -> "-0.010--0.026"), as the tables print them. Negative numbers are
printed with a plain hyphen-minus.
"""

import csv
import json
import re

from verifier import paths

AREAS = ("benchmark", "prompts", "models", "steps", "errors", "thresholds", "confidence", "fulltext", "cost", "time",
         "decision_models", "loop", "batching", "indra", "pln", "settings", "dates", "external")
KEY = re.compile(r"[a-z0-9_-]+(\.[a-z0-9_-]+)+")

_entries = {}


def _signif(x, digits):
    """x rounded to `digits` significant digits, printed without a trailing exponent."""
    return f"{float(f'{x:.{digits}g}'):g}" if x else "0"


FORMATS = {
    "pct1": lambda x: f"{100 * x:.1f}",
    "pct0": lambda x: f"{100 * x:.0f}",
    "pts1": lambda x: f"{100 * x:+.1f}",
    "dec3": lambda x: f"{x:.3f}",
    "dec2": lambda x: f"{x:.2f}",
    "sdec3": lambda x: f"{x:+.3f}",
    "int": lambda x: f"{round(x):,}",
    "usd0": lambda x: f"{x:.0f}",
    "usd_k": lambda x: f"{x:,.0f}",
    "times0": lambda x: f"{x:.0f}",
    "s2": lambda x: _signif(x, 2),
    "date": str,
}


UNSIGNED = {"pts1": "pct1", "sdec3": "dec3"}  # the format of an interval's ends


def printed(value, fmt):
    """How the paper prints a value in a format; a (lo, hi) pair as "lo--hi"."""
    if fmt not in FORMATS:
        raise ValueError(f"unknown format {fmt!r}; known: {', '.join(FORMATS)}")
    if isinstance(value, (list, tuple)):
        lo, hi = value
        return f"{FORMATS[fmt](lo)}--{FORMATS[fmt](hi)}"
    return FORMATS[fmt](value)


def record(key, value, *, fmt, source, ci=None, n=None, inputs=(), level="a"):
    """Enter one number into the ledger and return its entry.

    key: as in the module docstring; value: the number at full precision (or a (lo, hi) range); fmt: its format;
    source: the function that computed it ("module:function"); ci: its interval (lo, hi), if any; n: the number of
    statements behind it, if any; inputs: the files it was computed from; level: "a", or "b" when it is read from a file
    a level-b script made. A key can be recorded once.
    """
    if not KEY.fullmatch(key) or key.split(".")[0] not in AREAS:
        raise ValueError(f"bad ledger key {key!r}: lowercase words separated by dots, starting with one of {AREAS}")
    if key in _entries:
        raise ValueError(f"ledger key {key!r} recorded twice (first by {_entries[key]['source']})")
    if level not in ("a", "b"):
        raise ValueError(f"level must be 'a' or 'b', not {level!r}")
    entry = {"key": key, "value": list(value) if isinstance(value, tuple) else value,
             "ci": list(ci) if ci is not None else None, "n": n, "fmt": fmt, "printed": printed(value, fmt),
             "printed_ci": printed(ci, UNSIGNED.get(fmt, fmt)) if ci is not None else None, "source": source,
             "inputs": [str(p) for p in inputs], "level": level}
    _entries[key] = entry
    return entry


def entries():
    """Every entry recorded so far, in the order recorded."""
    return list(_entries.values())


def clear():
    """Forget every entry (a fresh ledger)."""
    _entries.clear()


def save(name, data):
    """Write one analysis module's full results to outputs/results/<name>.json, which the figures and tables read;
    return the path."""
    paths.OUTPUT_RESULTS.mkdir(parents=True, exist_ok=True)
    path = paths.OUTPUT_RESULTS / f"{name}.json"
    path.write_text(json.dumps(data, indent=1) + "\n")
    return path


def write(folder=None):
    """Write the ledger: numbers.json (every entry, sorted by key) and numbers.tsv (key, printed value, source; an
    interval on its own row under key + ".ci") in `folder` (default outputs/). Returns the two paths."""
    folder = paths.OUTPUTS if folder is None else folder
    folder.mkdir(parents=True, exist_ok=True)
    rows = sorted(_entries.values(), key=lambda e: e["key"])
    json_path, tsv_path = folder / "numbers.json", folder / "numbers.tsv"
    json_path.write_text(json.dumps(rows, indent=1) + "\n")
    with open(tsv_path, "w", newline="") as f:
        out = csv.writer(f, delimiter="\t", lineterminator="\n")
        out.writerow(["key", "printed", "source"])
        for e in rows:
            out.writerow([e["key"], e["printed"], e["source"]])
            if e["printed_ci"] is not None:
                out.writerow([e["key"] + ".ci", e["printed_ci"], e["source"]])
    return json_path, tsv_path
