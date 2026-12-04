"""The numbers ledger: formats as the paper prints them, key rules, and the files it writes."""

import csv
import json

import pytest

from analysis import ledger
from verifier import paths


@pytest.fixture(autouse=True)
def fresh(tmp_path, monkeypatch):
    ledger.clear()
    monkeypatch.setattr(paths, "OUTPUTS", tmp_path / "outputs")
    monkeypatch.setattr(paths, "OUTPUT_RESULTS", tmp_path / "outputs" / "results")
    yield
    ledger.clear()


@pytest.mark.parametrize("value, fmt, text", [
    (0.8461, "pct1", "84.6"), (0.8461, "pct0", "85"), (0.027, "pts1", "+2.7"), (-0.0031, "pts1", "-0.3"),
    (0.91745, "dec3", "0.917"), (0.849, "dec2", "0.85"), (0.0103, "sdec3", "+0.010"), (-0.00994, "sdec3", "-0.010"),
    (8616, "int", "8,616"), (78.2, "usd0", "78"), (6722.4, "usd_k", "6,722"), (87.2, "times0", "87"),
    (0.2238, "s2", "0.22"), (3.71, "s2", "3.7"), (13.4, "s2", "13"), ("2026-11-04", "date", "2026-11-04"),
])
def test_formats(value, fmt, text):
    assert ledger.printed(value, fmt) == text


def test_ranges_and_intervals_print_as_lo_hi():
    assert ledger.printed((0.82, 0.87), "pct1") == "82.0--87.0"
    e = ledger.record("models.cdb.glide.optimized.accuracy", 0.8461, fmt="pct1", ci=(0.82, 0.870), n=874,
                      source="comparison:test_metrics", inputs=["results/answers/glide/cdb/guideline_passages_test.jsonl"])
    assert e["printed"] == "84.6" and e["printed_ci"] == "82.0--87.0" and e["ci"] == [0.82, 0.87] and e["level"] == "a"


def test_keys_are_checked_and_recorded_once():
    for bad in ("Models.cdb.glide", "models", "results.cdb.glide.accuracy", "models.cdb glide.accuracy"):
        with pytest.raises(ValueError):
            ledger.record(bad, 1, fmt="int", source="t")
    ledger.record("pln.first20.curated.glide", 8, fmt="int", source="pln:curves")
    with pytest.raises(ValueError, match="twice"):
        ledger.record("pln.first20.curated.glide", 8, fmt="int", source="pln:curves")
    with pytest.raises(ValueError, match="unknown format"):
        ledger.record("pln.first20.curated.sol", 8, fmt="percent", source="pln:curves")
    with pytest.raises(ValueError, match="level"):
        ledger.record("pln.first20.curated.sol", 8, fmt="int", source="pln:curves", level="c")


def test_write_and_save():
    ledger.record("steps.signor.glide.fix.diff", 0.027, fmt="pts1", ci=(0.01, 0.045), source="comparison:steps")
    ledger.record("confidence.both.glide.calibration_error", 0.0143, fmt="dec3", source="thresholds:calibration")
    json_path, tsv_path = ledger.write()
    entries = json.load(open(json_path))
    assert [e["key"] for e in entries] == ["confidence.both.glide.calibration_error", "steps.signor.glide.fix.diff"]
    rows = list(csv.reader(open(tsv_path), delimiter="\t"))
    assert rows[0] == ["key", "printed", "source"]
    assert rows[1:] == [["confidence.both.glide.calibration_error", "0.014", "thresholds:calibration"],
                        ["steps.signor.glide.fix.diff", "+2.7", "comparison:steps"],
                        ["steps.signor.glide.fix.diff.ci", "1.0--4.5", "comparison:steps"]]
    path = ledger.save("comparison", {"rows": [1, 2]})
    assert path == paths.OUTPUT_RESULTS / "comparison.json" and json.load(open(path)) == {"rows": [1, 2]}
    assert len(ledger.entries()) == 2
