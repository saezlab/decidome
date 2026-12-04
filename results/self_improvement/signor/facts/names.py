"""Which HGNC names of the claim's two genes occur in the paper (title, abstract, text, figure legends).

Looks up the regulator's and the target's approved name, aliases and previous symbols in data/hgnc/names.json and
matches them in the paper's text as whole words. Matches names only; never looks for relation words."""

import json
import re
from functools import lru_cache
from pathlib import Path

GREEK = {"α": "alpha", "β": "beta", "γ": "gamma", "δ": "delta", "ε": "epsilon", "ζ": "zeta", "η": "eta",
         "θ": "theta", "ι": "iota", "κ": "kappa", "λ": "lambda", "μ": "mu", "ξ": "xi", "π": "pi", "σ": "sigma",
         "τ": "tau", "ω": "omega"}


NAMES = "data/hgnc/names.json"


def _root():
    here = Path(__file__).resolve()
    for p in here.parents:
        if (p / NAMES).exists():
            return p
    raise FileNotFoundError(NAMES)


@lru_cache(maxsize=1)
def _names():
    return json.load(open(_root() / NAMES))


@lru_cache(maxsize=1)
def _owners():
    """Lower-cased short name -> the approved symbols that carry it (symbol, alias or previous symbol)."""
    out = {}
    for sym, entry in _names().items():
        for n in [sym] + list(entry.get("aliases") or []) + list(entry.get("previous") or []):
            if " " not in n and len(n) <= 12:
                out.setdefault(n.lower(), set()).add(sym)
    return out


def _greek(text):
    for g, w in GREEK.items():
        text = text.replace(g, w)
    return text


def _pattern(name):
    """A whole-word pattern for a name; a hyphen or space may separate letters from digits ('ERK8' ~ 'ERK-8')."""
    name = _greek(name)
    parts = re.findall(r"[A-Za-z]+|[0-9]+|[^A-Za-z0-9]", name)
    out = ""
    for i, part in enumerate(parts):
        if i and parts[i - 1][-1].isalnum() and part[0].isalnum():
            out += r"[- ]?"
        if part in "- ":
            out += r"[- ]?"
        else:
            out += re.escape(part)
    return re.compile(r"(?<![A-Za-z0-9])" + out + r"(?![A-Za-z0-9])", re.I if " " in name else 0)


def _variants(name):
    """Single-word names are matched case-sensitively, also in the rodent style (first letter capital, rest lower)."""
    if " " in name:
        return [name]
    out = [name]
    if name.upper() == name and any(c.isalpha() for c in name):
        out.append(name[0] + name[1:].lower())
    return out


def _usable(name):
    if len(name) < 3 or name.isdigit():
        return False
    return True


def _found(sym, text):
    entry = _names().get(sym)
    if entry is None:
        return None, []
    candidates = [sym] + list(entry.get("aliases") or []) + list(entry.get("previous") or []) + [entry.get("name") or ""]
    seen, hits = set(), []
    for name in candidates:
        if not name or not _usable(name) or name.lower() in seen:
            continue
        seen.add(name.lower())
        for v in _variants(name):
            m = _pattern(v).search(text)
            if m:
                hits.append((name, m.group(0)))
                break
    return entry, hits


def _describe(role, sym, entry, hits):
    if entry is None:
        return None
    full = entry.get("name") or sym
    if not hits:
        return (f"the {role} {sym} ({full}): none of its HGNC names (symbol, aliases, previous symbols, full name) "
                f"occurs in the paper text given")
    shown = []
    for name, seen in hits:
        others = sorted(_owners().get(name.lower(), set()) - {sym}) if " " not in name else []
        txt = f"'{seen}'"
        if name.lower() == sym.lower():
            txt += " (its symbol)"
        elif others:
            txt += f" (an HGNC name of {sym}, also used for {', '.join(others[:3])})"
        else:
            txt += f" (an HGNC name of {sym})"
        shown.append(txt)
    return f"the {role} {sym} ({full}) occurs in the paper as " + ", ".join(shown)


def names_in_paper(claim, answers):
    text = _greek(" ".join(str(claim.get(k) or "") for k in ("title", "abstract", "fulltext", "captions")))
    parts, value = [], {}
    for role, key in (("regulator", "a"), ("target", "b")):
        sym = str(claim.get(key) or "")
        entry, hits = _found(sym, text)
        value[key] = [h[1] for h in hits]
        line = _describe(role, sym, entry, hits)
        if line:
            parts.append(line)
    if not parts:
        return {"value": value, "conclusion": None}
    return {"value": value, "conclusion": "Gene names matched in the paper (HGNC): " + "; ".join(parts) + "."}
