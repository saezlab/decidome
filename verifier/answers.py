"""The shipped answers and gold labels, by model, benchmark, method and half.

Every function returns statements in the order of the statements' own file (the half of the benchmark, the ProClaim-eval
labels, the excluded records), never in the order of an answer file, whose lines are in the order the requests
completed. The bootstrap's draws depend on this order (verifier.scoring.bootstrap), so it is fixed here once. Every
function also checks that the answers cover exactly the statements of the labels.

Models are named by their folder under results/answers/ (`glide`, `claude-opus-5-5`, `gpt-6.1-sol`, `glm-5.3`,
`mammoth-1`, `pplx-decider-v1.1`), benchmarks as `signor` (SIGNOR) and `cdb` (connectomeDB2025), methods by their
names in prompts/methods.yaml, halves as `train` (folds 1-5) and `test`. A method asked again in a later run is read
under its name with `_again` (`answers("glide", "cdb", "guideline_passages_again", "test")`).
"""

import json

import yaml

from verifier import paths, statements

BENCHMARKS = statements.BENCHMARKS
VALIDATION_FOLDS = (4, 5)  # the validation set: the folds of the training half that kept or rejected each fix

labels = statements.labels  # (gold, papers) of a half in file order: labels(bench, split)


def _read(path):
    return [json.loads(line) for line in open(path)]


def _in_order(rows, ids, path, key="claim_id"):
    """{id: row} in the order of `ids`, after checking that the rows cover exactly these statements, once each."""
    by_id = {}
    for r in rows:
        if r[key] in by_id:
            raise ValueError(f"{path}: statement {r[key]} answered twice")
        by_id[r[key]] = r
    if set(by_id) != set(ids):
        missing, extra = set(ids) - set(by_id), set(by_id) - set(ids)
        raise ValueError(f"{path}: answers and labels differ ({len(missing)} statements without an answer, "
                         f"{len(extra)} answers to other statements)")
    return {k: by_id[k] for k in ids}


def validation(bench):
    """(gold, papers) of the validation set (training folds 4-5), in the order of the training file."""
    gold, papers = labels(bench, "train")
    fold = {statements.statement_id(bench, r["claim_id"]): r["fold"] for r in statements.records(bench, "train")}
    keep = [k for k in gold if fold[k] in VALIDATION_FOLDS]
    return {k: gold[k] for k in keep}, {k: papers[k] for k in keep}


def answers(model, bench, method, split):
    """{statement id: answer} of one model and method on one half, in the order of the half's file. The validation set
    is read from the `train` answers (restrict them to validation(bench))."""
    gold, _ = labels(bench, split)
    path = paths.answers_file(model, bench, method, split)
    return _in_order(_read(path), list(gold), path)


def optimized(bench):
    """The method name of the benchmark's optimised prompt (on connectomeDB2025 the guideline prompt on passages,
    since the self-improvement loop kept no fix there)."""
    return yaml.safe_load(open(paths.PROMPTS / "methods.yaml"))["benchmarks"][bench]["optimized_prompt"]


def pooled(model, methods=None, split="test"):
    """(gold, papers, answers) of both benchmarks together, SIGNOR then connectomeDB2025, each in its file order, with
    ids and papers prefixed by the benchmark ("signor:<id>") so that they stay distinct. `methods`: {bench: method},
    by default each benchmark's optimised prompt."""
    methods = methods or {b: optimized(b) for b in BENCHMARKS}
    gold, papers, out = {}, {}, {}
    for bench in BENCHMARKS:
        g, p = labels(bench, split)
        a = answers(model, bench, methods[bench], split)
        for k in g:
            gold[f"{bench}:{k}"], papers[f"{bench}:{k}"], out[f"{bench}:{k}"] = g[k], f"{bench}:{p[k]}", a[k]
    return gold, papers, out


def proclaim_statements():
    """The 95 ProClaim-eval SIGNOR statements, {id: {label, kind, paper, in_test_half}} in the order of the labels file
    that `python -m build.proclaim labels` derives offline from the shipped archive (work/, never shipped)."""
    return json.load(open(paths.WORK / "proclaim" / "labels.json"))


def proclaim(method, model="glide"):
    """(gold, papers, answers) of one model (by default the decision model) with one method on the ProClaim-eval SIGNOR
    statements, in the order of their labels."""
    records = proclaim_statements()
    path = paths.RESULTS / "answers" / model / "proclaim" / f"{method}.jsonl"
    return ({k: r["label"] for k, r in records.items()}, {k: r["paper"] for k, r in records.items()},
            _in_order(_read(path), list(records), path))


def all_statements(model):
    """(gold, papers, answers) of every statement of the study a model answered with the optimised prompt: both test
    halves as `pooled` gives them, then the ProClaim-eval statements in the order of their labels, with ids and papers
    prefixed "proclaim:" (1,811 statements)."""
    gold, papers, out = pooled(model)
    g, p, a = proclaim(optimized("signor"), model)
    for k in g:
        gold[f"proclaim:{k}"], papers[f"proclaim:{k}"], out[f"proclaim:{k}"] = g[k], f"proclaim:{p[k]}", a[k]
    return gold, papers, out


def excluded(method):
    """(records, answers) of the SIGNOR records excluded while the benchmark was built: {id: record} in the order of
    data/signor/excluded.jsonl, and the decision model's answers to them with one method in the same order."""
    records = {r["id"]: r for r in _read(paths.DATA / "signor" / "excluded.jsonl")}
    path = paths.RESULTS / "answers" / "glide" / "signor_excluded" / f"{method}.jsonl"
    return records, _in_order(_read(path), list(records), path)


def tokens(model, bench, method):
    """{statement id: token counts of the request and reply} of one model and method on a test half, in file order."""
    gold, _ = labels(bench, "test")
    path = paths.RESULTS / "tokens" / model / bench / f"{method}_test.jsonl"
    return _in_order(_read(path), list(gold), path)


def timing(model):
    """One model's timing runs: (statements, throughput). `statements`: a row per statement and repeat, with its
    seconds (`s`) and the run's benchmark, method and repeat added from the file name <bench>_<method>_r<repeat>.jsonl;
    `throughput`: a dict per window file throughput_<bench>_<method>_r<repeat>.json, with the same three added."""
    folder = paths.RESULTS / "timing" / model
    rows, windows = [], []
    for path in sorted(folder.glob("*_r*.json*")):
        stem = path.stem.removeprefix("throughput_")
        bench, rest = stem.split("_", 1)
        method, repeat = rest.rsplit("_r", 1)
        run = {"model": model, "benchmark": bench, "method": method, "repeat": int(repeat)}
        if path.name.startswith("throughput_"):
            windows.append(json.load(open(path)) | run)
        else:
            rows += [json.loads(line) | run for line in open(path)]
    return rows, windows


def indra(gene):
    """{item id: answer} of the INDRA verifier on one gene's evidence, in the order of its answer file."""
    path = paths.RESULTS / "indra" / gene / "answers.jsonl"
    rows = _read(path)
    return _in_order(rows, [r["claim_id"] for r in rows], path)
