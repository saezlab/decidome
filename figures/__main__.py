"""Every figure of the paper from the analyses' results: `python -m figures`.

Each script reads outputs/results/*.json (written by `python -m analysis`, which must run first), computes only the
geometry it draws, and saves outputs/figures/<name>.pdf and .png under the file name the manuscript includes, with
the numbers it prints in <name>.numbers.json. Three figures are put together from panels drawn into
outputs/figures/panels/ (figures/compose.py): the two display items of the main text and Supplementary Fig. 7. The
display items' own scripts draw most of their panels (Fig. 1a,b with figures/cost_accuracy.py); Fig. 1c,d and Fig. 2d,e
are drawn by the scripts of two supplementary figures beside their own (rejection_calibration, indra_belief), so the
display items run last. Supplementary Fig. 7 is cut from the chart its own script draws first (abstract_vs_paper). Two
figures (indra_structure, example_interaction) are laid out by Graphviz, whose `dot` program must be on the PATH.

    python -m figures                          every figure
    python -m figures --only pln_partners      only these scripts (comma-separated)
    python -m figures --list                   the scripts, the files they write and where the paper shows them
"""

import argparse
import importlib
import shutil
import sys
import time

import matplotlib

matplotlib.use("Agg")  # files only, no window: macOS's default backend writes the PDFs slightly smaller than set

from figures import style  # noqa: E402
from verifier import paths  # noqa: E402

# The one place that numbers the paper's figures. Script: the file it writes (outputs/figures/<file>.pdf), and where
# the paper shows it; in the paper's order.
SCRIPTS = {
    "graphical_abstract": ("graphical_abstract", "graphical abstract"),
    "display_language_models": ("brief_fig1", "Fig. 1"),
    "display_accuracy_interactions": ("brief_fig2", "Fig. 2"),
    "approach": ("method", "Supplementary Fig. 1"),
    "benchmarks": ("benchmarks", "Supplementary Fig. 2"),
    "unanswered": ("unanswered", "Supplementary Fig. 3"),
    "answered_subset": ("answered_subset", "Supplementary Fig. 4"),
    "thresholds": ("ed_thresholds", "Supplementary Fig. 5"),
    "rejection_calibration": ("brief_cdb_curves", "Supplementary Fig. 6"),
    "abstract_vs_paper": ("brief_abstract_vs_paper", "Supplementary Fig. 7"),
    "indra_structure": ("supp_indra", "Supplementary Fig. 8"),
    "indra_belief": ("brief_indra_belief", "Supplementary Fig. 9"),
    "belief_values": ("supp_belief_values", "Supplementary Fig. 10"),
    "grounding": ("ed_grounding", "Supplementary Fig. 11"),
    "pln_partners": ("pln", "Supplementary Fig. 12"),
    "example_interaction": ("ed_example", "Supplementary Fig. 13"),
    "recovery": ("ed_recovery", "Supplementary Fig. 14"),
    "verdicts": ("brief_verdicts", "Supplementary Fig. 15"),
}
COMPOSED = ("display_language_models", "display_accuracy_interactions")  # run after the panels they take
GRAPHVIZ = {"indra_structure", "example_interaction"}  # laid out by Graphviz's dot


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m figures", description=__doc__.split("\n\n")[0])
    parser.add_argument("--only", help="comma-separated scripts to run (default: all)")
    parser.add_argument("--list", action="store_true", help="print the scripts and the files they write")
    args = parser.parse_args(argv)
    if args.list:
        for script, (name, where) in SCRIPTS.items():
            print(f"{script:30s} outputs/figures/{name}.pdf  ({where})")
        return 0
    chosen = list(SCRIPTS)
    if args.only:
        wanted = [s.strip() for s in args.only.split(",") if s.strip()]
        unknown = [s for s in wanted if s not in SCRIPTS]
        if unknown:
            parser.error(f"unknown script(s): {', '.join(unknown)}; known: {', '.join(SCRIPTS)}")
        chosen = [s for s in SCRIPTS if s in wanted]
    chosen = [s for s in chosen if s not in COMPOSED] + [s for s in COMPOSED if s in chosen]
    if not (paths.OUTPUT_RESULTS / "comparison.json").exists():
        sys.exit("outputs/results/ is empty: run `python -m analysis` first")
    if GRAPHVIZ & set(chosen) and not shutil.which("dot"):
        sys.exit(f"Graphviz's `dot` is not on the PATH, and {' and '.join(sorted(GRAPHVIZ))} need it: install "
                 "Graphviz (brew install graphviz, or apt install graphviz), or leave them out with --only")
    start = time.time()
    for script in chosen:
        t = time.time()
        importlib.import_module(f"figures.{script}").main()
        print(f"{script}: outputs/figures/{SCRIPTS[script][0]}.pdf ({time.time() - t:.1f} s)", flush=True)
    print(f"done in {time.time() - start:.0f} s")
    font = style.font_found()
    if font in style.SAME_WIDTHS:
        print(f"note: {style.FONT} is not installed; the figures are set in {font}, which has its letter widths")
    elif font != style.FONT:
        print(f"note: neither {style.FONT} nor a font with its letter widths ({', '.join(style.SAME_WIDTHS)}) is "
              f"installed. The figures are set in {font}, whose letters are wider: the numbers are the same, but "
              "some labels overrun their boxes, and Figs. 1 and 2, whose panels are cut at fixed rectangles, lose "
              "the end of a few labels")
    return 0


if __name__ == "__main__":
    sys.exit(main())
