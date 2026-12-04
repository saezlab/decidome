"""The two other decision models, mammoth-1 and pplx-decider-v1.1, against GLiDE on the test halves: do the results
depend on the decision model?

Paper items: Supplementary Notes r:models (within 3.1 points of GLiDE; mammoth-1 1.9 to 3.1 points more accurate on
SIGNOR), r:steps (the steps within each model), r:thresholds (AUPRC and thresholds on connectomeDB2025), r:confidence
(confidence of the other two) and r:fulltext (paper against abstract); Supplementary Table st:models; Supplementary
Note sn:models (cuts to the input limit, differences, agreement with GLiDE, the primary endpoint and paper against
abstract within each model); Methods m:others (input limits).

Each model is compared with GLiDE on the same method, paired by statement: accuracy of both with intervals, the
difference (model minus GLiDE) with its interval, exact McNemar, the Brier gain and the share of statements with the
same verdict. For the plain question and the guideline prompt, which read the whole full text, a request over the
model's input limit had its full text cut from the end (and, where that was not enough, its legends; `kept` in the
answer line), so the comparison is repeated on the statements whose paper has a full text. The steps of the prompt
(prompts/methods.yaml) are computed within each model. With the optimised prompt, every decision model, GLiDE
included, gets what the Results report for GLiDE: paper against abstract on the statements with a full text, the AUPRC
of rejecting false statements, acceptance thresholds, and the confidence of its verdicts over both test halves (the
probability of its verdict, max(P, 1 - P), as the verdict follows P). GLiDE's own ledger keys for these are recorded
by analysis/thresholds.py and analysis/fulltext.py; here they are computed alike for the table.

Inputs: data/<benchmark>/test.jsonl; results/answers/{glide,mammoth-1,pplx-decider-v1.1}/<benchmark>/<method>_test.jsonl.
Writes outputs/results/decision_models.json (read by analysis/tables.py for Supplementary Table st:models).

    python -m analysis.decision_models
"""

import statistics

from analysis import ledger
from analysis.comparison import BENCHMARK, CLASS_METRICS, FORMAT, MODEL, key, methods_of, record_paired
from verifier import answers, methods, models, scoring, statements

SOURCE = "analysis.decision_models"
OTHERS = ("mammoth-1", "pplx-decider-v1.1")
GLIDE_LIMIT = 40_000  # tokens: the longest request GLiDE's server accepts (Methods m:model)
THRESHOLDS = (0.5, 0.7, 0.8, 0.9)
HIGH, LOW = 0.95, 0.7  # confidence bands of Supplementary Table st:models


def record(key_, value, fmt, function, **kw):
    return ledger.record(key_, value, fmt=fmt, source=f"{SOURCE}:{function}", **kw)


def full_text_statements(bench):
    """{statement id: gold} of the test statements whose paper has a full text, in file order."""
    gold, _ = answers.labels(bench, "test")
    has = {statements.statement_id(bench, r["claim_id"]): r["has_fulltext"] for r in statements.records(bench, "test")}
    return {k: v for k, v in gold.items() if has[k]}


def against_glide(gold, papers, model, glide):
    """The model against GLiDE on the statements of `gold`."""
    p = scoring.paired(gold, model, glide, papers)
    ids = list(gold)
    return {"n": p["n"], "accuracy": p["accuracy_a"], "glide_accuracy": p["accuracy_b"],
            "glide_accuracy_ci": scoring.bootstrap(ids, papers, lambda ks: scoring.accuracy(gold, glide, ks)),
            "accuracy_diff": p["accuracy_diff"], "accuracy_diff_ci": p["accuracy_diff_ci"],
            "right_only_model": p["mcnemar"][0], "right_only_glide": p["mcnemar"][1], "mcnemar_p": p["mcnemar"][2],
            "brier_gain": p["brier_gain"], "brier_gain_ci": p["brier_gain_ci"],
            "same_verdict": scoring.mean(model[k]["label"] == glide[k]["label"] for k in ids)}


def record_against(prefix, c, function, qualifier=""):
    q = f".{qualifier}" if qualifier else ""
    if qualifier:
        record(f"{prefix}.accuracy{q}", c["accuracy"], "pct1", function)
    record(f"{prefix}.glide_accuracy{q}", c["glide_accuracy"], "pct1", function, ci=c["glide_accuracy_ci"])
    record(f"{prefix}.diff_vs_glide{q}", c["accuracy_diff"], "pts1", function, ci=c["accuracy_diff_ci"], n=c["n"])
    record(f"{prefix}.brier_gain_vs_glide{q}", c["brier_gain"], "sdec3", function, ci=c["brier_gain_ci"])
    record(f"{prefix}.right_only_model{q}", c["right_only_model"], "int", function)
    record(f"{prefix}.right_only_glide{q}", c["right_only_glide"], "int", function)
    record(f"{prefix}.mcnemar_p{q}", c["mcnemar_p"], "dec3", function)
    record(f"{prefix}.same_verdict{q}", c["same_verdict"], "pct0", function)
    record(f"{prefix}.n{q}", c["n"], "int", function)


def cut(model_answers, n_full):
    """How many requests had their full text cut to the input limit, the median share of the full text kept, and how
    many also lost legends."""
    kept = [a["kept"]["fulltext"] for a in model_answers.values() if "fulltext" in a.get("kept", {})]
    return {"statements": len(kept), "of_with_fulltext": n_full,
            "median_kept": statistics.median(k / n for k, n in kept) if kept else None,
            "legends_cut": sum("captions" in a.get("kept", {}) for a in model_answers.values())}


def each_method():
    """Every method of mammoth-1 and pplx-decider-v1.1 on each test half, against GLiDE."""
    f = "each_method"
    out = {}
    for bench in BENCHMARK:
        gold, papers = answers.labels(bench, "test")
        full = full_text_statements(bench)
        for model in OTHERS:
            for method in methods_of(bench):
                mine = answers.answers(model, bench, method, "test")
                glide = answers.answers("glide", bench, method, "test")
                s = scoring.scores(gold, mine, papers, "accept")
                row = {"scores": s, "against_glide": against_glide(gold, papers, mine, glide),
                       "cut": cut(mine, len(full))}
                prefix = key("models", bench, model, method)
                for m in ("accuracy", "brier"):
                    record(f"{prefix}.{m}", s[m], FORMAT[m], f, ci=s[m + "_ci"], n=s["n"])
                for m in CLASS_METRICS:
                    record(f"{prefix}.{m}.accept", s[m], FORMAT[m], f, ci=s[m + "_ci"], n=s["n"])
                record(f"{prefix}.n", s["n"], "int", f)
                record(f"{prefix}.calls", s["calls"], "int", f)
                prefix = key("decision_models", bench, model, method)
                record(f"{prefix}.accuracy", s["accuracy"], "pct1", f, ci=s["accuracy_ci"], n=s["n"])
                for m in ("sensitivity", "specificity", "auprc"):
                    record(f"{prefix}.{m}.accept", s[m], FORMAT[m], f)
                record(f"{prefix}.brier", s["brier"], "dec3", f)
                record_against(prefix, row["against_glide"], f)
                c = row["cut"]
                record(f"{prefix}.cut.statements", c["statements"], "int", f)
                record(f"{prefix}.cut.of_with_fulltext", c["of_with_fulltext"], "int", f)
                record(f"{prefix}.cut.legends_cut", c["legends_cut"], "int", f)
                if c["statements"]:
                    record(f"{prefix}.cut.median_kept", c["median_kept"], "pct0", f)
                    row["with_fulltext"] = against_glide(full, papers, mine, glide)
                    record_against(prefix, row["with_fulltext"], f, "with_fulltext")
                out.setdefault(bench, {}).setdefault(model, {})[method] = row
    ranges(out)
    return out


def ranges(out):
    """The ranges over prompts that Supplementary Note sn:models quotes: each model's difference from GLiDE per
    benchmark, its agreement with GLiDE over both, the median share of the full text kept where requests were cut,
    and the requests that also lost their legends."""
    f = "ranges"
    span = lambda values: (min(values), max(values))  # noqa: E731
    for model in OTHERS:
        rows = [(bench, row) for bench in BENCHMARK for row in out[bench][model].values()]
        for bench in BENCHMARK:
            record(f"decision_models.{bench}.{MODEL[model]}.all.diff_vs_glide",
                   span([r["against_glide"]["accuracy_diff"] for b, r in rows if b == bench]), "pts1", f)
        record(f"decision_models.both.{MODEL[model]}.all.same_verdict",
               span([r["against_glide"]["same_verdict"] for _, r in rows]), "pct0", f)
        record(f"decision_models.both.{MODEL[model]}.all.cut.median_kept",
               span([r["cut"]["median_kept"] for _, r in rows if r["cut"]["statements"]]), "pct0", f)
        record(f"decision_models.both.{MODEL[model]}.all.cut.legends_cut",
               sum(r["cut"]["legends_cut"] for _, r in rows), "int", f)


def steps():
    """The steps of the prompt within mammoth-1 and pplx-decider-v1.1 (GLiDE's: analysis/comparison.py)."""
    f = "steps"
    out = {}
    for bench in BENCHMARK:
        gold, papers = answers.labels(bench, "test")
        for model in OTHERS:
            for step, (a, b) in methods.steps(bench).items():
                p = scoring.paired(gold, answers.answers(model, bench, a, "test"),
                                   answers.answers(model, bench, b, "test"), papers)
                record_paired(f"steps.{bench}.{MODEL[model]}.{step}", p, f, record)
                out.setdefault(bench, {}).setdefault(model, {})[step] = p | {"a": a, "b": b}
    return out


def optimized_prompt():
    """With the optimised prompt, for GLiDE and the two other models alike: paper against abstract alone on the
    statements with a full text; the AUPRC of rejection and four acceptance thresholds; and, over both test halves, the
    confidence of the verdicts against how often they are right. Ledger keys for mammoth-1 and pplx-decider-v1.1, and
    the pooled confidence of all three."""
    f = "optimized_prompt"
    out = {}
    for model in ("glide",) + OTHERS:
        pooled = []
        for bench in BENCHMARK:
            gold, papers = answers.labels(bench, "test")
            full = full_text_statements(bench)
            paper_method, abstract_method = methods.steps(bench)["paper"]
            a = answers.answers(model, bench, paper_method, "test")
            b = answers.answers(model, bench, abstract_method, "test")
            p = scoring.paired(full, a, b, papers)
            ids = list(gold)
            n_true = sum(g == scoring.SUPPORT for g in gold.values())
            entry = {"fulltext": {"n": p["n"], "accuracy_abstract": p["accuracy_b"], "accuracy_paper": p["accuracy_a"],
                                  "diff": p["accuracy_diff"], "diff_ci": p["accuracy_diff_ci"], "fixed": p["mcnemar"][0],
                                  "broke": p["mcnemar"][1], "mcnemar_p": p["mcnemar"][2]},
                     "auprc_rejection": scoring.auprc(gold, a, ids, "reject"),
                     "auprc_rejection_ci": scoring.bootstrap(ids, papers,
                                                             lambda ks: scoring.auprc(gold, a, ks, "reject")),
                     "thresholds": {}}
            for t in THRESHOLDS:
                tp, fp = scoring.at_threshold(a, gold, t)
                entry["thresholds"][t] = {"accepted_true": tp / (tp + fp), "true_kept": tp / n_true,
                                          "false_rejected": (len(ids) - n_true - fp) / (len(ids) - n_true)}
            pooled += [(scoring.confidence(a[k]), scoring.is_right(a[k], gold[k])) for k in ids]
            out.setdefault(model, {})[bench] = entry
            if model == "glide":
                continue
            prefix = key("fulltext", bench, model, paper_method, "paper_vs_abstract")
            e = entry["fulltext"]
            record(f"{prefix}.n", e["n"], "int", f)
            record(f"{prefix}.accuracy_abstract", e["accuracy_abstract"], "pct1", f)
            record(f"{prefix}.accuracy_paper", e["accuracy_paper"], "pct1", f)
            record(f"{prefix}.diff", e["diff"], "pts1", f, ci=e["diff_ci"])
            record(f"{prefix}.fixed", e["fixed"], "int", f)
            record(f"{prefix}.broke", e["broke"], "int", f)
            record(f"{prefix}.mcnemar_p", e["mcnemar_p"], "dec3", f)
            prefix = key("thresholds", bench, model, paper_method)
            record(f"{prefix}.auprc_rejection", entry["auprc_rejection"], "dec3", f, ci=entry["auprc_rejection_ci"])
            for t, v in entry["thresholds"].items():
                tag = f"t{round(10 * t):02d}"
                for m in ("accepted_true", "true_kept", "false_rejected"):
                    record(f"{prefix}.{m}.{tag}", v[m], "pct0", f)
        high = [ok for c, ok in pooled if c >= HIGH]
        low = [ok for c, ok in pooled if c < LOW]
        conf = {"n": len(pooled), "mean_confidence": statistics.mean(c for c, _ in pooled),
                "accuracy": scoring.mean(ok for _, ok in pooled), "share_095": len(high) / len(pooled),
                "right_095": scoring.mean(high), "share_below_07": len(low) / len(pooled),
                "right_below_07": scoring.mean(low)}
        out[model]["confidence"] = conf
        prefix = f"decision_models.both.{MODEL[model]}.optimized.confidence"
        record(f"{prefix}.n", conf["n"], "int", f)
        record(f"{prefix}.mean_confidence", conf["mean_confidence"], "dec2", f)
        record(f"{prefix}.accuracy", conf["accuracy"], "pct0", f)
        for m in ("share_095", "right_095", "share_below_07", "right_below_07"):
            record(f"{prefix}.{m}", conf[m], "pct0", f)
    return out


def limits():
    """Each decision model's input limit in tokens: GLiDE's server's, and the two others' as the runtime fits requests
    to them (verifier/models.py)."""
    out = {"glide": GLIDE_LIMIT} | {m: models.MODELS[m]["limit"][0] for m in OTHERS}
    for model, tokens in out.items():
        record(f"settings.input_limit.{MODEL[model]}", tokens, "int", "limits")
    return out


def main():
    results = {"limits": limits(), "methods": each_method(), "steps": steps(), "optimized_prompt": optimized_prompt()}
    ledger.save("decision_models", results)
    return [e for e in ledger.entries() if e["source"].startswith(SOURCE + ":")]


if __name__ == "__main__":
    for entry in main():
        print(entry["key"], entry["printed"] + (f" ({entry['printed_ci']})" if entry["printed_ci"] else ""))
