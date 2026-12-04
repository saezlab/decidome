"""FamPlex's families and complexes, which tell which genes a family partner stands for.

INDRA grounds many entities to a FamPlex family or complex (PKA, PP1, SERCA). The study counts such a partner as
curated when any of its member genes is curated with the gene in OmniPath, and the paper facts name a family's
members to the decision model. FamPlex's `relations.csv` gives the members: rows `isa` and `partof` whose parent is a
FamPlex entry, followed down to HGNC genes (verifier/indra/facts.py `members`).

The shipped file is the one the study used, downloaded on 11 November 2026 from FamPlex's default branch; its SHA-256
and git blob hash are in data/famplex/SOURCE.md, so the FamPlex commit it corresponds to can be found and a new
download compared with it.

    python -m build.famplex fetch [--ref REF]   download relations.csv (default: the default branch) into work/famplex/
    python -m build.famplex check               compare that download with data/famplex/relations.csv
    python -m build.famplex install             copy the download to data/famplex/relations.csv

FamPlex is released under CC0.
"""

import argparse
import hashlib
import shutil
import urllib.request
from pathlib import Path

from verifier import paths

URL = "https://raw.githubusercontent.com/sorgerlab/famplex/{ref}/relations.csv"
DEFAULT_REF = "master"
SHIPPED = paths.DATA / "famplex" / "relations.csv"


def download_path(work=None):
    return (work or paths.WORK) / "famplex" / "relations.csv"


def fetch(ref=DEFAULT_REF, work=None):
    """Download relations.csv at a FamPlex branch, tag or commit."""
    target = download_path(work)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(urllib.request.urlopen(URL.format(ref=ref), timeout=120).read())
    print(f"FamPlex relations.csv at {ref} -> {target}")


def digests(path):
    """SHA-256 of the file, and its git blob hash (what `git hash-object` gives, to find the commit in FamPlex)."""
    data = path.read_bytes()
    blob = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
    return hashlib.sha256(data).hexdigest(), blob


def check(work=None):
    """Whether a new download equals the shipped file; if not, how many relation rows each has."""
    new, old = download_path(work), SHIPPED
    same = digests(new) == digests(old)
    rows = lambda p: sum(1 for line in open(p) if line.strip())
    print(f"FamPlex: download {'equals' if same else 'differs from'} the shipped file "
          f"({rows(new)} rows downloaded, {rows(old)} shipped)")
    return same


def install(work=None):
    SHIPPED.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(download_path(work), SHIPPED)
    sha256, blob = digests(SHIPPED)
    print(f"{SHIPPED}: SHA-256 {sha256}, git blob {blob}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("command", choices=("fetch", "check", "install"))
    parser.add_argument("--ref", default=DEFAULT_REF, help="FamPlex branch, tag or commit to download")
    parser.add_argument("--work", type=Path, help="folder for downloads (default: work/)")
    args = parser.parse_args()
    if args.command == "fetch":
        fetch(args.ref, args.work)
    elif args.command == "check":
        raise SystemExit(0 if check(args.work) else 1)
    else:
        install(args.work)


if __name__ == "__main__":
    main()
