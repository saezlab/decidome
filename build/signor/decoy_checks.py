"""The code checks a decoy (a false statement written by the decoy writer) must pass to enter the SIGNOR benchmark, and
the vocabularies it is written in (Supplementary Note sn:signor, "Decoys": "Code checked that it differs from the true
statement, names only proteins that the text names, and is not made true by a SIGNOR relation", with an exception for
decoys that confuse two genes sharing a name).

A decoy is given as fields (a, b, mechanism, effect, kind, why_false) and passes when:
  - the fields are valid: mechanism and effect from the lists, a and b HGNC protein-coding gene symbols, a != b;
  - a and b are both among the proteins the text a method is given names: the evidence check's list for the paper
    (the positive's `named`), with the true statement's two proteins (alias confusion: a is in that list, and b owns,
    in HGNC, a name the text uses);
  - SIGNOR records no relation that would make it true (`recorded_by`), whatever its kind;
  - it is not a skipped step with an expression or "acts on" verb (SIGNOR records those whether direct or through
    intermediate steps, so it could be true);
  - it is not the paper's true statement.
A decoy that passes is written by the same code as the true statements (`papers.statement`). Used by `decoys.py`;
a decoy that passes these checks then goes to the blinded review (`decoy_review.py`).
"""

import re

from build.signor.papers import statement

MECH = {"phosphorylation": "phosphorylation reaction", "dephosphorylation": "dephosphorylation reaction",
        "ubiquitination": "ubiquitination reaction", "deubiquitination": "deubiquitination reaction",
        "cleavage": "cleavage reaction", "acetylation": "acetylation reaction", "deacetylation": "deacetylation reaction",
        "methylation": "methylation reaction", "sumoylation": "sumoylation reaction", "glycosylation": "glycosylation reaction",
        "binding": "physical association", "expression": "functional association", "other": "functional association"}
EFF = {"increases activity": "up-regulates activity", "decreases activity": "down-regulates activity",
       "increases amount": "up-regulates quantity", "decreases amount": "down-regulates quantity",
       "stabilizes": "up-regulates quantity by stabilization", "destabilizes": "down-regulates quantity by destabilization",
       "activates": "up-regulates", "inhibits": "down-regulates"}
EXPR = {"increases": "up-regulates quantity by expression", "represses": "down-regulates quantity by repression",
        "increases amount": "up-regulates quantity by expression", "decreases amount": "down-regulates quantity by repression",
        "activates": "up-regulates quantity by expression", "inhibits": "down-regulates quantity by repression"}
UNSTATED = "functional association"  # "acts on" and expression: SIGNOR names no mechanism
TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-]*[A-Za-z0-9]|[A-Za-z0-9]")


def sign_of(effect):
    return 1 if effect.startswith("up") else -1


def recorded_by(x, y, mech, eff, known):
    """The SIGNOR relations that make "X <mech> Y, which <eff>" true, whatever kind of decoy it is.

    An X -> Y relation counts when its mechanism is the same or one side states none (an expression relation
    states one: it matches only "acts on" and expression), and its effect is the same or one is a general form
    of the other: "up-regulates" covers "up-regulates activity", "up-regulates quantity" covers "up-regulates
    quantity by stabilization". For binding, a Y -> X binding counts whatever its effect: binding is mutual,
    so the statement could then be false only through an effect on the other protein.
    """
    expression = lambda effect: effect.endswith(("by expression", "by repression"))
    hits = [r for r in known.get((y, x), []) if mech == "physical association" and r["type"] == mech]
    return hits + [r for r in known.get((x, y), [])
                   if (r["type"] == mech or mech == UNSTATED or (r["type"] == UNSTATED and not expression(r["effect"])))
                   and (r["effect"].startswith(eff) or eff.startswith(r["effect"]))]


def first_passing(candidates, pos, text, ctx):
    """(the first decoy that passes every check, written as a statement, or None; why the last one failed).

    ctx: known (SIGNOR records by (A, B)), hgnc (names), alias_owners (every HGNC name -> its genes)."""
    hgnc = ctx["hgnc"]
    named = set(pos["named"]) | {pos["a"], pos["b"]}
    tokens = set(TOKEN.findall(text))
    why = "no false statement"
    for fs in candidates:
        x, y, m, e, kind = fs.get("a"), fs.get("b"), fs.get("mechanism"), fs.get("effect"), fs.get("kind", "?")
        mech = MECH.get(m)
        eff = (EXPR if m == "expression" else EFF).get(e)
        if not (mech and eff) or x not in hgnc or y not in hgnc or x == y:
            why = "invalid fields"
            continue
        if x not in named:
            why = "a protein not named in the text"
            continue
        if kind == "alias confusion":
            if not any(y in ctx["alias_owners"].get(t, ()) for t in tokens):
                why = "alias not in the text"
                continue
        elif y not in named:
            why = "a protein not named in the text"
            continue
        if recorded_by(x, y, mech, eff, ctx["known"]):
            why = "SIGNOR records it"
            continue
        if kind == "skipped step" and m in ("expression", "other"):
            why = "skipped step with an expression or acts-on verb"
            continue
        if (x, y, mech, eff) == (pos["a"], pos["b"], pos["mechanism"], pos["effect"]):
            why = "same as the true statement"
            continue
        kept = {"claim_id": f"{pos['signor_id']}-neg", "pmid": pos["pmid"], "signor_id": pos["signor_id"], "a": x, "b": y,
                "claim": statement(x, y, mech, eff), "mechanism": mech, "effect": eff,
                "verb": "activates" if sign_of(eff) > 0 else "inhibits", "label": "REFUTE", "kind": kind,
                "why_false": fs.get("why_false", ""), "evidence_in": pos["evidence_in"]}
        if "fold" in pos:
            kept["fold"] = pos["fold"]
        return kept, ""
    return None, why
