"""Acceptance tests of the release: what a reader gets from `make paper` equals the manuscript, the tree is fit to
publish, and the reference files and settings list are complete.

The comparisons with the manuscript need `make paper` (outputs/); they are skipped, saying so, when outputs/ is
missing. `make check` also runs the same tools directly, and those fail instead.
"""

import csv
import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
OUTPUTS = ROOT / "outputs"
TOOLS = ROOT / "tools"


def tool(name):
    spec = importlib.util.spec_from_file_location(name, TOOLS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


paper_made = pytest.mark.skipif(not (OUTPUTS / "numbers.json").exists(), reason="run `make paper` first")


# ------------------------------------------------------------------------------------------- against the manuscript

@paper_made
def test_every_table_equals_the_manuscripts():
    result = tool("check_tables").compare()
    assert len(result) == 11
    assert [name for name, diff in result.items() if diff is not None] == []


@paper_made
def test_every_number_of_the_manuscript_equals_the_ledger():
    check = tool("check_numbers")
    ledger = {e["key"]: e for e in json.load(open(OUTPUTS / "numbers.json"))}
    rows = check.read_table()
    assert check.check_rows(rows, ledger) == []
    assert sum(bool(r["key"]) for r in rows) >= 645


@paper_made
def test_every_figure_is_drawn_at_the_manuscripts_size_and_prints_the_ledgers_numbers():
    assert tool("check_figures").main([]) == 0


@paper_made
def test_the_ledger_holds_every_key_the_text_and_the_figures_use():
    keys = {e["key"] for e in json.load(open(OUTPUTS / "numbers.json"))}
    rows = tool("check_numbers").read_table()
    assert sorted({r["key"] for r in rows if r["key"]} - keys) == []
    for sidecar in (OUTPUTS / "figures").glob("*.numbers.json"):
        assert sorted(k.removesuffix(".ci") for k in json.load(open(sidecar)) if k.removesuffix(".ci") not in keys) \
            == [], sidecar.name


# ------------------------------------------------------------------------------------------- level a stays local

def test_the_analyses_open_no_network_connection_and_write_only_into_the_folder_given(tmp_path):
    """The quick analysis modules, run with every socket connection refused and outputs redirected: they finish, and
    write nothing outside the given folder. (The slow modules read the same kinds of files.)"""
    code = f"""
import socket, sys
def refuse(*args, **kwargs):
    raise RuntimeError("level a opened a network connection")
socket.socket.connect = refuse
socket.create_connection = refuse
from pathlib import Path
from verifier import paths
out = Path(sys.argv[1])
paths.OUTPUTS, paths.OUTPUT_RESULTS, paths.OUTPUT_TABLES = out, out / "results", out / "tables"
from analysis import ledger, benchmarks, cost_time, self_improvement, batching, indra, pln
for module in (benchmarks, cost_time, self_improvement, batching, indra, pln):
    module.main()
ledger.write()
"""
    before = set(p for p in (ROOT / "outputs").rglob("*")) if (ROOT / "outputs").exists() else set()
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    run = subprocess.run([sys.executable, "-c", code, str(tmp_path)], cwd=ROOT, env=env, capture_output=True, text=True)
    assert run.returncode == 0, run.stderr[-2000:]
    assert (tmp_path / "numbers.json").exists() and (tmp_path / "results" / "indra.json").exists()
    after = set(p for p in (ROOT / "outputs").rglob("*")) if (ROOT / "outputs").exists() else set()
    assert after == before


# ------------------------------------------------------------------------------------------- fit to publish

def test_the_tree_holds_no_key_private_path_host_or_private_word():
    """With the private words and patterns of the environment (SCAN_PRIVATE_WORDS, SCAN_PRIVATE_FILE,
    SCAN_PATTERNS_FILE) when they are given."""
    scan = tool("scan_release")
    files, hits, review, hosts = scan.scan(ROOT, scan.private_words(), scan.private_patterns())
    assert len(files) > 300
    assert dict(hits) == {}


def test_the_scan_finds_what_it_must_find(tmp_path):
    scan = tool("scan_release")
    fake_key = "sk-ant-" + "a1b2c3d4" * 4
    home = "/" + "Users/someone/x"
    (tmp_path / "a.py").write_text(f'KEY = "{fake_key}"\npath = "{home}"\n# someword and a draft marker\n')
    (tmp_path / ".env").write_text("X=1\n")
    (tmp_path / "patterns.txt").write_text("# a comment\ndraft note\tdraft marker\n")
    files, hits, _, _ = scan.scan(tmp_path, ["someword"], scan.private_patterns(tmp_path / "patterns.txt"))
    assert {"anthropic key", "private path", "private name", "draft note", "file that must not ship"} <= set(hits)


# ------------------------------------------------------------------------------------------- reference files

def test_the_text_numbers_table_is_complete_and_well_formed():
    rows = tool("check_numbers").read_table()
    assert len(rows) > 830
    notes = {"name", "label", "prompt", "definition", "no source", "provenance", "bound", "literature"}
    for r in rows:
        assert r["key"] or r["note"].split(":")[0] in notes, r
        assert not r["key"] or r["part"] in ("value", "lo", "hi", "ci_lo", "ci_hi"), r
        allowed = ("5",) if r["key"].endswith(".mixed_model.or") and r["part"] == "ci_hi" else ("", "1")
        assert r["tolerance"] in allowed, r


def test_the_text_formats():
    check = tool("check_numbers")
    assert check.formatted(6.24e-07, "sci_mantissa") == "6" and check.formatted(6.24e-07, "sci_exponent") == "-7"
    assert check.formatted("2026-10-29", "date_text") == "29 October 2026"
    assert check.formatted(13263, "int_1000") == "13,000" and check.formatted(-0.006, "pct1_abs") == "0.6"
    assert check.within_units("3.6", "3.5") and not check.within_units("3.7", "3.5")
    assert check.within_units("7.2", "7.0", 5) and check.within_units("6.5", "7.0", 5)
    assert not check.within_units("7.6", "7.0", 5)


def test_the_manuscripts_numbers_are_the_tables_rows_when_the_manuscript_is_given():
    manuscript = os.environ.get("MANUSCRIPT")
    if not manuscript:
        pytest.skip("set MANUSCRIPT to the manuscript's .tex file")
    check = tool("check_numbers")
    assert check.compare_manuscript(check.read_table(), manuscript) == []
    assert tool("prompt_notes").check(manuscript) == []


def test_the_prompt_note_elements_load_from_the_prompt_files():
    elements = tool("prompt_notes").elements()
    assert len(elements) == 89
    assert elements[0] == ("plain question", "Does the paper support the claim: {claim}?")


def test_every_reference_table_and_figure_is_present():
    assert len(list((ROOT / "reference" / "tables").glob("*.tex"))) == 11
    assert len(list((ROOT / "reference" / "figures").glob("*.pdf"))) == 18


def test_settings_example_names_every_setting_the_code_reads():
    listed = set(re.findall(r"^([A-Z][A-Z0-9_]+)=", (ROOT / "settings.example.env").read_text(), re.M))
    read = set()
    for path in [*ROOT.glob("verifier/**/*.py"), *ROOT.glob("build/**/*.py")]:
        read |= set(re.findall(r"settings\.(?:get|require)\(\s*\"([A-Z][A-Z0-9_]+)\"", path.read_text()))
    for path in ROOT.glob("serving/**/*.sh"):
        for names in re.findall(r"^\s*require ([A-Z0-9_ ]+)$", path.read_text(), re.M):
            read |= set(names.split())
    read |= {"MAMMOTH_URLS", "PPLX_DECIDER_URLS", "MAMMOTH_TOKENIZER", "PPLX_DECIDER_TOKENIZER", "GLIDE_URLS",
             "EVIDENCE_CHECK_MODEL", "DECOY_MODEL", "REVIEW_MODEL",
             "CLAUDE_OPUS_MODEL", "GPT_SOL_MODEL", "GLM_MODEL", "GLM_EBI_MODEL"}  # read through a variable
    assert sorted(read - listed) == []
    assert all(not value for value in re.findall(r"^[A-Z][A-Z0-9_]+=(.*)$",
                                                 (ROOT / "settings.example.env").read_text(), re.M))


def documentation():
    """Every Markdown file git would publish: the README, the guides in docs/ and the folders' own pages."""
    listed = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "*.md"], cwd=ROOT, capture_output=True,
                            text=True).stdout.split("\n")
    return [ROOT / f for f in listed if f and (ROOT / f).exists()] or sorted(ROOT.glob("**/*.md"))


def test_the_guides_name_only_make_targets_that_exist():
    targets = set(re.findall(r"^([a-z-]+):", (ROOT / "Makefile").read_text(), re.M))
    guides = [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))]
    assert len(guides) > 5
    for guide in guides:
        text = guide.read_text()
        commands = re.findall(r"`make ([^`]+)`", text) + re.findall(r"^make ([^#\n]+)", text, re.M)
        words = {w for c in commands for w in c.split() if "=" not in w}
        assert sorted(words - targets) == [], guide.name


def test_the_links_of_the_documentation_lead_to_files():
    """Every relative link of a Markdown file names a file or folder of the repository, and the README reaches every
    guide of docs/."""
    for page in documentation():
        if page.parent.name == "reference" and page.parent.parent.parent.name == "data":
            continue  # the agent's curation sources, verbatim: they link to SIGNOR's manual, which is not shipped
        for target in re.findall(r"\]\(([^)\s]+)\)", page.read_text()):
            if not re.match(r"[a-z]+:|#", target):
                assert (page.parent / target.split("#")[0]).exists(), f"{page.relative_to(ROOT)}: {target}"
    readme = (ROOT / "README.md").read_text()
    assert [g.name for g in sorted((ROOT / "docs").glob("*.md")) if f"(docs/{g.name})" not in readme] == []
