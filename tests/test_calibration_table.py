"""Supplementary Table st:calibration (analysis/tables.py, from the results analysis/thresholds.py saves): the two
blocks of statements and the models in the manuscript's order, every count, calibration error and difference equal to
the ledger's, and the rows of GLM-5.3, whose intervals reach below zero, as the manuscript prints them."""

import re

import pytest

from analysis import ledger, tables, thresholds
from analysis.comparison import MODEL, NAME
from verifier import paths


@pytest.fixture
def outputs(tmp_path, monkeypatch):
    """A fresh ledger and an outputs folder of its own."""
    for name, sub in (("OUTPUTS", ""), ("OUTPUT_RESULTS", "results"), ("OUTPUT_TABLES", "tables")):
        monkeypatch.setattr(paths, name, tmp_path / sub)
    ledger.clear()
    yield tmp_path
    ledger.clear()


def test_calibration_table_prints_the_ledgers_values(outputs):
    ledger.save("thresholds", {"calibration_all": thresholds.calibration("all"),
                               "calibration": thresholds.calibration("both")})
    lines = tables.calibration().splitlines()
    assert [x for x in lines if x.startswith(r"\multicolumn")] == [
        r"\multicolumn{7}{@{}l}{\textit{All statements, 1,811}} \\",
        r"\multicolumn{7}{@{}l}{\textit{Test halves, 1,716}} \\"]
    rows = [x.removesuffix(r" \\").replace("$-$", "-").split(" & ") for x in lines if " & " in x][1:]
    assert [r[0] for r in rows] == [NAME[m] for m in tables.CALIBRATION_MODELS] * 2
    p = {e["key"]: (e["printed"], e["printed_ci"]) for e in ledger.entries()}
    for word, block in (("all", rows[:4]), ("both", rows[4:])):
        for model, (_, n, _, _, error, same, diff) in zip(tables.CALIBRATION_MODELS, block):
            key = f"confidence.{word}.{MODEL[model]}.optimized"
            assert (n, error) == (p[f"{key}.n_answered"][0], p[f"{key}.calibration_error"][0]), key
            if model == "glide":
                assert same == diff == "--"
                continue
            value, lo, hi = re.fullmatch(r"\\ci\{(.+)\}\{(.+) to (.+)\}", diff).groups()
            assert same == p[f"{key}.calibration_error.glide_same_statements"][0], key
            assert (value, f"{lo}--{hi}") == p[f"{key}.calibration_error.diff_vs_glide"], key
    glm = [x for x in lines if x.startswith("GLM-5.3")]
    assert glm == [r"GLM-5.3 & 1,700 & 0.92 & 89.8 & 0.035 & 0.015 & \ci{+0.021}{$-$0.002 to 0.034} \\",
                   r"GLM-5.3 & 1,613 & 0.92 & 90.3 & 0.029 & 0.019 & \ci{+0.010}{$-$0.010 to 0.026} \\"]
