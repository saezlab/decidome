"""Rejecting false statements, acceptance thresholds, agreement between the decision model and GPT-6.1 sol, and the
calibration of the four models' confidence; all with the optimised prompt. Rejection, thresholds and agreement are on
the test halves; calibration is over all 1,811 statements (both test halves and ProClaim-eval) and, as a second view,
over the two test halves alone (1,716 statements).

Paper items: the main text's paragraph on confidence (over all 1,811 statements, GPT-6.1 sol gave 92% of its verdicts a
confidence of at least 0.95, 89% of them right, against 98% of the decision model's) and Fig. fig:one c (calibration
over all statements) and d (confidence by agreement on connectomeDB2025); Supplementary Note r:confidence, the
decision model is better calibrated (GPT-6.1 sol's calibration error ten times the decision model's; over all 1,811
statements, 62% of the decision model's verdicts right with a confidence between 0.5 and 0.7; on connectomeDB2025
median confidence 0.92, 0.73-0.78, 0.95; GPT-6.1 sol at P >= 0.99 on connectomeDB2025, 89.5% to 96.1% and 62%), with
its part "The decision model and GPT-6.1 sol" (84% same verdict; at the same share of true statements kept, 97.5% and
86.7% against 99.4% and 89.5%); Supplementary Table st:calibration (on the statements each model answered: their
number, mean confidence, accuracy and calibration error, the decision model's calibration error on the same
statements, and the difference with its interval; over all 1,811 statements, calibration errors 0.012, 0.127, 0.035
and 0.081, and over the two test halves alone, 1,716); Supplementary Note r:thresholds, stricter thresholds trade
coverage for precision (AUPRC 0.917, 0.922, 0.796, 0.516; AUROC 0.936 against 0.915; rejected 85% and 16% at 0.5, 95%
and 42% at 0.8; accepted 85% true at 0.5, 92% at 0.8, and 98% at 0.9 keeping 32%; SIGNOR at 0.7, 93% to 98%, 73%);
Supplementary Fig. ed:thresholds (a,b the acceptance curves, the decision model at 0.7, 0.8 and 0.9 and GPT-6.1 sol
at 0.99; c the verdicts of the two on the same statements); Supplementary Fig. fig:curves (a,b the rejection curves on
connectomeDB2025).

Definitions (Methods "Evaluation"; verifier/scoring.py): rejection is the positive class of the rejection curves
(statements ranked by 1 - P(supported); an unanswered statement ranks as the worst error); a threshold t accepts the
statements with P >= t, and an unanswered statement is always wrong; a model's confidence in a verdict is the
probability it gives that verdict; the calibration error is the expected calibration error over the bins 0.5, 0.6, 0.7,
0.8, 0.9, 0.95, 1 (a confidence below 0.5, a verdict stated against the model's own P, in a bin of its own), on the
statements a model answered. Its statements, by their word in the ledger keys (STATEMENTS): `all`, the 1,811
statements of answers.all_statements (both test halves, SIGNOR then connectomeDB2025, then the 95 ProClaim-eval
statements); `both`, the two test halves of answers.pooled. A paper is named with its set, so a ProClaim-eval paper that
is also a paper of the SIGNOR test half is resampled as a paper of each. The interval of a difference in calibration
error resamples papers, as every interval of the paper (scoring.bootstrap), the statements in the loader's order. At
the same share of true statements kept, the decision model's threshold is the P of the k-th most probable true
statement, k the number of true statements GPT-6.1 sol's verdicts keep; ties at that P are kept too.

Inputs: data/<benchmark>/test.jsonl; results/answers/<model>/<benchmark>/<optimised prompt>_test.jsonl and
results/answers/<model>/proclaim/<optimised SIGNOR prompt>.jsonl for the decision model, Claude Opus 5.5, GPT-6.1 sol
and GLM-5.3; the ProClaim-eval labels (work/proclaim/labels.json, from `python -m build.proclaim labels`).
Writes outputs/results/thresholds.json (read by figures/rejection_calibration.py, figures/thresholds.py and
analysis/tables.py): `acceptance`, `rejection` and `agreement` by test half; `calibration_all` (all 1,811 statements)
and `calibration` (the two test halves), each `statements`, their number, and {model: its calibration}: the number of
statements it answered, its mean confidence, accuracy and calibration error on them, the bins (the number of verdicts,
their share, mean confidence and accuracy) and, for a language model, the decision model's calibration error on the
same statements (`calibration_error_decision_model`) and the difference (`diff`, `diff_ci`).

    python -m analysis.thresholds
"""

import statistics

from analysis import ledger
from analysis.comparison import BENCHMARK, LANGUAGE_MODELS, MODEL
from verifier import answers, scoring

SOURCE = "analysis.thresholds"
MODELS = ("glide",) + LANGUAGE_MODELS
THRESHOLDS = (0.5, 0.7, 0.8, 0.9)  # marked on the decision model's acceptance curve
SOL_THRESHOLD = 0.99               # marked on GPT-6.1 sol's
HIGH, LOW = 0.95, 0.7              # confidence bands the text quotes
AGREEMENT = ("both_right", "both_wrong", "only_glide_right", "only_sol_right")
STATEMENTS = {"all": answers.all_statements, "both": answers.pooled}  # calibration's statements, by ledger word


def record(key, value, fmt, function, **kw):
    return ledger.record(key, value, fmt=fmt, source=f"{SOURCE}:{function}", **kw)


def tag(t):
    """A threshold's word in ledger keys: t05 for 0.5, t099 for 0.99."""
    return "t" + f"{t:.2f}".rstrip("0").replace(".", "")


def load(bench):
    """(gold, papers, {model: answers}) of a test half, every model with the benchmark's optimised prompt."""
    gold, papers = answers.labels(bench, "test")
    method = answers.optimized(bench)
    return gold, papers, {m: answers.answers(m, bench, method, "test") for m in MODELS}


def counts_at(a, gold, t):
    """True and false statements accepted at threshold t (None: by the verdicts), and the shares the text quotes."""
    tp, fp = scoring.at_threshold(a, gold, t)
    n_true = sum(g == scoring.SUPPORT for g in gold.values())
    n_false = len(gold) - n_true
    return {"true_accepted": tp, "false_accepted": fp, "precision": tp / (tp + fp), "true_kept": tp / n_true,
            "false_rejected": (n_false - fp) / n_false, "true_rejected": (n_true - tp) / n_true,
            "rejected_that_are_false": (n_false - fp) / (n_false - fp + n_true - tp)}


# ------------------------------------------------------------------------------------------------- thresholds

def acceptance():
    """Per test half and model: the acceptance curve (precision against true statements kept as the threshold falls),
    the verdicts, the decision model at 0.5, 0.7, 0.8 and 0.9, GPT-6.1 sol at 0.99 (Supplementary Fig. ed:thresholds),
    and the decision model at the share of true statements GPT-6.1 sol's verdicts keep."""
    f = "acceptance"
    out = {}
    for t in THRESHOLDS:
        record(f"settings.thresholds.glide.{tag(t)}", t, "s2", f)
    record("settings.thresholds.sol", SOL_THRESHOLD, "s2", f)
    record("settings.confidence.high", HIGH, "s2", f)
    record("settings.confidence.low", LOW, "s2", f)
    for bench in BENCHMARK:
        gold, _, res = load(bench)
        for model, a in res.items():
            recall, precision = scoring.acceptance_curve(a, gold)
            row = {"curve": {"recall": recall, "precision": precision}, "verdict": counts_at(a, gold, None),
                   "thresholds": {}}
            prefix = f"thresholds.{bench}.{MODEL[model]}.optimized"
            v = row["verdict"]
            record(f"{prefix}.verdict.curve_points", len(recall), "int", f)
            record(f"{prefix}.verdict.true_accepted", v["true_accepted"], "int", f)
            record(f"{prefix}.verdict.false_accepted", v["false_accepted"], "int", f)
            record(f"{prefix}.verdict.precision", v["precision"], "pct1", f)
            record(f"{prefix}.verdict.true_kept", v["true_kept"], "pct0", f)
            if bench == "cdb":
                record(f"{prefix}.verdict.false_rejected", v["false_rejected"], "pct0", f)
                record(f"{prefix}.verdict.true_rejected", v["true_rejected"], "pct0", f)
                record(f"{prefix}.verdict.rejected_that_are_false", v["rejected_that_are_false"], "pct0", f)
            marks = THRESHOLDS if model == "glide" else (SOL_THRESHOLD,) if model == "gpt-6.1-sol" else ()
            for t in marks:
                c = counts_at(a, gold, t)
                row["thresholds"][t] = c
                record(f"{prefix}.{tag(t)}.true_accepted", c["true_accepted"], "int", f)
                record(f"{prefix}.{tag(t)}.false_accepted", c["false_accepted"], "int", f)
                record(f"{prefix}.{tag(t)}.precision", c["precision"], "pct1" if model != "glide" else "pct0", f)
                record(f"{prefix}.{tag(t)}.true_kept", c["true_kept"], "pct0", f)
                if model == "glide":
                    record(f"{prefix}.accepted_true.{tag(t)}", c["precision"], "pct0", f)
                    record(f"{prefix}.true_kept.{tag(t)}", c["true_kept"], "pct0", f)
                    record(f"{prefix}.false_rejected.{tag(t)}", c["false_rejected"], "pct0", f)
                    record(f"{prefix}.true_rejected.{tag(t)}", c["true_rejected"], "pct0", f)
            out.setdefault(bench, {})[model] = row
        out[bench]["same_true_kept"] = same_true_kept(res["gpt-6.1-sol"], res["glide"], gold, bench)
    return out


def same_true_kept(other, glide, gold, bench):
    """The decision model with its threshold raised to keep as many true statements as the other model's verdicts keep:
    the threshold is the P of the k-th most probable true statement (k: true statements the other keeps), and every
    statement at or above it is accepted."""
    f = "same_true_kept"
    k = scoring.at_threshold(other, gold, None)[0]
    t = sorted((glide[i]["p"] for i, g in gold.items() if g == scoring.SUPPORT), reverse=True)[k - 1]
    c = counts_at(glide, gold, t)
    prefix = f"thresholds.{bench}.glide.optimized"
    record(f"{prefix}.precision_at_sol_true_kept", c["precision"], "pct1", f)
    record(f"{prefix}.at_sol_true_kept.threshold", t, "dec2", f)
    record(f"{prefix}.at_sol_true_kept.true_accepted", c["true_accepted"], "int", f)
    record(f"{prefix}.at_sol_true_kept.false_accepted", c["false_accepted"], "int", f)
    return c | {"threshold": t, "other_true_kept": k}


# ------------------------------------------------------------------------------------------------- rejection

def rejection():
    """On connectomeDB2025: each model's rejection precision-recall and ROC curves (Supplementary Fig. fig:curves a,b),
    AUPRC and AUROC with intervals, and each language model minus the decision model; for Claude Opus 5.5, which
    declined a quarter of the statements, also the curves and areas over the statements it answered alone (dashed in
    fig:curves a,b: a secondary view, the other models are not restricted to them); on SIGNOR, the decision model's
    AUPRC."""
    f = "rejection"
    out = {}
    for bench in BENCHMARK:
        gold, papers, res = load(bench)
        ids = list(gold)
        positives = [gold[k] != scoring.SUPPORT for k in ids]
        for model in MODELS if bench == "cdb" else ("glide",):
            a = res[model]
            auprc = lambda ks, a=a: scoring.auprc(gold, a, ks, "reject")
            auroc = lambda ks, a=a: scoring.auroc_of(gold, a, ks)
            row = {"auprc": auprc(ids), "auprc_ci": scoring.bootstrap(ids, papers, auprc)}
            prefix = f"thresholds.{bench}.{MODEL[model]}.optimized"
            record(f"{prefix}.auprc_rejection", row["auprc"], "dec3", f, ci=row["auprc_ci"])
            if bench == "cdb":
                scores = [1 - scoring.ranking_score(a[k], gold[k]) for k in ids]
                row |= {"auroc": auroc(ids), "auroc_ci": scoring.bootstrap(ids, papers, auroc),
                        "pr_points": scoring.pr_points(scores, positives),
                        "roc_points": scoring.roc_points(scores, positives),
                        "unanswered": sum(not scoring.answered(a[k]) for k in ids)}
                record(f"{prefix}.auroc", row["auroc"], "dec3", f, ci=row["auroc_ci"])
                if model == "claude-opus-5-5":
                    kept = [k for k in ids if scoring.answered(a[k])]
                    kept_scores = [1 - scoring.ranking_score(a[k], gold[k]) for k in kept]
                    kept_positives = [gold[k] != scoring.SUPPORT for k in kept]
                    row["answered"] = {"n": len(kept), "false_share": scoring.mean(kept_positives),
                                       "auprc": auprc(kept), "auroc": auroc(kept),
                                       "pr_points": scoring.pr_points(kept_scores, kept_positives),
                                       "roc_points": scoring.roc_points(kept_scores, kept_positives)}
                    record(f"{prefix}.auprc_rejection_answered", row["answered"]["auprc"], "dec3", f, n=len(kept))
                    record(f"{prefix}.auroc_answered", row["answered"]["auroc"], "dec3", f, n=len(kept))
                if model != "glide":
                    g = res["glide"]
                    for name, fn in (("auprc_rejection", lambda ks, x: scoring.auprc(gold, x, ks, "reject")),
                                     ("auroc", lambda ks, x: scoring.auroc_of(gold, x, ks))):
                        diff = lambda ks, fn=fn, a=a: fn(ks, a) - fn(ks, g)
                        row[f"{name}_diff"], row[f"{name}_diff_ci"] = diff(ids), scoring.bootstrap(ids, papers, diff)
                        record(f"{prefix}.{name}.diff_vs_glide", row[f"{name}_diff"], "sdec3", f,
                               ci=row[f"{name}_diff_ci"])
            out.setdefault(bench, {})[model] = row
        out[bench]["false_share"] = scoring.mean(positives)
    return out


# ------------------------------------------------------------------------------------------------- confidence

def category(gold_label, glide, sol):
    """Where the two models' verdicts on one statement fall: both right, both wrong, or only one right."""
    g, s = scoring.is_right(glide, gold_label), scoring.is_right(sol, gold_label)
    return "both_right" if g and s else "both_wrong" if not (g or s) else "only_glide_right" if g else "only_sol_right"


def agreement():
    """The decision model and GPT-6.1 sol on the same statements of each test half (Supplementary Fig. ed:thresholds c;
    Supplementary Note r:confidence): how often both are right, both wrong, or one only, on all, true and false
    statements; and the confidence of each in its verdicts, by test half and by these groups (connectomeDB2025's in
    Fig. fig:one d)."""
    f = "agreement"
    out = {}
    for bench in BENCHMARK:
        gold, _, res = load(bench)
        glide, sol = res["glide"], res["gpt-6.1-sol"]
        cat = {k: category(gold[k], glide[k], sol[k]) for k in gold}
        parts = {"all": list(gold), "true": [k for k in gold if gold[k] == scoring.SUPPORT],
                 "false": [k for k in gold if gold[k] != scoring.SUPPORT]}
        row = {"parts": {}, "confidence": {}}
        for part, ids in parts.items():
            n = {c: sum(cat[k] == c for k in ids) for c in AGREEMENT}
            row["parts"][part] = {"n": len(ids), **n}
            prefix = f"confidence.{bench}.both.optimized.agreement.{part}"
            record(f"{prefix}.n", len(ids), "int", f)
            for c in AGREEMENT:
                record(f"{prefix}.{c}", n[c], "int", f)
                record(f"{prefix}.{c}.share", n[c] / len(ids), "pct0", f)
        same = sum(glide[k]["label"] == sol[k]["label"] for k in gold)
        row["same_verdict"] = same
        record(f"confidence.{bench}.both.optimized.agreement.all.same_verdict", same, "int", f)
        record(f"confidence.{bench}.both.optimized.agreement.all.same_verdict.share", same / len(gold), "pct1", f)
        for model, a in (("glide", glide), ("gpt-6.1-sol", sol)):
            conf = {k: scoring.confidence(a[k]) for k in gold}
            right = {k: scoring.is_right(a[k], gold[k]) for k in gold}
            high = [k for k in gold if conf[k] >= HIGH]
            low = [k for k in gold if conf[k] < LOW]
            by_group = {c: [conf[k] for k in gold if cat[k] == c] for c in AGREEMENT}
            c = {"mean_confidence": scoring.mean(conf.values()), "accuracy": scoring.mean(right.values()),
                 "share_at_least_0_95": len(high) / len(gold), "n_below_0_7": len(low),
                 "by_group": by_group}
            prefix = f"confidence.{bench}.{MODEL[model]}.optimized"
            record(f"{prefix}.mean_confidence", c["mean_confidence"], "dec2", f)
            record(f"{prefix}.accuracy", c["accuracy"], "pct0", f)
            record(f"{prefix}.share_at_least_0_95", c["share_at_least_0_95"], "pct0", f)
            record(f"{prefix}.n_below_0_7", len(low), "int", f)
            record(f"{prefix}.right_at_least_0_95", scoring.mean(right[k] for k in high), "pct0", f)
            if low:
                record(f"{prefix}.right_below_0_7", scoring.mean(right[k] for k in low), "pct0", f)
            for group, values in by_group.items():
                c[f"median_{group}"] = statistics.median(values)
                record(f"{prefix}.median_{group}", c[f"median_{group}"], "dec2", f)
            row["confidence"][model] = c
        out[bench] = row
    return out


def calibration_error(a, gold):
    """The calibration error of answers `a` on statements ks (a function of ks, for the bootstrap)."""
    return lambda ks: scoring.calibration_error([scoring.confidence(a[k]) for k in ks],
                                                [scoring.is_right(a[k], gold[k]) for k in ks])


def calibration(word):
    """Over the statements `word` names (STATEMENTS: `all`, the 1,811 statements; `both`, the two test halves): their
    number; the decision model's and GPT-6.1 sol's verdicts by confidence bin (Fig. fig:one c) and the shares the text
    quotes; for every model, on the statements it answered, their number, its mean confidence, accuracy, verdicts by
    bin and calibration error and, for the language models, the decision model's calibration error on the same
    statements, with the interval of the difference (Supplementary Table st:calibration)."""
    f = "calibration"
    load = STATEMENTS[word]
    gold, papers, ref = load("glide")
    error_ref = calibration_error(ref, gold)
    record(f"confidence.{word}.statements", len(gold), "int", f)
    out = {"statements": len(gold)}
    for model in MODELS:
        a = ref if model == "glide" else load(model)[2]
        ids = [k for k in gold if scoring.answered(a[k])]
        conf = {k: scoring.confidence(a[k]) for k in ids}
        right = {k: scoring.is_right(a[k], gold[k]) for k in ids}
        error = calibration_error(a, gold)
        row = {"n_answered": len(ids), "mean_confidence": scoring.mean(conf.values()),
               "accuracy": scoring.mean(right.values()), "calibration_error": error(ids),
               "bins": scoring.calibration_bins([conf[k] for k in ids], [right[k] for k in ids])}
        prefix = f"confidence.{word}.{MODEL[model]}.optimized"
        record(f"{prefix}.calibration_error", row["calibration_error"], "dec3", f, n=len(ids))
        record(f"{prefix}.n_answered", len(ids), "int", f)
        if model in ("glide", "gpt-6.1-sol"):  # answered every statement: drawn in fig:one c
            high = [k for k in ids if conf[k] >= HIGH]
            low = [k for k in ids if conf[k] < LOW]
            record(f"{prefix}.mean_confidence", row["mean_confidence"], "dec2", f)
            record(f"{prefix}.accuracy", row["accuracy"], "pct0", f)
            record(f"{prefix}.share_at_least_0_95", len(high) / len(ids), "pct0", f)
            record(f"{prefix}.right_at_least_0_95", scoring.mean(right[k] for k in high), "pct0", f)
            if low:
                record(f"{prefix}.right_below_0_7", scoring.mean(right[k] for k in low), "pct0", f)
            for b in row["bins"]:
                name = "bin{:03d}_{:03d}".format(round(100 * b["bin"][0]), round(100 * b["bin"][1]))
                record(f"{prefix}.{name}.n", b["n"], "int", f)
                record(f"{prefix}.{name}.share", b["share"], "pct1", f)
                record(f"{prefix}.{name}.mean_confidence", b["mean_confidence"], "dec3", f)
                record(f"{prefix}.{name}.accuracy", b["accuracy"], "dec3", f)
                record(f"{prefix}.{name}.drawn", int(b["drawn"]), "int", f)
        else:
            record(f"{prefix}.mean_confidence_answered", row["mean_confidence"], "dec2", f)
            record(f"{prefix}.accuracy_answered", row["accuracy"], "pct0", f)
        if model != "glide":
            diff = lambda ks, error=error: error(ks) - error_ref(ks)
            row |= {"calibration_error_decision_model": error_ref(ids), "diff": diff(ids),
                    "diff_ci": scoring.bootstrap(ids, papers, diff)}
            record(f"{prefix}.calibration_error.glide_same_statements", row["calibration_error_decision_model"],
                   "dec3", f)
            record(f"{prefix}.calibration_error.diff_vs_glide", row["diff"], "sdec3", f, ci=row["diff_ci"], n=len(ids))
        out[model] = row
    return out


def main():
    results = {"acceptance": acceptance(), "rejection": rejection(), "agreement": agreement(),
               "calibration": calibration("both"), "calibration_all": calibration("all")}
    ledger.save("thresholds", results)
    return [e for e in ledger.entries() if e["source"].startswith(SOURCE + ":")]


if __name__ == "__main__":
    for entry in main():
        print(entry["key"], entry["printed"] + (f" ({entry['printed_ci']})" if entry["printed_ci"] else ""))
