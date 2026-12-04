"""The scores (verifier/scoring.py): the unanswered rule, the metrics, the bootstrap, calibration and thresholds.

The reference functions below (`paper_resample`, `paper_loop_bound`) are the resampling code the paper's intervals and
the self-improvement loop's keep rule were computed with, kept here to pin the bootstrap's draws to them.
The golden tests at the end recompute published values from the shipped answers and compare them with the paper's
numbers in tests/golden/paper_numbers.json.
"""

import json
import math
import random
from pathlib import Path

import pytest
from sklearn.metrics import average_precision_score, precision_recall_curve, roc_auc_score, roc_curve

from verifier import answers, paths, scoring as S

T, F = "SUPPORT", "REFUTE"
GOLDEN = Path(__file__).parent / "golden" / "paper_numbers.json"


def ans(label, p):
    return {"label": label, "p": p}


UNANSWERED = ans("NO_ANSWER", None)


# ------------------------------------------------------------------------------------------- the unanswered rule

def test_an_unanswered_statement_is_wrong_whatever_its_label_and_at_every_threshold():
    for gold in (T, F):
        assert not S.is_right(UNANSWERED, gold)
        assert S.accepted(UNANSWERED, gold) == (gold == F)
        for t in (0.0, 0.5, 1.0):
            assert S.accepted(UNANSWERED, gold, t) == (gold == F)
    assert S.probability(UNANSWERED, T) == 0.0 and S.probability(UNANSWERED, F) == 1.0
    assert S.brier(UNANSWERED, T) == 2.0 and S.brier(UNANSWERED, F) == 2.0
    assert S.ranking_score(UNANSWERED, T) < 0 and S.ranking_score(UNANSWERED, F) > 1


def test_verdict_and_probability_are_separate():
    stated_against_p = ans(F, 0.7)  # a chat model can state a verdict against its own probability
    assert not S.is_right(stated_against_p, T) and not S.accepted(stated_against_p, T)
    assert S.accepted(stated_against_p, T, 0.5)  # a threshold reads P
    assert S.confidence(stated_against_p) == pytest.approx(0.3)
    assert S.confidence(ans(T, 0.5)) == 0.5  # the decision model's tie is SUPPORT


def test_metrics_count_unanswered_statements_as_wrong():
    gold = {"a": T, "b": T, "c": F, "d": F}
    a = {"a": ans(T, 0.9), "b": UNANSWERED, "c": ans(F, 0.2), "d": UNANSWERED}
    assert S.accuracy(gold, a) == 0.5
    assert S.sensitivity(gold, a) == 0.5 and S.specificity(gold, a) == 0.5
    assert S.precision(gold, a) == 0.5  # accepted: a (true) and d (unanswered false)
    assert S.precision(gold, a, positive="reject") == 0.5  # rejected: c (false) and b (unanswered true)
    assert S.sensitivity(gold, a, positive="reject") == 0.5  # false statements rejected
    assert S.brier_of(gold, a) == pytest.approx((2 * 0.01 + 2 + 2 * 0.04 + 2) / 4)
    # ranked by P, the unanswered true statement comes last and the unanswered false one first
    assert S.auprc(gold, a) == pytest.approx(average_precision_score([1, 1, 0, 0], [0.9, -1, 0.2, 2]))
    assert S.auroc_of(gold, a) == 0.25  # only a (0.9) outranks a false statement (c, 0.2)


def test_scores_and_paired():
    gold = {"a": T, "b": F, "c": T, "d": F}
    groups = {k: k for k in gold}
    good = {k: ans(g, 0.9 if g == T else 0.1) for k, g in gold.items()}
    bad = {k: ans(T, 0.6) for k in gold}
    s = S.scores(gold, good, groups)
    assert s["accuracy"] == 1 and s["sensitivity"] == 1 and s["brier"] == pytest.approx(0.02)
    assert s["n"] == 4 and s["unanswered"] == 0 and s["accuracy_ci"] == (1, 1)
    p = S.paired(gold, good, bad, groups)
    assert p["brier_gain"] > 0 and p["mcnemar"][:2] == (2, 0) and p["accuracy_diff"] == 0.5
    assert p["accuracy_a"] == 1 and p["accuracy_b"] == 0.5
    with pytest.raises(ValueError):
        S.scores(gold, {"a": good["a"]}, groups)
    with pytest.raises(ValueError):
        S.precision(gold, good, positive="true")


def test_mcnemar_is_the_exact_two_sided_binomial_test():
    from scipy.stats import binomtest
    for x, y in ((0, 0), (3, 0), (12, 5), (40, 41), (7, 25)):
        expected = binomtest(x, x + y, 0.5).pvalue if x + y else 1.0
        assert S.mcnemar(x, y) == pytest.approx(expected, abs=1e-12)


# ------------------------------------------------------------------------------------------- AUPRC and AUROC

def test_average_precision_matches_scikit_learn_with_ties():
    ps = [0.9, 0.8, 0.8, 0.7, 0.4, 0.4, 0.2, 0.1]
    ys = [1, 0, 1, 1, 0, 1, 0, 0]
    assert S.average_precision([1.0, 0.0], [1, 0]) == 1.0
    assert S.average_precision(ps, ys) == pytest.approx(average_precision_score(ys, ps), abs=1e-12)
    assert math.isnan(S.average_precision([0.3, 0.2], [0, 0]))


def test_auroc_equals_scikit_learn_to_the_last_digit_with_ties_and_weights():
    rng = random.Random(1)
    for _ in range(50):
        n = rng.randint(2, 60)
        scores = [rng.choice([0.1, 0.2, 0.5, 0.5, 0.9, rng.random()]) for _ in range(n)]
        ys = [rng.random() < 0.5 for _ in range(n)]
        if len(set(ys)) < 2:
            continue
        weights = [rng.choice([6.0, 370 / 30]) for _ in range(n)]
        assert S.auroc(scores, ys) == roc_auc_score(ys, scores)
        assert S.auroc(scores, ys, weights) == roc_auc_score(ys, scores, sample_weight=weights)
    assert math.isnan(S.auroc([0.1, 0.2], [True, True]))


def test_curve_points_match_scikit_learn():
    rng = random.Random(2)
    scores = [rng.choice([0.05, 0.2, 0.5, 0.8, 0.95, 2.0, -1.0, rng.random()]) for _ in range(300)]
    ys = [rng.random() < 0.5 for _ in range(300)]
    precision, recall, _ = precision_recall_curve(ys, scores)
    assert S.pr_points(scores, ys) == (recall[:-1].tolist(), precision[:-1].tolist())
    fpr, tpr, _ = roc_curve(ys, scores)
    assert S.roc_points(scores, ys) == (fpr.tolist(), tpr.tolist())


# ------------------------------------------------------------------------------------------- the bootstrap

def paper_resample(ids, groups, fn, n=2000, seed=0):
    """The paper's paper-level bootstrap."""
    by_group = {}
    for k in ids:
        by_group.setdefault(groups[k], []).append(k)
    blocks = list(by_group.values())
    rng, values = random.Random(seed), []
    for _ in range(n):
        picked = [k for block in rng.choices(blocks, k=len(blocks)) for k in block]
        values.append(fn(picked))
    values.sort()
    return values[int(0.025 * n)], values[int(0.975 * n) - 1]


def paper_loop_bound(diffs, papers, n=2000, seed=0):
    """The self-improvement loop's one-sided lower 95% bound: per-paper sums drawn, mean as a ratio of sums."""
    by_paper = {}
    for d, p in zip(diffs, papers):
        by_paper.setdefault(p, []).append(d)
    totals = [(sum(v), len(v)) for v in by_paper.values()]
    rng, means = random.Random(seed), []
    for _ in range(n):
        picked = rng.choices(totals, k=len(totals))
        means.append(sum(t for t, _ in picked) / sum(k for _, k in picked))
    means.sort()
    return means[int(0.05 * n)]


def toy(n=300, seed=3):
    rng = random.Random(seed)
    ids = [f"s{i}" for i in range(n)]
    groups = {k: f"p{rng.randint(0, n // 3)}" for k in ids}
    right = {k: rng.random() < 0.8 for k in ids}
    return ids, groups, right


def test_bootstrap_reproduces_the_papers_draws():
    ids, groups, right = toy()
    acc = lambda ks: S.mean(right[k] for k in ks)
    assert S.bootstrap(ids, groups, acc) == paper_resample(ids, groups, acc)
    assert S.bootstrap(ids, groups, acc, n=500, seed=7) == paper_resample(ids, groups, acc, n=500, seed=7)
    # one stratum is the same as none
    assert S.bootstrap(ids, groups, acc, strata={k: "all" for k in ids}) == S.bootstrap(ids, groups, acc)


def test_bootstrap_depends_on_the_order_of_the_statements():
    ids, groups, right = toy()
    acc = lambda ks: S.mean(right[k] for k in ks)
    shuffled = ids[:]
    random.Random(0).shuffle(shuffled)
    assert S.bootstrap(shuffled, groups, acc) != S.bootstrap(ids, groups, acc)


def test_one_sided_bound_is_the_loops_keep_rule():
    ids, groups, right = toy()
    other = {k: random.Random(hash(k) % 1000).random() < 0.75 for k in ids}
    diff = {k: right[k] - other[k] for k in ids}
    bound = S.bootstrap(ids, groups, lambda ks: S.mean(diff[k] for k in ks), bounds=(0.05,))[0]
    assert bound == pytest.approx(paper_loop_bound([diff[k] for k in ids], [groups[k] for k in ids]), abs=1e-12)


def test_bootstrap_drops_undefined_resamples():
    ids = [f"s{i}" for i in range(20)]
    groups = {k: k for k in ids}
    rare = {k: k == "s0" for k in ids}  # most resamples have no positive statement
    lo, hi = S.bootstrap(ids, groups, lambda ks: 1.0 if any(rare[k] for k in ks) else float("nan"))
    assert lo == hi == 1.0


# ------------------------------------------------------------------------------------------- calibration

def test_confidence_bins():
    assert [S.confidence_bin(c) for c in (0.3, 0.5, 0.59, 0.6, 0.94, 0.95, 0.999, 1.0)] == [-1, 0, 0, 1, 4, 5, 5, 5]
    bins = S.calibration_bins([0.55, 0.55, 0.97, 0.99, 1.0, 1.0, 1.0, 0.4], [1, 0, 1, 1, 1, 1, 0, 0])
    assert [(b["bin"], b["n"], b["drawn"]) for b in bins] == [((0.0, 0.5), 1, False), ((0.5, 0.6), 2, False),
                                                             ((0.95, 1.0), 5, True)]
    assert bins[2]["accuracy"] == 0.8 and bins[2]["share"] == 5 / 8


def test_calibration_error():
    assert S.calibration_error([0.55, 0.55], [1, 0]) == pytest.approx(0.05)
    assert S.calibration_error([1.0, 1.0, 0.95, 0.95], [1, 1, 1, 0]) == pytest.approx(0.5 * 0 + 0.5 * 0.45)
    conf, right = [0.6, 0.65, 0.97, 0.97, 0.3], [1, 0, 1, 1, 1]
    expected = 0.4 * abs(0.5 - 0.625) + 0.4 * abs(1 - 0.97) + 0.2 * abs(1 - 0.3)
    assert S.calibration_error(conf, right) == pytest.approx(expected)


# ------------------------------------------------------------------------------------------- thresholds

def test_thresholds_and_curves():
    gold = {"a": T, "b": T, "c": T, "d": F, "e": F, "f": F}
    a = {"a": ans(T, 0.9), "b": ans(T, 0.6), "c": UNANSWERED, "d": ans(T, 0.6), "e": ans(F, 0.2), "f": UNANSWERED}
    assert S.at_threshold(a, gold, None) == (2, 2)
    assert S.at_threshold(a, gold, 0.7) == (1, 1)
    assert S.at_threshold(a, gold, 0.0) == (2, 3)
    recall, precision = S.acceptance_curve(a, gold)
    assert recall[0] == 0 and precision[0] == 0  # before any answer: only the unanswered false f is accepted
    assert recall[1] == pytest.approx(1 / 3) and precision[1] == 0.5  # P >= 0.9: a, and f
    assert recall[-1] == pytest.approx(2 / 3) and precision[-1] == pytest.approx(2 / 5)


# ------------------------------------------------------------------------------------------- golden values

def shipped():
    return (paths.RESULTS / "answers" / "glide" / "cdb" / "guideline_passages_test.jsonl").exists()


@pytest.mark.skipif(not shipped(), reason="needs the shipped answers (results/answers/)")
def test_golden_metrics_row_and_paired_difference():
    golden = json.load(open(GOLDEN))["numbers"]
    gold, papers = answers.labels("cdb", "test")
    row = S.scores(gold, answers.answers("glide", "cdb", "guideline_passages", "test"), papers, "reject")
    for metric in ("accuracy", "sensitivity", "specificity", "precision", "auprc", "auroc", "brier"):
        g = golden[f"models.cdb.glide.optimized.{metric}"]
        assert row[metric] == g["value"] and list(row[metric + "_ci"]) == g["ci"]
    row = S.scores(gold, answers.answers("glide", "cdb", "guideline_passages", "test"), papers, "accept")
    for metric in ("sensitivity", "specificity", "precision", "auprc"):
        g = golden[f"models.cdb.glide.optimized.{metric}.accept"]
        assert row[metric] == g["value"] and list(row[metric + "_ci"]) == g["ci"]
    gold, papers = answers.labels("signor", "test")
    p = S.paired(gold, answers.answers("glide", "signor", "optimized", "test"),
                 answers.answers("glide", "signor", "guideline_passages", "test"), papers)
    g = golden["steps.signor.glide.fix.diff"]
    assert p["accuracy_diff"] == g["value"] and list(p["accuracy_diff_ci"]) == g["ci"]


@pytest.mark.skipif(not shipped(), reason="needs the shipped answers (results/answers/)")
def test_golden_calibration_error_interval_for_glm():
    """The interval the text's 'not for GLM-5.3' rests on, as printed."""
    golden = json.load(open(GOLDEN))["numbers"]["confidence.both.glm.optimized.calibration_error.diff_vs_glide"]
    gold, papers, glm = answers.pooled("glm-5.3")
    _, _, glide = answers.pooled("glide")
    ids = [k for k in gold if S.answered(glm[k])]
    error = lambda a, ks: S.calibration_error([S.confidence(a[k]) for k in ks], [S.is_right(a[k], gold[k]) for k in ks])
    diff = lambda ks: error(glm, ks) - error(glide, ks)
    lo, hi = S.bootstrap(ids, papers, diff)
    assert (f"{diff(ids):+.3f}", f"{lo:+.3f} to {hi:+.3f}") == (golden["printed"], golden["printed_ci"])
