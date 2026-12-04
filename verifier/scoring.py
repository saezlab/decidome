"""Scores of a model's verdicts against the gold labels: the paper's metrics, its bootstrap, calibration and thresholds.

An answer is a dict with `label`, the verdict (SUPPORT, REFUTE or NO_ANSWER), and `p`, the model's P(supported), which
is None when the model left the statement unanswered. A gold label is SUPPORT (a true statement) or REFUTE (a false
one). A set of statements is given as `gold`, a dict {statement id: gold label} in the order of the statements' file,
with `answers`, a dict {statement id: answer} that covers every statement of `gold`, and, for intervals, `groups`, a
dict {statement id: paper}.

The unanswered rule. A statement a model left unanswered (a chat model reached its output cap, refused, or gave no
valid answer) stays in every score and counts as wrong, whatever its gold label and at every threshold: it is never a
right verdict; a true one is never accepted and a false one always is; in the Brier score its probability is 0 if it
is true and 1 if it is false; when statements are ranked by P, a true one ranks below and a false one above every
answered statement. Leaving it out would drop the model's failures, which are harder than average.

Verdict and probability are separate. The verdict is the label the model states: for the decision model the label with
the higher probability, SUPPORT at a tie (P = 0.5); for a chat model the label it writes, which can disagree with the
probability it states. Accuracy, sensitivity, specificity, precision and the agreement and calibration of verdicts use
the verdict; AUPRC, AUROC, the Brier score, thresholds and curves use P.

Intervals are 95% intervals from 2,000 bootstrap resamples of whole papers (`bootstrap`), so that statements about the
same paper, which share their evidence, move together. Every interval in the paper comes from this one function; the
expert review of INDRA interactions resamples single statements within its two sampling pools (`strata`).
"""

import math
import random
from bisect import bisect_right

import numpy as np

SUPPORT, REFUTE, NO_ANSWER = "SUPPORT", "REFUTE", "NO_ANSWER"
N_RESAMPLES = 2000
CONFIDENCE_BINS = (0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 1.0)  # the last bin, 0.95 to 1.0, includes 1.0
MIN_BIN = 5  # a calibration bin with fewer statements is not drawn


# ------------------------------------------------------------------------------------------------- one answer

def answered(a):
    """Whether the model gave the statement a probability."""
    return a["p"] is not None


def is_right(a, gold_label):
    """Whether the verdict is right. An unanswered statement is wrong whatever its label."""
    return answered(a) and a["label"] == gold_label


def accepted(a, gold_label, threshold=None):
    """Whether the statement is accepted: by the stated verdict, or with a `threshold` when P >= threshold. An
    unanswered statement is accepted when it is false and rejected when it is true, so that it is wrong either way."""
    if not answered(a):
        return gold_label != SUPPORT
    if threshold is None:
        return a["label"] == SUPPORT
    return a["p"] >= threshold


def probability(a, gold_label):
    """P(supported) for the Brier score: the model's P, or the worst value for an unanswered statement (0 if it is
    true, 1 if it is false)."""
    if answered(a):
        return a["p"]
    return 0.0 if gold_label == SUPPORT else 1.0


def ranking_score(a, gold_label):
    """P(supported) for ranking the statements (AUPRC, AUROC): the model's P, or for an unanswered statement -1 if it
    is true and 2 if it is false, below and above every probability, so that it is the last true and the first false
    statement accepted."""
    if answered(a):
        return a["p"]
    return -1.0 if gold_label == SUPPORT else 2.0


def confidence(a):
    """The probability the model gives its own verdict: P for a SUPPORT verdict, 1 - P for any other. It is below 0.5
    only where a chat model states a verdict against its own P. Defined for answered statements only."""
    return a["p"] if a["label"] == SUPPORT else 1 - a["p"]


def brier(a, gold_label):
    """The Brier score of one statement, summed over the two labels: (p - y)^2 + ((1 - p) - (1 - y))^2 = 2 (p - y)^2,
    from 0 (certain and right) to 2 (certain and wrong); y is 1 for a true statement."""
    return 2 * (probability(a, gold_label) - (gold_label == SUPPORT)) ** 2


# ------------------------------------------------------------------------------------------------- primitives

def mean(values):
    """The mean, NaN for no values."""
    values = list(values)
    return sum(values) / len(values) if values else float("nan")


def average_precision(scores, positives):
    """Area under the precision-recall curve as a step sum over the distinct scores, a run of tied scores forming one
    step (the definition of scikit-learn's average_precision_score); `positives` flags the positive statements. NaN
    without a positive statement."""
    n_pos = sum(positives)
    if not n_pos:
        return float("nan")
    order = sorted(zip(scores, positives), key=lambda x: -x[0])
    ap = tp = fp = recall_before = 0.0
    i = 0
    while i < len(order):
        score = order[i][0]
        while i < len(order) and order[i][0] == score:
            tp, fp, i = tp + order[i][1], fp + 1 - order[i][1], i + 1
        recall = tp / n_pos
        ap += (recall - recall_before) * tp / (tp + fp)
        recall_before = recall
    return ap


def auroc(scores, positives, weights=None):
    """Area under the ROC curve: the probability that a positive statement scores higher than a negative one, a tie
    counting one half. With `weights`, each pair of a positive and a negative statement counts with the product of
    their weights (used where statements were sampled at different rates). It is computed as the trapezoid area under
    the curve's corners (`roc_points`), the way scikit-learn's roc_auc_score computes it, so that the paper's values
    are matched to the last digit. NaN if either class is empty."""
    if all(positives) or not any(positives):
        return float("nan")
    fpr, tpr = roc_points(scores, positives, weights)
    return float(np.trapezoid(tpr, fpr))


def mcnemar(only_a, only_b):
    """Exact two-sided McNemar test: the probability of a split of the discordant statements at least as uneven as
    (only_a, only_b) if each were equally likely to go either way."""
    n = only_a + only_b
    if not n:
        return 1.0
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(min(only_a, only_b) + 1)) / 2 ** n)


# ------------------------------------------------------------------------------------------------- the bootstrap

def _quantile(values, q):
    """The bootstrap bound at q of sorted values: as many values are cut below a lower bound (q < 0.5) as above the
    matching upper bound, int(q n) of n."""
    n = len(values)
    return values[int(q * n)] if q < 0.5 else values[int(q * n) - 1]


def _blocks(ids, groups):
    """The statements grouped by `groups`, the groups in the order in which `ids` first meet them."""
    by_group = {}
    for k in ids:
        by_group.setdefault(groups[k], []).append(k)
    return list(by_group.values())


def bootstrap(ids, groups, statistic, n=N_RESAMPLES, seed=0, strata=None, bounds=(0.025, 0.975)):
    """The paper's bootstrap: an interval for statistic(ids) from `n` resamples of whole groups (papers).

    Each resample draws as many groups as there are, with replacement (random.Random(seed).choices), and passes the
    statements of the drawn groups, in the order drawn, to `statistic`. With `strata` ({id: stratum}), groups are
    drawn within each stratum, as many as it has, the strata in the order in which `ids` first meet them. Resamples on
    which the statistic is undefined (NaN) are dropped. Returns the sorted values at `bounds`: the default is the
    two-sided 95% interval, (0.05,) the one-sided lower 95% bound. The draws depend on the order of `ids`, which is
    therefore the order of the statements' file.
    """
    if strata is None:
        layers = [_blocks(ids, groups)]
    else:
        by_stratum = {}
        for k in ids:
            by_stratum.setdefault(strata[k], []).append(k)
        layers = [_blocks(members, groups) for members in by_stratum.values()]
    rng, values = random.Random(seed), []
    for _ in range(n):
        picked = [k for blocks in layers for block in rng.choices(blocks, k=len(blocks)) for k in block]
        values.append(statistic(picked))
    values = sorted(v for v in values if not math.isnan(v))
    return tuple(_quantile(values, q) for q in bounds)


# ------------------------------------------------------------------------------------------------- metrics of a set

def _positive_class(gold_label, positive):
    """Whether a statement is in the positive class: true statements when acceptance is positive, false ones when
    rejection is."""
    if positive not in ("accept", "reject"):
        raise ValueError(f"positive must be 'accept' or 'reject', not {positive!r}")
    return (gold_label == SUPPORT) == (positive == "accept")


def accuracy(gold, answers, ids=None):
    """The share of right verdicts."""
    ids = list(gold) if ids is None else ids
    return mean(is_right(answers[k], gold[k]) for k in ids)


def sensitivity(gold, answers, ids=None, positive="accept"):
    """The share of right verdicts on the statements of the positive class: true statements accepted, or with
    positive="reject" (the Supplementary Table of metrics, the rejection curves) false statements rejected."""
    ids = list(gold) if ids is None else ids
    return accuracy(gold, answers, [k for k in ids if _positive_class(gold[k], positive)])


def specificity(gold, answers, ids=None, positive="accept"):
    """The share of right verdicts on the statements of the negative class."""
    ids = list(gold) if ids is None else ids
    return accuracy(gold, answers, [k for k in ids if not _positive_class(gold[k], positive)])


def precision(gold, answers, ids=None, positive="accept"):
    """The share of the positive verdicts that are right: of the accepted statements, the true ones; or with
    positive="reject", of the rejected statements, the false ones. An unanswered statement is a wrong verdict: a false
    one counts as accepted, a true one as rejected."""
    ids = list(gold) if ids is None else ids
    said = [k for k in ids if accepted(answers[k], gold[k]) == (positive == "accept")]
    return mean(_positive_class(gold[k], positive) for k in said)


def auprc(gold, answers, ids=None, positive="accept"):
    """Average precision of the statements ranked by P(supported) (`ranking_score`), true statements positive; or with
    positive="reject", ranked by 1 - P, false statements positive."""
    ids = list(gold) if ids is None else ids
    if positive == "accept":
        return average_precision([ranking_score(answers[k], gold[k]) for k in ids], [gold[k] == SUPPORT for k in ids])
    return average_precision([1 - ranking_score(answers[k], gold[k]) for k in ids], [gold[k] != SUPPORT for k in ids])


def auroc_of(gold, answers, ids=None):
    """AUROC of P(supported) (`ranking_score`) for the true statements; the same whichever class is positive."""
    ids = list(gold) if ids is None else ids
    return auroc([ranking_score(answers[k], gold[k]) for k in ids], [gold[k] == SUPPORT for k in ids])


def brier_of(gold, answers, ids=None):
    """The mean Brier score (0 to 2)."""
    ids = list(gold) if ids is None else ids
    return mean(brier(answers[k], gold[k]) for k in ids)


def _covered(gold, answers):
    missing = [k for k in gold if k not in answers]
    if missing:
        raise ValueError(f"{len(missing)} statements have no answer, e.g. {missing[0]}")
    return list(gold)


def scores(gold, answers, groups, positive="accept"):
    """One row of a results table: the counts, and accuracy, sensitivity, specificity, precision, AUPRC, AUROC and the
    Brier score, each with its 95% interval (key + "_ci"). Sensitivity and specificity are resampled on the statements
    of their class only. `positive` is "accept" (true statements positive, as in the reports) or "reject" (false
    statements positive, as in the Supplementary Table of metrics); accuracy, AUROC and Brier do not depend on it."""
    ids = _covered(gold, answers)
    pos = [k for k in ids if _positive_class(gold[k], positive)]
    neg = [k for k in ids if not _positive_class(gold[k], positive)]
    out = {"n": len(ids), "n_true": sum(gold[k] == SUPPORT for k in ids), "n_false": sum(gold[k] != SUPPORT for k in ids),
           "unanswered": sum(not answered(answers[k]) for k in ids)}
    metrics = [("accuracy", lambda ks: accuracy(gold, answers, ks), ids),
               ("sensitivity", lambda ks: sensitivity(gold, answers, ks, positive), pos),
               ("specificity", lambda ks: specificity(gold, answers, ks, positive), neg),
               ("precision", lambda ks: precision(gold, answers, ks, positive), ids),
               ("auprc", lambda ks: auprc(gold, answers, ks, positive), ids),
               ("auroc", lambda ks: auroc_of(gold, answers, ks), ids),
               ("brier", lambda ks: brier_of(gold, answers, ks), ids)]
    for name, statistic, on in metrics:
        out[name] = statistic(on)
        out[name + "_ci"] = bootstrap(on, groups, statistic)
    out["calls"] = mean(answers[k].get("calls", 1) for k in ids)
    return out


def paired(gold, a, b, groups):
    """Answers `a` against answers `b` on the same statements: the accuracy of each and their difference (a minus b,
    in shares) with its interval; the Brier gain (b's score minus a's, positive when a is better) with its interval;
    exact McNemar on the statements only one gets right (right only with a, right only with b, p); and the Brier gain
    on the statements whose probability changed."""
    ids = _covered(gold, a)
    _covered(gold, b)
    right_a = {k: is_right(a[k], gold[k]) for k in ids}
    right_b = {k: is_right(b[k], gold[k]) for k in ids}
    diff = {k: right_a[k] - right_b[k] for k in ids}
    gain = {k: brier(b[k], gold[k]) - brier(a[k], gold[k]) for k in ids}
    mean_of = lambda values: (lambda ks: mean(values[k] for k in ks))
    only_a, only_b = sum(d == 1 for d in diff.values()), sum(d == -1 for d in diff.values())
    changed = [k for k in ids if probability(a[k], gold[k]) != probability(b[k], gold[k])]
    return {"n": len(ids), "accuracy_a": mean(right_a.values()), "accuracy_b": mean(right_b.values()),
            "accuracy_diff": mean_of(diff)(ids), "accuracy_diff_ci": bootstrap(ids, groups, mean_of(diff)),
            "brier_gain": mean_of(gain)(ids), "brier_gain_ci": bootstrap(ids, groups, mean_of(gain)),
            "mcnemar": (only_a, only_b, mcnemar(only_a, only_b)), "n_changed": len(changed),
            "brier_gain_changed": mean_of(gain)(changed) if changed else 0.0,
            "brier_gain_changed_ci": bootstrap(changed, groups, mean_of(gain)) if changed else (0.0, 0.0)}


# ------------------------------------------------------------------------------------------------- calibration

def confidence_bin(c):
    """The index of a confidence's bin in CONFIDENCE_BINS (0 for 0.5 to 0.6, ..., 5 for 0.95 to 1.0); -1 for a
    confidence below 0.5, a verdict stated against the model's own P, which forms a bin of its own."""
    if c < CONFIDENCE_BINS[0]:
        return -1
    return min(bisect_right(CONFIDENCE_BINS, c) - 1, len(CONFIDENCE_BINS) - 2)


def calibration_bins(conf, right, min_n=MIN_BIN):
    """Per confidence bin with statements, in bin order: its edges, the number and share of verdicts in it, their mean
    confidence and the share that are right, and whether it is drawn (at least `min_n` verdicts)."""
    by_bin = {}
    for c, r in zip(conf, right):
        by_bin.setdefault(confidence_bin(c), []).append((c, r))
    out = []
    for b in sorted(by_bin):
        rows = by_bin[b]
        edges = (0.0, CONFIDENCE_BINS[0]) if b < 0 else (CONFIDENCE_BINS[b], CONFIDENCE_BINS[b + 1])
        out.append({"bin": edges, "n": len(rows), "share": len(rows) / len(conf),
                    "mean_confidence": mean(c for c, _ in rows), "accuracy": mean(r for _, r in rows),
                    "drawn": len(rows) >= min_n})
    return out


def calibration_error(conf, right):
    """Expected calibration error over the confidence bins: the mean over verdicts of the absolute gap between the
    share of right verdicts in the verdict's bin and the bin's mean confidence. 0 when every bin is right as often as
    it is confident."""
    return sum(b["share"] * abs(b["accuracy"] - b["mean_confidence"]) for b in calibration_bins(conf, right, 0))


# ------------------------------------------------------------------------------------------------- thresholds

def at_threshold(answers, gold, t):
    """(true statements accepted, false statements accepted) when every answered statement with P >= t is accepted;
    with t None, by the stated verdicts. An unanswered false statement is always accepted, a true one never."""
    tp = sum(1 for k, g in gold.items() if g == SUPPORT and accepted(answers[k], g, t))
    fp = sum(1 for k, g in gold.items() if g != SUPPORT and accepted(answers[k], g, t))
    return tp, fp


def _operating_points(answers, gold):
    """(true accepted, false accepted) as the threshold falls through every stated P, from accepting no answered
    statement (only the unanswered false ones) to accepting all."""
    fp0 = sum(1 for k, g in gold.items() if g != SUPPORT and not answered(answers[k]))
    answered_ = [(answers[k]["p"], g == SUPPORT) for k, g in gold.items() if answered(answers[k])]
    points = [(0, fp0)]
    for t in sorted({p for p, _ in answered_}, reverse=True):
        points.append((sum(1 for p, y in answered_ if y and p >= t), fp0 + sum(1 for p, y in answered_ if not y and p >= t)))
    return points


def acceptance_curve(answers, gold):
    """The precision-recall curve of acceptance, (recall, precision) lists: as the threshold on P falls, the share of
    true statements kept against the share of accepted statements that are true. Between two operating points the
    curve is interpolated in counts (true and false statements accepted), as random tie-breaking among statements of
    equal P would give, with up to 40 points per step. It starts where only the unanswered false statements are
    accepted, or, if there are none, at the first threshold that accepts anything."""
    n_true = sum(g == SUPPORT for g in gold.values())
    points = _operating_points(answers, gold)
    tp, fp = [], []
    for (a_tp, a_fp), (b_tp, b_fp) in zip(points, points[1:]):
        if a_tp + a_fp == 0:
            tp.append(b_tp), fp.append(b_fp)
            continue
        f = np.linspace(0, 1, max(2, min(40, b_tp - a_tp + b_fp - a_fp + 1)))
        tp.extend(a_tp + f * (b_tp - a_tp)), fp.extend(a_fp + f * (b_fp - a_fp))
    tp, fp = np.array(tp, float), np.array(fp, float)
    return (tp / n_true).tolist(), (tp / (tp + fp)).tolist()


def _cumulative(scores, positives, weights=None):
    """(true positives, false positives) accumulated from the highest score down, at the last statement of each run
    of equal scores; with `weights`, sums of weights. Ties are taken in reverse input order and the sums are running
    sums, as in scikit-learn, so that the curves and areas equal its values to the last digit."""
    order = sorted(range(len(scores)), key=lambda i: scores[i])[::-1]
    tps, fps = [], []
    tp = fp = 0
    for j, i in enumerate(order):
        w = 1 if weights is None else weights[i]
        if positives[i]:
            tp += w
        else:
            fp += w
        if j + 1 == len(order) or scores[order[j + 1]] != scores[i]:
            tps.append(tp), fps.append(fp)
    return tps, fps


def pr_points(scores, positives):
    """The operating points of a precision-recall curve, (recall, precision), from the lowest threshold (recall 1) to
    the highest; the steps scikit-learn's precision_recall_curve draws, without its added end point (recall 0,
    precision 1), which no threshold gives."""
    tps, fps = _cumulative(scores, positives)
    recall = [tp / tps[-1] for tp in tps]
    prec = [tp / (tp + fp) for tp, fp in zip(tps, fps)]
    return recall[::-1], prec[::-1]


def roc_points(scores, positives, weights=None):
    """The points of a ROC curve, (false positive rate, true positive rate), from (0, 0) up, keeping only its corners:
    a point where the curve runs straight on is dropped (the points scikit-learn's roc_curve returns by default)."""
    tps, fps = _cumulative(scores, positives, weights)
    second = lambda v: [(v[i + 2] - v[i + 1]) - (v[i + 1] - v[i]) for i in range(len(v) - 2)]
    if len(tps) > 2:
        bends = [a or b for a, b in zip(second(fps), second(tps))]
        keep = [0] + [i + 1 for i, bend in enumerate(bends) if bend] + [len(tps) - 1]
        tps, fps = [tps[i] for i in keep], [fps[i] for i in keep]
    tps, fps = [0] + tps, [0] + fps
    return [fp / fps[-1] for fp in fps], [tp / tps[-1] for tp in tps]
