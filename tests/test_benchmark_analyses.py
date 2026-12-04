"""The benchmark analyses (analysis/{benchmarks,comparison,errors,thresholds,fulltext,cost_time,decision_models,
self_improvement,batching}.py) against the paper's numbers in tests/golden/paper_numbers.json and against the
manuscript.

The fast analyses run here, into a temporary outputs folder. The slow ones (every metric with its bootstrap, the other
decision models, the Bayesian model of the full text) are checked from outputs/numbers.json when `python -m analysis`
has written it, and skipped otherwise. Numbers are compared exactly, floating-point numbers up to their last bits
(`same`), in which platforms differ.
"""

import json
import math
import re

import pytest
import yaml

from analysis import batching, benchmarks, cost_time, errors, ledger, self_improvement, thresholds
from verifier import paths

GOLDEN = json.load(open(paths.ROOT / "tests" / "golden" / "paper_numbers.json"))["numbers"]
AREAS = ("benchmark", "confidence", "cost", "decision_models", "errors", "fulltext", "loop", "models", "settings",
         "steps", "thresholds", "time")
ALIAS = [(r"(.*)\.printed", r"\1"),  # the same number printed by a second script under another key
         (r"(confidence\.cdb\.\w+\.optimized)\.median\.both_(right|wrong)", r"\1.median_both_\2"),
         (r"(confidence\.cdb\.\w+\.optimized)\.median\.decision_model_right", r"\1.median_only_glide_right"),
         (r"(confidence\.cdb\.\w+\.optimized)\.median\.gpt-6_1_sol_right", r"\1.median_only_sol_right"),
         (r"(confidence\.cdb\.both\.optimized\.agreement)\.both_(right|wrong)\.n", r"\1.all.both_\2"),
         (r"(confidence\.cdb\.both\.optimized\.agreement)\.decision_model_right\.n", r"\1.all.only_glide_right"),
         (r"(confidence\.cdb\.both\.optimized\.agreement)\.gpt-6_1_sol_right\.n", r"\1.all.only_sol_right")]
ROUNDED = [(r"time\..*\.(median_s|mean_s|median_s_without_retried)", 3), (r"time\..*\.throughput\.per_hour(_range)?", 1),
           (r"loop\..*\.lower_bound", 4)]  # stored rounded by the script that wrote the golden value
NOT_RECORDED = [r"time\..*\.throughput\.hardware"]  # strings, not numbers


@pytest.fixture
def outputs(tmp_path, monkeypatch):
    """A fresh ledger and an outputs folder of its own."""
    for name, sub in (("OUTPUTS", ""), ("OUTPUT_RESULTS", "results"), ("OUTPUT_TABLES", "tables")):
        monkeypatch.setattr(paths, name, tmp_path / sub)
    ledger.clear()
    yield tmp_path
    ledger.clear()


def numbers_of(text):
    return [float(x.replace(",", "")) for x in re.findall(r"-?\d[\d,]*\.?\d*", text.replace("--", " "))]


def same(got, want):
    """Equal; a floating-point number may differ in its last bits (a platform's exp, log and sums differ there)."""
    if isinstance(want, list) and isinstance(got, list):
        return len(got) == len(want) and all(same(g, w) for g, w in zip(got, want))
    if isinstance(want, float) and isinstance(got, (int, float)) and not isinstance(got, bool):
        return math.isclose(got, want, rel_tol=1e-9, abs_tol=1e-12)
    return got == want


def check_golden(entries, areas, exclude=()):
    """Every golden key of `areas` (but those matching `exclude`, computed by an analysis not run) must be in the
    entries and equal its golden value; returns how many were compared."""
    mine = {e["key"]: e for e in entries}
    checked = 0
    for key, g in GOLDEN.items():
        if key.split(".")[0] not in areas or any(re.fullmatch(p, key) for p in NOT_RECORDED + list(exclude)):
            continue
        target = key
        for pattern, alias in ALIAS:
            if target not in mine and re.fullmatch(pattern, key):
                target = re.sub(pattern, alias, key)
        if re.fullmatch(r"(fulltext\..*\.(true|false))\.ci", key):  # an odds ratio's interval, keyed apart
            target = key[:-3] + ".or"
            if target in mine:
                assert same(mine[target]["ci"], g["value"]), key
                checked += 1
            continue
        e = mine.get(target)
        value = g.get("value")
        if e is None:
            assert isinstance(value, float) and math.isnan(value), f"{key}: not in the ledger"
            continue  # undefined (no verdict in the band): not recorded
        checked += 1
        digits = next((d for pattern, d in ROUNDED if re.fullmatch(pattern, key)), None)
        if isinstance(value, list) and len(value) == 1 and not isinstance(e["value"], list):
            value = value[0]
        if digits is not None:
            r = lambda v: [round(x, digits) for x in v] if isinstance(v, list) else round(v, digits)  # noqa: E731
            assert r(e["value"]) == value and ("ci" not in g or r(e["ci"]) == g["ci"]), key
        elif "value" in g:
            assert same(e["value"], value), key
            assert "ci" not in g or same(e["ci"], g["ci"]), key
        else:  # a number a script only printed: equal at its printed digits
            want = numbers_of(g["printed"] + " " + g.get("printed_ci", "").replace(" to ", " "))
            got = [e["value"]] + (e["ci"] or []) if "printed_ci" in g else [e["value"]]
            decimals = [len(x.split(".")[1]) if "." in x else 0 for x in re.findall(r"\d[\d,]*\.?\d*",
                        g["printed"] + " " + g.get("printed_ci", ""))]
            assert any(all(round(s * v, d) == w for v, w, d in zip(got, want, decimals)) for s in (1, 100)), key
    return checked


# ------------------------------------------------------------------------------------------------- fast analyses

def test_benchmarks_equal_golden_and_methods(outputs):
    benchmarks.main()
    assert check_golden(ledger.entries(), ("benchmark",)) == 33
    printed = {e["key"]: e["printed"] for e in ledger.entries()}
    construction = "benchmark.signor.construction"
    assert [printed[f"{construction}.{k}"] for k in ("relations", "papers", "primary.relations", "primary.papers",
                                                     "ranked", "checked", "passed", "not_passed")] == \
        ["25,014", "10,885", "22,856", "10,206", "22,735", "2,302", "1,200", "1,102"]
    assert printed[f"{construction}.left_out"] == "166" and printed[f"{construction}.with_decoy"] == "1,034"
    assert [printed[f"benchmark.excluded.{g}"] for g in ("conflict", "evidence_not_found", "protein_not_named",
                                                         "decoy_writer_flagged", "all")] == ["87", "358", "380", "61",
                                                                                              "886"]
    assert (printed["prompts.signor.guideline.rules"], printed["prompts.cdb.guideline.rules"]) == ("21", "14")
    assert (printed["benchmark.cdb.train.mouse_style"], printed["benchmark.cdb.train.mouse_style.rejected"]) == \
        ("188", "187")


def test_batching_reproduces_the_methods_sentence(outputs):
    batching.main()
    p = {e["key"].removeprefix("batching.both.glide.all."): e["printed"] for e in ledger.entries()}
    assert (p["probabilities"], p["unchanged"], p["within_small"], p["small"], p["bound"]) == \
        ("7,904", "73", "99", "0.02", "0.07")
    assert (p["verdicts_changed"], p["verdicts_changed.share"], p["max_accuracy_moved"]) == ("18", "0.2", "+0.2")
    assert (p["repeated"], p["repeated.identical"]) == ("500", "500")


def test_self_improvement_equals_golden_and_the_loops_log(outputs):
    self_improvement.main()  # asserts every fix's numbers against the loop's own log
    assert check_golden(ledger.entries(), ("loop",)) == 35


def test_cost_and_time_equal_golden(outputs):
    cost_time.main()
    assert check_golden(ledger.entries(), ("time",)) == 276
    printed = {e["key"]: e["printed"] for e in ledger.entries()}
    assert [printed[f"cost.both.{m}.optimized.multiple_of_glide"] for m in ("sol", "claude", "glm")] == \
        ["87", "301", "469"]
    assert [printed[f"time.both.{m}.optimized.multiple_of_glide"] for m in ("sol", "glm", "claude")] == \
        ["17", "21", "31"]
    assert printed["cost.both.glide.optimized.usd_per_million"] == "78"
    assert printed["time.both.glide.passages.capacity_multiple"] == "2.7"
    # GLM-5.3's cost: the tokens of its second run, every one counted by the server (Supplementary Note on cost)
    assert [printed[f"cost.{s}.glm.optimized.usd_per_million"] for s in ("both", "signor", "cdb")] == \
        ["36,327", "37,224", "35,463"]
    assert [printed[f"cost.both.glm.optimized.{k}"] for k in ("capped_replies", "share_capped_replies",
                                                               "share_reasoning_answered")] == ["119", "54", "39"]
    assert [printed[f"cost.{b}.glm.optimized.second_run_accuracy"] for b in ("signor", "cdb")] == ["87.2", "82.4"]


def test_a_run_counted_by_its_server_stops_the_cost_when_a_count_is_missing():
    run = cost_time.SERVER_COUNTED[0]
    counted = {"answered": True, "output_tokens": 30, "reasoning_tokens": 20, "reasoning_chars": 80}
    capped = {"no_answer": "output cap reached: finish length, 900 input tokens, 64000 output tokens"}
    cost_time.check_server_counted(run, "signor", "optimized", {"a": counted, "b": {"answered": False}},
                                   {"b": capped})
    for lines, res in (({"a": counted | {"reasoning_tokens": None}}, {}),
                       ({"a": counted | {"reasoning_tokens": 40}}, {}),
                       ({"b": {"answered": False}}, {"b": {"no_answer": "output cap reached: finish length"}})):
        with pytest.raises(SystemExit, match="without the server's token counts"):
            cost_time.check_server_counted(run, "signor", "optimized", lines, res)
    cost_time.check_server_counted("glm-5.3", "signor", "optimized", {"a": counted | {"reasoning_tokens": None}}, {})


def test_thresholds_equal_golden_and_the_supplementary_note(outputs):
    thresholds.main()
    others = [r"thresholds\.\w+\.(mammoth|pplx)\..*"]  # recorded by analysis/decision_models.py
    assert check_golden(ledger.entries(), ("confidence", "thresholds"), others) == 290
    p = {e["key"]: (e["printed"], e["printed_ci"]) for e in ledger.entries()}
    agreement = "confidence.{}.both.optimized.agreement.{}.{}"
    assert [p[agreement.format(b, "all", "same_verdict")][0] for b in ("signor", "cdb")] == ["704", "735"]
    for part, cells in (("all", ("75", "63", "33", "66", "73", "62")), ("true", ("74", "39", None, "52", "35", None)),
                        ("false", ("1", "24", None, "14", "38", None))):
        for bench, (glide, sol, neither) in (("signor", cells[:3]), ("cdb", cells[3:])):
            assert p[agreement.format(bench, part, "only_glide_right")][0] == glide
            assert p[agreement.format(bench, part, "only_sol_right")][0] == sol
            assert neither is None or p[agreement.format(bench, part, "both_wrong")][0] == neither
    for bench, sol, glide, precision in (("signor", ("315", "2"), ("350", "25"), ("97.5", "99.4")),
                                         ("cdb", ("350", "41"), ("367", "65"), ("86.7", "89.5"))):
        t = f"thresholds.{bench}.{{}}.optimized.verdict.{{}}"
        assert (p[t.format("sol", "true_accepted")][0], p[t.format("sol", "false_accepted")][0]) == sol
        assert (p[t.format("glide", "true_accepted")][0], p[t.format("glide", "false_accepted")][0]) == glide
        assert (p[f"thresholds.{bench}.glide.optimized.precision_at_sol_true_kept"][0],
                p[t.format("sol", "precision")][0]) == precision
    c = "confidence.both.{}.optimized.calibration_error"
    assert [p[c.format(m)][0] for m in ("glide", "glm", "claude", "sol")] == ["0.014", "0.029", "0.082", "0.122"]
    assert [p[c.format(m) + ".glide_same_statements"][0] for m in ("sol", "claude", "glm")] == ["0.014", "0.017",
                                                                                                "0.019"]
    assert [p[c.format(m) + ".diff_vs_glide"] for m in ("sol", "claude", "glm")] == \
        [("+0.108", "0.079--0.120"), ("+0.065", "0.045--0.074"), ("+0.010", "-0.010--0.026")]


def test_errors_without_proclaim_equal_golden(outputs):
    for part in (errors.confusion, errors.shared_errors, errors.binding, errors.expression, errors.excluded):
        part()
    assert check_golden(ledger.entries(), ("errors",), [r"errors\.proclaim\..*"]) == 175
    p = {e["key"]: e["printed"] for e in ledger.entries()}
    shared = "errors.{}.all.optimized.{}"
    assert [p[shared.format(b, "glide_wrong")] for b in ("signor", "cdb")] == ["96", "135"]
    assert [p[shared.format(b, "glide_and_sol_wrong")] for b in ("signor", "cdb")] == ["33", "62"]
    assert [p[shared.format(b, "share_of_glide_errors_sol_also_wrong")] for b in ("signor", "cdb")] == ["34", "46"]
    assert [p[shared.format(b, "wrong_for_every_model")] for b in ("signor", "cdb")] == ["11", "49"]
    assert [p[shared.format(b, "of_them_true")] for b in ("signor", "cdb")] == ["10", "28"]
    binding = "errors.signor.glide.{}.binding.training_half.{}.{}"
    assert [p[binding.format(m, g, k)] for m in ("guideline_passages", "optimized") for g in ("binding", "other")
            for k in ("accepted", "share")] == ["87", "52", "376", "84", "135", "80", "383", "86"]
    assert p[binding.format("optimized", "binding", "n")] == "168" and p[binding.format("optimized", "other", "n")] \
        == "445"


@pytest.mark.skipif(not all((paths.WORK / "proclaim" / name).exists() for name in ("labels.json", "counts.json")),
                    reason="needs the ProClaim-eval labels: python -m build.proclaim labels")
def test_proclaim_equals_golden_and_the_supplementary_note(outputs):
    errors.proclaim()
    assert check_golden(ledger.entries(), ("errors",), [r"errors\.(?!proclaim).*"]) == 88
    p = {e["key"]: (e["printed"], e["printed_ci"]) for e in ledger.entries()}
    right = "errors.proclaim.glide.{}.right.{}"
    assert p[right.format("optimized", "not_in_test_half")] == ("76.7", "67.5--85.4")
    assert p[right.format("plain", "not_in_test_half")] == ("69.8", "61.6--77.4")
    assert p[right.format("optimized", "all")] == ("78.9", "70.5--86.8")
    assert p[right.format("plain", "all")] == ("71.6", "63.5--79.1")
    assert p["errors.proclaim.statements.without_fulltext"][0] == "91"


# ------------------------------------------------------------------------------------------------- slow analyses

FULL = paths.OUTPUTS / "numbers.json"
FULL_COUNT = 2165  # every golden key of these areas but the 17 hardware strings and 3 undefined values


@pytest.mark.skipif(not FULL.exists(), reason="run python -m analysis first (writes outputs/numbers.json)")
def test_full_ledger_equals_golden_and_the_supplementary_note():
    entries = json.load(open(FULL))
    assert check_golden(entries, AREAS) == FULL_COUNT
    p = {e["key"]: (e["printed"], e["printed_ci"]) for e in entries}
    m = "models.{}.{}.optimized.{}"
    assert [p[m.format(b, "claude", "unanswered")][0] for b in ("signor", "cdb")] == ["66", "218"]
    assert [p[m.format(b, "claude", "unanswered_true")][0] for b in ("signor", "cdb")] == ["32", "128"]
    assert [p[m.format(b, "glm", "unanswered")][0] for b in ("signor", "cdb")] == ["44", "59"]
    assert [p[m.format(b, "glm", "unanswered_true")][0] for b in ("signor", "cdb")] == ["38", "37"]
    assert [p[m.format(b, x, "accuracy_answered")][0] for x in ("claude", "glm") for b in ("signor", "cdb")] == \
        ["96.0", "86.6", "92.9", "87.9"]
    assert [p[m.format(b, x, "accuracy_answered.glide_same_statements")][0] for x in ("claude", "glm")
            for b in ("signor", "cdb")] == ["88.5", "86.3", "89.3", "85.8"]
    assert [p[m.format(b, x, "brier_answered.diff_vs_glide")] for x in ("claude", "glm") for b in ("signor", "cdb")] \
        == [("-0.080", "-0.103---0.057"), ("-0.027", "-0.056--0.002"), ("-0.022", "-0.052--0.008"),
            ("-0.017", "-0.049--0.013")]
    resent = "models.both.claude.optimized.resent"
    assert (p[resent][0], p[resent + ".declined_again"][0], p[resent + ".declined_bio"][0],
            p[resent + ".answered"][0]) == ("283", "234", "234", "49")


# ------------------------------------------------------------------------------------------------- the rest

def test_external_numbers_are_valid_ledger_entries(outputs):
    for key, entry in yaml.safe_load(open(paths.ROOT / "analysis" / "external.yaml")).items():
        value = tuple(entry["value"]) if isinstance(entry["value"], list) else entry["value"]
        ledger.record(key, value, fmt=entry["fmt"], source=f"analysis/external.yaml:{entry['cite']}")
        assert entry["cite"] and entry["where"]


def test_threshold_tags_and_unanswered_tokens():
    assert [thresholds.tag(t) for t in (0.5, 0.7, 0.99)] == ["t05", "t07", "t099"]
    assert cost_time.unanswered_tokens("output cap reached: finish length, 0 output tokens, 9 reasoning characters",
                                       1200.0, 50) == (1200.0, cost_time.OUTPUT_LIMIT, False)
    assert cost_time.unanswered_tokens("refused: declined the request (category None)", 900.0, 50) == (900.0, 0, True)
    assert cost_time.unanswered_tokens("no valid answer in the reply: no JSON object", 800.0, 50) == (800.0, 50, False)
