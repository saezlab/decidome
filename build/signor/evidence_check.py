"""The evidence check of the SIGNOR benchmark (step 3, called by `papers.py`; Supplementary Note sn:signor, "True
statements"): one
conversation per SIGNOR relation with a language model (Claude Sonnet 5.5) that locates the curator's evidence in the
text a method is given.

The model is given the relation (as the benchmark states it, with SIGNOR's fields and the HGNC names of A and B), the
curator's comment and the paper's text (title, abstract and, when there is one, the full text with legends, as the
benchmark gives them), with prompts/signor_construction/evidence_check.md as the system prompt. It replies with a JSON
object: the passage holding the curator's evidence, the names the text uses for A and B, a conflict (the text is about
another protein, shows the reverse, or contradicts the effect) or none, and the proteins the text names. It locates;
it does not judge whether the evidence is convincing.

Code checks the reply against the text: the passage, the names of A and B and a conflict's quote must occur in the
text (ignoring case, spacing and dash and quote styles: `norm`). When one does not, the problems go back to the model,
up to MAX_CORRECTIONS times; what still fails then is dropped. Each protein in the list must have an HGNC symbol (an
alias or previous symbol of exactly one gene is replaced by that gene's symbol) and its name must occur in the text; a
protein that does not is dropped from the list without a correction. A relation passes when the passage is found, A
and B are named, nothing conflicts, and the text names at least MIN_OTHERS other SIGNOR proteins.

Every reply is cached under the SHA-256 of its request (work/signor/evidence_check/cache/, `construction_lm.ask`);
each relation's conversation and verdict are written to work/signor/evidence_check/out/<signor_id>.json (they quote
the paper: never shipped). Inputs that change a request: the prompt file, the paper's frozen record, SIGNOR's fields
and comment, data/hgnc/names.json and the model's name.
"""

import json
import re
import unicodedata

from build.signor import EVIDENCE_CHECK
from build.signor.construction_lm import ask, read_json_object, reply_text, strip_none
from build.signor.freeze import sha256, write_json
from verifier import paths, statements

PROMPT = paths.PROMPTS / "signor_construction" / "evidence_check.md"
EFFORT, MAX_TOKENS, MAX_CORRECTIONS, MIN_OTHERS = "medium", 32000, 2, 2
KINDS = ("different protein", "reversed", "contradicted")
DASHES = str.maketrans({c: "-" for c in "‐‑‒–—−"}
                       | {"‘": "'", "’": "'", "“": '"', "”": '"'})


def context(recs):
    """What the check needs besides the paper: HGNC names, the symbol of each alias or previous symbol that belongs to
    exactly one gene, and the proteins SIGNOR records relations for."""
    hgnc = json.load(open(paths.DATA / "hgnc" / "names.json"))
    owners = {}
    for sym, g in hgnc.items():
        for n in {*g["aliases"], *g["previous"]} - {sym}:
            owners.setdefault(n, set()).add(sym)
    return {"hgnc": hgnc, "symbol_of": {n: next(iter(s)) for n, s in owners.items() if len(s) == 1 and n not in hgnc},
            "signor_proteins": {x for r in recs for x in (r["a"], r["b"])}}


def norm(text):
    """Text as compared with a quote: NFKC, case-folded, one style of dash and quote, single spaces."""
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", text).translate(DASHES).casefold()).strip()


def parts(paper):
    """{where: text} for what a method is given: title, abstract, and the full text's body and legends."""
    out = {"title": paper["title"], "abstract": paper["abstract"]}
    if paper["fulltext"]:
        body, legends = statements.full_text(paper["fulltext"])
        out |= {"body": body, "legend": legends}
    return out


def render(rel, paper, hgnc):
    """The user message for one relation."""
    name = lambda s: f"{s} ({hgnc.get(s, {}).get('name', 'no HGNC name')})"
    p = parts(paper)
    out = [f"# {rel['signor_id']} (PMID {rel['pmid']})", "", f"**The statement:** {rel['claim']}", "",
           f"**SIGNOR's fields:** interaction type {rel['type']}; effect {rel['effect']}", "",
           f"**A:** {name(rel['a'])}", f"**B:** {name(rel['b'])}", "", f"**The curator's comment:** {rel['comment']}", "",
           "---", "", f"**Title:** {p['title']}", "", f"**Abstract:** {p['abstract']}", ""]
    if "body" in p:
        out += ["**Full text:**", "", p["body"], "", "**Figure and table legends:**", "", p["legend"]]
    else:
        out += ["**Full text:** none (title and abstract only)"]
    return "\n".join(out)


def request(model, effort, system, messages):
    """The request of one turn."""
    return {"model": model, "max_tokens": MAX_TOKENS, "thinking": {"type": "adaptive", "display": "summarized"},
            "output_config": {"effort": effort}, "system": system, "messages": messages}


def read_reply(text):
    """(the answer, None) or (None, what is wrong with its format)."""
    data, problem = read_json_object(text)
    if problem:
        return None, problem
    ev, conflict, proteins = data.get("evidence"), data.get("conflict"), data.get("proteins", [])
    if ev is not None and not (isinstance(ev, dict) and isinstance(ev.get("quote"), (str, type(None)))):
        return None, '`evidence` must be null or {"quote": "..."}.'
    for k in ("a", "b"):
        if data.get(k) is not None and not isinstance(data[k], str):
            return None, f"`{k}` must be null or a string."
    if conflict is not None and not (isinstance(conflict, dict) and conflict.get("kind") in KINDS):
        return None, f'`conflict` must be null or {{"kind": one of {", ".join(KINDS)}, "quote": "...", "reason": "..."}}.'
    if not isinstance(proteins, list) or not all(isinstance(p, dict) and isinstance(p.get("symbol"), str)
                                                 and isinstance(p.get("as"), str) for p in proteins):
        return None, '`proteins` must be a list of {"symbol": "...", "as": "..."}.'
    blank = lambda s: s if isinstance(s, str) and s.strip() else None
    return {"evidence": blank((ev or {}).get("quote")), "a": blank(data.get("a")), "b": blank(data.get("b")),
            "conflict": conflict, "proteins": [{"symbol": p["symbol"].strip(), "as": p["as"]} for p in proteins]}, None


def ground(answer, given, ctx):
    """(the answer with what the text bears out, the problems to send back, the proteins dropped from the list): every
    quote and name must occur in `given` ({where: normalised text}); every protein needs an HGNC symbol."""
    where = lambda s: next((w for w, t in given.items() if norm(s) in t), None)
    kept, problems, dropped = dict(answer), [], []
    if answer["evidence"] and not where(answer["evidence"]):
        problems.append(f"The evidence passage isn't in the text exactly as you copied it: \"{answer['evidence'][:200]}\".")
        kept["evidence"] = None
    for k in ("a", "b"):
        if answer[k] and not where(answer[k]):
            problems.append(f"The name you gave for {k.upper()}, \"{answer[k]}\", isn't in the text.")
            kept[k] = None
    c = answer["conflict"]
    if c and not (isinstance(c.get("quote"), str) and c["quote"].strip() and where(c["quote"])):
        problems.append("The conflict's quote isn't in the text exactly as you copied it.")
        kept["conflict"] = None
    proteins = []
    for p in answer["proteins"]:
        symbol = p["symbol"] if p["symbol"] in ctx["hgnc"] else ctx["symbol_of"].get(p["symbol"])
        if symbol is None:
            dropped.append(f"{p['symbol']} ({p['as']}): not an HGNC symbol")
        elif not where(p["as"]):
            dropped.append(f"{p['symbol']} ({p['as']}): not in the text")
        else:
            proteins.append({"symbol": symbol, "as": p["as"]})
    kept["proteins"] = proteins
    kept["evidence_where"] = where(kept["evidence"]) if kept["evidence"] else None
    return kept, problems, dropped


def verdict(kept, rel, ctx):
    """(passed, the outcome): the first reason the relation fails, or "pass"."""
    others = {p["symbol"] for p in kept["proteins"]} & ctx["signor_proteins"] - {rel["a"], rel["b"]}
    if kept["conflict"]:
        return False, f"conflict: {kept['conflict']['kind']}"
    if not kept["evidence"]:
        return False, "evidence not in the text"
    if not kept["a"]:
        return False, "A not named"
    if not kept["b"]:
        return False, "B not named"
    if len(others) < MIN_OTHERS:
        return False, f"fewer than {MIN_OTHERS} other SIGNOR proteins named"
    return True, "pass"


def check(lm, system, rel, paper, ctx, cfg, folder=EVIDENCE_CHECK):
    """One relation: ask, check against the text, correct; writes <folder>/out/<signor_id>.json and returns the
    record. rel: a SIGNOR record with its statement rendered ("claim"); lm: a client, or None to replay offline."""
    user = render(rel, paper, ctx["hgnc"])
    given = {w: norm(t) for w, t in parts(paper).items()}
    messages = [{"role": "user", "content": user}]
    record = {"signor_id": rel["signor_id"], "pmid": rel["pmid"], "a": rel["a"], "b": rel["b"], "claim": rel["claim"],
              "model": cfg["model"], "effort": cfg["effort"], "user_sha256": sha256(user), "turns": []}
    kept = None
    for turn in range(MAX_CORRECTIONS + 1):
        try:
            key, response, cached = ask(lm, request(cfg["model"], cfg["effort"], system, messages), folder / "cache")
        except Exception as error:  # the SDK has retried, or the replay lacks it; the walk stops here
            record |= {"outcome": "error", "passed": False, "error": f"{type(error).__name__}: {str(error)[:500]}"}
            return record
        reply = reply_text(response)
        step = {"request_sha256": key, "cached": cached, "stop_reason": response["stop_reason"], "usage": response["usage"],
                "thinking": [b.get("thinking", "") for b in response["content"] if b["type"] == "thinking"], "reply": reply}
        record["turns"].append(step)
        if response["stop_reason"] == "refusal":
            step["stop_details"] = response.get("stop_details")
            break
        answer, problem = read_reply(reply)
        if answer is not None:
            kept, problems, dropped = ground(answer, given, ctx)
            if dropped:
                step["dropped"] = dropped
            if not problems:
                break
            step["problems"] = problems
            follow = "\n".join(problems) + "\n\nCorrect these and reply with the whole JSON object again."
        else:
            step["problems"] = [problem]
            follow = f"{problem}\n\nReply with only the JSON object, in the answer format."
        if turn == MAX_CORRECTIONS:
            break
        messages = messages + [{"role": "assistant", "content": strip_none(response["content"])},
                               {"role": "user", "content": follow}]
    if kept is None:
        stop = record["turns"][-1]["stop_reason"]
        record |= {"outcome": "refused" if stop == "refusal" else "bad format", "passed": False}
    else:
        passed, outcome = verdict(kept, rel, ctx)
        named = sorted({p["symbol"] for p in kept["proteins"]} | {rel["a"], rel["b"]})
        where = kept["evidence_where"]
        record |= {"answer": kept, "named": named, "evidence_where": where,
                   "evidence_in": None if where is None else "abstract" if where in ("title", "abstract") else "fulltext",
                   "outcome": outcome, "passed": passed}
    write_json(folder / "out" / f"{rel['signor_id']}.json", record)
    return record


def evidence_of(signor_id, folder=EVIDENCE_CHECK):
    """(the evidence passage the check found for a relation, where it is), or (None, None) when there is no record."""
    path = folder / "out" / f"{signor_id}.json"
    if not path.exists():
        return None, None
    r = json.load(open(path))
    return (r.get("answer") or {}).get("evidence"), r.get("evidence_where")
