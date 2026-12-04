"""Step 3 of the SIGNOR benchmark: the evidence check over the candidates in rank order, one relation per paper, the
statements, and the split into training and test papers (Supplementary Note sn:signor, "True statements" and
"Training and test halves"; Methods m:statements).

Order: the candidates (`candidates.py`) whose interaction type and effect the statement wording covers (22,735 in the
paper), ranked: a relation that shares exactly one protein with another relation SIGNOR records for the same paper (a
chain SIGNOR documents) first, then the paper's text naming more other SIGNOR proteins (the name matcher's count,
capped at 8), then chance. Chance is a seeded hash (SEED) of the SIGNOR id, so a relation's draw does not depend on
which other candidates there are.

Choice: the relations are walked in that order. A relation is skipped when its paper already has one or its
interaction type has reached TYPE_CAP of the total; otherwise the evidence check (`evidence_check.py`) checks it, and
it is chosen when it passes. The walk stops at TRAIN + TEST papers (2,302 relations from 1,491 papers checked in the
paper). The checks run in parallel batches, but the walk reads their verdicts in rank order, so the choice depends
only on the verdicts, never on timing; a relation the check could not complete (an endpoint error, or a request
missing from the cache in an offline replay) stops the walk.

Statements are written by code from SIGNOR's interaction type and causal statement (`statement`), for example
"PHKG1 phosphorylates PYGM, which increases its activity" or "HOXA10 represses the expression of PHGDH", so that the
decoys, given as the same fields, read alike.

Split: papers that share a protein pair (either order) in any of their SIGNOR relations form one group; the groups are
taken in a seeded hash order and the test half takes each one it has room for (TEST papers), the training half the
rest (TRAIN papers, then five folds that keep papers and protein pairs together, `folds`).

Writes, in work/signor/: positives_train.jsonl, positives_test.jsonl (one SIGNOR relation per paper, as a statement,
with where the evidence is and the proteins the check found named), and in work/signor/evidence_check/: runs.jsonl
(each run's settings, fingerprints and counts), report.md, report.json (counts) and conflicts.jsonl (the relations the
check found the text against, with its reason: mostly errors in SIGNOR such as two genes confused through a shared
name). The paper's are in data/signor/construction/.

Run anew, the evidence check's verdicts differ (a language model); with the paper's request cache in
work/signor/evidence_check/cache/ and --offline, the run replays the paper's.

Usage: python -m build.signor.papers [--offline] [--workers N] [--pilot N] [--model M] [--effort E]
  --pilot N  check only the first N relations the walk reaches and print the outcomes; writes no positives
"""

import argparse
import hashlib
import json
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from build.signor import EVIDENCE_CHECK, FROZEN, WORK, export, export_path
from build.signor import names as signor_names
from verifier import paths

SEED, TRAIN, TEST, TYPE_CAP = 3, 700, 500, 0.40
FOLDS = 5

MECHANISM = {  # SIGNOR interaction type -> verb
    "phosphorylation reaction": "phosphorylates", "dephosphorylation reaction": "dephosphorylates",
    "ubiquitination reaction": "ubiquitinates", "deubiquitination reaction": "deubiquitinates",
    "cleavage reaction": "cleaves", "acetylation reaction": "acetylates", "deacetylation reaction": "deacetylates",
    "methylation reaction": "methylates", "demethylation reaction": "demethylates", "sumoylation reaction": "sumoylates",
    "desumoylation reaction": "desumoylates", "glycosylation reaction": "glycosylates", "hydroxylation reaction": "hydroxylates",
    "guanine nucleotide exchange factor reaction": "acts as an exchange factor for", "physical association": "binds",
    "functional association": "acts on",
}
EFFECT = {  # SIGNOR causal statement -> clause
    "up-regulates activity": "which increases its activity", "down-regulates activity": "which decreases its activity",
    "up-regulates quantity": "which increases its amount", "down-regulates quantity": "which decreases its amount",
    "up-regulates quantity by stabilization": "which stabilizes it", "down-regulates quantity by destabilization": "which destabilizes it",
    "up-regulates": "which activates it", "down-regulates": "which inhibits it",
    "up-regulates quantity by expression": "which increases its expression", "down-regulates quantity by repression": "which represses its expression",
}


def statement(a, b, mechanism, effect):
    """The statement for a relation, from SIGNOR's interaction type and causal statement."""
    if mechanism == "functional association" and effect.endswith("by expression"):
        return f"{a} increases the expression of {b}"
    if mechanism == "functional association" and effect.endswith("by repression"):
        return f"{a} represses the expression of {b}"
    return f"{a} {MECHANISM[mechanism]} {b}, {EFFECT[effect]}"


def chance(key):
    """A number in [0, 1) drawn for key by a seeded hash: the same for the same key, whatever else is drawn."""
    return int(hashlib.sha256(f"{SEED}:{key}".encode()).hexdigest()[:13], 16) / 16 ** 13


def groups_by_pair(papers, pairs_of):
    """Union-find over papers: two papers that share an unordered protein pair are one group."""
    parent = {p: p for p in papers}
    find = lambda p: p if parent[p] == p else find(parent[p])
    first = {}
    for p in papers:
        for pair in pairs_of[p]:
            if pair in first:
                parent[find(p)] = find(first[pair])
            else:
                first[pair] = p
    out = defaultdict(list)
    for p in papers:
        out[find(p)].append(p)
    return list(out.values())


def folds(statements, n=FOLDS):
    """Deal groups of statements that share a paper or a protein pair (in either order) into n folds, largest group
    first, each into the currently smallest fold. Sets statement["fold"] (1..n) in place and returns the fold sizes."""
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for c in statements:
        parent[find(("paper", c["pmid"]))] = find(("pair", frozenset((c["a"].upper(), c["b"].upper()))))
    groups = defaultdict(list)
    for c in statements:
        groups[find(("paper", c["pmid"]))].append(c)
    sizes = [0] * n
    for group in sorted(groups.values(), key=lambda g: (-len(g), g[0]["claim_id"])):
        f = sizes.index(min(sizes))
        for c in group:
            c["fold"] = f + 1
        sizes[f] += len(group)
    return sizes


class Stopped(Exception):
    """The evidence check could not complete a relation, so the walk cannot go on in order."""


def ranked(cands, recs):
    """The candidates whose type and effect can be stated, with their statement ("claim"), best first."""
    by_pmid = defaultdict(list)
    for r in recs:
        by_pmid[r["pmid"]].append(r)

    def score(c):
        others = {frozenset((r["a"], r["b"])) for r in by_pmid[c["pmid"]]} - {frozenset((c["a"], c["b"]))}
        chain = any(len(o & {c["a"], c["b"]}) == 1 for o in others)
        return (chain, min(len(c["others_named"]), 8), chance(c["signor_id"]))

    out = [{**c, "claim": statement(c["a"], c["b"], c["type"], c["effect"]), "chain": score(c)[0]}
           for c in cands if c["type"] in MECHANISM and c["effect"] in EFFECT]
    return sorted(out, key=score, reverse=True), by_pmid


def walk(order, judge, batch, pilot=None):
    """({pmid: (relation, the check's record)} chosen, Counter of the checked relations' outcomes, every record the
    check returned, the papers of the checked relations): the relations in order, each skipped when its paper is
    chosen or its type is at the cap, else checked by judge(relations) -> records, until TRAIN + TEST papers (or, for a
    pilot, `pilot` relations checked)."""
    target, cap = TRAIN + TEST, TYPE_CAP * (TRAIN + TEST)
    chosen, types, outcomes, records, papers = {}, Counter(), Counter(), {}, set()
    skip = lambda c: c["pmid"] in chosen or types[c["type"]] >= cap
    done = lambda: len(chosen) >= target or (pilot is not None and sum(outcomes.values()) >= pilot)
    i = 0
    while i < len(order) and not done():
        span = []  # the next relations the walk would check, as things stand; checking stays in order below
        while i + len(span) < len(order) and sum(not skip(c) for c in span) < batch:
            span.append(order[i + len(span)])
        todo = [c for c in span if not skip(c) and c["signor_id"] not in records]
        records |= {c["signor_id"]: r for c, r in zip(todo, judge(todo))}
        for c in span:
            i += 1
            if skip(c):
                continue
            r = records[c["signor_id"]]
            if r["outcome"] == "error":
                raise Stopped(f"{c['signor_id']}: {r['error']}")
            outcomes[r["outcome"]] += 1
            papers.add(c["pmid"])
            if r["passed"]:
                chosen[c["pmid"]] = (c, r)
                types[c["type"]] += 1
            if done():
                break
    return chosen, outcomes, records, papers


def choose(cands, recs, judge, batch=16, pilot=None):
    """(training positives with their folds, test positives, a summary as lines, the walk's counts, every record) from
    the candidates, SIGNOR's records and the evidence check (judge); for a pilot, no positives."""
    order, by_pmid = ranked(cands, recs)
    picked, outcomes, records, papers_checked = walk(order, judge, batch, pilot)
    checked = sum(outcomes.values())
    counts = {"relations ranked": len(order), "papers ranked": len({c["pmid"] for c in order}),
              "relations checked": checked, "papers checked": len(papers_checked),
              "outcomes": dict(outcomes.most_common()),
              "checks not used (paper or type filled meanwhile, or the walk ended)": len(records) - checked,
              "papers chosen": len(picked)}
    gate_lines = [f"relations ranked: {len(order)} ({counts['papers ranked']} papers); checked by the gate: "
                  f"{checked}; passed: {outcomes['pass']}",
                  "gate outcomes: " + ", ".join(f"{k} {n}" for k, n in outcomes.most_common())]
    if pilot is not None:
        return None, None, gate_lines, counts, records
    chosen = [c for c, _ in picked.values()]
    gate_of = {c["signor_id"]: r for c, r in picked.values()}
    types = Counter(c["type"] for c in chosen)

    pairs_of = {c["pmid"]: {frozenset((c["a"], c["b"]))} | {frozenset((r["a"], r["b"])) for r in by_pmid[c["pmid"]]}
                for c in chosen}
    groups = groups_by_pair([c["pmid"] for c in chosen], pairs_of)
    groups.sort(key=lambda g: chance(min(g)))  # a group's place does not depend on which other groups there are
    train, test = set(), set()
    for g in groups:
        (test if len(test) + len(g) <= TEST else train).update(g)

    claims = []
    for c in chosen:
        g = gate_of[c["signor_id"]]
        claims.append({"claim_id": f"{c['signor_id']}-pos", "pmid": c["pmid"], "signor_id": c["signor_id"], "a": c["a"],
                       "b": c["b"], "claim": c["claim"], "mechanism": c["type"], "effect": c["effect"],
                       "verb": "activates" if c["sign"] > 0 else "inhibits", "label": "SUPPORT", "kind": "positive",
                       "evidence_in": g["evidence_in"], "named": g["named"], "split": "train" if c["pmid"] in train else "test"})
    strip = lambda cs: [{k: v for k, v in c.items() if k != "split"} for c in cs]
    train_claims = strip(c for c in claims if c["split"] == "train")
    test_claims = strip(c for c in claims if c["split"] == "test")
    folds(train_claims)
    others = Counter(min(len(set(c["named"]) - {c["a"], c["b"]}), 8) for c in claims)
    counts |= {"papers chosen by half": {"train": len(train_claims), "test": len(test_claims)},
               "chained relations": sum(c["chain"] for c in chosen), "types": dict(types.most_common()),
               "evidence in": dict(Counter(c["evidence_in"] for c in claims)),
               "other proteins named (capped 8)": {str(k): v for k, v in sorted(others.items())}}
    summary = [f"{len(chosen)} papers chosen: {len(train_claims)} training, {len(test_claims)} test", *gate_lines,
               f"chained relations: {sum(c['chain'] for c in chosen)} | types: {dict(types.most_common())}",
               f"evidence in: {dict(Counter(c['evidence_in'] for c in claims))} | proteins named besides A and B, by the "
               f"gate (capped 8): {dict(sorted(others.items()))}"]
    return train_claims, test_claims, summary, counts, records


def conflicts(records):
    """The relations the check found the text against (another protein, the reverse, a contradicted effect), with the
    check's reason; no quotes from the paper."""
    return [{"signor_id": r["signor_id"], "pmid": r["pmid"], "statement": r["claim"],
             "conflict": r["answer"]["conflict"]["kind"], "reason": r["answer"]["conflict"].get("reason", "")}
            for _, r in sorted(records.items()) if r["outcome"].startswith("conflict: ")]


def names_context(recs):
    """For rendering a paper (`decoys.py`): names that HGNC gives to more than one gene (2+ characters, no spaces),
    and the name index of every SIGNOR protein."""
    hgnc = json.load(open(paths.DATA / "hgnc" / "names.json"))
    alias_owners = defaultdict(set)
    for sym, g in hgnc.items():
        for n in [sym, *g["aliases"], *g["previous"]]:
            if len(n) >= 2 and " " not in n:
                alias_owners[n].add(sym)
    return {"alias_owners": alias_owners, "index": signor_names.name_index({x for r in recs for x in (r["a"], r["b"])})}


def others_of(pos, by_pmid):
    """The paper's other SIGNOR relations, as statements."""
    return sorted({statement(r["a"], r["b"], r["type"], r["effect"]) for r in by_pmid[pos["pmid"]]
                   if r["signor_id"] != pos["signor_id"] and r["type"] in MECHANISM and r["effect"] in EFFECT})


def main(argv=None):
    from build.signor import construction_lm, evidence_check
    from build.signor.freeze import canonical, check_snapshot, sha256

    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--offline", action="store_true", help="replay from the request cache only; never call a model")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--pilot", type=int, help="check only the first N relations the walk reaches; write no positives")
    ap.add_argument("--model", help="default: the setting EVIDENCE_CHECK_MODEL")
    ap.add_argument("--effort", default=evidence_check.EFFORT)
    a = ap.parse_args(argv)
    cfg = {"model": construction_lm.model_names(EVIDENCE_CHECK_MODEL=a.model)["EVIDENCE_CHECK_MODEL"], "effort": a.effort}

    frozen = check_snapshot(FROZEN)
    recs = export.signor_records()
    cands = [json.loads(line) for line in open(WORK / "candidates.jsonl")]
    lm = None if a.offline else construction_lm.client()
    system, ctx = evidence_check.PROMPT.read_text(), evidence_check.context(recs)
    inputs = {"snapshot (MANIFEST.json inputs_sha256)": frozen, "SIGNOR export": sha256(export_path().read_bytes()),
              "candidates.jsonl": sha256((WORK / "candidates.jsonl").read_bytes()),
              "data/hgnc/names.json": sha256((paths.DATA / "hgnc" / "names.json").read_bytes())}
    code = [Path(__file__), evidence_check.PROMPT] + [Path(m.__file__) for m in
                                                       (evidence_check, construction_lm, export, signor_names)]
    run = {"started": construction_lm.now(), **({"pilot": a.pilot} if a.pilot is not None else {}), **cfg,
           "max_tokens": evidence_check.MAX_TOKENS,
           "max_corrections": evidence_check.MAX_CORRECTIONS, "min_others": evidence_check.MIN_OTHERS,
           **construction_lm.run_settings(lm), "prompt_sha256": sha256(evidence_check.PROMPT.read_bytes()),
           "inputs_sha256": sha256(canonical(inputs)), "inputs": inputs,
           "code_sha256": {p.name: sha256(p.read_bytes()) for p in code}}
    calls = Counter()

    def judge(relations):
        def one(c):
            paper = json.load(open(FROZEN / "papers" / f"{c['pmid']}.json"))
            r = evidence_check.check(lm, system, c, paper, ctx, cfg)
            calls.update("cached" if t["cached"] else "sent" for t in r["turns"])
            return r
        with ThreadPoolExecutor(a.workers) as pool:
            out = list(pool.map(one, relations))
        if sys.stderr.isatty():
            print(f"  evidence check: {sum(calls.values())} calls ({calls['sent']} sent, {calls['cached']} from the "
                  "cache)", end="\r", file=sys.stderr)
        return out

    EVIDENCE_CHECK.mkdir(parents=True, exist_ok=True)
    try:
        train_claims, test_claims, summary, counts, records = choose(cands, recs, judge, batch=2 * a.workers,
                                                                     pilot=a.pilot)
    except Stopped as stop:
        run.update({"finished": construction_lm.now(), "stopped": str(stop), "calls": dict(calls)})
        with open(EVIDENCE_CHECK / "runs.jsonl", "a") as f:
            f.write(json.dumps(run) + "\n")
        raise SystemExit(f"\nthe evidence check could not complete {stop}; rerun to resume (replies so far are cached)")
    print(f"evidence check: {sum(calls.values())} calls ({calls['sent']} sent, {calls['cached']} from the cache)")
    run.update({"finished": construction_lm.now(), "calls": dict(calls), **counts})
    with open(EVIDENCE_CHECK / "runs.jsonl", "a") as f:
        f.write(json.dumps(run) + "\n")
    if a.pilot is None:
        for split, cs in (("train", train_claims), ("test", test_claims)):
            with open(WORK / f"positives_{split}.jsonl", "w") as f:
                for c in cs:
                    f.write(json.dumps(c) + "\n")
        (EVIDENCE_CHECK / "report.md").write_text("# SIGNOR step 3: the evidence check and the choice\n\n"
                                                  + "\n\n".join(summary) + f"\n\nModel: {cfg['model']}, effort {cfg['effort']}.\n")
        found = conflicts(records)
        (EVIDENCE_CHECK / "conflicts.jsonl").write_text("".join(json.dumps(c) + "\n" for c in found))
        (EVIDENCE_CHECK / "report.json").write_text(json.dumps(
            {**cfg, **counts, "calls": dict(calls), "conflicts recorded": len(found)}, indent=1) + "\n")
        print(f"{len(found)} conflicts written to {(EVIDENCE_CHECK / 'conflicts.jsonl').relative_to(paths.ROOT)}")
    print("\n".join(summary))


if __name__ == "__main__":
    main()
