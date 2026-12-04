"""python -m verifier <run|report|replay|compare|repeat|methods>: run the paper's methods on a model, score them,
replay the shipped answers from the recorded replies, and compare two runs statement by statement.

  run      every method (or --methods) on one half of each benchmark (or --benchmarks): answers to
           work/runs/<name>/<benchmark>/<method>_<split>.jsonl, the run's request cache work/runs/<name>/requests.sqlite,
           and one usage line per method (requests, seconds, GLiDE's busy GPU-seconds). <name> is the model's name unless
           --name gives another (the batching check runs GLiDE as glide_one_request_per_batch). Statements need their
           texts (--texts, default work/texts/<benchmark>/) and, for passages, work/passages/<benchmark>/medcpt.json.
           `--benchmarks proclaim` and `signor_excluded` run SIGNOR's methods on the sets build/ makes
           (work/statements/<set>.jsonl, their own passages); their answer files are named <method>.jsonl.
  report   accuracy and every metric per method, and the paper's steps as paired differences, from the statements'
           labels: on the test half; on the training half for the training set (folds 1-3), the validation set
           (folds 4-5) and all folds. Answers from results/answers/<model>/ or, with --name, work/runs/<name>/.
  replay   rebuild the request of every shipped answer (results/answers/) from the texts and passages, answer it from
           the recorded replies only (results/replies/<model>/, never a model) into work/replay/, and compare with the
           shipped line on claim_id, input, label, p, calls and kept; a differing line is explained when another file of
           replies to the same request, or another statement with the byte-identical request, holds the shipped answer. Writes
           work/replay/replay.json.
  compare  two answer folders (results/answers/<model>, work/runs/<name>): per statement, the change in P and in the
           verdict; per method, the paired accuracy difference with its interval (scoring.paired).
  repeat   send a seeded sample of a run's requests again, one at a time and through no cache, and record the answers
           and the server's request counter (the batching check's second pass).
  methods  every method's identity (hash, prompt content hash, evidence); --check compares with results/methods.json.

The statement fingerprint every answer line carries (`input`) is the one the paper's runs wrote, so a rebuilt statement
can be checked against the shipped answers, and a re-run against the paper's run, statement by statement.
"""

import argparse
import datetime
import json
import random
import statistics
import sys
import time
from pathlib import Path

from verifier import cache as cache_module
from verifier import decision_models, evidence, methods as M, models, paths, scoring, statements
from verifier.cache import RequestCache
from verifier.runner import fingerprint, run_cached

BUILT = {"proclaim": "signor", "signor_excluded": "signor"}  # sets built outside the benchmarks: the methods they use
RUNS, REPLAY, TEXTS = paths.WORK / "runs", paths.WORK / "replay", paths.WORK / "texts"
COMPARED = ("input", "label", "p", "calls", "kept")


# ------------------------------------------------------------------------------------------------------- statements
def statements_of(bench, split, texts_root):
    """The statements a run asks: a benchmark's half with its texts, or a built set."""
    if bench in BUILT:
        return statements.built(bench)
    return statements.load(bench, split, Path(texts_root) / bench)


def methods_of(bench, only=None):
    """{name: Method} for a benchmark or a built set (which takes SIGNOR's methods on its own passages): the methods of
    the evaluation, or the ones named in `only`, which may be methods asked after it (prompts/methods.yaml,
    `later_methods`)."""
    ms = M.load(benchmarks=[BUILT.get(bench, bench)], later=bool(only))[BUILT.get(bench, bench)]
    if bench in BUILT:
        for m in ms.values():
            if m.passages_kind:
                m.passages = evidence.load_passages(evidence.passages_file(bench, m.passages_kind))
    return {n: m for n, m in ms.items() if not only or n in only}


def answer_name(bench, method, split):
    return f"{method}.jsonl" if bench in BUILT else f"{method}_{split}.jsonl"


def recorded_replies(model, extra=()):
    """The model's recorded replies (results/replies/<model>/, its subfolders included, except indra/, which the
    INDRA verifier reads) and any further files of replies given."""
    folder = paths.REPLIES / model
    found = sorted(p for p in folder.rglob("*") if p.suffix in (".jsonl", ".sqlite")
                   and "indra" not in p.relative_to(folder).parts) if folder.exists() else []
    return found + [Path(p) for p in extra]


# -------------------------------------------------------------------------------------------------------------- run
def cmd_run(args):
    name = args.name or args.model
    out = RUNS / name
    model = models.get(args.model, client=not args.offline, fit=True)
    decide = RequestCache(out / "requests.sqlite", model.get("decide"), model["backend"], model["model"],
                          offline=args.offline, replies=recorded_replies(args.model, args.replies) if args.offline else args.replies)
    decide.fit = model.get("fit")
    for bench in args.benchmarks.split(","):
        shown = statements_of(bench, args.split, args.texts)
        if args.folds:
            keep = {int(f) for f in args.folds.split(",")}
            shown = [s for s in shown if s.get("fold") in keep]
        if args.sample:
            shown = random.Random(0).sample(shown, min(args.sample, len(shown)))
        only = set(args.methods.split(",")) if args.methods else None
        for mname, method in methods_of(bench, only).items():
            path = out / bench / answer_name(bench, mname, args.split)
            gpu = (lambda: decision_models.gpu_stats()) if args.model == "glide" and not args.offline else (lambda: None)
            before, start, new_before = gpu(), time.time(), decide.new
            done = run_cached(shown, lambda s, method=method: method(s, decide), path)
            after = gpu()
            usage = {"time": datetime.datetime.now().isoformat(timespec="seconds"), "benchmark": bench, "method": mname,
                     "split": args.split, "hash": method.hash, "statements": len(done),
                     "new_requests": decide.new - new_before, "wall_s": round(time.time() - start, 1)}
            if before and after:
                usage |= {"server_requests": after["requests"] - before["requests"],
                          "busy_s": round(after["busy_s"] - before["busy_s"], 1)}
            with open(out / "usage.jsonl", "a") as f:
                f.write(json.dumps(usage) + "\n")
            missing = len(shown) - len(done)
            print(f"{bench:16} {mname:20} {len(done)}/{len(shown)}" + (f"  ({missing} failed)" if missing else "")
                  + f"  {usage['new_requests']} new requests, {usage['wall_s']:.0f} s", flush=True)
    print(decide.summary())


# ----------------------------------------------------------------------------------------------------------- report
def _row_line(name, row):
    cells = []
    for k, v in row.items():
        if isinstance(v, float):
            cells.append(f"{k} {v:.3f}")
        elif isinstance(v, int):
            cells.append(f"{k} {v}")
        elif isinstance(v, (list, tuple)) and len(v) == 2 and all(isinstance(x, float) for x in v):
            cells.append(f"{k} {v[0]:.3f} to {v[1]:.3f}")
    return f"| {name} | " + "; ".join(cells) + " |"


def cmd_report(args):
    folder = RUNS / args.name if args.name else paths.RESULTS / "answers" / args.model
    lines, summary = [f"# {args.name or args.model}, {args.split}", ""], {}
    for bench in args.benchmarks.split(","):
        gold, papers = statements.labels(bench, args.split)
        parts = {"test half": list(gold)}
        if args.split == "train":
            folds = {statements.statement_id(bench, r["claim_id"]): r["fold"] for r in statements.records(bench, "train")}
            parts = {"training set (folds 1-3)": [k for k in gold if folds[k] <= 3],
                     "validation set (folds 4-5)": [k for k in gold if folds[k] >= 4], "all folds": list(gold)}
        answers = {}
        for mname in M.manifest()["benchmarks"][bench]["methods"]:
            path = folder / bench / f"{mname}_{args.split}.jsonl"
            if path.exists():
                answers[mname] = {r["claim_id"]: r for r in map(json.loads, open(path))}
        summary[bench] = {}
        for part, ids in parts.items():
            g = {k: gold[k] for k in ids}
            lines += [f"## {bench}: {part} ({len(g)} statements)", "", "| method | scores |", "|---|---|"]
            summary[bench][part] = {"methods": {}, "steps": {}}
            for mname, a in answers.items():
                if not all(k in a for k in g):
                    lines.append(f"| {mname} | answers cover {sum(k in a for k in g)} of {len(g)} statements: not scored |")
                    continue
                row = scoring.scores(g, {k: a[k] for k in g}, papers, positive="accept")
                summary[bench][part]["methods"][mname] = row
                lines.append(_row_line(mname, row))
            lines += ["", "| step | paired difference |", "|---|---|"]
            for step, (a, b) in M.steps(bench).items():
                if a in summary[bench][part]["methods"] and b in summary[bench][part]["methods"]:
                    p = scoring.paired(g, {k: answers[a][k] for k in g}, {k: answers[b][k] for k in g}, papers)
                    summary[bench][part]["steps"][step] = {"a": a, "b": b, **p}
                    lines.append(_row_line(f"{step}: {a} - {b}", p))
            lines.append("")
    out = RUNS / (args.name or args.model)
    out.mkdir(parents=True, exist_ok=True)
    (out / f"report_{args.split}.md").write_text("\n".join(lines) + "\n")
    (out / f"summary_{args.split}.json").write_text(json.dumps(summary, indent=1, default=list) + "\n")
    print("\n".join(lines))
    print(f"wrote {out / f'report_{args.split}.md'} and summary_{args.split}.json")


# ----------------------------------------------------------------------------------------------------------- replay
AGAIN = "_again"  # <method>_again_<split>.jsonl: a method asked again in a later run (results/README.md)


def shipped_files(model_names, benchmarks):
    """(model, set, method, split or None, path) of every shipped answer file of these models and sets. A file of a
    method asked again in a later run is replayed as that method: its requests are the first run's, and its answers
    are in the cache of the later run."""
    out = []
    for model in model_names:
        for folder in sorted((paths.RESULTS / "answers" / model).glob("*")):
            if folder.name not in benchmarks:
                continue
            for path in sorted(folder.glob("*.jsonl")):
                if folder.name in BUILT:
                    out.append((model, folder.name, path.stem, None, path))
                else:
                    method, _, split = path.stem.rpartition("_")
                    out.append((model, folder.name, method.removesuffix(AGAIN), split, path))
    return out


class _Recorder:
    """A cache that also records, per statement, the key of the last request it answered."""

    def __init__(self, cache, cid, keys):
        self.cache, self.cid, self.keys, self.fit = cache, cid, keys, cache.fit

    def __call__(self, state, questions):
        k = cache_module.key(self.cache.backend, self.cache.model, state, questions)
        response = self.cache(state, questions)
        self.keys[self.cid] = k
        return response


def replay_one(model, bench, mname, split, path, texts_root, extra):
    """Rebuild and answer every statement of one shipped file from the recorded replies; compare line by line on
    COMPARED. A line that differs is explained when possible: another file of replies holds the same request with the
    shipped answer (the caches of two runs that asked it), or another statement of the file sent the byte-identical
    request and its shipped answer is the cached one (two identical requests answered concurrently, of which the cache
    kept one)."""
    shipped = {r["claim_id"]: r for r in map(json.loads, open(path))}
    entry = models.get(model, client=False, fit=True)
    recorded = recorded_replies(model, extra)
    method = methods_of(bench, {mname})[mname]

    def answer_all(shown, caches, out):
        cache = RequestCache(None, None, entry["backend"], entry["model"], offline=True, replies=caches)
        cache.fit = entry.get("fit")
        keys = {}
        out.unlink(missing_ok=True)
        return run_cached(shown, lambda s: method(s, _Recorder(cache, s["claim_id"], keys)), out), keys

    shown = [s for s in statements_of(bench, split, texts_root) if s["claim_id"] in shipped]
    out = REPLAY / model / bench / path.name
    replayed, keys = answer_all(shown, recorded, out)
    same = lambda mine, r: all(mine.get(k) == r.get(k) for k in COMPARED)
    fingerprints = {s["claim_id"]: fingerprint(s) for s in shown}
    result = {"model": model, "set": bench, "method": mname, "split": split, "hash": method.hash, "shipped": len(shipped),
              "statements_rebuilt": len(shown), "same_fingerprint": sum(fingerprints.get(c) == r.get("input") for c, r in shipped.items()),
              "answered_from_cache": len(replayed), "identical": 0, "identical_from_another_cache": {}, "twin_request": 0,
              "different": [], "not_in_cache": 0, "not_in_cache_unanswered": 0}
    differing = []
    for cid, r in shipped.items():
        mine = replayed.get(cid)
        if mine is None:
            result["not_in_cache"] += 1
            result["not_in_cache_unanswered"] += r.get("p") is None
        elif same(mine, r):
            result["identical"] += 1
        else:
            differing.append(cid)
    for one in recorded if differing and len(recorded) > 1 else []:
        again, _ = answer_all([s for s in shown if s["claim_id"] in differing], [one], out.with_suffix(".alternative"))
        found = [c for c in differing if c in again and same(again[c], shipped[c])]
        if found:
            result["identical_from_another_cache"][str(one.name)] = len(found)
            differing = [c for c in differing if c not in found]
    out.with_suffix(".alternative").unlink(missing_ok=True)
    by_key = {}
    for cid, k in keys.items():
        by_key.setdefault(k, []).append(cid)
    for cid in differing:
        twins = [t for t in by_key.get(keys.get(cid), []) if t != cid]
        if any(shipped[t]["p"] == replayed[cid]["p"] and shipped[t]["label"] == replayed[cid]["label"] for t in twins):
            result["twin_request"] += 1
        else:
            result["different"].append({"claim_id": cid, "fields": [k for k in COMPARED if replayed[cid].get(k) != shipped[cid].get(k)]})
    return result


def cmd_replay(args):
    names = list(models.MODELS) if args.all or not args.model else args.model.split(",")
    benches = set(args.benchmarks.split(","))
    results = []
    for model, bench, mname, split, path in shipped_files(names, benches):
        if args.methods and mname not in args.methods.split(","):
            continue
        r = replay_one(model, bench, mname, split, path, args.texts, args.replies)
        results.append(r)
        print(f"{model:18} {bench:16} {mname:20} {split or '':5} shipped {r['shipped']:5}  same input {r['same_fingerprint']:5}  "
              f"from cache {r['answered_from_cache']:5}  identical {r['identical']:5}  "
              f"from another cache {sum(r['identical_from_another_cache'].values()):4}  twin request {r['twin_request']:3}  "
              f"unexplained {len(r['different']):3}  not cached {r['not_in_cache']} (unanswered {r['not_in_cache_unanswered']})",
              flush=True)
    REPLAY.mkdir(parents=True, exist_ok=True)
    (REPLAY / "replay.json").write_text(json.dumps(results, indent=1) + "\n")
    total = {k: sum(r[k] for r in results) for k in ("shipped", "statements_rebuilt", "same_fingerprint", "answered_from_cache",
                                                     "identical", "twin_request", "not_in_cache", "not_in_cache_unanswered")}
    total["identical_from_another_cache"] = sum(sum(r["identical_from_another_cache"].values()) for r in results)
    total["unexplained"] = sum(len(r["different"]) for r in results)
    print(f"all: {total}; wrote {REPLAY / 'replay.json'}")


# ---------------------------------------------------------------------------------------------------------- compare
def cmd_compare(args):
    a_root, b_root = Path(args.a), Path(args.b)
    out = {"a": str(args.a), "b": str(args.b), "split": args.split, "methods": {}}
    rows = ["\t".join(["benchmark", "method", "statement_id", "paper_id", "label", "p_a", "p_b", "difference_b_minus_a",
                       "verdict_a", "verdict_b"])]
    for bench in args.benchmarks.split(","):
        gold, papers = statements.labels(bench, args.split)
        for path in sorted((a_root / bench).glob(f"*_{args.split}.jsonl")):
            other = b_root / bench / path.name
            mname = path.stem.rpartition("_")[0]
            if not other.exists() or (args.methods and mname not in args.methods.split(",")):
                continue
            a = {r["claim_id"]: r for r in map(json.loads, open(path))}
            b = {r["claim_id"]: r for r in map(json.loads, open(other))}
            ids = [k for k in gold if k in a and k in b and a[k].get("input") == b[k].get("input")]
            answered = [k for k in ids if a[k]["p"] is not None and b[k]["p"] is not None]
            d = sorted(abs(b[k]["p"] - a[k]["p"]) for k in answered)
            g = {k: gold[k] for k in ids}
            flips = [k for k in ids if a[k]["label"] != b[k]["label"]]
            out["methods"][f"{bench}/{mname}"] = {
                "statements": len(gold), "in_a": len(a), "in_b": len(b), "same_input": len(ids),
                "equal_p_share": sum(x == 0 for x in d) / len(d) if d else None,
                "abs_diff_median": statistics.median(d) if d else None, "abs_diff_max": d[-1] if d else None,
                "verdict_flips": len(flips), "verdict_flips_within_0.04_of_half": sum(abs(a[k]["p"] - 0.5) <= 0.04 for k in flips
                                                                                    if a[k]["p"] is not None),
                "paired_b_minus_a": scoring.paired(g, {k: b[k] for k in ids}, {k: a[k] for k in ids}, papers)}
            for k in ids:
                pa, pb = a[k]["p"], b[k]["p"]
                rows.append("\t".join(map(str, [bench, mname, k, papers[k], gold[k], pa, pb,
                                                 (pb - pa) if pa is not None and pb is not None else "", a[k]["label"], b[k]["label"]])))
            m = out["methods"][f"{bench}/{mname}"]
            print(f"{bench:7} {mname:20} same input {m['same_input']}/{m['statements']}  equal P {m['equal_p_share']}  "
                  f"max |dP| {m['abs_diff_max']}  verdict flips {m['verdict_flips']}", flush=True)
    folder = Path(args.out)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "compare.json").write_text(json.dumps(out, indent=1, default=list) + "\n")
    (folder / "compare_per_statement.tsv").write_text("\n".join(rows) + "\n")
    print(f"wrote {folder / 'compare.json'} and compare_per_statement.tsv")


# ----------------------------------------------------------------------------------------------------------- repeat
def cmd_repeat(args):
    """The sample is drawn with random.Random(seed) from every (benchmark, method, statement), in benchmark, method and
    file order; each request is built by the method as in a run and sent straight to the model."""
    entry = models.get(args.model)
    only = set(args.methods.split(",")) if args.methods else None
    by_bench = {b: {s["claim_id"]: s for s in statements_of(b, args.split, args.texts)} for b in args.benchmarks.split(",")}
    ms = {b: methods_of(b, only) for b in by_bench}
    triples = [(b, n, cid) for b in by_bench for n in ms[b] for cid in by_bench[b]]
    sample = random.Random(args.seed).sample(triples, args.n)
    health = (lambda: decision_models.gpu_stats()) if args.model == "glide" else (lambda: None)
    before = health()
    with open(args.out, "w") as f:
        for i, (bench, mname, cid) in enumerate(sample, 1):
            method, statement, sent = ms[bench][mname], by_bench[bench][cid], {}

            def decide(state, questions, sent=sent):
                sent["key"] = cache_module.key(entry["backend"], entry["model"], state, questions)
                return entry["decide"](state, questions)
            decide.fit = entry.get("fit")
            try:
                r = method(statement, decide)
                row = {"label": r["label"], "p": r["p"]}
            except Exception as error:
                row = {"failed": f"{type(error).__name__}: {error}"[:300]}
            f.write(json.dumps({"benchmark": bench, "method": mname, "hash": method.hash, "claim_id": cid,
                                "input": fingerprint(statement), "key": sent.get("key"), **row}) + "\n")
            f.flush()
            if i % 100 == 0:
                print(f"repeat: {i}/{args.n}", flush=True)
        f.write(json.dumps({"server_before": before, "server_after": health(), "sample": args.n, "seed": args.seed}) + "\n")
    print(f"wrote {args.out}")


# ---------------------------------------------------------------------------------------------------------- methods
def cmd_methods(args):
    described = {b: {n: m.describe() for n, m in ms.items()} for b, ms in M.load(later=True).items()}
    described["max_evidence"] = evidence.MAX_EVIDENCE
    print(json.dumps(described, indent=1))
    if args.check:
        shipped = json.load(open(paths.RESULTS / "methods.json"))
        bad = []
        for b, ms in M.load(later=True).items():
            for n, m in ms.items():
                of_bench = shipped["benchmarks"].get(b, {})
                record = (of_bench.get("methods", {}) | of_bench.get("later_methods", {})).get(n)
                if record is None:
                    bad.append((b, n, "not in results/methods.json"))
                    continue
                for key in ("hash", "prompt_hash"):
                    if key in record and record[key] != getattr(m, key):
                        bad.append((b, n, key, record[key], getattr(m, key)))
        print("every method's hash equals results/methods.json" if not bad else f"DIFFERENT: {bad}")
        sys.exit(1 if bad else 0)


def main():
    ap = argparse.ArgumentParser(prog="python -m verifier", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    every = ",".join(statements.BENCHMARKS)
    p = sub.add_parser("run")
    p.add_argument("--model", required=True, choices=list(models.MODELS))
    p.add_argument("--split", required=True, choices=statements.SPLITS)
    p.add_argument("--benchmarks", default=every, help=f"comma-separated: {every}, or a built set ({', '.join(BUILT)})")
    p.add_argument("--methods", help="comma-separated; default: all")
    p.add_argument("--folds", help="training folds, e.g. 4,5")
    p.add_argument("--sample", type=int, help="a seeded random sample (seed 0) of this many statements")
    p.add_argument("--offline", action="store_true", help="never ask the model: answers from the run's cache and the recorded replies only")
    p.add_argument("--replies", nargs="*", default=[], help="further read-only files of replies (SQLite or JSON lines)")
    p.add_argument("--name", help="the run's folder under work/runs/ (default: the model's name)")
    p.add_argument("--texts", default=str(TEXTS), help="folder with <benchmark>/papers.json and fulltext.json")
    p = sub.add_parser("report")
    p.add_argument("--model", required=True)
    p.add_argument("--split", required=True, choices=statements.SPLITS)
    p.add_argument("--benchmarks", default=every)
    p.add_argument("--name", help="score work/runs/<name>/ instead of the shipped answers")
    p = sub.add_parser("replay")
    p.add_argument("--all", action="store_true", help="every model with shipped answers")
    p.add_argument("--model", help="comma-separated models")
    p.add_argument("--benchmarks", default=",".join([*statements.BENCHMARKS, *BUILT]))
    p.add_argument("--methods")
    p.add_argument("--replies", nargs="*", default=[], help="further read-only files of replies besides results/replies/<model>/")
    p.add_argument("--texts", default=str(TEXTS))
    p = sub.add_parser("compare")
    p.add_argument("a", help="an answer folder: results/answers/<model> or work/runs/<name>")
    p.add_argument("b")
    p.add_argument("--split", required=True, choices=statements.SPLITS)
    p.add_argument("--benchmarks", default=every)
    p.add_argument("--methods")
    p.add_argument("--out", required=True)
    p = sub.add_parser("repeat")
    p.add_argument("--model", required=True, choices=list(models.MODELS))
    p.add_argument("--split", default="train", choices=statements.SPLITS)
    p.add_argument("--benchmarks", default=every)
    p.add_argument("--methods")
    p.add_argument("--n", type=int, default=500)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--texts", default=str(TEXTS))
    p.add_argument("--out", required=True)
    p = sub.add_parser("methods")
    p.add_argument("--check", action="store_true")
    args = ap.parse_args()
    {"run": cmd_run, "report": cmd_report, "replay": cmd_replay, "compare": cmd_compare, "repeat": cmd_repeat,
     "methods": cmd_methods}[args.cmd](args)


if __name__ == "__main__":
    main()
