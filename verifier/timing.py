"""Latency and throughput of the verifiers, without the request cache (level c; the times of the paper's Fig. 1b).

The times recorded by the test runs cannot be compared between models (GLiDE's include queueing over three servers;
a gateway's include unknown load), so every model answers the same statements under the same conditions:

- Sample: N statements per benchmark (100 in the paper) drawn once with seed 0 from the test half, in file order, the
  same for every model and method, plus W warm-up statements (3) that are not counted (`sample`). No label is read and
  no answer kept: only times and token counts.
- Requests: built by the method exactly as in the test runs, sent to the model directly, never through the request
  cache; one at a time, the next sent when the previous one returned (`run`). The sample goes in a random order per
  repeat (seed = the repeat's number).
- A reply that reaches the output cap is timed like any other: it is what that statement costs.
- Attempts: the transports retry failed connections and rate limits after waits of seconds; each request records its
  attempts (HTTP calls, and the retries the Anthropic SDK logs), so the summary can also leave out retried requests.
- Throughput (`throughput`): W warm-up requests, then 16 requests kept in flight (--workers) for 10 minutes
  (--minutes), drawing from the whole test half in a random order (seed 1000 + repeat); a statement counts if its reply
  arrived within the window. On one GLiDE server, which answers one request at a time, this is statements per GPU-hour.
- Repeats: each setting is run again at other times of day (--repeat 1, 2, 3); `analysis/cost_time.py` takes a
  statement's median over repeats and a setting's median over statements, with the paper bootstrap over papers.

    python -m verifier.timing sample [N] [W]
    python -m verifier.timing run glide --repeat 1 --hardware "1x NVIDIA H200, GLiDE server, batch 16"
    python -m verifier.timing throughput <model> --repeat 1 --hardware "..." [--workers 16 --minutes 10]

The hardware text is the user's own description, recorded with each time. A run appends to
work/timing/<model>/<benchmark>_<method>_r<repeat>.jsonl and skips statements already there, so an interrupted run
resumes; a throughput pass writes work/timing/<model>/throughput_<benchmark>_<method>_r<repeat>.json once.
"""

import argparse
import datetime
import json
import logging
import random
import sys
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from verifier import methods as M, models, paths, statements
from verifier.language_models import NoAnswer

OUT = paths.WORK / "timing"
SHIPPED_SAMPLE = paths.RESULTS / "timing" / "sample.json"
LANGUAGE = {"signor": ["optimized"], "cdb": ["guideline_passages"]}  # a language model answers the optimised prompt
SETTINGS = {"glide": {"signor": ["plain", "guideline", "guideline_passages", "optimized"],
                      "cdb": ["plain", "guideline", "guideline_passages"]},
            "glm-5.3": LANGUAGE, "claude-opus-5-5": LANGUAGE, "gpt-6.1-sol": LANGUAGE}

_local = threading.local()
_urlopen = urllib.request.urlopen


def _counting_urlopen(*args, **kwargs):
    """urllib's urlopen, counting the HTTP calls of the current thread (each attempt of a request is one)."""
    _local.calls = getattr(_local, "calls", 0) + 1
    return _urlopen(*args, **kwargs)


class _SdkRetries(logging.Handler):
    """Counts the retries the Anthropic SDK logs for the current thread."""

    def emit(self, record):
        if record.getMessage().startswith("Retrying request"):
            _local.retries = getattr(_local, "retries", 0) + 1


def count_attempts():
    urllib.request.urlopen = _counting_urlopen
    log = logging.getLogger("anthropic._base_client")
    log.setLevel(logging.INFO)
    log.propagate = False
    log.addHandler(_SdkRetries())


def test_statements(bench, texts):
    return statements.load(bench, "test", texts / bench)


def cmd_sample(n=100, warmup=3, texts=paths.WORK / "texts"):
    """Draw the sample (seed 0) from the test half's ids in file order; it must equal the shipped one when there is one."""
    sample = {}
    for bench in statements.BENCHMARKS:
        ids = [s["claim_id"] for s in test_statements(bench, texts)]
        picked = random.Random(0).sample(ids, n + warmup)
        sample[bench] = {"statements": picked[:n], "warmup": picked[n:]}
    if SHIPPED_SAMPLE.exists() and json.load(open(SHIPPED_SAMPLE)) != sample:
        sys.exit(f"the sample differs from {SHIPPED_SAMPLE}")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "sample.json").write_text(json.dumps(sample, indent=1) + "\n")
    print(f"{n} statements and {warmup} warm-up per benchmark -> {OUT / 'sample.json'}")


class Timer:
    """Times each request sent to the model and counts its attempts; the method's answer is passed on and not kept."""

    def __init__(self, decide, fit=None):
        self.decide, self.last, self.fit = decide, None, fit

    def __call__(self, state, questions, tries=5):
        _local.calls = _local.retries = 0
        start = time.perf_counter()
        # a request that fails (an empty reply, the connection's retries used up) is sent again, as a run asks it again;
        # the time covers every attempt. After `tries` the statement is recorded as failed.
        for attempt in range(tries):
            try:
                response = self.decide(state, questions)
                break
            except NoAnswer as error:
                self.last = {"s": time.perf_counter() - start, "capped": True, "note": str(error)[:200],
                             "attempts": max(_local.calls, attempt + 1) + _local.retries}
                raise
            except Exception as error:
                note = f"{type(error).__name__}: {error}"[:200]
                if attempt == tries - 1:
                    self.last = {"s": time.perf_counter() - start, "capped": False, "failed": True, "note": note,
                                 "attempts": max(_local.calls, attempt + 1) + _local.retries}
                    raise
                print(f"retrying after {note}", flush=True)
                time.sleep(5 * 2 ** attempt)
        usage = response.get("usage", {})
        self.last = {"s": time.perf_counter() - start, "capped": False,
                     "attempts": max(_local.calls, attempt + 1) + _local.retries,
                     **{k: usage.get(k) for k in ("input_tokens", "output_tokens", "reasoning_chars")}}
        return response


def time_one(method, statement, timer):
    timer.last = None
    try:
        method(statement, timer)  # a capped reply is caught by the method (NO_ANSWER); its time is in timer.last
    except Exception:
        if not (timer.last or {}).get("failed"):
            raise
    return timer.last


def _sample():
    return json.load(open(OUT / "sample.json" if (OUT / "sample.json").exists() else SHIPPED_SAMPLE))


def cmd_run(args):
    sample, m = _sample(), models.get(args.model)
    timer = Timer(m["decide"], m.get("fit"))
    settings = {"model": m["model"]}  # as the request cache names it: a language model's effort and reply format
    ms = M.load()
    for bench, names in SETTINGS[args.model].items():
        if args.benchmarks and bench not in args.benchmarks.split(","):
            continue
        by_id = {s["claim_id"]: s for s in test_statements(bench, args.texts)}
        for name in names:
            method = ms[bench][name]
            path = OUT / args.model / f"{bench}_{name}_r{args.repeat}.jsonl"
            path.parent.mkdir(parents=True, exist_ok=True)
            done = {json.loads(line)["claim_id"] for line in open(path)} if path.exists() else set()
            todo = [k for k in sample[bench]["statements"] if k not in done]
            random.Random(args.repeat).shuffle(todo)
            if not todo:
                continue
            for k in sample[bench]["warmup"]:
                time_one(method, by_id[k], timer)
            with open(path, "a") as f:
                for i, k in enumerate(todo):
                    t = time_one(method, by_id[k], timer)
                    row = {"claim_id": k, "paper": by_id[k]["groups"]["paper"], "hash": method.hash,
                           "repeat": args.repeat, "at": datetime.datetime.now().isoformat(timespec="seconds"),
                           "hardware": args.hardware, "settings": settings, **t}
                    f.write(json.dumps(row) + "\n")
                    f.flush()
                    if (i + 1) % 10 == 0:
                        print(f"{args.model} {bench} {name} r{args.repeat}: {len(done) + i + 1}/"
                              f"{len(sample[bench]['statements'])}", flush=True)
            print(f"{args.model} {bench} {name} r{args.repeat}: done", flush=True)


def _window(method, by_id, order, m, workers, minutes):
    """`workers` requests kept in flight until `minutes` have passed, drawing statements in `order`; one row per reply."""
    queue, lock, rows = iter(order), threading.Lock(), []
    start = time.perf_counter()
    deadline = start + 60 * minutes

    def worker():
        timer = Timer(m["decide"], m.get("fit"))
        while True:
            with lock:
                k = next(queue, None) if time.perf_counter() < deadline else None
            if k is None:
                return
            sent = time.perf_counter() - start
            t = time_one(method, by_id[k], timer)
            rows.append({"claim_id": k, "sent_s": round(sent, 3), "done_s": round(sent + t["s"], 3), **t})

    with ThreadPoolExecutor(workers) as pool:
        futures = [pool.submit(worker) for _ in range(workers)]
    for f in futures:  # a worker that failed would leave fewer requests in flight: no pass is written
        f.result()
    return rows


def cmd_throughput(args):
    sample, m = _sample(), models.get(args.model)
    settings = {"model": m["model"], "workers": args.workers, "minutes": args.minutes}
    ms = M.load()
    for bench, names in SETTINGS[args.model].items():
        if args.benchmarks and bench not in args.benchmarks.split(","):
            continue
        by_id = {s["claim_id"]: s for s in test_statements(bench, args.texts)}
        warmup = sample[bench]["warmup"]
        for name in names:
            method = ms[bench][name]
            path = OUT / args.model / f"throughput_{bench}_{name}_r{args.repeat}.json"
            if path.exists():
                print(f"{path.name} exists: skipped", flush=True)
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            warm = Timer(m["decide"], m.get("fit"))
            for k in warmup:
                time_one(method, by_id[k], warm)
            order = [k for k in by_id if k not in warmup]
            random.Random(1000 + args.repeat).shuffle(order)
            rows = _window(method, by_id, order, m, args.workers, args.minutes)
            window = 60 * args.minutes
            exhausted = len(rows) == len(order)
            counted = [r for r in rows if r["done_s"] <= window]
            elapsed = max(r["done_s"] for r in rows) if exhausted and rows else window
            meta = {"model": args.model, "benchmark": bench, "method": name, "hash": method.hash, "repeat": args.repeat,
                    "at": datetime.datetime.now().isoformat(timespec="seconds"), "hardware": args.hardware,
                    "settings": settings, "window_s": window, "elapsed_s": round(elapsed, 3), "exhausted": exhausted,
                    "counted": len(rows) if exhausted else len(counted),
                    "per_hour": round(3600 * (len(rows) if exhausted else len(counted)) / elapsed, 1),
                    "retried": sum(r["attempts"] > 1 for r in rows), "capped": sum(r["capped"] for r in rows),
                    "failed": sum(r.get("failed", False) for r in rows)}
            path.write_text(json.dumps({"meta": meta, "rows": rows}) + "\n")
            print(f"{args.model} {bench} {name} r{args.repeat}: {meta['counted']} statements in "
                  f"{meta['elapsed_s']:.0f} s, {meta['per_hour']:,.0f} per hour", flush=True)


def main():
    p = argparse.ArgumentParser(prog="python -m verifier.timing", description=__doc__.splitlines()[0])
    p.add_argument("--texts", default=paths.WORK / "texts", type=Path, help="folder with <benchmark>/papers.json and fulltext.json")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sample")
    s.add_argument("n", nargs="?", type=int, default=100)
    s.add_argument("warmup", nargs="?", type=int, default=3)
    for name in ("run", "throughput"):
        r = sub.add_parser(name)
        r.add_argument("model", choices=list(SETTINGS))
        r.add_argument("--repeat", type=int, required=True)
        r.add_argument("--hardware", required=True, help="where the model ran, in your words, recorded with each time")
        r.add_argument("--benchmarks", help="comma-separated subset, e.g. signor")
        if name == "throughput":
            r.add_argument("--workers", type=int, default=16, help="requests in flight")
            r.add_argument("--minutes", type=float, default=10, help="length of the window")
    a = p.parse_args()
    count_attempts()
    {"sample": lambda: cmd_sample(a.n, a.warmup, a.texts), "run": lambda: cmd_run(a), "throughput": lambda: cmd_throughput(a)}[a.cmd]()


if __name__ == "__main__":
    main()
