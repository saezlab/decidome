"""What the full text adds: the decision model reading a paper against its abstract alone, and every model on the
statements whose paper has an open-access full text against the others.

Paper items: the main text and Fig. fig:two c (329 statements, 76% to 86%); Supplementary Note r:fulltext (82% to 92%,
odds ratio 5.2 (2.5-12.6), 41 fixed and 7 broken, 25 of the 41 true; 76% to 85%, odds ratio 3.6 (1.3-11.3), 15 and 3;
over both benchmarks, 514 statements, 81% to 90%, 56 and 10; without the 185 synthetic false statements, 329 statements,
76.3% to 85.7%, 40 and 9, 9.4 points (5.5-13.6); the 185 SIGNOR relations alone, 76.2% to 86.5%, 25 and 6; 91.6% against
86.2%; and the checks: odds ratios for true and false statements, two other priors, the mixed model, McNemar, the paired
bootstrap, divergences and R-hat); Supplementary Fig. fig:fulltext (370 and 144 statements, 185 synthetic false
statements); Supplementary Table st:fulltext.

Abstract against paper (Supplementary Note r:fulltext): each test statement whose paper has a full text was answered
twice with the benchmark's optimised prompt, on MedCPT passages from the paper and on the title and abstract alone (the
`paper` step of prompts/methods.yaml). The effect is the paired odds ratio of a right verdict, paper against abstract,
from a Bayesian conditional logistic model on the discordant statements (right with exactly one of the two):
    y_i = 1 if right only with the paper, 0 if right only with the abstract
    logit P(y_i = 1) = beta + u_paper(i),  beta ~ Normal(0, 1),  u ~ Normal(0, sigma),  sigma ~ HalfNormal(1)
reported as the posterior median of exp(beta) with its 95% equal-tailed credible interval. Also: one beta for true and
one for false statements; the priors Normal(0, 0.5) and Normal(0, 2.5); a mixed model on all paired verdicts (right ~
paper + (1 | statement) + (1 | paper)); exact McNemar; the paired bootstrap of verifier/scoring.py; and a Dirichlet(1, 1,
1, 1) posterior of the accuracy difference. Sampling: PyMC NUTS, 4 chains of 2,000 draws after 1,000 tuning steps,
target_accept 0.99 (mixed model: 2,000 tuning steps, 0.995), seed 0; statements in the order of the test file, papers
sorted. The posterior draws may differ in the last digits between platforms.

The false statements of the SIGNOR test half were generated synthetically (SYNTHETIC), so the main text and Fig. fig:two
c give the two readings without them: on SIGNOR's curated relations (its true statements, qualifier `true`), on every
connectomeDB2025 pair, and on the two together (`fulltext.both...not_synthetic`); over both benchmarks, the text also
gives every statement with a full text. Each group: the share right with the abstract alone and with the paper, and
their paired difference (paper minus abstract), with intervals from the bootstrap over papers, the statements of the two
test files in their order, SIGNOR first.

Inputs: data/<benchmark>/test.jsonl (`has_fulltext`); results/answers/<model>/<benchmark>/<method>_test.jsonl of the
decision model (paper and abstract arms) and the three language models.
Writes outputs/results/fulltext.json (with the primary posterior draws, which figures/abstract_vs_paper.py draws;
`abstract_against_paper_both`, both benchmarks together, and `abstract_against_paper_not_synthetic`, per benchmark and
together without the synthetic false statements, with the statements of the same kind in the test halves, `n_all`).

    python -m analysis.fulltext
"""

import numpy as np

from analysis import ledger
from analysis.comparison import BENCHMARK, LANGUAGE_MODELS, MODEL
from verifier import answers, methods, scoring, statements

SOURCE = "analysis.fulltext"
SEED, DRAWS, TUNE, CHAINS = 0, 2000, 1000, 4
PRIORS = {"prior_0_5": 0.5, "prior_2_5": 2.5}  # the two other priors of the log odds ratio
DIRICHLET_DRAWS = 20_000
SYNTHETIC = ("signor",)  # the benchmarks whose false statements were generated synthetically (the decoys)


def record(key, value, fmt, function, **kw):
    return ledger.record(key, value, fmt=fmt, source=f"{SOURCE}:{function}", **kw)


def has_fulltext(bench):
    """{statement id: whether its paper has an open-access full text}, in the order of the test file."""
    return {statements.statement_id(bench, r["claim_id"]): r["has_fulltext"] for r in statements.records(bench, "test")}


# ------------------------------------------------------------------------------------------------- across papers

def by_fulltext():
    """Each model with the optimised prompt on the test statements whose paper has a full text and on the others:
    statements, unanswered, accuracy, and the difference with its interval (Supplementary Table st:fulltext)."""
    f = "by_fulltext"
    out = {}
    for bench in BENCHMARK:
        gold, papers = answers.labels(bench, "test")
        ft = has_fulltext(bench)
        ids = list(gold)
        groups = {"with": [k for k in ids if ft[k]], "without": [k for k in ids if not ft[k]]}
        record(f"fulltext.{bench}.test.with_fulltext", len(groups["with"]), "int", f)
        record(f"fulltext.{bench}.test.with_fulltext.share", len(groups["with"]) / len(ids), "pct0", f)
        for model in ("glide",) + LANGUAGE_MODELS:
            a = answers.answers(model, bench, answers.optimized(bench), "test")
            right = {k: scoring.is_right(a[k], gold[k]) for k in ids}
            row = {}
            prefix = f"fulltext.{bench}.{MODEL[model]}.optimized"
            for g, ks in groups.items():
                acc = lambda xs: scoring.mean(right[k] for k in xs)
                row[g] = {"n": len(ks), "unanswered": sum(not scoring.answered(a[k]) for k in ks),
                          "accuracy": acc(ks), "accuracy_ci": scoring.bootstrap(ks, papers, acc)}
                record(f"{prefix}.n.{g}", len(ks), "int", f)
                record(f"{prefix}.unanswered.{g}", row[g]["unanswered"], "int", f)
                record(f"{prefix}.accuracy.{g}", row[g]["accuracy"], "pct1", f, ci=row[g]["accuracy_ci"], n=len(ks))
            diff = lambda ks: (scoring.mean(right[k] for k in ks if ft[k])
                               - scoring.mean(right[k] for k in ks if not ft[k]))
            row["diff"], row["diff_ci"] = diff(ids), scoring.bootstrap(ids, papers, diff)
            record(f"{prefix}.accuracy.diff", row["diff"], "pts1", f, ci=row["diff_ci"])
            out.setdefault(bench, {})[model] = row
    return out


# ------------------------------------------------------------------------------------------------- paper against abstract

def paired_rows(bench):
    """One row per test statement whose paper has a full text, in the order of the test file: its paper, whether it is
    false, and whether each verdict (abstract alone, paper) is right; with the gold labels, both arms and the papers."""
    gold, papers = answers.labels(bench, "test")
    ft = has_fulltext(bench)
    paper_method, abstract_method = methods.steps(bench)["paper"]
    paper = answers.answers("glide", bench, paper_method, "test")
    abstract = answers.answers("glide", bench, abstract_method, "test")
    keep = [k for k in gold if ft[k]]
    rows = [{"id": k, "paper": papers[k], "decoy": int(gold[k] != scoring.SUPPORT),
             "abstract": int(scoring.is_right(abstract[k], gold[k])),
             "passages": int(scoring.is_right(paper[k], gold[k]))} for k in keep]
    return rows, {k: gold[k] for k in keep}, paper, abstract, papers


def summary(log_or):
    o = np.exp(log_or)
    return {"or": float(np.median(o)), "ci": [float(np.quantile(o, 0.025)), float(np.quantile(o, 0.975))],
            "p_gt_1": float((log_or > 0).mean())}


def conditional(rows, prior_sd=1.0, by_label=False):
    """The conditional logistic model on the discordant statements; with by_label, one log odds ratio for true and one
    for false statements. Returns the summary and the posterior odds ratios (of the first coefficient)."""
    import arviz as az
    import pymc as pm
    d = [r for r in rows if r["abstract"] != r["passages"]]
    y = np.array([r["passages"] for r in d])
    papers = sorted({r["paper"] for r in d})
    pi = np.array([papers.index(r["paper"]) for r in d])
    decoy = np.array([r["decoy"] for r in d])
    with pm.Model():
        sigma = pm.HalfNormal("sigma", 1.0)
        u = pm.Normal("u", 0, 1, shape=len(papers)) * sigma  # non-centred
        b = pm.Normal("b", 0, prior_sd, shape=2 if by_label else None)
        pm.Bernoulli("y", logit_p=(b[decoy] if by_label else b) + u[pi], observed=y)
        idata = pm.sample(DRAWS, tune=TUNE, chains=CHAINS, random_seed=SEED, progressbar=False, target_accept=0.99)
    post = idata.posterior["b"].values.reshape(CHAINS * DRAWS, -1)
    out = {"n_discordant": len(d), "right_only_paper": int(y.sum()), "right_only_abstract": int(len(y) - y.sum()),
           "rhat_max": float(az.rhat(idata, var_names=["b"]).to_array().max()),
           "divergences": int(idata.sample_stats["diverging"].values.sum())}
    if by_label:
        out |= {"true": summary(post[:, 0]), "false": summary(post[:, 1]),
                "n_discordant_by_label": {"true": int((decoy == 0).sum()), "false": int((decoy == 1).sum())}}
    else:
        out |= summary(post[:, 0])
    return out, np.exp(post[:, 0])


def mixed_model(rows, prior_sd=1.0):
    """The mixed model on all paired verdicts, with random intercepts per statement and per paper."""
    import arviz as az
    import pymc as pm
    n = len(rows)
    y = np.array([r["abstract"] for r in rows] + [r["passages"] for r in rows])
    x = np.array([0] * n + [1] * n)
    si = np.tile(np.arange(n), 2)
    papers = sorted({r["paper"] for r in rows})
    pi = np.tile(np.array([papers.index(r["paper"]) for r in rows]), 2)
    with pm.Model():
        a = pm.Normal("a", 0, 2.5)
        b = pm.Normal("b", 0, prior_sd)
        us = pm.Normal("us", 0, 1, shape=n) * pm.HalfNormal("s_statement", 2.0)
        up = pm.Normal("up", 0, 1, shape=len(papers)) * pm.HalfNormal("s_paper", 1.0)
        pm.Bernoulli("y", logit_p=a + b * x + us[si] + up[pi], observed=y)
        idata = pm.sample(DRAWS, tune=2 * TUNE, chains=CHAINS, random_seed=SEED, progressbar=False, target_accept=0.995)
    return summary(idata.posterior["b"].values.ravel()) | {
        "rhat_max": float(az.rhat(idata, var_names=["b"]).to_array().max()),
        "divergences": int(idata.sample_stats["diverging"].values.sum())}


def accuracy_difference(rows):
    """The accuracy difference (paper minus abstract, in points) under a Dirichlet(1, 1, 1, 1) posterior over the four
    paired outcomes."""
    rng = np.random.default_rng(SEED)
    k = [sum(r["abstract"] and r["passages"] for r in rows), sum(r["passages"] and not r["abstract"] for r in rows),
         sum(r["abstract"] and not r["passages"] for r in rows),
         sum(not r["abstract"] and not r["passages"] for r in rows)]
    p = rng.dirichlet(np.array(k) + 1, size=DIRICHLET_DRAWS)
    diff = 100 * (p[:, 1] - p[:, 2])
    return {"counts": dict(zip(("both_right", "only_paper", "only_abstract", "both_wrong"), k)),
            "accuracy_abstract": 100 * (k[0] + k[2]) / len(rows), "accuracy_paper": 100 * (k[0] + k[1]) / len(rows),
            "diff": float(np.median(diff)), "ci": [float(np.quantile(diff, 0.025)), float(np.quantile(diff, 0.975))]}


def abstract_against_paper():
    """The decision model reading the paper against the abstract alone (Supplementary Fig. fig:fulltext;
    Supplementary Note r:fulltext)."""
    f = "abstract_against_paper"
    out, draws = {}, {}
    for bench in BENCHMARK:
        rows, gold, paper, abstract, papers = paired_rows(bench)
        primary, draws[bench] = conditional(rows)
        boot = scoring.paired(gold, paper, abstract, papers)
        fixed, broke, p_value = boot["mcnemar"]
        true_fixed = sum(r["passages"] and not r["abstract"] and not r["decoy"] for r in rows)
        true_broke = sum(r["abstract"] and not r["passages"] and not r["decoy"] for r in rows)
        by_label = conditional(rows, by_label=True)[0]
        out[bench] = {
            "n": len(rows), "n_all": len(answers.labels(bench, "test")[0]), "papers": len({r["paper"] for r in rows}),
            "accuracy_abstract": boot["accuracy_b"], "accuracy_paper": boot["accuracy_a"],
            "fixed": fixed, "broke": broke, "mcnemar_p": p_value,
            "bootstrap": {"diff": boot["accuracy_diff"], "ci": boot["accuracy_diff_ci"]},
            "discordant_true": {"fixed": true_fixed, "broke": true_broke},
            "primary": primary, "by_label": by_label, "accuracy": accuracy_difference(rows),
            "checks": {name: conditional(rows, prior_sd=sd)[0] for name, sd in PRIORS.items()}
            | {"mixed_model": mixed_model(rows)},
            "posterior_odds_ratio": draws[bench].tolist()}
        o = out[bench]
        prefix = f"fulltext.{bench}.glide.optimized.paper_vs_abstract"
        record(f"{prefix}.n", o["n"], "int", f)
        record(f"{prefix}.papers", o["papers"], "int", f)
        record(f"{prefix}.accuracy_abstract", o["accuracy_abstract"], "pct0", f)
        record(f"{prefix}.accuracy_paper", o["accuracy_paper"], "pct0", f)
        record(f"{prefix}.diff", o["bootstrap"]["diff"], "pts1", f, ci=o["bootstrap"]["ci"])
        record(f"{prefix}.fixed", fixed, "int", f)
        record(f"{prefix}.broke", broke, "int", f)
        record(f"{prefix}.mcnemar_p", p_value, "dec3", f)
        record(f"{prefix}.or", primary["or"], "dec2", f, ci=primary["ci"])
        record(f"{prefix}.p_gt_1", primary["p_gt_1"], "dec3", f)
        record(f"{prefix}.posterior_diff", o["accuracy"]["diff"] / 100, "pts1", f,
               ci=[v / 100 for v in o["accuracy"]["ci"]])
        for label, fixed_, broke_ in (("true", true_fixed, true_broke),
                                      ("false", fixed - true_fixed, broke - true_broke)):
            record(f"{prefix}.{label}.fixed", fixed_, "int", f)
            record(f"{prefix}.{label}.broken", broke_, "int", f)
            record(f"{prefix}.{label}.or", by_label[label]["or"], "dec2", f, ci=by_label[label]["ci"])
        for name, check in o["checks"].items():
            record(f"{prefix}.{name}.or", check["or"], "dec2", f, ci=check["ci"])
        fits = [primary, by_label, *o["checks"].values()]
        record(f"{prefix}.rhat_max", max(x["rhat_max"] for x in fits), "dec3", f)
        record(f"{prefix}.divergences", sum(x["divergences"] for x in fits), "int", f)
    return out


# ---------------------------------------------------------------------------------------------- without the synthetic

def pooled_rows():
    """The paired rows of both benchmarks together, SIGNOR then connectomeDB2025, each in the order of its test file,
    with ids and papers prefixed by the benchmark ("signor:<id>") and the benchmark added."""
    return [r | {"id": f"{bench}:{r['id']}", "paper": f"{bench}:{r['paper']}", "bench": bench}
            for bench in BENCHMARK for r in paired_rows(bench)[0]]


def readings(rows, n_all):
    """The two readings on a group of paired rows: statements, those of the same kind in the test halves (`n_all`),
    papers, the share right with the abstract alone and with the paper, the paired difference (paper minus abstract),
    each with its interval from the bootstrap over papers, and the verdicts the paper fixed and broke."""
    ids = [r["id"] for r in rows]
    by_id = {r["id"]: r for r in rows}
    papers = {k: by_id[k]["paper"] for k in ids}
    out = {"n": len(ids), "n_all": n_all, "papers": len(set(papers.values()))}
    for name, reading in (("abstract", "abstract"), ("paper", "passages")):
        share = lambda ks, reading=reading: scoring.mean(by_id[k][reading] for k in ks)
        out[f"accuracy_{name}"], out[f"accuracy_{name}_ci"] = share(ids), scoring.bootstrap(ids, papers, share)
    gain = lambda ks: scoring.mean(by_id[k]["passages"] - by_id[k]["abstract"] for k in ks)
    return out | {"diff": gain(ids), "diff_ci": scoring.bootstrap(ids, papers, gain),
                  "fixed": sum(r["passages"] and not r["abstract"] for r in rows),
                  "broken": sum(r["abstract"] and not r["passages"] for r in rows)}


def without_synthetic():
    """The decision model reading the paper against the abstract alone on both benchmarks together (every test
    statement whose paper has a full text), and without the false statements of SIGNOR, which are synthetic: SIGNOR's
    curated relations (its true statements), every connectomeDB2025 pair, and the two together (the main text and
    Fig. fig:two c; Supplementary Note r:fulltext)."""
    f = "without_synthetic"
    rows = pooled_rows()
    gold = {bench: answers.labels(bench, "test")[0] for bench in BENCHMARK}
    real = lambda r: not (r["decoy"] and r["bench"] in SYNTHETIC)
    n_real = {bench: sum(bench not in SYNTHETIC or g == scoring.SUPPORT for g in gold[bench].values())
              for bench in BENCHMARK}
    both = readings(rows, sum(len(g) for g in gold.values()))
    kept = {bench: readings([r for r in rows if r["bench"] == bench and real(r)], n_real[bench]) for bench in BENCHMARK}
    kept["both"] = readings([r for r in rows if real(r)], sum(n_real.values()))
    prefix = "fulltext.{}.glide.optimized.paper_vs_abstract".format
    record(f"{prefix('both')}.n", both["n"], "int", f)
    record(f"{prefix('both')}.accuracy_abstract", both["accuracy_abstract"], "pct0", f, ci=both["accuracy_abstract_ci"])
    record(f"{prefix('both')}.accuracy_paper", both["accuracy_paper"], "pct0", f, ci=both["accuracy_paper_ci"])
    record(f"{prefix('both')}.fixed", both["fixed"], "int", f)
    record(f"{prefix('both')}.broke", both["broken"], "int", f)
    for bench, qualifier in (("both", "not_synthetic"), ("signor", "true")):
        group, q = kept[bench], f"{prefix(bench)}.{qualifier}"
        record(f"{q}.n", group["n"], "int", f)
        record(f"{q}.accuracy_abstract", group["accuracy_abstract"], "pct1", f, ci=group["accuracy_abstract_ci"])
        record(f"{q}.accuracy_paper", group["accuracy_paper"], "pct1", f, ci=group["accuracy_paper_ci"])
        record(f"{q}.diff", group["diff"], "pts1", f, ci=group["diff_ci"], n=group["n"])
    # SIGNOR's true statements fixed and broken are recorded by abstract_against_paper (`.true.fixed`, `.true.broken`)
    record(f"{prefix('both')}.not_synthetic.fixed", kept["both"]["fixed"], "int", f)
    record(f"{prefix('both')}.not_synthetic.broken", kept["both"]["broken"], "int", f)
    record(f"{prefix('signor')}.false.n", sum(r["bench"] == "signor" and not real(r) for r in rows), "int", f)
    return {"abstract_against_paper_both": both, "abstract_against_paper_not_synthetic": kept}


def settings():
    """The Bayesian model's settings the Methods state: chains, draws, the prior of the log odds ratio, the two other
    priors of the checks."""
    f = "settings"
    record("settings.fulltext.chains", CHAINS, "int", f)
    record("settings.fulltext.draws", DRAWS, "int", f)
    record("settings.fulltext.prior_sd", conditional.__defaults__[0], "s2", f)
    record("settings.fulltext.check_prior_sd", (PRIORS["prior_0_5"], PRIORS["prior_2_5"]), "s2", f)
    return {"chains": CHAINS, "draws": DRAWS, "prior_sd": conditional.__defaults__[0], "check_priors": PRIORS}


def main():
    results = {"settings": settings(), "by_fulltext": by_fulltext(), "abstract_against_paper": abstract_against_paper()}
    results |= without_synthetic()
    ledger.save("fulltext", results)
    return [e for e in ledger.entries() if e["source"].startswith(SOURCE + ":")]


if __name__ == "__main__":
    for entry in main():
        print(entry["key"], entry["printed"] + (f" ({entry['printed_ci']})" if entry["printed_ci"] else ""))
