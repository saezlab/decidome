"""Statements reach a method exactly as the paper's runs built them: the fingerprint of every loaded statement equals
the one the paper's own loader gave the same lines and texts (computed once with that loader), so a rebuilt statement
can be checked against the `input` of every shipped answer line. Also: no field that gives the label away reaches a
method, and true and false statements carry the same fields."""

import json

import pytest

from verifier import paths, statements
from verifier.runner import fingerprint

RECORDS = {
 "signor": {
  "train": [
   {
    "claim_id": "SIGNOR-X1-pos",
    "claim": "AAA1 phosphorylates BBB2, which increases its activity",
    "label": "SUPPORT",
    "fold": 2,
    "a": "AAA1",
    "b": "BBB2",
    "verb": "phosphorylates",
    "mechanism": "phosphorylation",
    "effect": "up-regulates activity",
    "evidence_in": "abstract",
    "kind": "positive",
    "pmid": "100",
    "signor_id": "SIGNOR-X1",
    "why_false": ""
   },
   {
    "claim_id": "SIGNOR-X1-flip",
    "claim": "AAA1 phosphorylates BBB2, which decreases its activity",
    "label": "REFUTE",
    "fold": 4,
    "a": "AAA1",
    "b": "BBB2",
    "verb": "phosphorylates",
    "mechanism": "phosphorylation",
    "effect": "down-regulates activity",
    "evidence_in": "fulltext",
    "kind": "wrong effect",
    "pmid": "200",
    "signor_id": "SIGNOR-X1",
    "why_false": "a reason"
   }
  ],
  "test": [
   {
    "claim_id": "SIGNOR-X2-pos",
    "claim": "CCC3 binds DDD4",
    "label": "SUPPORT",
    "a": "CCC3",
    "b": "DDD4",
    "verb": "binds",
    "mechanism": "binding",
    "effect": "up-regulates",
    "evidence_in": "fulltext",
    "kind": "positive",
    "pmid": "300",
    "signor_id": "SIGNOR-X2",
    "why_false": ""
   }
  ]
 },
 "cdb": {
  "train": [
   {
    "claim_id": "cdb-1",
    "claim": "LIG1 as ligand directly interacts extracellularly with REC1 as receptor",
    "label": "REFUTE",
    "fold": 1,
    "a": "LIG1",
    "b": "REC1",
    "kind": "rejected",
    "curator_comment": "No primary evidence",
    "source_db": "x",
    "retracted": False,
    "pmid": "100"
   }
  ],
  "test": [
   {
    "claim_id": "cdb-2",
    "claim": "LIG2 as ligand directly interacts extracellularly with REC2 as receptor",
    "label": "SUPPORT",
    "a": "LIG2",
    "b": "REC2",
    "kind": "accepted",
    "curator_comment": "",
    "source_db": "y",
    "retracted": False,
    "pmid": "200"
   }
  ]
 }
}
PAPERS = {"100": {"title": "A title", "abstract": "An abstract."}, "200": {"title": "Another", "abstract": ""}, "300": {"title": "Third", "abstract": "Third abstract é."}}
FULLTEXT = {"200": {"sections": [{"title": "Results", "paragraphs": ["One.", "Two."]}, {"title": "", "paragraphs": ["Three."]}], "captions": ["Figure 1. A legend."]}, "300": {"sections": [{"title": "Introduction", "paragraphs": ["Body α."]}], "captions": []}}
# statement fingerprints by the paper's loader (training halves as `load_train`, test halves as the test runs opened
# them), on these lines and texts
PAPER_FINGERPRINTS = {
 "signor/train/5823c6f679": "040c68f36430",
 "signor/train/a725b2c88a": "da9e68119d45",
 "signor/test/ee30d97a2c": "4bdd9c511d2f",
 "cdb/train/cdb-1": "2b4182035e4a",
 "cdb/test/cdb-2": "c2377095f930"
}


@pytest.fixture
def shipped(tmp_path, monkeypatch):
    """The fixture as the release ships it (why_false dropped, has_fulltext added) and its texts in one folder."""
    for bench, halves in RECORDS.items():
        (tmp_path / "data" / bench).mkdir(parents=True)
        for split, rows in halves.items():
            lines = [{k: v for k, v in r.items() if k != "why_false"} | {"has_fulltext": r["pmid"] in FULLTEXT} for r in rows]
            (tmp_path / "data" / bench / f"{split}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in lines))
        (tmp_path / "texts" / bench).mkdir(parents=True)
        (tmp_path / "texts" / bench / "papers.json").write_text(json.dumps(PAPERS))
        (tmp_path / "texts" / bench / "fulltext.json").write_text(json.dumps(FULLTEXT))
    monkeypatch.setattr(paths, "DATA", tmp_path / "data")
    statements._json.cache_clear()
    return tmp_path


def test_fingerprints_equal_the_paper_loader(shipped):
    got = {f"{b}/{split}/{s['claim_id']}": fingerprint(s)
           for b in RECORDS for split in RECORDS[b] for s in statements.load(b, split, shipped / "texts" / b)}
    assert got == PAPER_FINGERPRINTS


def test_test_statements_carry_no_label_or_fold_and_training_ones_do(shipped):
    for b in RECORDS:
        assert all("label" in s and "fold" in s for s in statements.load(b, "train", shipped / "texts" / b))
        assert not any({"label", "fold"} & set(s) for s in statements.load(b, "test", shipped / "texts" / b))


def test_hidden_fields_never_reach_a_method_and_signor_ids_are_opaque(shipped):
    for b in RECORDS:
        for split in RECORDS[b]:
            for s in statements.load(b, split, shipped / "texts" / b):
                assert not statements.HIDDEN & set(s)
                assert not s["claim_id"].endswith(("-pos", "-flip"))
                assert set(s["groups"]) == {"paper", "pair"}
    gold, papers = statements.labels("signor", "train")
    assert list(gold) == [statements.opaque_id("SIGNOR-X1-pos"), statements.opaque_id("SIGNOR-X1-flip")]
    assert list(papers.values()) == ["100", "200"]


def test_without_texts_only_the_shipped_fields_are_returned(shipped):
    s = statements.load("signor", "train")[1]
    assert "title" not in s and "fulltext" not in s and s["has_fulltext"] is True


@pytest.mark.parametrize("bench", statements.BENCHMARKS)
@pytest.mark.parametrize("split", statements.SPLITS)
def test_shipped_true_and_false_statements_have_the_same_fields(bench, split):
    """On the shipped data (skipped without it): a field present only on false statements would give the label
    away."""
    if not paths.statements_file(bench, split).exists():
        pytest.skip("needs the shipped statements (data/)")
    rows = [statements.from_record(bench, r) for r in statements.records(bench, split)]
    keys = lambda label: {frozenset(k for k in r if r.get(k) is not None) for r in rows if r["label"] == label}
    assert keys("SUPPORT") == keys("REFUTE")
    assert not statements.HIDDEN & {k for r in rows for k in r}
