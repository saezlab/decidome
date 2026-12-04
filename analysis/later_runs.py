"""The two further runs on the test halves, each with the method it is compared with asked again in the same run:
connectomeDB2025's guideline prompt with a fix the self-improvement loop tested but did not keep, and SIGNOR's
optimised prompt on all available text.

Paper items: Supplementary Note r:steps (the tested fix 1.0 point less accurate than the guideline prompt on passages
asked again in the same run, -2.4 to 0.3; all available text against passages with the optimised prompt: 88.7% against
88.6% on the SIGNOR test half, a difference of -1.1 to 0.8); Fig. fig:two a (the hatched bar of the tested fix) and
fig:two b (SIGNOR: tokens read and the change in accuracy); Methods m:loop and m:evaluation.

The runs (prompts/methods.yaml, `later_methods`): on connectomeDB2025, `tested_fix`, the guideline prompt on MedCPT
passages with fix X2, the fix with the largest gain on the validation set among those the loop tested and did not keep;
on SIGNOR, `optimized_fulltext`, the optimised prompt on all available text (the title, the abstract and, where the
paper is open access, the full text and legends) in place of the MedCPT passages. Both ran on other GPUs than the test
runs (NVIDIA A100 against H200), so each asked the benchmark's optimised prompt again in the same run
(`guideline_passages_again`, `optimized_again`), and the comparison is with those answers.

Definitions: accuracy with its interval from the bootstrap over papers (verifier/scoring.py), statements in the order of
the test file; `diff`, the paired difference in accuracy of the run's two methods with its interval, the method the key
names minus the other (the tested fix minus the prompt asked again; the passages asked again minus all available text,
as Fig. fig:two b shows it); `verdicts_changed`, the verdicts of the prompt asked again that differ from its answers in
the test run. On SIGNOR, every number is also given on the true statements alone (qualifier `true`), its curated
relations without the synthetic false statements, as Fig. fig:two b shows them; for these,
`cost.signor.glide.<method>.input_tokens.true` is the mean number of tokens the decision model read per statement, as
its server counted them. The passages were sent as the same requests in both runs (their fingerprints are checked), so
their tokens are those of the test run.

Inputs: data/<benchmark>/test.jsonl; results/answers/glide/cdb/{tested_fix,guideline_passages_again,
guideline_passages}_test.jsonl; results/answers/glide/signor/{optimized_fulltext,optimized_again,optimized}_test.jsonl;
results/tokens/glide/signor/{optimized_fulltext,optimized}_test.jsonl.
Writes outputs/results/later_runs.json: `cdb` (the tested fix, Fig. fig:two a) and `signor` (all available text against
passages on all statements and on the true statements, Fig. fig:two b), each with the accuracy of the run's two methods
and of the optimised prompt in the test run.

    python -m analysis.later_runs
"""

from analysis import ledger
from verifier import answers, scoring

SOURCE = "analysis.later_runs"
RUNS = {  # benchmark: the further method, and the pair whose difference is reported (a minus b)
    "cdb": ("tested_fix", ("tested_fix", "guideline_passages_again")),
    "signor": ("optimized_fulltext", ("optimized_again", "optimized_fulltext"))}


def record(key, value, fmt, function, **kw):
    return ledger.record(key, value, fmt=fmt, source=f"{SOURCE}:{function}", **kw)


def methods(bench):
    """(the further method, the optimised prompt asked again in the same run, the optimised prompt
    in the test run)."""
    test = answers.optimized(bench)
    return RUNS[bench][0], f"{test}_again", test


def run(bench, ids=None):
    """One run on the statements `ids` of a test half (by default all, in file order): the accuracy of each method of
    the run and of the optimised prompt in the test run, with intervals; the run's paired difference with its interval
    and the statements right with only one of the two; the verdicts of the prompt asked again that differ from the test
    run."""
    gold, papers = answers.labels(bench, "test")
    ids = list(gold) if ids is None else ids
    later, again, test = methods(bench)
    got = {m: answers.answers("glide", bench, m, "test") for m in (later, again, test)}
    assert all(got[again][k]["input"] == got[test][k]["input"] for k in gold), f"{bench}: {again} sent other requests"
    out = {"n": len(ids), "papers": len({papers[k] for k in ids})}
    for m, res in got.items():
        accuracy = lambda ks, res=res: scoring.accuracy(gold, res, ks)
        out[m] = {"accuracy": accuracy(ids), "accuracy_ci": scoring.bootstrap(ids, papers, accuracy)}
    a, b = RUNS[bench][1]
    p = scoring.paired({k: gold[k] for k in ids}, got[a], got[b], papers)
    out["diff"] = {"a": a, "b": b, "value": p["accuracy_diff"], "ci": p["accuracy_diff_ci"],
                   "right_only_a": p["mcnemar"][0], "right_only_b": p["mcnemar"][1], "mcnemar_p": p["mcnemar"][2]}
    out["verdicts_changed"] = sum(got[again][k]["label"] != got[test][k]["label"] for k in ids)
    return out


def record_run(bench, r, function, qualifier=""):
    """Record a run's two accuracies with their counts, its difference and the verdicts changed."""
    q = f".{qualifier}" if qualifier else ""
    later, again, _ = methods(bench)
    for m in (later, again):
        record(f"steps.{bench}.glide.{m}.accuracy{q}", r[m]["accuracy"], "pct1", function, ci=r[m]["accuracy_ci"],
               n=r["n"])
        record(f"steps.{bench}.glide.{m}.n{q}", r["n"], "int", function)
    d = r["diff"]
    record(f"steps.{bench}.glide.{d['a']}.diff{q}", d["value"], "pts1", function, ci=d["ci"], n=r["n"])
    record(f"steps.{bench}.glide.{again}.verdicts_changed{q}", r["verdicts_changed"], "int", function)


def tested_fix():
    """connectomeDB2025: the guideline prompt on MedCPT passages with the tested fix, against the same prompt without
    it asked again in the same run (Fig. fig:two a, hatched bar)."""
    f = "tested_fix"
    r = run("cdb")
    record_run("cdb", r, f)
    return {"all": r}


def mean_tokens(bench, method, ids):
    """The mean number of input tokens the decision model read per statement of `ids` with a method on a test half."""
    t = answers.tokens("glide", bench, method)
    return sum(t[k]["input_tokens"] for k in ids) / len(ids)


def all_available_text():
    """SIGNOR: the optimised prompt on MedCPT passages, asked again in the same run, against the same prompt on all
    available text, on the test half and on its true statements (Fig. fig:two b), with the tokens read per
    statement."""
    f = "all_available_text"
    gold, _ = answers.labels("signor", "test")
    later, _, test = methods("signor")
    out = {}
    for part, ids in (("all", list(gold)), ("true", [k for k in gold if gold[k] == scoring.SUPPORT])):
        out[part] = run("signor", ids) | {"input_tokens": {m: mean_tokens("signor", m, ids) for m in (later, test)}}
    record_run("signor", out["all"], f)
    record_run("signor", out["true"], f, "true")
    for m, tokens in out["true"]["input_tokens"].items():
        record(f"cost.signor.glide.{m}.input_tokens.true", tokens, "int", f, n=out["true"]["n"])
    return out


def main():
    results = {"cdb": tested_fix(), "signor": all_available_text()}
    ledger.save("later_runs", results)
    return [e for e in ledger.entries() if e["source"].startswith(SOURCE + ":")]


if __name__ == "__main__":
    for entry in main():
        print(entry["key"], entry["printed"] + (f" ({entry['printed_ci']})" if entry["printed_ci"] else ""))
