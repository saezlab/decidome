"""The answer files: an answer is reused only while its statement is unchanged."""

import json

from verifier.runner import fingerprint, load, run_cached


def counting():
    calls = []

    def fn(statement):
        calls.append(statement["claim_id"])
        return {"label": "SUPPORT", "text_seen": statement["claim"]}
    return fn, calls


def test_unchanged_reused_changed_asked_again_others_kept(tmp_path):
    path = tmp_path / "m.jsonl"
    a = {"claim_id": "a", "claim": "A binds B"}
    b = {"claim_id": "b-neg", "claim": "B inhibits C"}
    other = {"claim_id": "c", "claim": "C binds D"}  # another fold: answered once, then not passed again
    fn, calls = counting()
    run_cached([a, b, other], fn, path)
    assert sorted(calls) == ["a", "b-neg", "c"]

    fn, calls = counting()
    rebuilt = {"claim_id": "b-neg", "claim": "B activates C"}  # a changed statement under the same id
    out = run_cached([a, rebuilt], fn, path)
    assert calls == ["b-neg"]
    assert out["b-neg"]["text_seen"] == "B activates C" and out["a"]["text_seen"] == "A binds B"
    lines = [json.loads(line) for line in open(path)]
    assert sorted(r["claim_id"] for r in lines) == ["a", "b-neg", "c"]  # one line each; the old one is gone
    assert load(path, [a, rebuilt, other]).keys() == {"a", "b-neg", "c"}
    assert load(path, [b]) == {}  # the old statement no longer has an answer


def test_lines_without_a_fingerprint_count_as_changed(tmp_path):
    path = tmp_path / "m.jsonl"
    statement = {"claim_id": "a", "claim": "A binds B"}
    path.write_text(json.dumps({"claim_id": "a", "label": "REFUTE"}) + "\n")
    assert load(path, [statement]) == {}
    fn, calls = counting()
    out = run_cached([statement], fn, path)
    assert calls == ["a"] and out["a"]["input"] == fingerprint(statement)


def test_the_fingerprint_is_the_papers():
    """12 hex digits of the SHA-1 of the statement's JSON, keys sorted, not ASCII-escaped: the `input` of the paper's
    answer lines (value computed with the paper's runner)."""
    assert fingerprint({"claim_id": "a", "claim": "A binds B α", "fold": 2}) == "c69e07707603"
