"""The two benchmarks: how they were built and what each set holds.

Paper items: Supplementary Fig. ed:benchmarks (a, connectomeDB2025 statements per set by the curators' decision; b,
the SIGNOR pipeline's counts and what each step did not keep: 1,200 relations passed of 2,302 from 1,491 papers, the
886 excluded records; c, decoys by kind per set, 1,034 papers); Supplementary Note sn:signor (25,014 relations; 22,856
from primary research; 22,735; 1,200 passed of 2,302; 814 and 386; 700 and 500 papers; 166 left out; 613 and 421) and
Methods m:signor (613 and 421 papers; the 886 excluded records, m:excluded); the main text (437 accepted and 437
rejected connectomeDB2025 statements); Supplementary Note sn:background (the six collections connectomeDB2025's
curators re-read: 37% of their pairs not supported, 16-50% per collection); Supplementary Fig. fig:approach caption
and Supplementary Note sn:prompts (21 and 14 rules; 23 and 15 lines); Supplementary Fig. sf:answered (842 and 874 test
statements); Methods m:folds (training and validation sets; 6 protein pairs in two folds, 4 of them in both sets),
m:statements (500 words; 43% and 17% of the training statements with a full text; 120,000 characters), m:passages
(2,000 tokens), m:model (up to 16 requests scored together), m:models (64,000 output tokens) and m:evaluation (2,000
resamples; the bin edges of calibration). The 1,811 statements of the study, with the 95 ProClaim-eval statements, are
counted by analysis/errors.py, which reads their labels.

Counts per set come from the statements: the training set is folds 1-3 of the training half, the validation set folds
4-5, and a statement's kind says how it was made (`positive` for a true statement, else the kind of decoy, or
connectomeDB2025's reason for rejecting the interaction). The SIGNOR pipeline's counts come from its record,
data/signor/construction/construction.json, and are checked against the statements. Rules are counted from
prompts/<benchmark>/rule_sources.yaml.

Inputs: data/<benchmark>/{train,test}.jsonl, data/signor/construction/{construction.json, positives_train.jsonl,
positives_test.jsonl}, data/signor/excluded.jsonl, data/cdb/source_stats.json, prompts/<benchmark>/rule_sources.yaml.
Writes outputs/results/benchmarks.json (read by figures/benchmarks.py).

    python -m analysis.benchmarks
"""

import json
import re
from collections import Counter

import yaml

from analysis import ledger
from analysis.comparison import BENCHMARK
from verifier import answers, evidence, language_models, paths, scoring, statements

SOURCE = "analysis.benchmarks"
SETS = {"training_set": (1, 2, 3), "validation_set": answers.VALIDATION_FOLDS, "test_half": None}
DECOY_KINDS = ("contrasted protein", "wrong effect", "wrong actor", "skipped step", "reversed step", "wrong mechanism",
               "alias confusion")
CDB_KINDS = ("positive", "no_support", "not_lr_pair")
EXCLUDED_GROUPS = ("conflict", "evidence not found", "protein not named", "decoy writer flagged")  # "control": no finding
NOT_TASK = "our definition of the task"  # the one SIGNOR rule that is not from SIGNOR's curation manual


def record(key, value, fmt, function, **kw):
    return ledger.record(key, value, fmt=fmt, source=f"{SOURCE}:{function}", **kw)


def word(text):
    return text.replace(" ", "_")


def sets():
    """Statements per set and kind, papers per half, full texts on the training half."""
    f = "sets"
    out = {}
    for bench in BENCHMARK:
        train, test = statements.records(bench, "train"), statements.records(bench, "test")
        by_set = {name: [r for r in train if r["fold"] in folds] if folds else test for name, folds in SETS.items()}
        out[bench] = {name: dict(Counter(r["kind"] for r in rows)) for name, rows in by_set.items()}
        for name, rows in by_set.items():
            record(f"benchmark.{bench}.{name}.statements", len(rows), "int", f)
            for kind, n in Counter(r["kind"] for r in rows).items():
                record(f"benchmark.{bench}.{name}.{word(kind)}", n, "int", f)
            record(f"benchmark.{bench}.{name}.false_statements", sum(r["label"] != "SUPPORT" for r in rows), "int", f)
        for split, rows in (("train", train), ("test", test)):
            record(f"benchmark.{bench}.{split}.papers", len({r["pmid"] for r in rows}), "int", f)
            record(f"benchmark.{bench}.{split}.true_share", sum(r["label"] == "SUPPORT" for r in rows) / len(rows),
                   "pct0", f)
        ft = sum(r["has_fulltext"] for r in train)
        record(f"benchmark.{bench}.train.with_fulltext", ft, "int", f)
        record(f"benchmark.{bench}.train.with_fulltext.share", ft / len(train), "pct0", f)
    for name, kinds in out["signor"].items():  # one decoy per true statement
        assert sum(kinds.get(k, 0) for k in DECOY_KINDS) == kinds["positive"], name
    return out


def study():
    """The statements of both test halves together (Methods m:evaluation); with the ProClaim-eval statements they are
    counted by analysis/errors.py."""
    f = "study"
    out = {bench: len(statements.records(bench, "test")) for bench in BENCHMARK}
    record("benchmark.both.test_half.statements", out["signor"] + out["cdb"], "int", f)
    return out


def folds():
    """SIGNOR protein pairs (unordered) that occur in more than one fold of the training half, and how many of these
    occur in both the training and the validation set (Methods m:folds)."""
    f = "folds"
    by_pair = {}
    for r in statements.records("signor", "train"):
        by_pair.setdefault(statements.pair(r["a"], r["b"]), set()).add(r["fold"])
    split = [p for p, fs in by_pair.items() if len(fs) > 1]
    across = [p for p in split if by_pair[p] & set(SETS["training_set"]) and by_pair[p] & set(SETS["validation_set"])]
    record("benchmark.signor.train.pairs_in_two_folds", len(split), "int", f)
    record("benchmark.signor.train.pairs_in_both_sets", len(across), "int", f)
    return {"pairs_in_two_folds": len(split), "pairs_in_both_sets": len(across)}


def mouse_symbols():
    """connectomeDB2025 statements whose interaction was listed with a mouse-style symbol (its id keeps the symbols as
    listed), how many of them were rejected, and the symbols left in mouse style because no human symbol was found
    (Methods m:cdb)."""
    f = "mouse_symbols"
    mouse = lambda s: s != s.upper()
    out = {}
    for split in ("train", "test"):
        rows = statements.records("cdb", split)
        listed = [r for r in rows if mouse(r["claim_id"].split("-", 1)[1])]
        left = [r for r in rows if mouse(r["a"]) or mouse(r["b"])]
        out[split] = {"listed": len(listed), "listed_rejected": sum(r["label"] != "SUPPORT" for r in listed),
                      "left": len(left), "symbols_left": sorted({s for r in left for s in (r["a"], r["b"]) if mouse(s)})}
        record(f"benchmark.cdb.{split}.mouse_style", len(listed), "int", f)
        record(f"benchmark.cdb.{split}.mouse_style.rejected", out[split]["listed_rejected"], "int", f)
        record(f"benchmark.cdb.{split}.mouse_style_left", len(left), "int", f)
    symbols = sorted({s for split in out.values() for s in split["symbols_left"]})
    record("benchmark.cdb.both.mouse_symbols_left", len(symbols), "int", f)
    return out


def construction():
    """The SIGNOR pipeline's counts (Supplementary Fig. ed:benchmarks b; Supplementary Note sn:signor), checked
    against the statements."""
    f = "construction"
    c = json.load(open(paths.DATA / "signor" / "construction" / "construction.json"))
    check, decoys = c["evidence_check"], c["decoys"]
    outcomes = check["outcomes"]
    not_passed = {"evidence_not_found": outcomes["evidence not in the text"],
                  "protein_not_named": outcomes["A not named"] + outcomes["B not named"],
                  "conflict": sum(n for k, n in outcomes.items() if k.startswith("conflict")),
                  "too_few_proteins": outcomes["fewer than 2 other SIGNOR proteins named"]}
    left_out = {k: sum(decoys["per_split"][s]["papers_left_out"][k] for s in ("train", "test"))
                for k in ("flagged", "refused", "no false statement")}
    left_out["pair_in_training"] = decoys["per_split"]["test"]["papers_dropped_pair_in_training"]
    positives = [json.loads(line) for split in ("train", "test")
                 for line in open(paths.DATA / "signor" / "construction" / f"positives_{split}.jsonl")]
    evidence_in = Counter(r["evidence_in"] for r in positives)
    out = {"funnel": c["funnel"], "ranked": check["relations_ranked"], "checked": check["relations_checked"],
           "passed": outcomes["pass"], "not_passed": not_passed, "evidence_in": dict(evidence_in),
           "papers_chosen": check["papers_chosen"], "left_out": left_out,
           "with_decoy": {s: c["benchmark"][s]["papers"] for s in ("train", "test")}}
    assert out["checked"] - out["passed"] == sum(not_passed.values())
    assert len(positives) == out["passed"] == sum(out["papers_chosen"].values())
    assert out["passed"] - sum(left_out.values()) == sum(out["with_decoy"].values())
    for split in ("train", "test"):
        assert c["benchmark"][split]["statements"] == len(statements.records("signor", split))
    first, primary = c["funnel"][0], c["funnel"][-1]
    p = "benchmark.signor.construction"
    record(f"{p}.relations", first["relations"], "int", f)
    record(f"{p}.papers", first["papers"], "int", f)
    record(f"{p}.primary.relations", primary["relations"], "int", f)
    record(f"{p}.primary.papers", primary["papers"], "int", f)
    record(f"{p}.ranked", out["ranked"], "int", f)
    record(f"{p}.checked", out["checked"], "int", f)
    record(f"{p}.checked.papers", check["papers_checked"], "int", f)
    record(f"{p}.passed", out["passed"], "int", f)
    record(f"{p}.not_passed", sum(not_passed.values()), "int", f)
    for k, n in not_passed.items():
        record(f"{p}.not_passed.{k}", n, "int", f)
    for k, n in evidence_in.items():
        record(f"{p}.evidence_in.{k}", n, "int", f)
    for k, n in out["papers_chosen"].items():
        record(f"{p}.papers_chosen.{k}", n, "int", f)
    record(f"{p}.left_out", sum(left_out.values()), "int", f)
    for k, n in left_out.items():
        record(f"{p}.left_out.{word(k)}", n, "int", f)
    record(f"{p}.with_decoy", sum(out["with_decoy"].values()), "int", f)
    for k, n in out["with_decoy"].items():
        record(f"{p}.with_decoy.{k}", n, "int", f)
    return out


def excluded():
    """The SIGNOR records the construction excluded, outside the test papers, by finding (Methods m:excluded)."""
    f = "excluded"
    groups = Counter(json.loads(line)["group"] for line in open(paths.DATA / "signor" / "excluded.jsonl"))
    for g in EXCLUDED_GROUPS:
        record(f"benchmark.excluded.{word(g)}", groups[g], "int", f)
    record("benchmark.excluded.all", sum(groups[g] for g in EXCLUDED_GROUPS), "int", f)
    return dict(groups)


def cdb_sources():
    """The six earlier ligand-receptor collections whose evidence connectomeDB2025's curators re-read (Supplementary
    Note sn:background): the share of the pairs they list that the curators did not support, per collection and over
    all six, and the distinct pairs. Read from data/cdb/source_stats.json, which `python -m build.cdb source-stats`
    makes from connectomeDB2025's Supplementary Table 1 (level b)."""
    f = "cdb_sources"
    path = "data/cdb/source_stats.json"
    six = json.load(open(paths.ROOT / path))["six_human_collections"]
    p = "benchmark.cdb.sources"
    record(f"{p}.collections", len(six["collections"]), "int", f, level="b", inputs=[path])
    record(f"{p}.pairs_listed", six["pairs_listed"], "int", f, level="b", inputs=[path])
    record(f"{p}.pairs_not_supported_share", six["pairs_not_supported_share"], "pct0", f, level="b", inputs=[path])
    record(f"{p}.pairs_not_supported_share.per_collection", tuple(six["pairs_not_supported_share_range"]), "pct0", f,
           level="b", inputs=[path])
    record(f"{p}.distinct_pairs_not_supported", six["distinct_pairs_not_supported"], "int", f, level="b",
           inputs=[path])
    return six


def prompt_rules():
    """Lines and rules of each guideline prompt, and how many of SIGNOR's rules come from its curation manual."""
    f = "prompt_rules"
    out = {}
    for bench in BENCHMARK:
        lines = yaml.safe_load(open(paths.PROMPTS / bench / "rule_sources.yaml"))["lines"]
        rules = [x for x in lines if x["role"] == "rule"]
        out[bench] = {"lines": len(lines), "rules": len(rules)}
        record(f"prompts.{bench}.guideline.lines", len(lines), "int", f)
        record(f"prompts.{bench}.guideline.rules", len(rules), "int", f)
        if bench == "signor":
            manual = [x for x in rules if not str(x["source"]).startswith(NOT_TASK)]
            out[bench]["from_manual"] = len(manual)
            record(f"prompts.{bench}.guideline.rules.from_manual", len(manual), "int", f)
    return out


def settings():
    """Settings the Methods state, read from the code that applies them: the characters of evidence kept, a language
    model's output limit, the bootstrap's resamples, and the calibration bins with the fewest verdicts a drawn bin has;
    the shortest full-text body kept and the passages' token budget and names per protein (build/texts.py,
    build/passages.py); the most requests GLiDE's server batches together (serving/glide/serve.sh)."""
    from build import passages, texts  # their constants only: both import nothing beyond the standard library here
    f = "settings"
    serve = (paths.ROOT / "serving" / "glide" / "serve.sh").read_text()
    max_batch = int(re.search(r"GLIDE_MAX_BATCH=\$\{GLIDE_MAX_BATCH:-(\d+)\}", serve).group(1))
    out = {"max_evidence_characters": evidence.MAX_EVIDENCE, "output_limit_tokens": language_models.MAX_OUTPUT_TOKENS,
           "bootstrap_resamples": scoring.N_RESAMPLES, "calibration_bins": list(scoring.CONFIDENCE_BINS),
           "calibration_min_bin": scoring.MIN_BIN, "fulltext_min_words": texts.MIN_WORDS,
           "passages_budget_tokens": passages.BUDGET, "passages_names_per_protein": passages.MAX_NAMES,
           "glide_max_batch": max_batch}
    record("settings.texts.min_words", texts.MIN_WORDS, "int", f, inputs=["build/texts.py"])
    record("settings.passages.budget_tokens", passages.BUDGET, "int", f, inputs=["build/passages.py"])
    record("settings.passages.names_per_protein", passages.MAX_NAMES, "int", f, inputs=["build/passages.py"])
    record("settings.glide.max_batch", max_batch, "int", f, inputs=["serving/glide/serve.sh"])
    record("settings.evidence.max_characters", out["max_evidence_characters"], "int", f)
    record("settings.language_models.output_limit", out["output_limit_tokens"], "int", f)
    record("settings.bootstrap.resamples", out["bootstrap_resamples"], "int", f)
    record("settings.calibration.bins", len(scoring.CONFIDENCE_BINS) - 1, "int", f)
    for i, edge in enumerate(scoring.CONFIDENCE_BINS):
        record(f"settings.calibration.edge{i}", edge, "s2", f)
    record("settings.calibration.min_bin", out["calibration_min_bin"], "int", f)
    return out


def main():
    results = {"sets": sets(), "study": study(), "folds": folds(), "mouse_symbols": mouse_symbols(),
               "construction": construction(), "excluded": excluded(), "cdb_sources": cdb_sources(),
               "prompt_rules": prompt_rules(), "settings": settings()}
    ledger.save("benchmarks", results)
    return [e for e in ledger.entries() if e["source"].startswith(SOURCE + ":")]


if __name__ == "__main__":
    for entry in main():
        print(entry["key"], entry["printed"] + (f" ({entry['printed_ci']})" if entry["printed_ci"] else ""))
