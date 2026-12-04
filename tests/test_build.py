"""The rebuild code (build/) keeps the paper's behaviour where it decides what a method reads or what the benchmark
holds: the full-text parse and the snapshot's plain text (golden values from the paper's own code on synthetic
inputs), the 500-word floor, the ProClaim-eval labels derived from the shipped archive (their SHA-256 equals the
paper's labels file), the statement wording, the decoy checks, the folds, the MedCPT segmentation and selection, the
snapshot manifest, the construction cache's offline replay, and the drift comparison. No network, model or work/ file
is needed."""

import hashlib
import json

import pytest

from build import cdb, drift, passages, proclaim, texts
from build.signor import construction_lm, decoy_checks, evidence_check, freeze, papers

XML = b"""<article xmlns:xlink="http://www.w3.org/1999/xlink"><front><article-meta><permissions>
<license xlink:href="http://creativecommons.org/licenses/by/4.0/"><license-p>Open access.</license-p></license>
</permissions></article-meta></front><body>
<p>An unheaded opening paragraph with enough words to be kept by the parser here.</p>
<sec><title>Results</title><p>Alpha binds beta in every assay we ran so far <xref ref-type="bibr" rid="r1">1</xref>,
<xref ref-type="bibr" rid="r2">2</xref> and the effect holds.</p>
<p>Too short to keep.</p>
<fig id="f2"><caption><p>Second figure legend with five words or more.</p></caption></fig>
<sec><title>Sub</title><p>A nested subsection paragraph that also has more than eight words.</p></sec></sec>
<sec><title>Acknowledgements</title><p>We thank many people for their help with this work over years.</p></sec>
<fig id="f10"><caption><p>Tenth figure legend, again with five words.</p></caption></fig>
<table-wrap id="t1"><caption><p>A table legend that is long enough to keep.</p></caption></table-wrap>
</body><back><ack><p>Funding acknowledgement text that should never appear in output.</p></ack></back></article>"""

# What the paper's own code gave for these inputs: the full-text parse and the snapshot's plain text.
PARSED = {"license": "https://creativecommons.org/licenses/by/4.0/",
          "sections": [{"title": "", "paragraphs": ["An unheaded opening paragraph with enough words to be kept by the "
                                                     "parser here."]},
                       {"title": "Results", "paragraphs": ["Alpha binds beta in every assay we ran so far and the "
                                                            "effect holds."]},
                       {"title": "Sub", "paragraphs": ["A nested subsection paragraph that also has more than eight "
                                                        "words."]}],
          "captions": ["Second figure legend with five words or more.", "Tenth figure legend, again with five words.",
                       "A table legend that is long enough to keep."]}
HTML = "Title with <i>italic</i> and&nbsp;space<h4>Background</h4>First part.<br/>Second <sup>2</sup> part &amp; more"
PLAIN = "Title with italic and space\nBackground: First part.\nSecond 2 part & more"


def test_parse_equals_the_papers_parse():
    assert texts.parse(XML) == PARSED


def test_plain_text_equals_the_papers():
    assert freeze.plain(HTML) == PLAIN


def test_a_full_text_under_500_words_counts_as_none():
    record = {"isOpenAccess": "Y", "pmcid": "PMC1", "title": "T", "abstractText": "A",
              "pubTypeList": {"pubType": ["Journal Article", "research-article"]}}
    paper, note = freeze.paper_record("1", record, "epmc/search_x.json", XML, "epmc/PMC1.xml.gz")
    assert paper["fulltext"] is None and note.startswith("full text of ") and paper["pub_types"] == ["Journal Article"]
    long = XML.replace(b"Too short to keep.", b" ".join([b"word"] * 600))
    paper, note = freeze.paper_record("1", record, "epmc/search_x.json", long, "epmc/PMC1.xml.gz")
    assert note == "" and paper["fulltext"]["words"] >= texts.MIN_WORDS and paper["fulltext"]["pmcid"] == "PMC1"


def test_proclaim_labels_from_the_shipped_archive_are_the_papers():
    its = proclaim.items()
    assert len(its) == 95 and len(proclaim.items(all_=True)) == 101
    text = json.dumps(proclaim.labels_of(its), indent=0, sort_keys=True)
    assert hashlib.sha256(text.encode()).hexdigest() == proclaim.LABELS_SHA256


def test_statement_wording():
    assert papers.statement("A1", "B2", "phosphorylation reaction", "up-regulates activity") == \
        "A1 phosphorylates B2, which increases its activity"
    assert papers.statement("A1", "B2", "functional association", "down-regulates quantity by repression") == \
        "A1 represses the expression of B2"


def test_decoy_checks():
    known = {("X1", "Y1"): [{"type": "phosphorylation reaction", "effect": "up-regulates activity", "pmid": "9"}]}
    assert decoy_checks.recorded_by("X1", "Y1", "phosphorylation reaction", "up-regulates", known)
    assert not decoy_checks.recorded_by("X1", "Y1", "phosphorylation reaction", "down-regulates activity", known)
    hgnc = {"X1": {}, "Y1": {}, "Z1": {}}
    pos = {"signor_id": "S-1", "pmid": "9", "a": "X1", "b": "Y1", "mechanism": "phosphorylation reaction",
           "effect": "up-regulates activity", "named": ["Z1"], "evidence_in": "abstract", "fold": 3}
    ctx = {"hgnc": hgnc, "known": known, "alias_owners": {}}
    fs = {"a": "Z1", "b": "Y1", "mechanism": "binding", "effect": "inhibits", "kind": "wrong actor", "why_false": "w"}
    kept, why = decoy_checks.first_passing([fs], pos, "text", ctx)
    assert why == "" and kept["claim"] == "Z1 binds Y1, which inhibits it" and kept["label"] == "REFUTE" and kept["fold"] == 3
    kept, why = decoy_checks.first_passing([fs | {"a": "Q9"}], pos, "text", ctx)
    assert kept is None and why == "invalid fields"


def test_folds_keep_papers_and_pairs_together():
    rows = [{"claim_id": f"c{i}", "pmid": p, "a": a, "b": b} for i, (p, a, b) in
            enumerate([("1", "A", "B"), ("1", "C", "D"), ("2", "b", "a"), ("3", "E", "F"), ("4", "G", "H")])]
    sizes = papers.folds(rows, n=2)
    fold = {r["claim_id"]: r["fold"] for r in rows}
    assert fold["c0"] == fold["c1"] == fold["c2"] and sum(sizes) == 5


def test_evidence_check_grounding():
    given = {"abstract": evidence_check.norm("Kinase X1 phosphorylates Y1 – strongly.")}
    answer = {"evidence": "x1 phosphorylates y1 - strongly", "a": "X1", "b": "Q", "conflict": None,
              "proteins": [{"symbol": "Y1", "as": "Y1"}]}
    ctx = {"hgnc": {"Y1": {}}, "symbol_of": {}}
    kept, problems, dropped = evidence_check.ground(answer, given, ctx)
    assert kept["evidence_where"] == "abstract" and kept["b"] is None and len(problems) == 1 and not dropped


def test_segment_and_select(tmp_path):
    pytest.importorskip("nltk")
    paper = {"sections": [{"title": "Results", "paragraphs": ["First sentence here. See Fig. 2 for more. Third one."]}],
             "captions": ["A legend sentence."]}
    rows = [{"claim_id": "s1", "claim": "QQ1 binds RR2", "a": "QQ1", "b": "RR2", "pmid": "7"}]
    try:
        passages.segment("signor", rows, {"7": paper}, tmp_path)
    except LookupError:
        pytest.skip("nltk's punkt data are not installed")
    seg = json.loads((tmp_path / "segments.jsonl").read_text())
    assert seg["query"] == "QQ1 binds RR2." and [s["text"] for s in seg["sents"]][:2] == ["First sentence here.",
                                                                                         "See Fig. 2 for more."]
    assert seg["windows"] == [[0, 1], [0, 2], [1, 2], [3, 3]]
    picked, kept, taken = passages.select(seg, [0.1, 0.9, 0.2, 0.0], [1500, 300, 400, 10])
    assert picked == {"fulltext": "[Results] See Fig. 2 for more. Third one.", "captions": "[Legend 1] A legend sentence."}
    assert taken == [2, 3] and kept == {1, 2, 3}


def test_snapshot_manifest_and_verify(tmp_path):
    root = tmp_path / "frozen"
    (root / "epmc").mkdir(parents=True)
    (root / "papers").mkdir()
    (root / "epmc" / "search_1.json").write_text("{}")
    freeze.write_json(root / "papers" / "1.json", {"pmid": "1", "open_access": False, "pmcid": None, "fulltext": None})
    freeze.write_manifest(root, {"papers listed": 1, "not_pubmed_ids": []}, {})
    fingerprint, problems = freeze.verify(root)
    assert problems == [] and len(fingerprint) == 64
    (root / "epmc" / "search_1.json").write_text("{ }")
    assert freeze.verify(root)[1] == ["changed: epmc/search_1.json"]


def test_construction_cache_replays_offline(tmp_path):
    request = {"model": "m", "messages": [{"role": "user", "content": "x"}]}
    with pytest.raises(construction_lm.NotCached):
        construction_lm.ask(None, request, tmp_path)
    key = construction_lm.request_key(request)
    freeze.write_json(tmp_path / f"{key}.json", {"request_sha256": key, "response": {"content": [], "stop_reason": "x"}})
    assert construction_lm.ask(None, request, tmp_path) == (key, {"content": [], "stop_reason": "x"}, True)


def test_cdb_pmid_cells():
    assert cdb.one_pmid("12345678") == "12345678" and cdb.one_pmid("123; 456") is None and cdb.one_pmid("123456789") is None
    assert cdb.pmid_of("PMID: 1234") is None and cdb.pmid_of("PMID:12345") == "12345"
    assert cdb.pair("a", "B") == cdb.pair("b", "A")


def test_glides_tokeniser_from_a_hub_id_is_loaded_at_the_papers_revision(monkeypatch):
    """The repository's main branch holds a later model: a Hugging Face id is pinned unless it names a revision."""
    transformers = pytest.importorskip("transformers")
    asked = []
    monkeypatch.setattr(transformers.AutoTokenizer, "from_pretrained", lambda *a, **k: asked.append((a, k)))
    passages.glide_tokenizer("fastino/GLiDE-27B")
    passages.glide_tokenizer("fastino/GLiDE-27B@other")
    assert asked == [(("fastino/GLiDE-27B",), {"revision": "d199b6d7e04523d87986b8b68cd62272ed1cefc0"}),
                     (("fastino/GLiDE-27B",), {"revision": "other"})]


def test_supplementary_files_come_from_the_public_api_even_with_a_mirror(monkeypatch):
    """A mirror of Europe PMC's search and full-text API does not serve supplementary files (`build.cdb fetch`)."""
    asked = []
    monkeypatch.setenv("EUROPEPMC_BASE", "http://mirror.example/rest")
    monkeypatch.setattr(texts, "get", lambda url, tries=4: asked.append(url) or b"")
    texts.supplementary_files("PMC1")
    texts.fulltext_xml("PMC1")
    assert asked == [f"{texts.EUROPE_PMC}/PMC1/supplementaryFiles", "http://mirror.example/rest/PMC1/fullTextXML"]


def test_drift_comparison():
    out = drift.compare_fingerprints({"a": "1", "b": "2", "c": "3"}, {"a": "1", "b": "9", "d": "4"})
    assert (out["same"], out["different"], out["not_rebuilt"], out["only_rebuilt"]) == (1, 1, 1, 1)
    assert drift.tree_diff({"x": {"y": 1}, "z": 2}, {"x": {"y": 2}}) == ["/x/y: rebuilt 1, shipped 2", "/z: only rebuilt (2)"]
