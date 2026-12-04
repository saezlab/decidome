"""Which names of the claim's two genes the paper uses.

Papers often name a protein by an older or alternative name rather than by its current gene symbol. This looks up
each gene's names (its symbol, HGNC aliases, previous symbols and name, and the UniProt-style names of the cdb name
list) and reports the ones found in the title, abstract, text or figure legends. A name listed for more than one
gene, or shorter than three characters, is not used.
"""

import json
import re
from functools import lru_cache
from pathlib import Path

hgnc_file = "data/hgnc/names.json"
alias_file = "data/cdb/aliases.json"
greek = {"α": "alpha", "β": "beta", "γ": "gamma", "δ": "delta", "κ": "kappa", "ε": "epsilon", "ζ": "zeta"}


def _find(rel):
    for base in [Path.cwd(), *Path(__file__).resolve().parents]:
        if (base / rel).exists():
            return base / rel
    raise FileNotFoundError(rel)


def _norm(s):
    for g, w in greek.items():
        s = s.replace(g, w)
    return s


def _key(name):
    return re.sub(r"[^a-z0-9]", "", _norm(name).lower())


@lru_cache(maxsize=1)
def _tables():
    """symbol -> its names; name key -> the symbols that list it."""
    names = {}
    hgnc = json.load(open(_find(hgnc_file)))
    for sym, entry in hgnc.items():
        names.setdefault(sym, set()).update([sym, entry.get("name") or "", *(entry.get("aliases") or []),
                                              *(entry.get("previous") or [])])
    for sym, lst in json.load(open(_find(alias_file))).items():
        names.setdefault(sym, set()).update([sym, *(lst or [])])
    names = {sym: {n for n in ns if isinstance(n, str) and n} for sym, ns in names.items()}
    owners = {}
    for sym, ns in names.items():
        for n in ns:
            k = _key(n)
            if k:
                owners.setdefault(k, set()).add(sym)
    return names, owners


def _pattern(name):
    toks = [t for t in re.split(r"[\s\-_/,()]+", _norm(name)) if t]
    if not toks:
        return None
    body = r"[\s\-_/]?".join(re.escape(t) for t in toks)
    flags = 0 if len(_key(name)) <= 3 else re.IGNORECASE
    return re.compile(r"(?<![A-Za-z0-9])" + body + r"(?![A-Za-z0-9])", flags)


def _found(sym, text):
    names, owners = _tables()
    key_sym = sym if sym in names else sym.upper()
    hits = []
    for n in sorted(names.get(key_sym, ()), key=lambda x: (-len(x), x)):
        k = _key(n)
        if len(k) < 3 or k.isdigit() or len(owners.get(k, ())) > 1:
            continue
        p = _pattern(n)
        m = p.search(text) if p else None
        if m and all(_key(m.group(0)) != _key(h) for h in hits):
            hits.append(m.group(0))
    return hits[:5]


def gene_names(claim, answers):
    text = _norm("\n".join(str(claim.get(f) or "") for f in ("title", "abstract", "fulltext", "captions")))
    a, b = claim["a"], claim["b"]
    found = {a: _found(a, text), b: _found(b, text)}
    parts = [f"{g} is named there as " + ", ".join(f'"{h}"' for h in hs) for g, hs in found.items() if hs]
    if not parts:
        return {"value": found, "conclusion": None}
    return {"value": found,
            "conclusion": "Names of the claim's genes found in the paper: " + "; ".join(parts) + ". Each of these names is "
                          "listed for that gene in the HGNC and UniProt name lists and for no other gene, so a protein "
                          "the paper calls by it is the product of that gene (or of its orthologue)."}
