"""Steps 4 and 5 of the SIGNOR benchmark: the decoys (one false statement per paper, written by a language model) and
the assembly of the statements (Supplementary Note sn:signor, "Decoys" and "Final sets": 613 training and 421 test
papers, each with one true statement and one decoy).

  generate  one conversation per chosen paper (work/signor/positives_{train,test}.jsonl, from `papers.py`) with the
            decoy writer (Claude Opus 5.5, adaptive thinking, effort high; prompts/signor_construction/decoy_writer.md).
            The user message gives SIGNOR's statement, the paper's other SIGNOR relations, the relations SIGNOR records
            among the proteins the text names, the title, abstract, full text and legends as the benchmark gives them to
            a method, the passage holding the evidence and the proteins named (both from the evidence check), and the
            names in the text that HGNC gives to more than one gene. The reply is JSON: optionally a flag that the text
            does not support SIGNOR's statement (with a reason), and one false statement as fields, or none. Code checks
            the decoy (`decoy_checks.first_passing`), then the blinded reviewer (`decoy_review.review`, Gemini 4 Argon)
            reads it with the text: it is rejected when the reviewer quotes a passage of the text that supports it, or
            finds it unrealistic for the paper (not for alias confusion: the reviewer cannot know the name is shared,
            and code checks that the text uses a name HGNC gives to b). When it fails, the reason goes back to the
            writer, up to MAX_CORRECTIONS times. Each paper's conversation is written to
            work/signor/decoys/<half>/out/<pmid>.json, each run to work/signor/decoys/runs.jsonl.
  assemble  code only: the statements of each half, work/signor/{train,test}.jsonl (one true statement and its decoy
            for each paper whose decoy passed; a test paper is dropped when one of its statements pairs two proteins
            that a training statement pairs), work/signor/flagged.jsonl (papers whose true statement the writer flagged,
            with the reason), work/signor/decoys/report.md and report.json, and work/signor/construction.json (every
            count of steps 2 to 5, as data/signor/construction/construction.json holds the paper's).

The statements are written as the paper's: a decoy keeps the writer's reason (`why_false`, which can quote the paper;
the shipped statements drop it) and no statement carries `has_fulltext` (`build/texts.py` and the statement loader
add it). Every writer and reviewer reply is cached under the SHA-256 of its request (work/signor/decoys/cache/), so
with the paper's cache and --offline the run replays the paper's; run anew, the language models write other decoys.

Usage:
  python -m build.signor.decoys generate [--offline] [--split train|test|both] [--pmids 1,2] [--workers N]
                                         [--model M] [--review-model M] [--effort E]
  python -m build.signor.decoys assemble [--split ...]
"""

import argparse
import json
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from build.signor import DECOYS, EVIDENCE_CHECK, FROZEN, SPLITS, WORK, construction_lm, decoy_checks, decoy_review
from build.signor import evidence_check, export, export_path
from build.signor.candidates import seen_text
from build.signor.construction_lm import ask, read_json_object, reply_text, strip_none
from build.signor.freeze import canonical, check_snapshot, sha256, write_json
from build.signor.papers import EFFECT, MECHANISM, names_context, others_of, statement
from verifier import paths

PROMPT = paths.PROMPTS / "signor_construction" / "decoy_writer.md"
EFFORT, MAX_TOKENS, MAX_CORRECTIONS = "high", 64000, 2
MECHANISMS = list(decoy_checks.MECH)
EFFECTS = list(decoy_checks.EFF) + ["increases", "represses"]
KINDS = ["alias confusion", "wrong mechanism", "skipped step", "contrasted protein", "reversed step", "wrong actor",
         "wrong effect"]
FIELDS = ["a", "b", "mechanism", "effect", "kind", "why_false"]
BUILD_ONLY = {"named"}  # positives' fields used to write decoys, left out of the statements


def positives(splits, pmids=None):
    """[(half, positive)] for the chosen halves, only the given PubMed ids if any."""
    out = []
    for split in splits:
        rows = [json.loads(line) for line in open(WORK / f"positives_{split}.jsonl")]
        out += [(split, r) for r in rows if not pmids or r["pmid"] in pmids]
    return out


def paper_of(pmid):
    path = FROZEN / "papers" / f"{pmid}.json"
    return json.load(open(path)) if path.exists() else None


def context():
    """What writing and checking need: SIGNOR's records by pair and by paper, curator comments, HGNC and UniProt names,
    the names that are aliases of more than one gene, the name index."""
    recs = export.signor_records()
    known, by_pmid = defaultdict(list), defaultdict(list)
    for r in recs:
        known[(r["a"], r["b"])].append(r)
        by_pmid[r["pmid"]].append(r)
    hgnc = json.load(open(paths.DATA / "hgnc" / "names.json"))
    alias_owners = defaultdict(set)  # for decoy_checks.first_passing: every HGNC name
    for sym, g in hgnc.items():
        for n in [sym, *g["aliases"], *g["previous"]]:
            alias_owners[n].add(sym)
    shown = names_context(recs)  # the names shown to the writer: 2+ characters, no spaces; the name index
    return {"known": known, "by_pmid": by_pmid, "comment": {r["signor_id"]: r["comment"] for r in recs},
            "hgnc": hgnc, "uniprot": json.load(open(paths.DATA / "signor" / "aliases.json")), "alias_owners": alias_owners,
            "shown_aliases": shown["alias_owners"], "index": shown["index"]}


def describe(r):
    """A SIGNOR record as a statement, as the benchmark writes them."""
    if r["type"] in MECHANISM and r["effect"] in EFFECT:
        return statement(r["a"], r["b"], r["type"], r["effect"])
    return f"{r['a']} -> {r['b']} ({r['type'] or 'no mechanism'}; {r['effect']})"


# ---------------------------------------------------------------------------------------------------------- generate
def render(pos, paper, ctx, checks=EVIDENCE_CHECK):
    """The user message for one paper."""
    pmid, seen = pos["pmid"], seen_text(paper)
    named = pos["named"]  # the evidence check's list (step 3), each name checked against the text
    proteins = set(named) | {pos["a"], pos["b"]}
    recorded = sorted({describe(r) for x in proteins for y in proteins for r in ctx["known"].get((x, y), [])})
    tokens = set(decoy_checks.TOKEN.findall(seen))
    shared = {t: sorted(ctx["shown_aliases"][t]) for t in sorted(tokens) if len(ctx["shown_aliases"].get(t, ())) >= 2}
    out = [f"# PMID {pmid}", "", f"**SIGNOR's statement:** {pos['claim']}", "",
           f"**Other relations SIGNOR cites this paper for:** {'; '.join(others_of(pos, ctx['by_pmid'])) or 'none'}", "",
           "**Relations SIGNOR records among the proteins the text names (from any paper):**", "",
           *([f"- {s}" for s in recorded] or ["none"]), "", f"**Title:** {paper['title']}", "",
           f"**Abstract:** {paper['abstract']}", ""]
    passage, where = evidence_check.evidence_of(pos["signor_id"], checks)
    if passage:
        out += [f"**Where SIGNOR's evidence is (passage from the {where}):** {passage}", ""]
    if paper["fulltext"]:
        p = evidence_check.parts(paper)
        out += ["**Full text:**", "", p["body"], "", "**Figure and table legends:**", "", p["legend"], ""]
    else:
        out += ["**Full text:** none (title and abstract only)", ""]
    out += [f"**Proteins the text names (symbols):** {', '.join(named) or 'none found'}", "",
            "**Names in the text that are official aliases of more than one gene:** "
            + ("; ".join(f"{t} = {', '.join(s)}" for t, s in shared.items()) or "none")]
    return "\n".join(out)


def request(model, effort, system, messages):
    """The writer's request of one turn."""
    return {"model": model, "max_tokens": MAX_TOKENS, "thinking": {"type": "adaptive", "display": "summarized"},
            "output_config": {"effort": effort}, "system": system, "messages": messages}


def read_reply(text):
    """(the answer, None) or (None, what is wrong with its format)."""
    data, problem = read_json_object(text)
    if problem:
        return None, problem
    flag, false = data.get("flag"), data.get("false")
    if isinstance(flag, dict) and not str(flag.get("reason", "")).strip():
        flag = None
    if flag is not None and not isinstance(flag, dict):
        return None, '`flag` must be null or {"reason": "..."}.'
    if false is not None:
        if not isinstance(false, dict):
            return None, "`false` must be null or an object with the fields a, b, mechanism, effect, kind, why_false."
        missing = [k for k in FIELDS if not isinstance(false.get(k), str) or not false[k].strip()]
        if missing:
            return None, f"`false` lacks {', '.join(missing)}."
        for field, allowed in (("mechanism", MECHANISMS), ("effect", EFFECTS), ("kind", KINDS)):
            if false[field] not in allowed:
                return None, f"`{field}` is \"{false[field]}\"; it must be one of: {', '.join(allowed)}."
        false = {k: false[k].strip() for k in FIELDS}
    return {"flag": flag, "false": false}, None


def explain(why, fs, pos, text, ctx):
    """Why the checks reject a decoy, for the writer (decoy_checks.first_passing gives the verdict)."""
    x, y, m, e = fs["a"], fs["b"], fs["mechanism"], fs["effect"]
    if why == "invalid fields":
        bad = [s for s in (x, y) if s not in ctx["hgnc"]]
        if bad:
            return f"{' and '.join(bad)} {'is not an official HGNC symbol' if len(bad) == 1 else 'are not official HGNC symbols'}."
        if x == y:
            return "The two proteins are the same."
        return (f"The effect \"{e}\" doesn't go with the mechanism \"{m}\": expression takes increases or represses "
                "(or an amount); the other mechanisms take the other effects.")
    if why == "a protein not named in the text":
        named = set(pos["named"]) | {pos["a"], pos["b"]}
        missing = [s for s in ((x,) if fs["kind"] == "alias confusion" else (x, y)) if s not in named]
        return (f"{' and '.join(missing) or x} {'is' if len(missing) < 2 else 'are'} not among the proteins the text "
                "names (listed above).")
    if why == "alias not in the text":
        return f"For alias confusion, the text must use a name that HGNC also gives to {y}; it uses none."
    if why == "SIGNOR records it":
        eff = (decoy_checks.EXPR if m == "expression" else decoy_checks.EFF)[e]
        hits = sorted({f"\"{describe(r)}\" (PMID {r['pmid']})"
                       for r in decoy_checks.recorded_by(x, y, decoy_checks.MECH[m], eff, ctx["known"])})
        return f"SIGNOR records {'; '.join(hits)}, which makes the statement true."
    if why == "skipped step with an expression or acts-on verb":
        return ("A skipped step can't use expression or other: SIGNOR records those whether A acts on B directly or "
                "through other proteins, so it would be true.")
    if why == "same as the true statement":
        return "That is SIGNOR's statement, which is true."
    return why


def converse(lm, system, split, pos, ctx, cfg, folder=DECOYS, checks=EVIDENCE_CHECK):
    """One paper: ask, check, correct; writes <folder>/<half>/out/<pmid>.json and returns its outcome."""
    paper = paper_of(pos["pmid"])
    if paper is None:
        return "not frozen"
    user, text = render(pos, paper, ctx, checks), seen_text(paper)
    messages = [{"role": "user", "content": user}]
    record = {"pmid": pos["pmid"], "claim_id": pos["claim_id"], "model": cfg["model"], "effort": cfg["effort"],
              "review_model": cfg["review_model"], "user_sha256": sha256(user), "turns": [], "flag": None, "decoy": None}
    outcome = None
    for turn in range(MAX_CORRECTIONS + 1):
        try:
            key, response, cached = ask(lm, request(cfg["model"], cfg["effort"], system, messages), folder / "cache")
        except Exception as error:  # the SDK has retried, or the replay lacks it; leave the paper for the next run
            outcome = "error"
            record["error"] = f"{type(error).__name__}: {str(error)[:500]}"
            break
        reply = reply_text(response)
        step = {"request_sha256": key, "cached": cached, "stop_reason": response["stop_reason"], "usage": response["usage"],
                "thinking": [b.get("thinking", "") for b in response["content"] if b["type"] == "thinking"], "reply": reply}
        record["turns"].append(step)
        if response["stop_reason"] == "refusal":
            outcome = "refused"
            step["stop_details"] = response.get("stop_details")
            break
        answer, problem = read_reply(reply)
        if answer is not None:
            record["flag"] = answer["flag"]
            if answer["flag"]:
                outcome = "flagged"
                break
            if answer["false"] is None:
                outcome = "no false statement"
                break
            kept, why = decoy_checks.first_passing([answer["false"]], pos, text, ctx)
            if kept:
                verdict = decoy_review.review(lm, kept["claim"], paper, cfg["review_model"], folder / "cache")
                if verdict["verdict"] == "unrealistic" and kept["kind"] == "alias confusion":
                    # the reviewer cannot know the shared name; code checked the text uses a name HGNC gives to b
                    verdict = verdict | {"verdict": "pass", "realism_waived": "alias confusion"}
                step["review"] = verdict
                if verdict["verdict"] == "error":
                    outcome, record["error"] = "error", f"review: {verdict['error']}"
                    break
                if verdict["verdict"] == "pass":
                    record["decoy"], outcome = kept, "decoy"
                    break
                if verdict["verdict"] == "bad format":  # the reviewer cannot vouch for it: the paper gets none
                    outcome = "review failed"
                    break
                why, problem = f"review: {verdict['verdict']}", verdict["problem"]
            else:
                problem = explain(why, answer["false"], pos, text, ctx)
            step["check"] = why
            follow = f"{problem}\n\nGive another false statement for this paper, or none, in the same JSON format."
        else:
            follow = f"{problem}\n\nReply with only the JSON object, in the answer format."
        step["problem"] = problem
        if turn == MAX_CORRECTIONS:
            outcome = "failed checks" if answer is not None else "bad format"
            break
        messages = messages + [{"role": "assistant", "content": strip_none(response["content"])},
                               {"role": "user", "content": follow}]
    record["outcome"] = outcome
    write_json(folder / split / "out" / f"{pos['pmid']}.json", record)
    return outcome


def generate(splits, pmids, cfg, workers, lm):
    system, ctx = PROMPT.read_text(), context()
    rows = positives(splits, pmids)
    inputs = {"snapshot (MANIFEST.json inputs_sha256)": check_snapshot(FROZEN),
              "SIGNOR export": sha256(export_path().read_bytes()),
              **{f"positives_{s}.jsonl": sha256((WORK / f"positives_{s}.jsonl").read_bytes()) for s in SPLITS},
              **{str(p.relative_to(paths.ROOT)): sha256(p.read_bytes())
                 for p in (paths.DATA / "hgnc" / "names.json", paths.DATA / "signor" / "aliases.json")}}
    code = [Path(__file__), PROMPT, decoy_review.PROMPT] + [Path(m.__file__) for m in
                                                            (decoy_checks, decoy_review, evidence_check, construction_lm)]
    run = {"started": construction_lm.now(), "splits": splits, "papers": len(rows), **cfg, "max_tokens": MAX_TOKENS,
           **construction_lm.run_settings(lm), "max_corrections": MAX_CORRECTIONS,
           "prompt_sha256": sha256(PROMPT.read_bytes()), "review_prompt_sha256": sha256(decoy_review.PROMPT.read_bytes()),
           "inputs_sha256": sha256(canonical(inputs)), "inputs": inputs,
           "code_sha256": {p.name: sha256(p.read_bytes()) for p in code}}
    outcomes = Counter()
    with ThreadPoolExecutor(workers) as pool:
        for k, outcome in enumerate(pool.map(lambda r: converse(lm, system, r[0], r[1], ctx, cfg), rows), 1):
            outcomes[outcome] += 1
            if sys.stderr.isatty():
                print(f"  {k}/{len(rows)} papers: {dict(outcomes.most_common())}", end="\r", file=sys.stderr)
    run.update({"finished": construction_lm.now(), "outcomes": dict(outcomes)})
    DECOYS.mkdir(parents=True, exist_ok=True)
    with open(DECOYS / "runs.jsonl", "a") as f:
        f.write(json.dumps(run) + "\n")
    print(json.dumps(run["outcomes"]))


# ---------------------------------------------------------------------------------------------------------- assemble
def assemble(splits):
    check_snapshot(FROZEN)
    report, halves, per_split, flagged, outcomes = ["# SIGNOR decoys, assembled", ""], {}, {}, [], Counter()
    for split in splits:
        claims, papers, left_out, kinds, corrected, reviews, unquoted = [], set(), Counter(), Counter(), Counter(), Counter(), 0
        for _, pos in positives([split]):
            path = DECOYS / split / "out" / f"{pos['pmid']}.json"
            if not path.exists():
                left_out["not generated"] += 1
                continue
            r = json.load(open(path))
            outcomes[r["outcome"]] += 1
            for t in r["turns"]:
                if "review" in t:
                    reviews[t["review"]["verdict"]] += 1
                    unquoted += bool(t["review"].get("supported_unquoted"))
            if r["outcome"] == "flagged":
                flagged.append({"pmid": pos["pmid"], "signor_id": pos["signor_id"], "statement": pos["claim"],
                                "evidence_in": pos["evidence_in"], "reason": r["flag"]["reason"], "split": split})
            if r["outcome"] != "decoy":
                left_out[r["outcome"]] += 1
                continue
            # build-time fields only positives carry (the check's protein list) would mark the true statement
            claims += [{k: v for k, v in pos.items() if k not in BUILD_ONLY}, r["decoy"]]
            kinds[r["decoy"]["kind"]] += 1
            corrected[len(r["turns"]) - 1] += 1
            papers.add(pos["pmid"])
        halves[split] = claims
        per_split[split] = {"papers_with_decoy": len(papers), "statements_assembled": len(claims),
                            "decoys_by_kind": dict(kinds.most_common()),
                            "corrections_before_pass": {str(k): v for k, v in sorted(corrected.items())},
                            "review": dict(reviews.most_common()), "papers_left_out": dict(left_out.most_common())}
        report += [f"## {split}", "", f"{len(papers)} papers kept ({len(claims)} statements)", "",
                   f"false statements by kind: {dict(kinds.most_common())}", "",
                   f"corrections before the false statement passed: {dict(sorted(corrected.items()))}", "",
                   f"independent review, every statement it read: {dict(reviews.most_common())}; passed although the "
                   f"reviewer said supported without a passage found in the text: {unquoted}", "",
                   f"papers left out: {dict(left_out.most_common())}", ""]
    if {"train", "test"} <= set(halves):  # a decoy can pair two proteins the other half pairs
        pair = lambda c: frozenset((c["a"], c["b"]))
        train_pairs = {pair(c) for c in halves["train"]}
        clash = {c["pmid"] for c in halves["test"] if pair(c) in train_pairs}
        halves["test"] = [c for c in halves["test"] if c["pmid"] not in clash]
        per_split["test"]["papers_dropped_pair_in_training"] = len(clash)
        report.append(f"test papers dropped because a protein pair also occurs in training: {len(clash)}\n")
    for split, claims in halves.items():
        (WORK / f"{split}.jsonl").write_text("".join(json.dumps(c) + "\n" for c in claims))
    (WORK / "flagged.jsonl").write_text("".join(json.dumps(q) + "\n" for q in flagged))
    (DECOYS / "report.md").write_text("\n".join(report) + "\n")
    counts = {"outcomes": dict(outcomes.most_common()), "per_split": per_split,
              "benchmark": {s: {"statements": len(c), "papers": len({x["pmid"] for x in c})} for s, c in halves.items()}}
    (DECOYS / "report.json").write_text(json.dumps(counts, indent=1) + "\n")
    construction(counts)
    print("\n".join(report))


def construction(decoy_counts):
    """work/signor/construction.json: every count of the construction in the layout of the paper's
    (data/signor/construction/construction.json), from the funnel, the evidence check's report and the decoys'."""
    funnel = json.load(open(WORK / "funnel.json"))["funnel"]
    check = json.load(open(EVIDENCE_CHECK / "report.json"))
    runs = [json.loads(line) for line in open(DECOYS / "runs.jsonl")] if (DECOYS / "runs.jsonl").exists() else []
    last = runs[-1] if runs else {}
    out = {"funnel": funnel,
           "evidence_check": {"model": check["model"], "effort": check["effort"],
                              "relations_ranked": check["relations ranked"], "papers_ranked": check["papers ranked"],
                              "relations_checked": check["relations checked"], "papers_checked": check["papers checked"],
                              "outcomes": check["outcomes"], "papers_chosen": check["papers chosen by half"],
                              "calls": check["calls"],
                              "checks_not_used": check["checks not used (paper or type filled meanwhile, or the walk ended)"],
                              "conflicts_recorded": check["conflicts recorded"]},
           "decoys": {"model": last.get("model"), "effort": last.get("effort"), "review_model": last.get("review_model"),
                      "outcomes": decoy_counts["outcomes"], "per_split": decoy_counts["per_split"]},
           "benchmark": decoy_counts["benchmark"]}
    (WORK / "construction.json").write_text(json.dumps(out, indent=1) + "\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("stage", choices=["generate", "assemble"])
    ap.add_argument("--offline", action="store_true", help="replay from the request cache only; never call a model")
    ap.add_argument("--split", choices=["train", "test", "both"], default="both")
    ap.add_argument("--pmids", default="", help="comma-separated PubMed ids (default: every paper of the half)")
    ap.add_argument("--model", help="default: the setting DECOY_MODEL")
    ap.add_argument("--review-model", help="default: the setting REVIEW_MODEL")
    ap.add_argument("--effort", default=EFFORT)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args(argv)
    splits = list(SPLITS) if a.split == "both" else [a.split]
    if a.stage == "generate":
        names = construction_lm.model_names(DECOY_MODEL=a.model, REVIEW_MODEL=a.review_model)
        lm = None if a.offline else construction_lm.client()
        generate(splits, {p.strip() for p in a.pmids.split(",") if p.strip()},
                 {"model": names["DECOY_MODEL"], "effort": a.effort, "review_model": names["REVIEW_MODEL"]}, a.workers, lm)
    else:
        assemble(splits)


if __name__ == "__main__":
    main()
