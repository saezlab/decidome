"""HGNC's names of the protein-coding genes (data/hgnc/names.json), the name lists the benchmarks' construction and the
decision model's facts read: the SIGNOR name matcher and evidence check (Supplementary Note sn:signor), the mapping of
connectomeDB2025's mouse-style symbols (Methods, "connectomeDB2025") and the INDRA paper facts.

For each approved symbol whose locus group is "protein-coding gene", its approved name (`name`), alias symbols and
names (`aliases`), previous symbols and names (`previous`) and gene groups (`groups`), from HGNC's complete set:

  python -m build.hgnc fetch              download hgnc_complete_set.txt into work/hgnc/ (about 16 MB; network)
  python -m build.hgnc names [--install]  work/hgnc/names.json from the download (data/hgnc/names.json with --install,
                                          which is how the shipped file was made)

What makes a rebuild differ: HGNC changes daily (new and withdrawn symbols, aliases, groups); the shipped file was
built from the download of 23 October 2026 (data/hgnc/SOURCE.md). `python -m build.drift hgnc` lists the genes and
fields that changed. A change reaches the paper's results only through a rebuilt construction or fact, never through
the shipped statements.
"""

import argparse
import csv
import json
import urllib.request

from verifier import paths

URL = "https://storage.googleapis.com/public-download-files/hgnc/tsv/tsv/hgnc_complete_set.txt"
DOWNLOAD = paths.WORK / "hgnc" / "hgnc_complete_set.txt"


def split(value):
    return [x.strip() for x in value.split("|") if x.strip()]


def fetch():
    DOWNLOAD.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(URL, headers={"User-Agent": "benchmark-rebuild (python-urllib)"})
    DOWNLOAD.write_bytes(urllib.request.urlopen(request, timeout=300).read())
    print(f"{URL} -> {DOWNLOAD.relative_to(paths.ROOT)}")


def names(source=DOWNLOAD):
    """{symbol: {name, aliases, previous, groups}} for the approved protein-coding genes."""
    out = {}
    for r in csv.DictReader(open(source), delimiter="\t"):
        if r["status"] != "Approved" or r["locus_group"] != "protein-coding gene":
            continue
        out[r["symbol"]] = {"name": r["name"], "aliases": split(r["alias_symbol"]) + split(r["alias_name"]),
                            "previous": split(r["prev_symbol"]) + split(r["prev_name"]), "groups": split(r["gene_group"])}
    return out


def write(install=False):
    if not DOWNLOAD.exists():
        raise SystemExit(f"{DOWNLOAD.relative_to(paths.ROOT)} is missing: run `python -m build.hgnc fetch` first")
    result = names()
    dest = paths.DATA / "hgnc" / "names.json" if install else paths.WORK / "hgnc" / "names.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    json.dump(result, open(dest, "w"), indent=0, ensure_ascii=False)
    print(f"{len(result)} protein-coding genes -> {dest.relative_to(paths.ROOT)}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("command", choices=["fetch", "names"])
    ap.add_argument("--install", action="store_true", help="names: write data/hgnc/names.json instead of work/")
    a = ap.parse_args(argv)
    fetch() if a.command == "fetch" else write(a.install)


if __name__ == "__main__":
    main()
