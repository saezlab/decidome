"""The decision model's verdicts and errors: confusion matrices, the statements people checked (ProClaim-eval), the
curated SIGNOR records the benchmark's construction excluded, errors shared with the language models, and binding
statements on the SIGNOR training half.

Paper items: Supplementary Note r:errors (84.0%, 85.1%, 94.1%, 83.1%; the 95 ProClaim-eval statements: 60 records, 26
of them false, and 35 reversed statements, 91 of 95 without a full text; 24 of 26, 30 of 32, 21 of 37 and the other
16; 886 records: 36%, 83%, 6%, 20-25%, 56%; "ProClaim-eval" without the 9 statements that share a paper or protein pair
with the SIGNOR test half: 76.7% and 69.8% on 86, against 78.9% and 71.6% on all 95) and r:steps (on ProClaim-eval, 13
and 19 of the 37 true statements accepted with the plain question and the guideline prompt, 4 statements with a full
text; of the 168 true bindings among the 613 true statements of the SIGNOR training half, 87 (52%) and 135 (80%)
accepted with the guideline prompt on MedCPT passages and the optimised prompt, and of the 445 others, 376 (84%) and
383 (86%)); the 95 ProClaim-eval statements in the main text and in Supplementary Notes sn:signor and r:models;
Supplementary Fig. fig:verdicts (a,b the confusion matrices; c P(supported) of the test half's statements and of the
excluded records) and Fig. fig:two a (accuracy of each prompt on ProClaim-eval); Supplementary Tables st:proclaim
(61.1% when every statement is rejected) and st:excluded; Methods m:proclaim (101 statements from 65 records and 59
papers, 35 records true and 30 false; 6 left out; 95 kept, 37 true and 58 false, from 55 papers); the 1,811 statements
of the study (the abstract; Supplementary Table st:calibration).

Definitions: a verdict is right when it equals the gold label, an unanswered statement is wrong (verifier/scoring.py);
the decision model accepts a statement when its verdict is SUPPORT (P(supported) >= 0.5). Intervals resample papers
(the ProClaim-eval statements in the order of their labels, the excluded records in the order of
data/signor/excluded.jsonl after the test statements). Excluded records whose only finding was that their paper names
too few other SIGNOR proteins (group "control") say nothing about support and are left out of every number here.

Inputs: data/signor/{train,test}.jsonl, data/cdb/test.jsonl, data/signor/excluded.jsonl, data/proclaim/papers_fulltext.json;
results/answers/glide/{signor,cdb,proclaim,signor_excluded}/, results/answers/<language model>/<benchmark>/; the
ProClaim-eval labels that `python -m build.proclaim labels` derives into work/proclaim/.
Writes outputs/results/errors.json (read by analysis/tables.py and figures/verdicts.py).

    python -m analysis.errors
"""

import json

from analysis import ledger
from analysis.comparison import BENCHMARK, LANGUAGE_MODELS, prompt_word
from verifier import answers, paths, scoring, statements

SOURCE = "analysis.errors"
PROCLAIM_METHODS = ("plain", "guideline", "guideline_passages", "optimized")  # SIGNOR's prompts
PROCLAIM_KINDS = (  # (subset key, ProClaim-eval kind of statement, or the gold label for the totals)
    ("signor_record_supported", "SIGNOR entry, supported"), ("reversed_supported", "opposite sign, supported"),
    ("true_statements", scoring.SUPPORT), ("signor_record_unsupported", "SIGNOR entry, wrong"),
    ("reversed_unsupported", "opposite sign, wrong"), ("false_statements", scoring.REFUTE), ("all", None))
EXCLUDED_GROUPS = (  # (group in data/signor/excluded.jsonl, key word, label of Supplementary Table st:excluded)
    ("evidence not found", "evidence_not_found", "Evidence not found in the text"),
    ("protein not named", "protein_not_named", "A protein not named in the text"),
    ("conflict", "conflict", "Conflict with the text"),
    ("decoy writer flagged", "decoy_writer_flagged", "Flagged while writing the decoy"))
EXCLUDED_METHODS = ("plain", "guideline_passages", "optimized")
BINDING = "physical association"  # SIGNOR's mechanism of a binding
EXPRESSION = ("up-regulates quantity by expression", "down-regulates quantity by repression")  # SIGNOR's effects
FOLDS = {"training_half": (1, 2, 3, 4, 5), "folds_1-3": (1, 2, 3), "folds_4-5": (4, 5)}


def record(key, value, fmt, function, **kw):
    return ledger.record(key, value, fmt=fmt, source=f"{SOURCE}:{function}", **kw)


def share(flags, ids, papers):
    """The share of `ids` flagged, with its interval over papers."""
    f = lambda ks: scoring.mean(flags[k] for k in ks)
    return {"n": len(ids), "k": sum(flags[k] for k in ids), "value": f(ids), "ci": scoring.bootstrap(ids, papers, f)}


# ------------------------------------------------------------------------------------------------- the test halves

def confusion():
    """The decision model's verdicts with the optimised prompt on each test half (Supplementary Fig. fig:verdicts a,b):
    true and false statements, accepted and rejected, and the share of each row."""
    f = "confusion"
    out = {}
    for bench in BENCHMARK:
        gold, _ = answers.labels(bench, "test")
        method = answers.optimized(bench)
        a = answers.answers("glide", bench, method, "test")
        tp, fp = scoring.at_threshold(a, gold, None)
        n_true = sum(g == scoring.SUPPORT for g in gold.values())
        n_false = len(gold) - n_true
        m = {"true_accepted": tp, "true_rejected": n_true - tp, "false_accepted": fp, "false_rejected": n_false - fp}
        prefix = f"errors.{bench}.glide.optimized.confusion"
        for cell, n in m.items():
            record(f"{prefix}.{cell}", n, "int", f)
            record(f"{prefix}.{cell}.share", n / (n_true if cell.startswith("true") else n_false), "pct1", f)
        out[bench] = m | {"accuracy": scoring.accuracy(gold, a)}
    return out


def shared_errors():
    """With the optimised prompt on each test half: the statements the decision model got wrong, how many of these
    GPT-6.1 sol also got wrong, and the statements every model got wrong (unanswered counted wrong), with how many
    were true; Claude Opus 5.5 on the statements it answered (Supplementary Note r:models)."""
    f = "shared_errors"
    out = {}
    for bench in BENCHMARK:
        gold, _ = answers.labels(bench, "test")
        has = {statements.statement_id(bench, r["claim_id"]): r["has_fulltext"]
               for r in statements.records(bench, "test")}
        method = answers.optimized(bench)
        res = {m: answers.answers(m, bench, method, "test") for m in ("glide",) + LANGUAGE_MODELS}
        wrong = {m: {k for k in gold if not scoring.is_right(r[k], gold[k])} for m, r in res.items()}
        every = set.intersection(*wrong.values())
        answered = [k for k in gold if scoring.answered(res["claude-opus-5-5"][k])]
        both = wrong["glide"] & wrong["gpt-6.1-sol"]
        row = {"n": len(gold), "with_fulltext": sum(has.values()), "wrong_for_every_model": len(every),
               "of_them_true": sum(gold[k] == scoring.SUPPORT for k in every),
               "of_them_with_fulltext": sum(has[k] for k in every), "glide_wrong": len(wrong["glide"]),
               "glide_and_sol_wrong": len(both), "share_of_glide_errors_sol_also_wrong": len(both) / len(wrong["glide"]),
               "claude_answered": len(answered),
               "claude_accuracy_on_answered": scoring.accuracy(gold, res["claude-opus-5-5"], answered),
               "glide_accuracy_on_the_same": scoring.accuracy(gold, res["glide"], answered)}
        for name, value in row.items():
            fmt = "int" if isinstance(value, int) else "pct0" if name.startswith("share") else "pct1"
            record(f"errors.{bench}.all.optimized.{name}", value, fmt, f)
        out[bench] = row
    return out


def binding():
    """True SIGNOR training statements accepted, bindings (SIGNOR's mechanism "physical association") against the
    others, with the guideline prompt, the guideline prompt on passages and the optimised prompt (which adds the fix
    the loop kept): on the training half, the training set and the validation set (Supplementary Note r:steps)."""
    f = "binding"
    true = [r for r in statements.records("signor", "train") if r["label"] == scoring.SUPPORT]
    record("errors.signor.train.true_statements", len(true), "int", f)
    out = {}
    for method in ("guideline", "guideline_passages", "optimized"):
        a = answers.answers("glide", "signor", method, "train")
        for part, folds in FOLDS.items():
            for group, pick in (("binding", lambda r: r["mechanism"] == BINDING),
                                ("other", lambda r: r["mechanism"] != BINDING)):
                ids = [statements.statement_id("signor", r["claim_id"]) for r in true if r["fold"] in folds and pick(r)]
                k = sum(a[i]["label"] == scoring.SUPPORT for i in ids)
                prefix = f"errors.signor.glide.{prompt_word('signor', method)}.binding.{part}.{group}"
                record(f"{prefix}.n", len(ids), "int", f)
                record(f"{prefix}.accepted", k, "int", f)
                record(f"{prefix}.share", k / len(ids), "pct0", f)
                out.setdefault(method, {}).setdefault(part, {})[group] = {"n": len(ids), "accepted": k}
    return out


def expression():
    """True SIGNOR training statements accepted with the guideline prompt, expression statements (SIGNOR's effects
    "up-regulates quantity by expression" and "down-regulates quantity by repression", written "A increases (represses)
    the expression of B") against the others (Methods m:guidelines)."""
    f = "expression"
    true = [r for r in statements.records("signor", "train") if r["label"] == scoring.SUPPORT]
    a = answers.answers("glide", "signor", "guideline", "train")
    out = {}
    for group, pick in (("expression", lambda r: r["effect"] in EXPRESSION),
                        ("other", lambda r: r["effect"] not in EXPRESSION)):
        ids = [statements.statement_id("signor", r["claim_id"]) for r in true if pick(r)]
        k = sum(a[i]["label"] == scoring.SUPPORT for i in ids)
        prefix = f"errors.signor.glide.guideline.expression.training_half.{group}"
        record(f"{prefix}.n", len(ids), "int", f)
        record(f"{prefix}.accepted", k, "int", f)
        record(f"{prefix}.share", k / len(ids), "pct0", f)
        out[group] = {"n": len(ids), "accepted": k}
    return out


# ------------------------------------------------------------------------------------------------- ProClaim-eval

def proclaim():
    """The decision model's SIGNOR prompts on the 95 ProClaim-eval statements, by kind of statement (Supplementary
    Table st:proclaim, Fig. fig:two a), with the true statements each prompt rejected, the accuracy
    of rejecting every statement, the same without the 9 statements that share a paper or protein pair with the SIGNOR
    test half (Supplementary Note r:errors), the papers of the statements, how many statements have an open-access
    full text, and the 1,811 statements of the study, both test halves with these (the abstract; Supplementary Table
    st:calibration)."""
    f = "proclaim"
    labels = answers.proclaim_statements()
    fulltext = json.load(open(paths.DATA / "proclaim" / "papers_fulltext.json"))
    subsets = {name: [k for k, v in labels.items() if v["kind"] == which or v["label"] == which or which is None]
               for name, which in PROCLAIM_KINDS}
    subsets["not_in_test_half"] = [k for k, v in labels.items() if not v["in_test_half"]]
    out = {"subsets": {name: len(ids) for name, ids in subsets.items()}, "methods": {}}
    for name, ids in subsets.items():
        record(f"errors.proclaim.statements.{name}", len(ids), "int", f)
    record("errors.proclaim.statements.signor_records",
           len(subsets["signor_record_supported"]) + len(subsets["signor_record_unsupported"]), "int", f)
    record("errors.proclaim.statements.reversed",
           len(subsets["reversed_supported"]) + len(subsets["reversed_unsupported"]), "int", f)
    for method in PROCLAIM_METHODS:
        gold, papers, a = answers.proclaim(method)
        right = {k: scoring.is_right(a[k], gold[k]) for k in gold}
        rows = {name: share(right, ids, papers) for name, ids in subsets.items()}
        prefix = f"errors.proclaim.glide.{prompt_word('signor', method)}"
        for name, s in rows.items():
            record(f"{prefix}.right.{name}", s["value"], "pct1", f, ci=s["ci"], n=s["n"])
            record(f"{prefix}.right.{name}.k", s["k"], "int", f)
            record(f"{prefix}.right.{name}.n", s["n"], "int", f)
        record(f"{prefix}.accuracy", rows["all"]["value"], "pct1", f, ci=rows["all"]["ci"], n=rows["all"]["n"])
        record(f"{prefix}.true_rejected", rows["true_statements"]["n"] - rows["true_statements"]["k"], "int", f)
        out["methods"][method] = rows
    gold = {k: v["label"] for k, v in labels.items()}
    reject_all = scoring.mean(g != scoring.SUPPORT for g in gold.values())
    with_text = [k for k, v in labels.items() if fulltext[v["paper"]]]
    out |= {"reject_all": reject_all, "with_fulltext": len(with_text),
            "papers_with_fulltext": len({labels[k]["paper"] for k in with_text})}
    record("errors.proclaim.reject_all.accuracy", reject_all, "pct0", f)
    record("errors.proclaim.statements.with_fulltext", len(with_text), "int", f)
    record("errors.proclaim.statements.without_fulltext", len(gold) - len(with_text), "int", f)
    record("errors.proclaim.papers.with_fulltext", out["papers_with_fulltext"], "int", f)
    out["papers"] = len({v["paper"] for v in labels.values()})
    record("errors.proclaim.papers.all", out["papers"], "int", f)
    record("errors.proclaim.statements.in_test_half", len(gold) - len(subsets["not_in_test_half"]), "int", f)
    counts_file = paths.WORK / "proclaim" / "counts.json"  # written with labels.json by `python -m build.proclaim labels`
    out["subset"] = json.load(open(counts_file))
    for k, n in out["subset"].items():
        record(f"benchmark.proclaim.subset.{k}", n, "int", f, inputs=[counts_file])
    out["study"] = sum(len(statements.records(bench, "test")) for bench in BENCHMARK) + len(gold)
    record("benchmark.all.statements", out["study"], "int", f)  # both test halves and ProClaim-eval
    return out


# ------------------------------------------------------------------------------------------------- excluded records

def excluded():
    """P(supported) of the excluded SIGNOR records against the true statements and decoys of the SIGNOR test half,
    per method: each group's size, mean P(supported) and share accepted, with intervals (Supplementary Fig.
    fig:verdicts c; Supplementary Table st:excluded, optimised prompt)."""
    f = "excluded"
    gold, papers = answers.labels("signor", "test")
    out = {}
    for method in EXCLUDED_METHODS:
        records, ex = answers.excluded(method)
        test = answers.answers("glide", "signor", method, "test")
        p = {k: a["p"] for k, a in test.items()} | {k: a["p"] for k, a in ex.items()}
        accepted = {k: a["label"] == scoring.SUPPORT for k, a in test.items()} | \
                   {k: a["label"] == scoring.SUPPORT for k, a in ex.items()}
        assert all(accepted[k] == (p[k] >= 0.5) for k in p)
        paper = dict(papers) | {k: r["pmid"] for k, r in records.items()}
        of = lambda group: [k for k, r in records.items() if r["group"] == group]
        groups = [("true", "true_statements_test_half", "True statements, test half",
                   [k for k in gold if gold[k] == scoring.SUPPORT]),
                  ("excluded", "excluded_records_all", "Excluded records, all",
                   [k for k, r in records.items() if r["group"] != "control"])]
        groups += [(word, "_".join(label.lower().split()), label, of(group)) for group, word, label in EXCLUDED_GROUPS]
        groups += [("decoy", "decoys_test_half", "Decoys, test half", [k for k in gold if gold[k] != scoring.SUPPORT])]
        rows = []
        for word, table_word, label, ids in groups:
            mean_p = lambda ks: scoring.mean(p[k] for k in ks)
            row = {"group": word, "label": label, "n": len(ids), "p": [p[k] for k in ids], "mean_p": mean_p(ids),
                   "mean_p_ci": scoring.bootstrap(ids, paper, mean_p), "accepted": share(accepted, ids, paper)}
            rows.append(row)
            prefix = f"errors.excluded.glide.{prompt_word('signor', method)}"
            record(f"{prefix}.histogram.{word}.n", len(ids), "int", f)
            record(f"{prefix}.histogram.{word}.mean_p", row["mean_p"], "dec2", f)
            record(f"{prefix}.histogram.{word}.accepted", row["accepted"]["value"], "pct0", f)
            if method == answers.optimized("signor"):
                record(f"{prefix}.{table_word}.n", len(ids), "int", f)
                record(f"{prefix}.{table_word}.mean_p", row["mean_p"], "dec2", f, ci=row["mean_p_ci"])
                record(f"{prefix}.{table_word}.accepted", row["accepted"]["value"], "pct1", f, ci=row["accepted"]["ci"])
                record(f"{prefix}.{table_word}.accepted.k", row["accepted"]["k"], "int", f)
        out[method] = rows
    return out


def main():
    results = {"confusion": confusion(), "shared_errors": shared_errors(), "binding": binding(),
               "expression": expression(), "proclaim": proclaim(), "excluded": excluded()}
    ledger.save("errors", results)
    return [e for e in ledger.entries() if e["source"].startswith(SOURCE + ":")]


if __name__ == "__main__":
    for entry in main():
        print(entry["key"], entry["printed"] + (f" ({entry['printed_ci']})" if entry["printed_ci"] else ""))
