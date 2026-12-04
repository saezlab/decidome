"""The fixes the self-improvement loop tested on each benchmark: accuracy on the validation set before and after each
fix, the paired gain with its two-sided interval, the one-sided lower bound of the keep rule, and whether it was kept.

Paper items: Supplementary Note r:steps (four fixes tested on SIGNOR, one kept; three on connectomeDB2025, none kept);
Supplementary Table st:fixes; Methods m:loop. The connectomeDB2025 fix with the largest gain here, X2, was asked on the
test half in a run of its own (analysis/later_runs.py).

Each fix was tested on the validation set (training folds 4-5) against the prompt it was added to, paired by statement:
the gain is the difference in accuracy, its two-sided 95% interval and the keep rule's one-sided 95% lower bound (the
5th percentile) come from the same bootstrap over papers (verifier/scoring.py). The loop's own record of each test
(results/self_improvement/<benchmark>/log.jsonl, rounded to four decimals) is checked against what is computed here.
The table describes each fix in a line of the paper's words (FIXES); the fixes themselves are in
results/self_improvement/<benchmark>/fixes/.

Inputs: data/<benchmark>/train.jsonl; results/self_improvement/<benchmark>/{log.jsonl, results/<prompt>_folds4-5.jsonl}.
Writes outputs/results/self_improvement.json (read by analysis/tables.py).

    python -m analysis.self_improvement
"""

import json

from analysis import ledger
from analysis.comparison import BENCHMARK
from verifier import answers, paths, scoring

SOURCE = "analysis.self_improvement"
FIXES = {  # what each tested fix says, in the paper's words (Supplementary Table st:fixes)
    ("signor", "X1"): "A binding is recorded with the effect implied by the role the paper gives it",
    ("signor", "X2"): "A modification is recorded with the effect the paper attributes to it",
    ("signor", "X3"): "Names of the two proteins found in the paper (HGNC)",
    ("signor", "X4"): "Binding is mutual: the target binding the regulator, or both in one complex, counts",
    ("cdb", "X1"): "Names of the two genes found in the paper (HGNC, UniProt)",
    ("cdb", "X2"): "An effect that needs the receptor does not show that the pair binds",
    ("cdb", "X3"): "An integrin named by its heterodimer counts for both subunits",
}
KIND = {"rule": "sentence", "facts": "code"}  # a fix is a sentence after the rules, or code whose output becomes facts


def record(key, value, fmt, function, **kw):
    return ledger.record(key, value, fmt=fmt, source=f"{SOURCE}:{function}", **kw)


def validation_answers(bench, prompt):
    """The decision model's answers on the validation set with one of the loop's prompts, in file order."""
    gold, _ = answers.validation(bench)
    path = paths.RESULTS / "self_improvement" / bench / "results" / f"{prompt}_folds4-5.jsonl"
    rows = {r["claim_id"]: r for r in map(json.loads, open(path))}
    assert set(rows) == set(gold), f"{path}: statements differ from the validation set"
    return {k: rows[k] for k in gold}


def fixes():
    """Every fix in the order the loop tested it."""
    f = "fixes"
    out = []
    for bench in BENCHMARK:
        gold, papers = answers.validation(bench)
        ids = list(gold)
        kept = []
        log = [json.loads(line) for line in open(paths.RESULTS / "self_improvement" / bench / "log.jsonl")]
        for e in log:
            if "id" not in e:
                continue
            a = validation_answers(bench, f"{bench}_" + "+".join(kept + [e["id"]]))
            b = validation_answers(bench, e["against"])
            p = scoring.paired(gold, a, b, papers)
            gain = {k: scoring.is_right(a[k], gold[k]) - scoring.is_right(b[k], gold[k]) for k in ids}
            lower = scoring.bootstrap(ids, papers, lambda ks: scoring.mean(gain[k] for k in ks), bounds=(0.05,))[0]
            v = e["validation"]
            assert v["n"] == len(ids) and round(p["accuracy_diff"], 4) == v["gain"], e
            assert [round(p["accuracy_b"], 4), round(p["accuracy_a"], 4)] == v["accuracy"], e
            assert round(lower, 4) == v["lower_one_sided_95"] and (lower > 0) == e["kept"], e
            row = {"bench": bench, "id": e["id"], "says": FIXES[bench, e["id"]], "cluster": e["cluster"],
                   "kind": KIND[e["kind"]], "kept": e["kept"], "against": e["against"], "n": len(ids),
                   "before": p["accuracy_b"], "after": p["accuracy_a"], "diff": p["accuracy_diff"],
                   "diff_ci": p["accuracy_diff_ci"], "lower_bound": lower}
            out.append(row)
            prefix = f"loop.{bench}.glide.{e['id'].lower()}"
            record(f"{prefix}.before", row["before"], "pct1", f)
            record(f"{prefix}.after", row["after"], "pct1", f)
            record(f"{prefix}.diff", row["diff"], "pts1", f, ci=row["diff_ci"], n=len(ids))
            record(f"{prefix}.lower_bound", lower, "pts1", f)
            record(f"{prefix}.kept", int(e["kept"]), "int", f)
            if e["kept"]:
                kept.append(e["id"])
        record(f"loop.{bench}.glide.fixes.tested", sum(r["bench"] == bench for r in out), "int", f)
        record(f"loop.{bench}.glide.fixes.kept", len(kept), "int", f)
    return out


def main():
    results = {"fixes": fixes()}
    ledger.save("self_improvement", results)
    return [e for e in ledger.entries() if e["source"].startswith(SOURCE + ":")]


if __name__ == "__main__":
    for entry in main():
        print(entry["key"], entry["printed"] + (f" ({entry['printed_ci']})" if entry["printed_ci"] else ""))
