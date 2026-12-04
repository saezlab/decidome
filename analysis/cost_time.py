"""Cost, time and capacity: the tokens of each test request priced at list prices, the controlled latency and
throughput runs, and the ratios and estimates the text derives from them.

Paper items: the abstract (17 to 31 times faster at 87 to 469 times lower cost); the main text and Fig. fig:one a,b
(US$78 against US$6,722; 0.22 s against 3.7 s); Supplementary Note r:models (up to US$36,327 and 6.9 s for the
language models, 87 to 469 and 17 to 31 times as much; under Cost, the cost per benchmark, and of GLM-5.3's second run
its 119 replies at the output limit, its accuracy (87.2% and 82.4%), and the 54% and 39% of its cost that are the
replies at the limit and the reasoning of the answered replies; under Capacity, 13,300 statements per hour, within 5%
of the inverse of the mean time, a million in about three days) and r:steps
(US$190 to US$76; about 13,600 against 5,000 statements per hour, with the guideline prompt on passages and on the
full text); the Supplementary Discussion sd:discussion (about 350,000 OmniPath checks for about US$27 in about a day);
Fig. fig:two b (tokens read per statement); Supplementary Table st:tokens; Methods m:costtime (the list prices of 10
November 2026, US$0.04 per million tokens for the decision model; with the plain question, US$9,900 and US$29,192 for
GPT-6.1 sol and Claude Opus 5.5 over both test halves, against US$6,722 and US$23,350; 100 statements per benchmark
timed, 16 requests in flight for 10 minutes).

Cost (Methods m:cost): each test request's tokens times the model's list price per million tokens, without discounts,
so the mean over statements is US$ per million statements, with an interval from a bootstrap over papers, per test
half and both together (SIGNOR then connectomeDB2025). The tokens are those the runs recorded (results/tokens/).
Where a run recorded none, they are estimated: a statement left unanswered takes the input tokens its record states,
else, for a request Claude Opus 5.5 refused with the optimised prompt, those counted when the same request was sent once
more (REFUSALS), else its request's characters at the run's characters per input token, and as output tokens those its
record states,
else the output limit for a reply that reached it, none for a refusal, and the run's median for a reply without a
valid answer. The server of GLM-5.3's test runs left its reasoning out of the output tokens, so GLM-5.3's tokens come
from its second run on both test halves (TOKENS_FROM: glm-5.3-ebi, the same model, prompt and settings on a server
that counts the reasoning in the output tokens and states the tokens of every reply); its verdicts stay those of the
scored run. Every token of that run is the server's own count: the analysis stops if a reply lacks them
(SERVER_COUNTED). A refusal is billed for its input; the cost with refusals free is also given.

Time (Methods m:time): a statement's time is its median over three repeats, one request at a time; a setting's time
is the median over statements (in the order of their sorted ids) with an interval from a bootstrap over papers, per
benchmark and both together. Capacity: statements answered per hour with 16 requests in flight over a 10-minute
window, the median over repeats, both benchmarks pooled over the repeats that ran on both.

Inputs: results/tokens/<model>/<benchmark>/<method>_test.jsonl, results/answers/<model>/<benchmark>/<method>_test.jsonl
(the `no_answer` records; for GLM-5.3, both of results/*/glm-5.3-ebi/),
results/answers/claude-opus-5-5/refusal_categories.jsonl, results/timing/<model>/,
data/<benchmark>/test.jsonl, data/omnipath/summary.json (level b: written by build/omnipath.py).
Writes outputs/results/cost_time.json (read by analysis/tables.py and by figures/cost_accuracy.py and
the two display items).

    python -m analysis.cost_time
"""

import json
import re
import statistics

from analysis import ledger
from analysis.comparison import MODEL, REFUSALS, prompt_word
from verifier import answers, language_models, paths, scoring

SOURCE = "analysis.cost_time"
# list prices, US$ per million tokens, on PRICES_DATE (Methods m:cost); reasoning is billed as output
PRICES_DATE = "2026-11-10"
PRICES = {"glide": {"input": 0.04, "output": 0.0, "source": "https://docs.fastino.ai/pricing"},
          "claude-opus-5-5": {"input": 4.00, "output": 20.00,
                              "source": "https://platform.claude.com/docs/en/about-claude/pricing"},
          "gpt-6.1-sol": {"input": 2.00, "output": 10.00, "source": "https://developers.openai.com/api/docs/pricing"},
          "glm-5.3": {"input": 1.40, "output": 4.40, "source": "https://docs.z.ai/guides/overview/pricing"}}
OUTPUT_LIMIT = language_models.MAX_OUTPUT_TOKENS  # output tokens of a language model's reply (Methods m:models)
# the run whose tokens price a model, where it is not the scored run: GLM-5.3's second run on the test halves, on a
# server that counts its reasoning (results/answers/glm-5.3-ebi/, results/tokens/glm-5.3-ebi/)
TOKENS_FROM = {"glm-5.3": "glm-5.3-ebi"}
SERVER_COUNTED = ("glm-5.3-ebi",)  # every token from the server's own counts: nothing converted or estimated
RUNS = {"glide": {"signor": ["plain", "guideline", "guideline_passages", "optimized"],
                  "cdb": ["plain", "guideline", "guideline_passages"]},
        "claude-opus-5-5": {"signor": ["plain", "optimized"], "cdb": ["plain", "guideline_passages"]},
        "gpt-6.1-sol": {"signor": ["plain", "optimized"], "cdb": ["plain", "guideline_passages"]},
        "glm-5.3": {"signor": ["optimized"], "cdb": ["guideline_passages"]}}
POOLED = {"plain": {"signor": "plain", "cdb": "plain"}, "guideline": {"signor": "guideline", "cdb": "guideline"},
          "guideline_passages": {"signor": "guideline_passages", "cdb": "guideline_passages"},
          "optimized": {"signor": "optimized", "cdb": "guideline_passages"}}  # both test halves together
MILLION = 1_000_000


def record(key, value, fmt, function, **kw):
    return ledger.record(key, value, fmt=fmt, source=f"{SOURCE}:{function}", **kw)


# ------------------------------------------------------------------------------------------------- cost

def check_server_counted(run, bench, method, lines, res):
    """For a run whose server counts every token: each answered request states its reasoning tokens within its output
    tokens, and each unanswered one states its input and output tokens in its record; otherwise stop."""
    if run not in SERVER_COUNTED:
        return
    bad = [k for k, x in lines.items() if x["answered"] and not (
        x.get("reasoning_tokens") is not None and x["output_tokens"] >= x["reasoning_tokens"]
        and (x["reasoning_tokens"] > 0 or not x["reasoning_chars"]))]
    bad += [k for k, x in lines.items() if not x["answered"] and not (
        re.search(r"\d+ input tokens", res[k].get("no_answer") or "")
        and re.search(r"\d+ output tokens", res[k].get("no_answer") or ""))]
    if bad:
        raise SystemExit(f"{run} {bench} {method}: {len(bad)} requests without the server's token counts, "
                         f"e.g. {bad[:3]}")


def unanswered_tokens(no_answer, input_estimate, median_output):
    """(input tokens, output tokens, refused) of a request left unanswered, from its record: the counts it states,
    else estimates."""
    stated_in = re.search(r"(\d+) input tokens", no_answer)
    stated_out = re.search(r"(\d+) output tokens", no_answer)
    t_in = int(stated_in.group(1)) if stated_in else input_estimate
    if no_answer.startswith("output cap reached"):
        return t_in, (int(stated_out.group(1)) if stated_out else 0) or OUTPUT_LIMIT, False
    if no_answer.startswith("refused"):
        return t_in, int(stated_out.group(1)) if stated_out else 0, True
    return t_in, int(stated_out.group(1)) if stated_out else median_output, False


def resent_input_tokens(run, bench, method):
    """{statement id: input tokens} of the requests a run refused, as counted when the same requests were sent once
    more (REFUSALS: Claude Opus 5.5's refusals with the optimised prompt); empty for every other run."""
    if run != "claude-opus-5-5":
        return {}
    rows = (json.loads(line) for line in open(REFUSALS))
    return {r["claim_id"]: r["input_tokens"] for r in rows if (r["benchmark"], r["method"]) == (bench, method)}


def run_cost(model, bench, method):
    """Per statement of the test run that prices a model (TOKENS_FROM, else its own), in file order: input and output
    tokens, cost (US$ per million statements), the cost if refusals were free, whether it was answered, refused or
    stopped at the output limit, the cost of the reasoning the server counted, and whether the verdict was right."""
    run = TOKENS_FROM.get(model, model)
    lines = answers.tokens(run, bench, method)
    res = answers.answers(run, bench, method, "test")
    check_server_counted(run, bench, method, lines, res)
    gold, _ = answers.labels(bench, "test")
    answered = [x for x in lines.values() if x["answered"]]
    chars_per_input = sum(x["request_chars"] for x in answered) / sum(x["input_tokens"] for x in answered)
    outs = sorted(x["output_tokens"] for x in answered)
    median_out = outs[len(outs) // 2]
    price = PRICES[model]
    resent = resent_input_tokens(run, bench, method)
    part = {k: {} for k in ("in", "out", "cost", "free", "reasoning_cost", "answered", "refused", "capped", "right")}
    for k, x in lines.items():
        refused = False
        if x["answered"]:
            t_in, t_out = x["input_tokens"], x["output_tokens"]
            reasoning = x.get("reasoning_tokens") or 0  # within the output tokens; counted by the server, where it does
        else:
            estimate = resent.get(k, x["request_chars"] / chars_per_input)
            t_in, t_out, refused = unanswered_tokens(res[k]["no_answer"], estimate, median_out)
            reasoning = 0
        usd = t_in * price["input"] + t_out * price["output"]
        part["in"][k], part["out"][k], part["cost"][k] = t_in, t_out, usd
        part["free"][k] = 0 if refused else usd
        part["reasoning_cost"][k] = reasoning * price["output"]
        part["answered"][k], part["refused"][k] = x["answered"], refused
        part["capped"][k] = not x["answered"] and res[k]["no_answer"].startswith("output cap reached")
        part["right"][k] = scoring.is_right(res[k], gold[k])
    return part, {k: x["paper"] for k, x in lines.items()}


def describe(part, papers):
    """Means per statement, the cost with its interval over papers, and the counts."""
    ids = list(part["cost"])
    mean = lambda d: (lambda ks: sum(d[k] for k in ks) / len(ks))
    out = {"statements": len(ids), "unanswered": sum(not v for v in part["answered"].values()),
           "refused": sum(part["refused"].values()), "capped": sum(part["capped"].values()),
           "input_tokens": mean(part["in"])(ids), "output_tokens": mean(part["out"])(ids), "usd": mean(part["cost"])(ids),
           "usd_ci": scoring.bootstrap(ids, papers, mean(part["cost"])), "usd_if_refusals_free": mean(part["free"])(ids),
           "accuracy": mean(part["right"])(ids)}
    capped = [k for k in ids if part["capped"][k]]
    out["share_capped"] = sum(part["cost"][k] for k in capped) / sum(part["cost"].values())
    out["share_reasoning_answered"] = sum(part["reasoning_cost"].values()) / sum(part["cost"].values())
    return out


def costs():
    """The cost of every test run whose cost the paper reports, per test half and both together. A model priced by
    another run than its scored one (TOKENS_FROM) is reported under its own name, with that run's replies at the
    output limit, the shares of its cost and its accuracy (the Note on cost's check against the scored run)."""
    f = "costs"
    record("dates.prices", PRICES_DATE, "date", f)
    for model, price in PRICES.items():
        record(f"cost.price.{MODEL[model]}.input", price["input"], "dec2", f)
        record(f"cost.price.{MODEL[model]}.output", price["output"], "dec2", f)
    out = {"prices": PRICES, "tokens_from": TOKENS_FROM, "runs": {}}
    for model, plan in RUNS.items():
        parts = {}
        for bench, ms in plan.items():
            for method in ms:
                part, papers = run_cost(model, bench, method)
                parts[bench, method] = (part, papers)
                out["runs"].setdefault(model, {}).setdefault(bench, {})[method] = describe(part, papers)
        for pooled, by_bench in POOLED.items():
            if any((b, m) not in parts for b, m in by_bench.items()):
                continue
            merged = {key: {f"{b}:{k}": v for b, m in by_bench.items() for k, v in parts[b, m][0][key].items()}
                      for key in parts["signor", by_bench["signor"]][0]}
            papers = {f"{b}:{k}": f"{b}:{v}" for b, m in by_bench.items() for k, v in parts[b, m][1].items()}
            out["runs"][model].setdefault("both", {})[pooled] = describe(merged, papers)
        for scope, by_method in out["runs"][model].items():
            for method, d in by_method.items():
                word = method if scope == "both" else prompt_word(scope, method)
                prefix = f"cost.{scope}.{MODEL[model]}.{word}"
                record(f"{prefix}.usd_per_million", d["usd"], "usd_k", f, ci=d["usd_ci"], n=d["statements"])
                record(f"{prefix}.input_tokens", d["input_tokens"], "int", f)
                record(f"{prefix}.output_tokens", d["output_tokens"], "int", f)
                record(f"{prefix}.statements", d["statements"], "int", f)
                record(f"{prefix}.unanswered", d["unanswered"], "int", f)
                record(f"{prefix}.refused", d["refused"], "int", f)
                if d["refused"]:
                    record(f"{prefix}.usd_if_refusals_free", d["usd_if_refusals_free"], "usd_k", f)
                if model not in TOKENS_FROM:
                    continue
                if scope == "both":
                    record(f"{prefix}.capped_replies", d["capped"], "int", f)
                    record(f"{prefix}.share_capped_replies", d["share_capped"], "pct0", f)
                    record(f"{prefix}.share_reasoning_answered", d["share_reasoning_answered"], "pct0", f)
                else:
                    record(f"{prefix}.second_run_accuracy", d["accuracy"], "pct1", f, n=d["statements"])
    return out


# ------------------------------------------------------------------------------------------------- time

def latency():
    """Seconds per statement, one request at a time, per setting and both benchmarks together."""
    f = "latency"
    out = []
    for model in RUNS:
        rows, _ = answers.timing(model)
        groups = {}
        for r in rows:
            groups.setdefault((r["benchmark"], r["method"]), []).append(r)
        for pooled, by_bench in POOLED.items():
            if all((b, m) in groups for b, m in by_bench.items()):
                groups["both", pooled] = [r for b, m in by_bench.items() for r in groups[b, m]]
        for (scope, method), rs in sorted(groups.items()):
            per = {}
            for r in rs:
                per.setdefault(f"{r['benchmark']}:{r['claim_id']}", []).append(r["s"])
            stmt = {k: statistics.median(v) for k, v in per.items()}
            papers = {f"{r['benchmark']}:{r['claim_id']}": f"{r['benchmark']}:{r['paper']}" for r in rs}
            ids = sorted(stmt)
            median = lambda ks: statistics.median(stmt[k] for k in ks)
            clean = [r["s"] for r in rs if r.get("attempts", 1) == 1]  # requests that needed no retry
            d = {"model": model, "benchmark": scope, "method": method, "statements": len(ids),
                 "repeats": sorted({r["repeat"] for r in rs}), "median_s": median(ids),
                 "median_s_ci": scoring.bootstrap(ids, papers, median), "mean_s": statistics.mean(stmt.values()),
                 "capped": sum(r["capped"] for r in rs), "failed": sum(r.get("failed", False) for r in rs),
                 "retried": len(rs) - len(clean), "median_s_without_retried": statistics.median(clean)}
            out.append(d)
            prefix = f"time.{scope}.{MODEL[model]}.{method}"
            record(f"{prefix}.median_s", d["median_s"], "s2", f, ci=d["median_s_ci"], n=len(ids))
            record(f"{prefix}.mean_s", d["mean_s"], "s2", f)
            record(f"{prefix}.statements", len(ids), "int", f)
            record(f"{prefix}.median_s_without_retried", d["median_s_without_retried"], "s2", f)
            for k in ("capped", "failed", "retried"):
                record(f"{prefix}.{k}", d[k], "int", f)
    return out


def in_flight(window):
    """The median number of requests in flight, every half second from 10 s to the last request sent."""
    rows = window["rows"]
    last = max(r["sent_s"] for r in rows)
    grid = [t / 2 for t in range(20, int(2 * last))] or [last]
    return statistics.median(sum(r["sent_s"] <= t < r["done_s"] for r in rows) for t in grid)


def throughput():
    """Statements answered per hour with 16 requests in flight over a 10-minute window: the median over repeats and
    its range, per setting and both benchmarks pooled."""
    f = "throughput"
    out = []
    for model in RUNS:
        groups = {}
        for w in answers.timing(model)[1]:
            m = w["meta"]
            groups.setdefault((m["benchmark"], m["method"]), []).append(m | {"in_flight": in_flight(w)})
        for pooled, by_bench in POOLED.items():
            if all((b, m) in groups for b, m in by_bench.items()):
                common = set.intersection(*({p["repeat"] for p in groups[b, m]} for b, m in by_bench.items()))
                if common:
                    groups["both", pooled] = [p for b, m in by_bench.items() for p in groups[b, m]
                                              if p["repeat"] in common]
        for (scope, method), ps in sorted(groups.items()):
            by_repeat = {}
            for p in ps:
                n, t = by_repeat.get(p["repeat"], (0, 0))
                by_repeat[p["repeat"]] = (n + p["counted"], t + p["elapsed_s"])
            rates = sorted(3600 * n / t for n, t in by_repeat.values())
            d = {"model": model, "benchmark": scope, "method": method, "repeats": sorted(by_repeat),
                 "per_hour": statistics.median(rates), "per_hour_range": [rates[0], rates[-1]],
                 "workers": sorted({p["settings"]["workers"] for p in ps}),
                 "minutes": sorted({p["settings"]["minutes"] for p in ps}),
                 "retried": sum(p["retried"] for p in ps), "capped": sum(p["capped"] for p in ps),
                 "failed": sum(p.get("failed", 0) for p in ps), "in_flight_median": min(p["in_flight"] for p in ps)}
            out.append(d)
            prefix = f"time.{scope}.{MODEL[model]}.{method}.throughput"
            record(f"{prefix}.per_hour", d["per_hour"], "int", f)
            record(f"{prefix}.per_hour_range", d["per_hour_range"], "int", f)
            record(f"{prefix}.in_flight_median", d["in_flight_median"], "int", f)
            for k in ("retried", "capped", "failed"):
                record(f"{prefix}.{k}", d[k], "int", f)
            record(f"{prefix}.workers", d["workers"][0], "int", f)
            record(f"{prefix}.minutes", d["minutes"][0], "int", f)
    return out


# ------------------------------------------------------------------------------------------------- ratios

def ratios(cost, times, rates):
    """The comparisons the text and the figures draw from cost and time, both test halves together, optimised prompt:
    each language model's multiple of the decision model's cost and time, the decision model's cost as a share of the
    cheapest, the capacity against the inverse of the mean time, the capacity gained by the passages, a million
    statements in days, and the OmniPath-scale estimate of the Supplementary Discussion sd:discussion."""
    f = "ratios"
    usd = {m: cost["runs"][m]["both"]["optimized"]["usd"] for m in RUNS}
    seconds = {d["model"]: d for d in times if d["benchmark"] == "both" and d["method"] == "optimized"}
    per_hour = {(d["model"], d["method"]): d["per_hour"] for d in rates if d["benchmark"] == "both"}
    out = {"cost_multiple": {}, "time_multiple": {}}
    for model in RUNS:
        if model == "glide":
            continue
        out["cost_multiple"][model] = usd[model] / usd["glide"]
        out["time_multiple"][model] = seconds[model]["median_s"] / seconds["glide"]["median_s"]
        record(f"cost.both.{MODEL[model]}.optimized.multiple_of_glide", out["cost_multiple"][model], "times0", f)
        record(f"time.both.{MODEL[model]}.optimized.multiple_of_glide", out["time_multiple"][model], "times0", f)
    cheapest = min(usd[m] for m in RUNS if m != "glide")
    out["share_of_cheapest"] = usd["glide"] / cheapest
    record("cost.both.glide.optimized.share_of_cheapest", out["share_of_cheapest"], "pct1", f)
    capacity = per_hour["glide", "optimized"]
    out["capacity_over_inverse_mean"] = capacity / (3600 / seconds["glide"]["mean_s"])
    record("time.both.glide.optimized.capacity_over_inverse_mean", out["capacity_over_inverse_mean"], "pct0", f)
    out["passages_capacity_multiple"] = per_hour["glide", "guideline_passages"] / per_hour["glide", "guideline"]
    record("time.both.glide.passages.capacity_multiple", out["passages_capacity_multiple"], "s2", f)
    out["million_days"] = MILLION / capacity / 24
    record("time.both.glide.optimized.million_statements_days", out["million_days"], "s2", f)
    omnipath = json.load(open(paths.DATA / "omnipath" / "summary.json"))
    checks = omnipath["curated_references"]
    out["omnipath"] = {"checks": checks, "usd": checks * usd["glide"] / MILLION, "days": checks / capacity / 24}
    record("cost.omnipath.glide.optimized.usd", out["omnipath"]["usd"], "usd0", f, level="b",
           inputs=["data/omnipath/summary.json"])
    record("time.omnipath.glide.optimized.days", out["omnipath"]["days"], "s2", f, level="b",
           inputs=["data/omnipath/summary.json"])
    return out


def main():
    cost = costs()
    times, rates = latency(), throughput()
    results = {"cost": cost, "latency": times, "throughput": rates, "ratios": ratios(cost, times, rates)}
    ledger.save("cost_time", results)
    return [e for e in ledger.entries() if e["source"].startswith(SOURCE + ":")]


if __name__ == "__main__":
    for entry in main():
        print(entry["key"], entry["printed"] + (f" ({entry['printed_ci']})" if entry["printed_ci"] else ""))
