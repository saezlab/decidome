"""Does batching change the decision model's answers? GLiDE's batched training answers (the paper's) against the same
requests scored again with one request per batch.

Paper items: Methods m:model (the training halves scored again one request at a time: 73% of the 7,904 probabilities
unchanged, none changed by more than 0.07; 18 verdicts changed (0.2%), all within 0.07 of the threshold; no prompt's
accuracy moved by more than 0.2 points; 500 repeated requests sent one at a time, identical).

The check ran every method of both benchmarks on the training halves (folds 1-5) against a GLiDE server that never
batches (one request at a time, one client, no request cache), then sent 500 of these requests again, drawn at random
(seed 0), to see whether one-at-a-time answers repeat exactly (serving/jobs/batching_check.sh). A verdict is SUPPORT
when P >= 0.5. The batched probabilities in the per-statement table are checked against the shipped training answers,
and each repeated request against the statement it was built from (its `input` fingerprint).

Inputs: results/batching/one_request_per_batch.tsv (per statement: benchmark, method, statement id, paper, gold label,
P batched and with one request per batch, both verdicts), results/batching/repeat_500.jsonl (the repeated requests and,
last, the server's request counters), results/answers/glide/<benchmark>/<method>_train.jsonl, data/<benchmark>/train.jsonl.
Writes outputs/results/batching.json.

    python -m analysis.batching
"""

import csv
import json

from analysis import ledger
from analysis.comparison import BENCHMARK, methods_of
from verifier import answers, paths, scoring

SOURCE = "analysis.batching"
FOLDER = paths.RESULTS / "batching"
SMALL = 0.02  # "changed by at most 0.02"
BOUND = 0.07  # "none by more than 0.07", and "within 0.07 of the threshold"
THRESHOLD = 0.5


def record(key, value, fmt, function, **kw):
    return ledger.record(key, value, fmt=fmt, source=f"{SOURCE}:{function}", **kw)


def table():
    """{(benchmark, method): {statement id: row}} of the per-statement table, checked against the shipped answers and
    labels."""
    rows = {}
    for r in csv.DictReader(open(FOLDER / "one_request_per_batch.tsv"), delimiter="\t"):
        r |= {"p_batched": float(r["p_batched"]), "p_unbatched": float(r["p_unbatched"])}
        rows.setdefault((r["benchmark"], r["method"]), {})[r["statement_id"]] = r
    for bench in BENCHMARK:
        gold, papers = answers.labels(bench, "train")
        for method in methods_of(bench):
            if method.endswith("_abstract"):
                continue
            shipped = answers.answers("glide", bench, method, "train")
            part = rows[bench, method]
            assert list(part) == list(gold), f"{bench} {method}: statements differ from the training half"
            for k, r in part.items():
                assert r["label"] == gold[k] and r["paper_id"] == papers[k]
                assert r["p_batched"] == shipped[k]["p"] and r["verdict_batched"] == shipped[k]["label"]
                for side in ("batched", "unbatched"):
                    assert r[f"verdict_{side}"] == (scoring.SUPPORT if r[f"p_{side}"] >= THRESHOLD else scoring.REFUTE)
    assert len(rows) == sum(1 for b in BENCHMARK for m in methods_of(b) if not m.endswith("_abstract"))
    return rows


def as_answers(part, side):
    return {k: {"label": r[f"verdict_{side}"], "p": r[f"p_{side}"]} for k, r in part.items()}


def compare(rows):
    """Per method and over all methods: probabilities unchanged, changed by at most SMALL, the largest change; verdicts
    changed and how far their probabilities were from the threshold; accuracy batched and unbatched, paired."""
    f = "compare"
    per_method = {}
    for (bench, method), part in rows.items():
        gold, papers = answers.labels(bench, "train")
        p = scoring.paired(gold, as_answers(part, "unbatched"), as_answers(part, "batched"), papers)
        diffs = [abs(r["p_unbatched"] - r["p_batched"]) for r in part.values()]
        flips = [r for r in part.values() if r["verdict_batched"] != r["verdict_unbatched"]]
        per_method[f"{bench}/{method}"] = {
            "n": len(part), "unchanged": sum(d == 0 for d in diffs), "max_abs_diff": max(diffs),
            "verdicts_changed": len(flips), "accuracy_batched": p["accuracy_b"], "accuracy_unbatched": p["accuracy_a"],
            "accuracy_diff": p["accuracy_diff"], "accuracy_diff_ci": p["accuracy_diff_ci"]}
    every = [r for part in rows.values() for r in part.values()]
    diffs = [abs(r["p_unbatched"] - r["p_batched"]) for r in every]
    flips = [r for r in every if r["verdict_batched"] != r["verdict_unbatched"]]
    distance = max(max(abs(r["p_batched"] - THRESHOLD), abs(r["p_unbatched"] - THRESHOLD)) for r in flips)
    moved = max(abs(m["accuracy_diff"]) for m in per_method.values())
    assert max(diffs) <= BOUND and distance <= BOUND
    out = {"probabilities": len(every), "unchanged": sum(d == 0 for d in diffs) / len(every),
           "within_small": sum(d <= SMALL for d in diffs) / len(every), "max_abs_diff": max(diffs),
           "verdicts_changed": len(flips), "verdicts_changed_share": len(flips) / len(every),
           "flip_max_distance": distance, "max_accuracy_moved": moved, "per_method": per_method}
    prefix = "batching.both.glide.all"
    record(f"{prefix}.probabilities", len(every), "int", f)
    record(f"{prefix}.unchanged", out["unchanged"], "pct0", f, n=len(every))
    record(f"{prefix}.within_small", out["within_small"], "pct0", f)
    record(f"{prefix}.small", SMALL, "dec2", f)
    record(f"{prefix}.max_abs_diff", out["max_abs_diff"], "dec2", f)
    record(f"{prefix}.bound", BOUND, "dec2", f)
    record(f"{prefix}.verdicts_changed", len(flips), "int", f)
    record(f"{prefix}.verdicts_changed.share", out["verdicts_changed_share"], "pct1", f)
    record(f"{prefix}.verdicts_changed.max_distance", distance, "dec2", f)
    record(f"{prefix}.max_accuracy_moved", moved, "pts1", f)
    return out


def repeat(rows):
    """The 500 requests sent again, one at a time and uncached: how many returned exactly the probability of their
    first one-at-a-time answer."""
    f = "repeat"
    lines = [json.loads(line) for line in open(FOLDER / "repeat_500.jsonl")]
    meta, lines = lines[-1], lines[:-1]
    inputs = {(b, m): {k: a["input"] for k, a in answers.answers("glide", b, m, "train").items()}
              for b, m in rows}
    identical = 0
    for r in lines:
        assert r["input"] == inputs[r["benchmark"], r["method"]][r["claim_id"]], r
        identical += r["p"] == rows[r["benchmark"], r["method"]][r["claim_id"]]["p_unbatched"]
    sent = meta["server_after"]["requests"] - meta["server_before"]["requests"]
    assert meta["max_batch"] == 1 and sent == len(lines) == meta["sample"]
    record("batching.both.glide.all.repeated", len(lines), "int", f)
    record("batching.both.glide.all.repeated.identical", identical, "int", f)
    return {"requests": len(lines), "identical": identical, "server_requests": sent, "seed": meta["seed"]}


def main():
    rows = table()
    results = {"compare": compare(rows), "repeat": repeat(rows)}
    ledger.save("batching", results)
    return [e for e in ledger.entries() if e["source"].startswith(SOURCE + ":")]


if __name__ == "__main__":
    for entry in main():
        print(entry["key"], entry["printed"] + (f" ({entry['printed_ci']})" if entry["printed_ci"] else ""))
