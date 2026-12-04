"""Check the Supplementary Tables: every outputs/tables/<name>.tex (written by `python -m analysis`) must equal the
manuscript's reference/tables/<name>.tex byte for byte. The reference files are the manuscript's table files; their
first line, a LaTeX comment, names the script of this repository that writes the table (reference/README.md).

    python tools/check_tables.py            exit status 1 if a table differs or is missing
    python tools/check_tables.py --diff     also print the differing lines
"""

import argparse
import difflib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "reference" / "tables"
OUTPUT = ROOT / "outputs" / "tables"


def body(path):
    """The file's lines, the first comment line included."""
    return path.read_text().splitlines(keepends=True)


def compare(reference=REFERENCE, output=OUTPUT):
    """{table name: None if equal, else the unified diff (list of lines) or a note}"""
    result = {}
    for ref in sorted(reference.glob("*.tex")):
        out = output / ref.name
        if not out.exists():
            result[ref.stem] = ["missing: " + str(out.relative_to(ROOT))]
            continue
        a, b = body(ref), body(out)
        result[ref.stem] = None if a == b else list(difflib.unified_diff(a, b, "reference", "outputs"))
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--diff", action="store_true", help="print the differing lines")
    args = parser.parse_args(argv)
    result = compare()
    if not result:
        sys.exit(f"no reference tables in {REFERENCE}")
    for name, diff in result.items():
        print(f"{name}.tex: {'identical' if diff is None else 'DIFFERS'}")
        if diff and args.diff:
            sys.stdout.writelines(diff)
    bad = [n for n, d in result.items() if d is not None]
    print(f"{len(result) - len(bad)} of {len(result)} tables identical to the manuscript's")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
