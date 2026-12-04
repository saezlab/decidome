"""Where every file of the repository lives, relative to its root.

Level a reads `data/` and `results/` (shipped) and writes only `outputs/`; levels b and c write only `work/`. Every
module takes its locations from here, so the layout is stated once.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"            # shipped statements and derived tables, free of paper text
RESULTS = ROOT / "results"      # shipped per-statement results: the inputs of level a
REPLIES = RESULTS / "replies"   # recorded replies: each model's reply to every request behind the shipped answers
PROMPTS = ROOT / "prompts"      # everything a model was asked
OUTPUTS = ROOT / "outputs"      # what level a writes: the numbers ledger, results JSON, tables, figures
WORK = ROOT / "work"            # what levels b and c write: texts, passages, new runs

OUTPUT_RESULTS = OUTPUTS / "results"   # one JSON per analysis module
OUTPUT_TABLES = OUTPUTS / "tables"     # the Supplementary Tables as LaTeX
OUTPUT_FIGURES = OUTPUTS / "figures"   # the figures as PDF and PNG


def statements_file(bench, split):
    """The statements of a benchmark's half: `train` (folds 1-5) or `test`."""
    return DATA / bench / f"{split}.jsonl"


def answers_file(model, bench, method, split):
    """One model's answers to one method on one half of a benchmark, a line per statement."""
    return RESULTS / "answers" / model / bench / f"{method}_{split}.jsonl"


def indra_dir(gene):
    """The text-free INDRA tables of one gene."""
    return DATA / "indra" / "genes" / gene
