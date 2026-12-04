"""The decision model judging from the abstract alone and with the paper: panel c of Fig. fig:two, the display item on
raising the decision model's accuracy and checking text-mined interactions (brief_fig2.pdf,
figures/display_accuracy_interactions.py).

Left, per benchmark, the share of verdicts right from the title and abstract alone and with the paper, on the test
statements whose paper has an open-access full text, the arrow carrying the gain in points (abstract_vs_paper.gains,
from the chart that Supplementary Fig. fig:fulltext is cut from). Right, one pie per benchmark: the share of its
statements whose paper has such a full text, the share the left side covers. SIGNOR's synthetic false statements are
left out, so SIGNOR is its curated relations (the true statements of its test half, 185 of 421 with a full text);
connectomeDB2025 is every accepted and rejected pair. Supplementary Fig. fig:fulltext keeps every statement: both
benchmarks together, and the odds ratio on each.

Draws outputs/results/fulltext.json (`abstract_against_paper_not_synthetic`, analysis/fulltext.py); computes only
layout. Writes outputs/figures/panels/abstract_paper.pdf, the strip of the display item that the panel fills, and its
numbers by panel.

    python -m figures.abstract_paper_panel
"""

import json

from analysis.comparison import BENCHMARK
from analysis.ledger import printed
from figures import style as S
from figures.abstract_vs_paper import PREFIX, gains, placing
from verifier import paths

NAME = f"{S.PANELS}/abstract_paper"
W, H = S.TEXT_WIDTH, 51.2  # mm: the strip of the display item that the panel fills
PIE, PIE_TOP = 25.0, 15.8  # mm: a pie's diameter and its top edge
QUALIFIER = {"signor": ".true", "cdb": ""}  # the statements kept: SIGNOR's true ones, every connectomeDB2025 pair
N_ALL = {"signor": "benchmark.signor.test_half.positive", "cdb": "benchmark.cdb.test_half.statements"}
WITH_FULLTEXT = {"signor": f"{PREFIX.format('signor')}.true.n", "cdb": "fulltext.cdb.test.with_fulltext"}


def shown(numbers, key, value, fmt):
    """The text a figure prints for a ledger value, noted for the sidecar."""
    numbers[key] = printed(value, fmt)
    return numbers[key]


def main():
    S.apply()
    groups = json.load(open(paths.OUTPUT_RESULTS / "fulltext.json"))["abstract_against_paper_not_synthetic"]
    numbers = {}
    fig = S.figure(W, H)
    box, text = placing(fig)
    # left: per benchmark, from the abstract alone to the paper
    text(4, 12, "Statements with a full text: correct verdicts", fontsize=S.LABEL, fontweight="bold")
    rows = []
    for bench, name in BENCHMARK.items():
        g, key = groups[bench], PREFIX.format(bench) + QUALIFIER[bench]
        rows.append((name, 100 * g["accuracy_abstract"], 100 * g["accuracy_paper"],
                     shown(numbers, f"{key}.accuracy_abstract", g["accuracy_abstract"], "pct1"),
                     shown(numbers, f"{key}.accuracy_paper", g["accuracy_paper"], "pct1"),
                     shown(numbers, f"{key}.diff", g["diff"], "pts1")))
    gains(box(28.44, 18.24, 49, 21.5), rows)
    # right: the share of each benchmark's statements whose paper has an open-access full text
    text(90.5, 12, "Statements whose paper is open access", fontsize=S.LABEL, fontweight="bold")
    for i, (bench, name) in enumerate(BENCHMARK.items()):
        g, left = groups[bench], 92.5 + 35.5 * i
        ax = box(left, PIE_TOP, PIE, PIE)
        ax.pie([g["n"], g["n_all"] - g["n"]], colors=[S.PAPER_READ, S.GRID], startangle=90, counterclock=False,
               radius=1.25, wedgeprops={"edgecolor": "white", "linewidth": 1.0})  # 1.25: the pie fills its box
        ax.set_aspect("equal")
        # the share of the statements kept equals the share of all test statements: a SIGNOR paper gives one true
        # statement and one decoy
        share = shown(numbers, f"fulltext.{bench}.test.with_fulltext.share", g["n"] / g["n_all"], "pct0")
        n = shown(numbers, WITH_FULLTEXT[bench], g["n"], "int")
        n_all = shown(numbers, N_ALL[bench], g["n_all"], "int")
        text(left + PIE / 2, PIE_TOP + PIE + 3.3, name, fontsize=S.TICK, fontweight="bold", ha="center")
        text(left + PIE / 2, PIE_TOP + PIE + 6.7, f"{share}% ({n} of {n_all})", fontsize=S.TICK, ha="center")
    text(4, 5, "c", fontsize=S.LETTER, fontweight="bold")
    text(8, 5, "Decision model: abstract alone against paper", fontsize=S.TITLE, fontweight="bold")
    S.save(fig, NAME, panels={"c": numbers})


if __name__ == "__main__":
    main()
