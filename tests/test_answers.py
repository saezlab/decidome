"""The answer loader: statements come in the order of the statements' file, whatever the order of the answer file, and
answers must cover exactly the labelled statements. The first tests build a small tree in a temporary folder; the last
ones check every shipped answer file against the shipped statements."""

import hashlib
import json
import random

import pytest

from verifier import answers, paths


def write(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


@pytest.fixture
def tree(tmp_path, monkeypatch):
    """A release-shaped tree: two benchmarks, both halves, the decision model's answers in a shuffled order."""
    for name in ("DATA", "RESULTS", "PROMPTS", "WORK"):
        monkeypatch.setattr(paths, name, tmp_path / name.lower())
    rng = random.Random(0)
    for bench, prefix in (("signor", "SIGNOR-"), ("cdb", "PMID-")):
        for split, n in (("train", 10), ("test", 6)):
            rows = [{"claim_id": f"{prefix}{split}{i}-{'pos' if i % 2 else 'flip'}", "label": "SUPPORT" if i % 2 else "REFUTE",
                     "pmid": str(100 + i // 2), "a": "A", "b": "B", "verb": "up-regulates"}
                    | ({"fold": i % 5 + 1} if split == "train" else {}) for i in range(n)]
            write(paths.DATA / bench / f"{split}.jsonl", rows)
            ids = [hashlib.sha1(r["claim_id"].encode()).hexdigest()[:10] if bench == "signor" else r["claim_id"] for r in rows]
            shuffled = ids[:]
            rng.shuffle(shuffled)
            for method in ("plain", "optimized" if bench == "signor" else "guideline_passages"):
                write(paths.answers_file("glide", bench, method, split),
                      [{"claim_id": k, "label": "SUPPORT", "p": 0.7} for k in shuffled])
    (paths.PROMPTS).mkdir(parents=True)
    (paths.PROMPTS / "methods.yaml").write_text("benchmarks:\n  signor:\n    optimized_prompt: optimized\n"
                                                "  cdb:\n    optimized_prompt: guideline_passages\n")
    return tmp_path


def test_labels_keep_the_file_order_and_make_signor_ids_opaque(tree):
    gold, papers = answers.labels("signor", "test")
    raw = [json.loads(line)["claim_id"] for line in open(paths.DATA / "signor" / "test.jsonl")]
    assert list(gold) == [hashlib.sha1(r.encode()).hexdigest()[:10] for r in raw]
    assert list(papers) == list(gold) and papers[list(gold)[0]] == "100"
    gold, _ = answers.labels("cdb", "test")
    assert list(gold)[0] == "PMID-test0-flip"


def test_answers_follow_the_labels_not_the_answer_file(tree):
    for bench, split in (("signor", "test"), ("cdb", "train")):
        gold, _ = answers.labels(bench, split)
        assert list(answers.answers("glide", bench, "plain", split)) == list(gold)


def test_validation_is_folds_4_and_5_in_file_order(tree):
    gold, papers = answers.validation("signor")
    train, _ = answers.labels("signor", "train")
    assert list(gold) == [k for i, k in enumerate(train) if i % 5 + 1 in (4, 5)] and list(papers) == list(gold)


def test_answers_must_cover_exactly_the_statements(tree):
    path = paths.answers_file("glide", "cdb", "plain", "test")
    rows = [json.loads(line) for line in open(path)]
    write(path, rows[:-1])
    with pytest.raises(ValueError, match="1 statements without an answer"):
        answers.answers("glide", "cdb", "plain", "test")
    write(path, rows + [{"claim_id": "other", "label": "SUPPORT", "p": 0.5}])
    with pytest.raises(ValueError, match="1 answers to other statements"):
        answers.answers("glide", "cdb", "plain", "test")
    write(path, rows + rows[:1])
    with pytest.raises(ValueError, match="answered twice"):
        answers.answers("glide", "cdb", "plain", "test")


def test_optimized_prompt_and_pooled_halves(tree):
    assert answers.optimized("signor") == "optimized" and answers.optimized("cdb") == "guideline_passages"
    gold, papers, pooled = answers.pooled("glide")
    signor, _ = answers.labels("signor", "test")
    cdb, _ = answers.labels("cdb", "test")
    assert list(gold) == [f"signor:{k}" for k in signor] + [f"cdb:{k}" for k in cdb]
    assert list(pooled) == list(gold) and papers[f"cdb:{list(cdb)[0]}"] == "cdb:100"


def test_timing_reads_benchmark_method_and_repeat_from_the_file_name(tree):
    write(paths.RESULTS / "timing" / "glide" / "cdb_guideline_passages_r2.jsonl", [{"claim_id": "x", "s": 0.2, "repeat": 2}])
    (paths.RESULTS / "timing" / "glide" / "throughput_cdb_guideline_passages_r2.json").write_text('{"meta": {}, "rows": []}')
    rows, windows = answers.timing("glide")
    assert rows == [{"claim_id": "x", "s": 0.2, "repeat": 2, "model": "glide", "benchmark": "cdb",
                     "method": "guideline_passages"}]
    assert windows[0]["method"] == "guideline_passages" and windows[0]["repeat"] == 2


# ------------------------------------------------------------------------------------------- the shipped files

def shipped_answer_files():
    folder = paths.RESULTS / "answers"
    return sorted(p for p in folder.glob("*/*/*_*.jsonl") if p.parent.name in answers.BENCHMARKS) if folder.exists() else []


@pytest.mark.skipif(not shipped_answer_files(), reason="needs the shipped answers (results/answers/)")
@pytest.mark.parametrize("path", shipped_answer_files(), ids=lambda p: str(p.relative_to(paths.RESULTS)))
def test_every_shipped_answer_file_covers_its_half(path):
    model, bench = path.parent.parent.name, path.parent.name
    method, split = path.stem.rsplit("_", 1)
    got = answers.answers(model, bench, method, split)
    gold, _ = answers.labels(bench, split)
    assert list(got) == list(gold)
    for a in got.values():
        assert (a["p"] is None) == (a["label"] == "NO_ANSWER"), a  # the unanswered rule's two signs agree


@pytest.mark.skipif(not (paths.DATA / "signor" / "test.jsonl").exists(), reason="needs the shipped statements (data/)")
def test_shipped_halves_have_the_papers_sizes():
    assert [len(answers.labels(b, s)[0]) for b in ("signor", "cdb") for s in ("train", "test")] == [1226, 842, 1000, 874]
    assert [len(answers.validation(b)[0]) for b in ("signor", "cdb")] == [478, 400]


LATER = (("signor", "optimized_fulltext", "optimized"), ("cdb", "tested_fix", "guideline_passages"))  # later, reference


@pytest.mark.skipif(not shipped_answer_files(), reason="needs the shipped answers (results/answers/)")
@pytest.mark.parametrize("bench,later,reference", LATER)
def test_a_later_run_asks_the_test_half_as_the_evaluation_did(bench, later, reference):
    """The later method, and its reference method asked again in the same run, answer every statement of the test
    half, built as in the evaluation (the same fingerprint); asking again changes few verdicts."""
    first = answers.answers("glide", bench, reference, "test")
    again = answers.answers("glide", bench, f"{reference}_again", "test")
    new = answers.answers("glide", bench, later, "test")
    assert list(first) == list(again) == list(new)
    assert all(first[k]["input"] == again[k]["input"] == new[k]["input"] for k in first)
    assert sum(first[k]["label"] != again[k]["label"] for k in first) <= 4
    assert max(abs(first[k]["p"] - again[k]["p"]) for k in first) <= 0.07


@pytest.mark.skipif(not (paths.WORK / "proclaim" / "labels.json").exists() or not shipped_answer_files(),
                    reason="needs the shipped answers and ProClaim-eval's labels (make proclaim-labels)")
def test_all_statements_are_both_test_halves_then_proclaim_eval():
    for model in ("glide", "claude-opus-5-5", "gpt-6.1-sol", "glm-5.3"):
        gold, papers, got = answers.all_statements(model)
        assert len(gold) == 1811 and list(gold) == list(papers) == list(got)
        assert [k.split(":")[0] for k in gold] == ["signor"] * 842 + ["cdb"] * 874 + ["proclaim"] * 95
        for method in ("plain", "optimized"):
            assert len(answers.proclaim(method, model)[2]) == 95
