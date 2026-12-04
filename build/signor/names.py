"""Which SIGNOR proteins a paper's text names, by name matching only (Supplementary Note sn:signor: the ranking of
candidates, "starting with the papers that name the most other SIGNOR proteins").

  name_index(symbols)   {name: symbol} for the names that point to exactly one of these proteins: the symbol, HGNC
                        aliases and previous symbols (data/hgnc/names.json), UniProt names (data/signor/aliases.json),
                        each a single word of 3+ characters with a capital or a digit, specific (with a digit or 5+
                        characters), not a common laboratory word, not a residue such as Y14, and not shared through
                        a symbol stem (HIF-1 belongs to HIF1A, so it names no other protein)
  named(text, index)    the SIGNOR proteins a text names, as whole words (case-sensitive, plus upper-cased symbols
                        with a digit, for mouse-style names)

The matcher only ranks candidates (`candidates.py`); the evidence check's own list of the proteins named replaces it
from step 3 on. A rebuild differs when the HGNC or UniProt names differ (both are shipped as the paper used them).
"""

import json
import re
from collections import defaultdict

from verifier import paths

COMMON = {"DNA", "RNA", "ATP", "ADP", "GTP", "GDP", "AMP", "PCR", "SDS", "PBS", "HEK", "CHO", "MCF", "WT", "KO",
          "mRNA", "siRNA", "shRNA", "miRNA", "cDNA", "ROS", "NMR", "MRI", "GFP", "HA", "FLAG", "MYC-tag", "SH2", "SH3",
          "II", "III", "IV", "VI", "VII", "VIII", "IX", "XI", "XII", "CELL", "AIM", "MAX", "ACT", "CAN", "GAP", "MET",
          "REST", "SET", "CAT", "MARK", "PAGE", "SDS-PAGE", "TNF-alpha", "IFN"}
TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-]*[A-Za-z0-9]|[A-Za-z0-9]")


def hgnc_names():
    return json.load(open(paths.DATA / "hgnc" / "names.json"))


def uniprot_names():
    return json.load(open(paths.DATA / "signor" / "aliases.json"))


def name_index(symbols):
    """{name: symbol} for names that point to exactly one SIGNOR protein."""
    hgnc, uniprot = hgnc_names(), uniprot_names()
    owners = defaultdict(set)
    for s in symbols:
        names = {*hgnc.get(s, {}).get("aliases", []), *hgnc.get(s, {}).get("previous", []), *uniprot.get(s, [])}
        owners[s].add(s)
        for n in names:  # an alias counts only if specific: it has a digit or 5+ characters ("JNK", "AKT", "RCC" don't)
            if (len(n) >= 3 and " " not in n and re.search(r"[A-Z0-9]", n) and n not in COMMON
                    and not re.fullmatch(r"[IVX]+|\d+", n) and (re.search(r"\d", n) or len(n) >= 5)):
                owners[n].add(s)
    norm = lambda n: re.sub(r"[-\s]", "", n.upper())
    stems = defaultdict(set)  # a symbol and the symbol without its last letter: HIF1A -> HIF1A, HIF1
    for t in symbols:
        stems[norm(t)].add(t)
        stems[norm(t)[:-1]].add(t)

    def specific(n, s):
        if n == s:
            return True
        if re.fullmatch(r"[STYKRHDE]\d{1,4}", n):  # reads as an amino-acid residue (Y14, S473)
            return False
        return not (stems.get(norm(n), set()) - {s})  # "HIF-1" is HIF1A's name too, not only SETD2's
    return {n: next(iter(s)) for n, s in owners.items() if len(s) == 1 and specific(n, next(iter(s)))}


def named(text, index):
    """The SIGNOR proteins named in a text, as whole words (case-sensitive, plus upper-cased mouse symbols)."""
    found = set()
    for token in TOKEN.findall(text):
        for t in (token, token.upper() if re.search(r"\d", token) else None):
            if t and t in index:
                found.add(index[t])
                break
    return found
