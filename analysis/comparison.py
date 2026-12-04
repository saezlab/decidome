"""The models and prompts on the two benchmarks and on ProClaim-eval: every metric, the paired differences, the steps of
the prompt, the statements the language models left unanswered, and the prompt each model is shown with.

Paper items: Fig. fig:one a,b (accuracy on the two re-curations, ProClaim-eval and the connectomeDB2025 test half);
Supplementary Note r:models (accuracy on the re-curations and on the SIGNOR test half, the differences from the decision
model, the share Claude Opus 5.5 declined; "Statements left unanswered": counts, true statements among them, accuracy
and Brier score on the statements each language model answered against the decision model on the same statements, and
every model on the statements Claude Opus 5.5 answered) and r:steps (the steps, on the test halves, the validation set
and ProClaim-eval); Supplementary Figs. sf:answered (the four models on the test statements Claude Opus 5.5
answered) and ed:unanswered with its caption (the re-sent refusals);
Supplementary Tables ed:metrics (every metric, rejection positive), ed:paired (paired differences) and st:proclaimmodels
(the four models on ProClaim-eval with both prompts); Methods m:models (statements left unanswered on ProClaim-eval,
GLM-5.3's verdicts against its own probability, the prompt each language model is shown with) and m:prompts
(decision-model answers at exactly 0.5).

Definitions (Methods m:evaluation; verifier/scoring.py): an unanswered statement is wrong in every metric; intervals are
2,000 bootstrap resamples of papers in the order of the statements' file, paired for differences. Metrics are recorded
twice where the paper uses both conventions: with acceptance positive (`.accept`: true statements accepted are the
sensitivity) and, for the rows of Supplementary Table ed:metrics, with rejection positive (no qualifier). A step is the
gain of one method over another (prompts/methods.yaml, `steps`). On connectomeDB2025 the optimised prompt is the
guideline prompt on MedCPT passages, keyed `optimized`; the abstract-alone methods are keyed `abstract`. ProClaim-eval's
statements were asked with SIGNOR's prompts: every SIGNOR prompt of the decision model, and the plain question and the
optimised prompt of each language model. Where the paper gives one accuracy per model on a re-curation (Methods
m:models), a language model is shown with the more accurate of the prompts it answered there, the optimised prompt in a
tie, and the decision model with the optimised prompt (`shown_prompt`; keyed `shown` where a number is taken over the
language models with these prompts, `language_models` in the model's place).

Inputs: data/<benchmark>/{train,test}.jsonl; results/answers/<model>/<benchmark>/<method>_{train,test}.jsonl for the
decision model and the three language models; results/answers/<model>/proclaim/ for the decision model and the three
language models, with the ProClaim-eval labels that `python -m build.proclaim labels` derives into work/proclaim/;
results/answers/claude-opus-5-5/refusal_categories.jsonl.
Writes outputs/results/comparison.json (read by analysis/tables.py and the figures).

    python -m analysis.comparison
"""

import json
import re
from collections import Counter

from analysis import ledger
from verifier import answers, methods, paths, scoring

SOURCE = "analysis.comparison"
BENCHMARK = {"signor": "SIGNOR", "cdb": "connectomeDB2025"}
MODEL = {"glide": "glide", "mammoth-1": "mammoth", "pplx-decider-v1.1": "pplx", "claude-opus-5-5": "claude",
         "gpt-6.1-sol": "sol", "glm-5.3": "glm"}  # results folder: the model's word in ledger keys
NAME = {"glide": "Decision model", "mammoth-1": "mammoth-1", "pplx-decider-v1.1": "pplx-decider-v1.1",
        "claude-opus-5-5": "Claude Opus 5.5", "gpt-6.1-sol": "GPT-6.1 sol", "glm-5.3": "GLM-5.3"}
LANGUAGE_MODELS = ("claude-opus-5-5", "gpt-6.1-sol", "glm-5.3")
TABLE_STEPS = ("rules", "passages", "fix")  # the steps of Supplementary Table ed:paired, in its order
PROCLAIM_STEPS = TABLE_STEPS + ("primary",)  # the steps on ProClaim-eval (it has no abstract-alone run)
PROCLAIM_SUBSETS = ("all", "true_statements", "false_statements", "not_in_test_half")
RE_CURATIONS = {"proclaim": "ProClaim-eval", "cdb": "connectomeDB2025"}  # agreement with curators (m:evaluation)
REFUSALS = paths.RESULTS / "answers" / "claude-opus-5-5" / "refusal_categories.jsonl"
CLASS_METRICS = ("sensitivity", "specificity", "precision", "auprc")  # the metrics that depend on the positive class
FORMAT = {"accuracy": "pct1", "sensitivity": "pct1", "specificity": "pct1", "precision": "pct1", "auprc": "dec3",
          "auroc": "dec3", "brier": "dec3"}


def record(key, value, fmt, function, **kw):
    return ledger.record(key, value, fmt=fmt, source=f"{SOURCE}:{function}", **kw)


def methods_of(bench):
    """The benchmark's methods, in the order of prompts/methods.yaml."""
    return list(methods.manifest()["benchmarks"][bench]["methods"])


def tested(model, bench):
    """The methods a model answered on the test half: every method for a decision model; the plain question and the
    optimised prompt for Claude Opus 5.5 and GPT-6.1 sol; the optimised prompt for GLM-5.3."""
    if model not in LANGUAGE_MODELS:
        return methods_of(bench)
    return ([] if model == "glm-5.3" else ["plain"]) + [answers.optimized(bench)]


def prompt_word(bench, method):
    """A method's word in ledger keys: `optimized` for the benchmark's optimised prompt, `abstract` for the optimised
    prompt on the abstract alone, else the method's name."""
    if method == answers.optimized(bench):
        return "optimized"
    return "abstract" if method.endswith("_abstract") else method


def key(area, bench, model, method, *rest):
    return ".".join([area, bench, MODEL[model], prompt_word(bench, method), *rest])


def shown_prompt(model, accuracy, optimized):
    """The prompt a model is shown with where the paper gives one accuracy per model on a set of statements (Methods
    m:models): the decision model's optimised prompt; for a language model, the more accurate of the prompts it
    answered on these statements, the optimised prompt in a tie. `accuracy`: {method: accuracy on the statements}."""
    if model not in LANGUAGE_MODELS or accuracy[optimized] == max(accuracy.values()):
        return optimized
    return max(accuracy, key=accuracy.get)


def record_scores(prefix, s, function, qualifier="", which=FORMAT):
    """Record a row of `scoring.scores` under prefix.<metric>[.qualifier], with the counts."""
    q = f".{qualifier}" if qualifier else ""
    for m in which:
        record(f"{prefix}.{m}{q}", s[m], FORMAT[m], function, ci=s[m + "_ci"], n=s["n"])
    record(f"{prefix}.n{q}", s["n"], "int", function)


def record_paired(prefix, p, function, record=record):
    """Record a paired comparison (`scoring.paired`, a minus b) under prefix; `record`: the recording function of the
    module that computed it, so that the ledger names that module as the source."""
    only_a, only_b, p_value = p["mcnemar"]
    record(f"{prefix}.diff", p["accuracy_diff"], "pts1", function, ci=p["accuracy_diff_ci"], n=p["n"])
    record(f"{prefix}.brier_gain", p["brier_gain"], "sdec3", function, ci=p["brier_gain_ci"], n=p["n"])
    record(f"{prefix}.mcnemar_p", p_value, "dec3", function)
    record(f"{prefix}.right_only_a", only_a, "int", function)
    record(f"{prefix}.right_only_b", only_b, "int", function)


# ------------------------------------------------------------------------------------------------- every metric

def test_metrics():
    """Every metric of each test run of the decision model and the language models: acceptance positive for every run
    (the reports), rejection positive as well for the rows of Supplementary Table
    ed:metrics (all but the abstract-alone runs)."""
    f = "test_metrics"
    out = {}
    for bench in BENCHMARK:
        gold, papers = answers.labels(bench, "test")
        for model in ("glide",) + LANGUAGE_MODELS:
            for method in tested(model, bench):
                a = answers.answers(model, bench, method, "test")
                accept = scoring.scores(gold, a, papers, "accept")
                row = {"accept": accept}
                prefix = key("models", bench, model, method)
                for m in ("accuracy", "brier"):
                    record(f"{prefix}.{m}", accept[m], FORMAT[m], f, ci=accept[m + "_ci"], n=accept["n"])
                for m in CLASS_METRICS:
                    record(f"{prefix}.{m}.accept", accept[m], FORMAT[m], f, ci=accept[m + "_ci"], n=accept["n"])
                record(f"{prefix}.n", accept["n"], "int", f)
                record(f"{prefix}.calls", accept["calls"], "int", f)
                if not method.endswith("_abstract"):
                    reject = scoring.scores(gold, a, papers, "reject")
                    row["reject"] = reject
                    for m in CLASS_METRICS + ("auroc",):
                        record(f"{prefix}.{m}", reject[m], FORMAT[m], f, ci=reject[m + "_ci"], n=reject["n"])
                    record(f"{prefix}.unanswered", reject["unanswered"], "int", f)
                out.setdefault(bench, {}).setdefault(model, {})[method] = row
    return out


def spread(test):
    """The most accurate model minus the least accurate, each with the optimised prompt, on each test half
    (Supplementary Note r:models: on the SIGNOR test half, the four models within 1.4 points of each other)."""
    f = "spread"
    out = {}
    for bench in BENCHMARK:
        method = answers.optimized(bench)
        accuracy = [test[bench][model][method]["accept"]["accuracy"] for model in ("glide",) + LANGUAGE_MODELS]
        out[bench] = max(accuracy) - min(accuracy)
        record(f"models.{bench}.all.optimized.accuracy_spread", out[bench], "pts1", f)
    return out


def validation_metrics():
    """The decision model's prompts on the validation set (training folds 4-5), rejection positive."""
    f = "validation_metrics"
    out = {}
    for bench in BENCHMARK:
        gold, papers = answers.validation(bench)
        for method in methods_of(bench):
            if method.endswith("_abstract"):
                continue
            a = answers.answers("glide", bench, method, "train")
            s = scoring.scores(gold, a, papers, "reject")
            record_scores(key("models", bench, "glide", method), s, f, "validation")
            record(key("models", bench, "glide", method, "unanswered.validation"), s["unanswered"], "int", f)
            out.setdefault(bench, {})[method] = s
    return out


# ------------------------------------------------------------------------------------------------- paired

def steps():
    """The steps of the prompt (prompts/methods.yaml) for the decision model on each test half and, for the table's
    steps, on the validation set; on the 95 ProClaim-eval statements, the table's steps and the optimised prompt against
    the plain question (Supplementary Note r:steps); the primary endpoint within Claude Opus 5.5 and GPT-6.1 sol."""
    f = "steps"
    out = {"test": {}, "validation": {}, "proclaim": {}}
    for bench in BENCHMARK:
        gold, papers = answers.labels(bench, "test")
        vgold, vpapers = answers.validation(bench)
        for model in ("glide", "claude-opus-5-5", "gpt-6.1-sol"):
            for step, (a, b) in methods.steps(bench).items():
                if model != "glide" and step != "primary":
                    continue
                p = scoring.paired(gold, answers.answers(model, bench, a, "test"),
                                   answers.answers(model, bench, b, "test"), papers)
                prefix = f"steps.{bench}.{MODEL[model]}.{step}"
                record_paired(prefix, p, f)
                record(f"{prefix}.after", p["accuracy_a"], "pct1", f)
                record(f"{prefix}.before", p["accuracy_b"], "pct1", f)
                out["test"].setdefault(bench, {}).setdefault(model, {})[step] = p | {"a": a, "b": b}
        for step, (a, b) in methods.steps(bench).items():
            if step not in TABLE_STEPS:
                continue
            p = scoring.paired(vgold, answers.answers("glide", bench, a, "train"),
                               answers.answers("glide", bench, b, "train"), vpapers)
            prefix = f"steps.{bench}.glide.{step}"
            record(f"{prefix}.diff.validation", p["accuracy_diff"], "pts1", f, ci=p["accuracy_diff_ci"], n=p["n"])
            record(f"{prefix}.after.validation", p["accuracy_a"], "pct1", f)
            record(f"{prefix}.before.validation", p["accuracy_b"], "pct1", f)
            out["validation"].setdefault(bench, {})[step] = p | {"a": a, "b": b}
    for step, (a, b) in methods.steps("signor").items():
        if step not in PROCLAIM_STEPS:
            continue
        gold, papers, ra = answers.proclaim(a)
        rb = answers.proclaim(b)[2]
        p = scoring.paired(gold, ra, rb, papers)
        prefix = f"steps.proclaim.glide.{step}"
        record(f"{prefix}.diff", p["accuracy_diff"], "pts1", f, ci=p["accuracy_diff_ci"], n=p["n"])
        record(f"{prefix}.after", p["accuracy_a"], "pct1", f)
        record(f"{prefix}.before", p["accuracy_b"], "pct1", f)
        out["proclaim"][step] = p | {"a": a, "b": b}
    return out


def against_decision_model():
    """Each language model with the optimised prompt, and GPT-6.1 sol with the plain question, minus the decision model
    with the optimised prompt, on the same test statements (Supplementary Table ed:paired)."""
    f = "against_decision_model"
    out = {}
    for bench in BENCHMARK:
        gold, papers = answers.labels(bench, "test")
        base = answers.answers("glide", bench, answers.optimized(bench), "test")
        rows = [(m, answers.optimized(bench)) for m in LANGUAGE_MODELS] + [("gpt-6.1-sol", "plain")]
        for model, method in rows:
            p = scoring.paired(gold, answers.answers(model, bench, method, "test"), base, papers)
            record(key("models", bench, model, method, "diff_vs_glide"), p["accuracy_diff"], "pts1", f,
                   ci=p["accuracy_diff_ci"], n=p["n"])
            out.setdefault(bench, []).append(p | {"model": model, "method": method})
    return out


# ------------------------------------------------------------------------------------------------- re-curations

def proclaim_models():
    """The decision model and the three language models on the 95 ProClaim-eval statements, each with the plain question
    and the optimised prompt (Supplementary Table st:proclaimmodels; Supplementary Notes r:models and r:errors; Methods
    m:models): the statements judged right, all of them, the true and the false ones, and those that share no paper or
    protein pair with the SIGNOR test half, each with its interval; the statements left unanswered, why, and how many
    were true; for a language model, the share right of the statements it answered, against the decision model with
    the optimised prompt on the same statements; the difference from the decision model with the optimised prompt,
    paired by statement; and the prompt each model is shown with (`shown_prompt`). Over the three language models, each
    with that prompt: the range of the shares of true statements accepted and of false statements rejected."""
    f = "proclaim_models"
    labels = answers.proclaim_statements()
    optimized = answers.optimized("signor")
    subsets = {"all": list(labels),
               "true_statements": [k for k, v in labels.items() if v["label"] == scoring.SUPPORT],
               "false_statements": [k for k, v in labels.items() if v["label"] != scoring.SUPPORT],
               "not_in_test_half": [k for k, v in labels.items() if not v["in_test_half"]]}
    assert tuple(subsets) == PROCLAIM_SUBSETS
    base = answers.proclaim(optimized)[2]
    out = {"n": {name: len(ids) for name, ids in subsets.items()}, "models": {}}
    for model in ("glide",) + LANGUAGE_MODELS:
        rows = {}
        for method in ("plain", optimized):
            gold, papers, a = answers.proclaim(method, model)
            right = lambda ks, a=a: scoring.accuracy(gold, a, ks)  # noqa: E731
            row = {name: {"n": len(ids), "k": sum(scoring.is_right(a[k], gold[k]) for k in ids), "value": right(ids),
                          "ci": scoring.bootstrap(ids, papers, right)} for name, ids in subsets.items()}
            left = [k for k in gold if not scoring.answered(a[k])]
            given = [k for k in gold if scoring.answered(a[k])]
            row["unanswered"] = {"n": len(left), "true": sum(gold[k] == scoring.SUPPORT for k in left),
                                 "reasons": dict(Counter(reason(a[k]["no_answer"]) for k in left))}
            row["answered"] = {"n": len(given), "k": sum(scoring.is_right(a[k], gold[k]) for k in given),
                               "value": right(given), "decision_model": scoring.accuracy(gold, base, given)}
            row["diff"] = None
            if (model, method) != ("glide", optimized):
                p = scoring.paired(gold, a, base, papers)
                row["diff"] = {"value": p["accuracy_diff"], "ci": p["accuracy_diff_ci"], "mcnemar": p["mcnemar"]}
            rows[method] = row
            prefix = f"models.proclaim.{MODEL[model]}.{prompt_word('signor', method)}"
            record(f"{prefix}.accuracy", row["all"]["value"], "pct1", f, ci=row["all"]["ci"], n=row["all"]["n"])
            for name in PROCLAIM_SUBSETS:
                s = row[name]
                record(f"{prefix}.right.{name}", s["value"], "pct1", f, ci=s["ci"], n=s["n"])
                record(f"{prefix}.right.{name}.k", s["k"], "int", f)
            u = row["unanswered"]
            record(f"{prefix}.unanswered", u["n"], "int", f)
            record(f"{prefix}.unanswered_true", u["true"], "int", f)
            record(f"{prefix}.unanswered_share", u["n"] / len(gold), "pct0", f, n=len(gold))
            for why, n in u["reasons"].items():
                record(f"{prefix}.unanswered.{why.replace(' ', '_')}", n, "int", f)
            if model in LANGUAGE_MODELS:
                g = row["answered"]
                record(f"{prefix}.n_answered", g["n"], "int", f)
                record(f"{prefix}.accuracy_answered", g["value"], "pct1", f, n=g["n"])
                record(f"{prefix}.accuracy_answered.k", g["k"], "int", f)
                record(f"{prefix}.accuracy_answered.glide_same_statements", g["decision_model"], "pct1", f)
            if row["diff"]:
                record(f"{prefix}.diff_vs_glide", row["diff"]["value"], "pts1", f, ci=row["diff"]["ci"], n=len(gold))
        shown = shown_prompt(model, {m: r["all"]["value"] for m, r in rows.items()}, optimized)
        out["models"][model] = {"shown": shown, "methods": rows}
    for name in ("true_statements", "false_statements"):
        values = [out["models"][m]["methods"][out["models"][m]["shown"]][name]["value"] for m in LANGUAGE_MODELS]
        record(f"models.proclaim.language_models.shown.right.{name}", (min(values), max(values)), "pct0", f)
    return out


def re_curations(test, proclaim):
    """What Fig. fig:one a,b draws on the two re-curations, ProClaim-eval and the connectomeDB2025 test half: for each
    model and each prompt it answered there, the accuracy with its interval and the statements left unanswered, and the
    prompt the model is shown with (`shown_prompt`). Recorded in the results only; the ledger keys are those of
    `proclaim_models` and `test_metrics`."""
    out = {}
    fields = ("n", "accuracy", "accuracy_ci", "unanswered")
    for bench in RE_CURATIONS:
        optimized = answers.optimized("signor" if bench == "proclaim" else bench)
        for model in ("glide",) + LANGUAGE_MODELS:
            if bench == "proclaim":
                runs = {m: dict(zip(fields, (r["all"]["n"], r["all"]["value"], r["all"]["ci"], r["unanswered"]["n"])))
                        for m, r in proclaim["models"][model]["methods"].items()}
            else:
                runs = {m: {k: test[bench][model][m]["accept"][k] for k in fields}
                        for m in ["plain", optimized] if m in tested(model, bench)}
            shown = shown_prompt(model, {m: r["accuracy"] for m, r in runs.items()}, optimized)
            out.setdefault(bench, {})[model] = {"shown": shown, "methods": runs}
    return out


def step_accuracy(test, validation):
    """The decision model's accuracy with each prompt of its steps, with its interval, on ProClaim-eval, each test half
    and each validation set (Fig. fig:two a). Recorded in the results only: the test
    halves' and validation sets' come from `test_metrics` and `validation_metrics`, ProClaim-eval's are those of
    analysis/errors.py (errors.proclaim.glide.<prompt>.accuracy)."""
    out = {"proclaim": {}, "test": {}, "validation": {}}
    for method in methods_of("signor"):
        if method.endswith("_abstract"):
            continue
        gold, papers, a = answers.proclaim(method)
        right = lambda ks, a=a: scoring.accuracy(gold, a, ks)  # noqa: E731
        out["proclaim"][method] = {"n": len(gold), "accuracy": right(list(gold)),
                                   "accuracy_ci": scoring.bootstrap(list(gold), papers, right)}
    for bench in BENCHMARK:
        out["test"][bench] = {m: {k: r["accept"][k] for k in ("n", "accuracy", "accuracy_ci")}
                              for m, r in test[bench]["glide"].items()}
        out["validation"][bench] = {m: {k: s[k] for k in ("n", "accuracy", "accuracy_ci")}
                                    for m, s in validation[bench].items()}
    return out


# ------------------------------------------------------------------------------------------------- unanswered

def reason(no_answer):
    """The kind of an unanswered statement, from its record: refused, output cap reached, no valid answer in the
    reply."""
    return re.sub(r"[:(].*", "", no_answer).strip()


def unanswered():
    """Per model, benchmark and prompt (Supplementary Fig. ed:unanswered): statements left unanswered, their share, how
    many were true, why; and how often a language model stated a verdict against its own probability (Methods)."""
    f = "unanswered"
    out = {}
    for bench in BENCHMARK:
        gold, _ = answers.labels(bench, "test")
        for model in ("glide",) + LANGUAGE_MODELS:
            for method in ["plain", answers.optimized(bench)]:
                if method not in tested(model, bench):
                    continue
                a = answers.answers(model, bench, method, "test")
                left = [k for k in gold if not scoring.answered(a[k])]
                reasons = Counter(reason(a[k]["no_answer"]) for k in left)
                against = sum(1 for k in gold if scoring.answered(a[k])
                              and (a[k]["label"] == scoring.SUPPORT) != (a[k]["p"] >= 0.5))
                prefix = key("models", bench, model, method)
                record(f"{prefix}.unanswered_share", len(left) / len(gold), "pct1", f, n=len(gold))
                record(f"{prefix}.unanswered_true", sum(gold[k] == scoring.SUPPORT for k in left), "int", f)
                for why, n in reasons.items():
                    record(f"{prefix}.unanswered.{why.replace(' ', '_')}", n, "int", f)
                if model in LANGUAGE_MODELS:
                    record(f"{prefix}.verdict_against_p", against, "int", f)
                out.setdefault(bench, {}).setdefault(model, {})[method] = {
                    "n": len(gold), "unanswered": len(left), "true": sum(gold[k] == scoring.SUPPORT for k in left),
                    "reasons": dict(reasons), "verdict_against_p": against}
    return out


def answered_only():
    """Claude Opus 5.5 and GLM-5.3 with the optimised prompt on the statements each answered, against the decision
    model on the same statements: accuracy, with its interval, and the Brier score with the interval of the difference
    (Supplementary Note r:models, "Statements left unanswered")."""
    f = "answered_only"
    out = {}
    for bench in BENCHMARK:
        gold, papers = answers.labels(bench, "test")
        method = answers.optimized(bench)
        base = answers.answers("glide", bench, method, "test")
        for model in ("claude-opus-5-5", "glm-5.3"):
            a = answers.answers(model, bench, method, "test")
            ids = [k for k in gold if scoring.answered(a[k])]
            diff = lambda ks: scoring.brier_of(gold, a, ks) - scoring.brier_of(gold, base, ks)
            accuracy = lambda ks, a=a: scoring.accuracy(gold, a, ks)
            row = {"n": len(ids), "accuracy": accuracy(ids), "accuracy_ci": scoring.bootstrap(ids, papers, accuracy),
                   "accuracy_decision_model": scoring.accuracy(gold, base, ids),
                   "brier": scoring.brier_of(gold, a, ids), "brier_decision_model": scoring.brier_of(gold, base, ids),
                   "brier_diff": diff(ids), "brier_diff_ci": scoring.bootstrap(ids, papers, diff)}
            prefix = key("models", bench, model, method)
            record(f"{prefix}.n_answered", row["n"], "int", f)
            record(f"{prefix}.accuracy_answered", row["accuracy"], "pct1", f, ci=row["accuracy_ci"], n=row["n"])
            record(f"{prefix}.accuracy_answered.glide_same_statements", row["accuracy_decision_model"], "pct1", f)
            record(f"{prefix}.brier_answered", row["brier"], "dec3", f, n=row["n"])
            record(f"{prefix}.brier_answered.glide_same_statements", row["brier_decision_model"], "dec3", f)
            record(f"{prefix}.brier_answered.diff_vs_glide", row["brier_diff"], "sdec3", f, ci=row["brier_diff_ci"])
            out.setdefault(bench, {})[model] = row
    return out


def claude_answered():
    """The four models with the optimised prompt on the test statements Claude Opus 5.5 answered, so that all four are
    compared on the same statements (Supplementary Fig. sf:answered; Supplementary Note r:models): each model's accuracy
    there, with its interval over these statements' papers, and the statements another language model left unanswered
    among them, which count as wrong."""
    f = "claude_answered"
    out = {}
    for bench in BENCHMARK:
        gold, papers = answers.labels(bench, "test")
        method = answers.optimized(bench)
        every = {m: answers.answers(m, bench, method, "test") for m in ("glide",) + LANGUAGE_MODELS}
        ids = [k for k in gold if scoring.answered(every["claude-opus-5-5"][k])]
        rows = {}
        for model, a in every.items():
            right = lambda ks, a=a: scoring.accuracy(gold, a, ks)  # noqa: E731
            rows[model] = {"accuracy": right(ids), "accuracy_ci": scoring.bootstrap(ids, papers, right),
                           "unanswered": sum(not scoring.answered(a[k]) for k in ids)}
            prefix = key("models", bench, model, method)
            record(f"{prefix}.accuracy_claude_answered", rows[model]["accuracy"], "pct1", f,
                   ci=rows[model]["accuracy_ci"], n=len(ids))
            if model in LANGUAGE_MODELS and model != "claude-opus-5-5":
                record(f"{prefix}.unanswered_claude_answered", rows[model]["unanswered"], "int", f)
        out[bench] = {"n": len(ids), "of": len(gold), "models": rows}
    return out


def refusals():
    """The statements Claude Opus 5.5 declined with the optimised prompt, sent a second time to record the refusal
    category (Supplementary Fig. ed:unanswered, caption): how many it declined again, in which category, and how many
    it answered."""
    f = "refusals"
    rows = [json.loads(line) for line in open(REFUSALS)]
    declined = {(b, k) for b in BENCHMARK for k, a in answers.answers(
        "claude-opus-5-5", b, answers.optimized(b), "test").items() if not scoring.answered(a)
        and reason(a["no_answer"]) == "refused"}
    assert {(r["benchmark"], r["claim_id"]) for r in rows} == declined, "re-sent statements and refusals differ"
    again = [r for r in rows if r["stop_reason"] == "refusal"]
    out = {"resent": len(rows), "declined_again": len(again),
           "categories": dict(Counter(r["refusal_category"] for r in again)),
           "answered": sum(r["stop_reason"] != "refusal" for r in rows)}
    prefix = "models.both.claude.optimized.resent"
    record(prefix, out["resent"], "int", f)
    record(f"{prefix}.declined_again", out["declined_again"], "int", f)
    for category, n in out["categories"].items():
        record(f"{prefix}.declined_{category}", n, "int", f)
    record(f"{prefix}.answered", out["answered"], "int", f)
    return out


def ties():
    """Decision-model test answers with a probability of exactly 0.5, which count as supported (Methods m:prompts)."""
    f = "ties"
    every = [a for b in BENCHMARK for m in methods_of(b) for a in answers.answers("glide", b, m, "test").values()]
    half = sum(a["p"] == 0.5 for a in every)
    assert all(a["label"] == scoring.SUPPORT for a in every if a["p"] == 0.5)
    record("models.both.glide.all.answers", len(every), "int", f)
    record("models.both.glide.all.p_half", half, "int", f)
    return {"answers": len(every), "p_half": half}


# ------------------------------------------------------------------------------------------------- main

def main():
    results = {"test": test_metrics(), "validation": validation_metrics(), "steps": steps(),
               "against_decision_model": against_decision_model(), "unanswered": unanswered(),
               "answered_only": answered_only(), "refusals": refusals(), "ties": ties()}
    results["spread"] = spread(results["test"])
    results["proclaim_models"] = proclaim_models()
    results["re_curations"] = re_curations(results["test"], results["proclaim_models"])
    results["step_accuracy"] = step_accuracy(results["test"], results["validation"])
    results["claude_answered"] = claude_answered()
    ledger.save("comparison", results)
    return [e for e in ledger.entries() if e["source"].startswith(SOURCE + ":")]


if __name__ == "__main__":
    for entry in main():
        print(entry["key"], entry["printed"] + (f" ({entry['printed_ci']})" if entry["printed_ci"] else ""))
