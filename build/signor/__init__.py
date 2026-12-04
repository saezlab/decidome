"""The construction of the SIGNOR benchmark (Supplementary Note sn:signor), one module per step, run in this order:

  1. freeze           every candidate paper's title, abstract, publication types and open-access full text, frozen
                      from Europe PMC (network), and a manifest of SHA-256 values; `rebuild` derives the paper records
                      again from the frozen replies, `verify` compares a snapshot with the paper's manifest
  2. candidates       SIGNOR's usable relations whose paper is frozen and is primary research (code only)
  3. papers           the relations in rank order through the evidence check (`evidence_check`, a language model:
                      Claude Sonnet 5.5), one relation per paper, until 1,200 papers; the split into 700 training
                      papers (five folds) and 500 test papers
  4. decoys generate  one false statement per paper (`decoys`, a language model: Claude Opus 5.5), checked by code
                      (`decoy_checks`) and by a blinded reviewer of another family (`decoy_review`: Gemini 4 Argon)
  5. decoys assemble  the statements of both halves, the flagged papers and the counts (code only)

`export` reads SIGNOR's causal export, `names` finds SIGNOR proteins named in a text, `construction_lm` is the
language-model client of steps 3 and 4 (settings, request cache, offline replay).

Everything is read from and written to work/signor/ (`WORK`), never data/: the shipped outcome of the paper's run is
in data/signor/ (statements, flagged papers, excluded records) and data/signor/construction/ (positives, conflicts,
reports, run records, counts, the snapshot's manifest); `python -m build.drift signor_construction` compares a rebuild
with it. Inputs that are not shipped: SIGNOR's causal export (`SIGNOR_EXPORT`, default
work/signor/signor_causalTab.txt.gz; data/signor/SOURCE.md gives its SHA-256 and where to get it) and the Europe PMC
snapshot (`work/signor/frozen/`, made by step 1).

Steps 1, 3 and 4 do not give the paper's output when run anew: Europe PMC changes, and the language models are not
deterministic, so a new run writes other false statements. Every language-model reply is stored under the SHA-256 of
its request, and a run with a step's request cache and `--offline` replays it without calling a model; the paper's
caches quote the papers and are not shipped, so the paper's run itself cannot be replayed from this repository.
"""

from verifier import paths, settings

WORK = paths.WORK / "signor"
FROZEN = WORK / "frozen"                       # the Europe PMC snapshot (step 1)
SHIPPED = paths.DATA / "signor" / "construction"  # the paper's construction records
EVIDENCE_CHECK = WORK / "evidence_check"       # step 3's cache, per-relation records, runs, report, conflicts
DECOYS = WORK / "decoys"                       # step 4's cache, per-paper records (train/, test/), runs, report
SPLITS = ("train", "test")


def export_path():
    """SIGNOR's causal export (MITAB, gzipped or plain): the setting SIGNOR_EXPORT, else work/signor/."""
    return paths.ROOT / settings.get("SIGNOR_EXPORT", str(WORK / "signor_causalTab.txt.gz"))
