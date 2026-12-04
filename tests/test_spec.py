"""Prompts: spec loading, hashing by content, the one request a spec sends per statement; and the check that the
prompt files are the prompts that ran (the paper's method hashes) and the agent-facing texts are byte-identical."""

import ast
import hashlib
import json

import pytest
import yaml

from verifier import methods, paths
from verifier.prompts import SpecError, ask, load

FACTS = "def names(claim, answers):\n    return {'value': claim['a'], 'conclusion': 'The paper names ' + claim['a'] + '.'}\n"

# the method hashes of the paper's runs (results/methods.json) and the content hashes of its prompt specs
PAPER_METHODS = {"signor": {"plain": "ab7f4993ae", "guideline": "af65061b60", "guideline_passages": "19719e14ad",
                            "optimized": "3f7eaa0169", "optimized_abstract": "395461bf50"},
                 "cdb": {"plain": "ab7f4993ae", "guideline": "6b26f9921a", "guideline_passages": "35e735f1a6",
                         "guideline_abstract": "e0358d9bc0"}}
LATER_METHODS = {"signor": {"optimized_fulltext": "e582a88ce0"}, "cdb": {"tested_fix": "17aac3bbbc"}}
PAPER_PROMPTS = {"prompts/signor/guideline_prompt.yaml": "b2b8eba4", "prompts/cdb/guideline_prompt.yaml": "51ac8abb",
                 "prompts/signor/optimized_prompt.yaml": "40713bb6", "prompts/cdb/tested_fix_prompt.yaml": "ef15af48"}
# SHA-256 of the files as the models and the agent read them, recorded when the paper's runs were made
AGENT_FACING = {"self_improvement/protocol.md": "afb645108b3425570dede88c7186658228d5920561cc6a93729c220645b1f954",
                "signor_construction/evidence_check.md": "a4c098c8febc626ced2fe7f3e70f174713b45fb7cec05053452793701a123c69",
                "signor_construction/decoy_writer.md": "cd3058ea5cd395028d3013c349a46136e652857e99cfa0af8298c61cdef72507",
                "signor_construction/decoy_reviewer.md": "ad9998b5bd1cd8e5fbe33cae7e43e35e96e718ecbe6718333a0b5df142a94dab",
                "indra/curation_question.json": "48f5d681c41dd185b487fe2f25440a13c46c239d41f4490630e213199f3cb699",
                "signor/fix_X1.yaml": "520af214b87fdffa7a9c1bed8b10d864852105092e66ed8ee45314227a1984da",
                "cdb/fix_X2.yaml": "71db663a7ce8e78de02eaf038c18c6b6c1e18d5d0c0db68e31744ead5c79b5dc",
                # the module docstring of the loop code that ran (whose file's SHA-256 began 5c35602d)
                "self_improvement/fix_format.md": "50c3bb3c713df600a2d26ac094420b57571d977ed3baa2ec1273e14d7a8fcbf6"}


def spec(tmp_path, facts_file="facts.py", **extra):
    (tmp_path / facts_file).write_text(FACTS)
    return {"name": "toy", "dataset": "toy", "labels": ["SUPPORT", "REFUTE"],
            "state": {"rules": "1. A rule.", "claim": "{claim}", "abstract": "{abstract}", "full_text": "{fulltext}"},
            "steps": [{"id": "s", "nodes": [{"id": "names", "source": "code", "code": f"{tmp_path / facts_file}:names",
                                            "why": "a note", "backing": "untested"}]}],
            "final": {"question": {"instructions": "Does the paper support '{claim}'?"},
                      "options": {"SUPPORT": "It does.", "REFUTE": "It does not."}}, **extra}


def write(tmp_path, data, name="s.yaml", header=""):
    (tmp_path / name).write_text(header + yaml.safe_dump(data, sort_keys=False))
    return load(tmp_path / name)


def answer(p_support):
    def decide(state, questions):
        decide.seen = (state, questions)
        return {"answers": {"verdict": {"type": "choice", "choice": "SUPPORT" if p_support >= 0.5 else "REFUTE",
                                        "probabilities": {"SUPPORT": p_support, "REFUTE": 1 - p_support}}}}
    return decide


STATEMENT = {"claim_id": "c", "claim": "A binds B", "a": "A", "b": "B", "abstract": "text", "label": "SUPPORT"}


def test_one_request_with_facts_after_the_named_field(tmp_path):
    s = write(tmp_path, spec(tmp_path, facts={"key": "facts", "after": "rules"}, code_fields=["a", "claim"]))
    decide = answer(0.3)
    record = ask(s, STATEMENT, decide)
    state, questions = decide.seen
    assert list(state) == ["rules", "facts", "claim", "abstract"]  # full_text left out: the statement has none
    assert state["facts"] == ["The paper names A."]
    assert questions["verdict"]["instructions"] == "Does the paper support 'A binds B'?"
    assert record["label"] == "REFUTE" and record["calls"] == 1 and record["answers"]["names"]["value"] == "A"


def test_facts_go_last_by_default_and_code_fields_limit_what_code_sees(tmp_path):
    seen = tmp_path / "seen.py"
    seen.write_text("def f(claim, answers):\n    return {'value': sorted(claim), 'conclusion': None}\n")
    data = spec(tmp_path, code_fields=["a"])
    data["steps"].append({"id": "s2", "nodes": [{"id": "fields", "source": "code", "code": f"{seen}:f"}]})
    decide = answer(0.9)
    record = ask(write(tmp_path, data), STATEMENT, decide)
    assert list(decide.seen[0])[-1] == "established" and record["answers"]["fields"]["value"] == ["a"]


def test_a_tie_at_one_half_is_support():
    s = load(paths.ROOT / "prompts/cdb/guideline_prompt.yaml")
    assert ask(s, {**STATEMENT, "title": "T", "fulltext": "", "captions": ""}, answer(0.5))["label"] == "SUPPORT"


def test_hash_ignores_paths_names_comments_and_notes(tmp_path):
    (tmp_path / "x").mkdir()
    (tmp_path / "y").mkdir()
    a = write(tmp_path / "x", spec(tmp_path / "x"), header="# a comment\n")
    moved = spec(tmp_path / "y", name="other")
    moved["steps"][0]["nodes"][0]["why"] = "another note"
    b = write(tmp_path / "y", moved, name="b.yaml")
    assert a["hash"] == b["hash"]
    (tmp_path / "y" / "facts.py").write_text(FACTS.replace("names ", "mentions "))
    assert load(tmp_path / "y" / "b.yaml")["hash"] != a["hash"]
    edited = spec(tmp_path / "x")
    edited["state"]["rules"] = "1. Another rule."
    assert write(tmp_path / "x", edited, name="c.yaml")["hash"] != a["hash"]


def test_yaml_words_stay_words_and_booleans_are_rejected(tmp_path):
    data = spec(tmp_path)
    data["state"] = {"yes": "{claim}", "on": "{abstract}"}
    assert set(write(tmp_path, data)["state"]) == {"yes", "on"}
    (tmp_path / "t.yaml").write_text(yaml.safe_dump(spec(tmp_path)).replace("claim: '{claim}'", "true: '{claim}'"))
    with pytest.raises(SpecError, match="boolean"):
        load(tmp_path / "t.yaml")


def test_model_questions_in_steps_and_wrong_options_are_rejected(tmp_path):
    data = spec(tmp_path)
    data["steps"][0]["nodes"][0] = {"id": "q", "source": "evidence", "question": {"type": "noul", "instructions": "?"}}
    with pytest.raises(SpecError, match="code"):
        write(tmp_path, data)
    data = spec(tmp_path)
    data["final"]["options"] = {"SUPPORT": "yes"}
    with pytest.raises(SpecError, match="labels"):
        write(tmp_path, data)


@pytest.mark.parametrize("path", sorted(PAPER_PROMPTS))
def test_every_prompt_loads_with_the_papers_content_hash(path):
    s = load(paths.ROOT / path)
    assert s["labels"] == ["SUPPORT", "REFUTE"] and s["hash"] == PAPER_PROMPTS[path]


def test_method_hashes_equal_the_papers():
    got = {b: {n: m.hash for n, m in ms.items()} for b, ms in methods.load().items()}
    assert got == PAPER_METHODS
    later = {b: {n: m.hash for n, m in ms.items()} for b, ms in methods.load(later=True).items()}
    assert later == {b: PAPER_METHODS[b] | LATER_METHODS[b] for b in PAPER_METHODS}


def test_method_hashes_equal_results_methods_json():
    path = paths.RESULTS / "methods.json"
    if not path.exists():
        pytest.skip("needs results/methods.json")
    shipped = json.load(open(path))["benchmarks"]
    for b, ms in methods.load(later=True).items():
        for n, m in ms.items():
            record = shipped[b]["later_methods" if n in LATER_METHODS[b] else "methods"][n]
            assert record["hash"] == m.hash
            assert record["prompt_hash"] == m.prompt_hash


def test_steps_and_optimized_prompts_name_methods():
    for b, ms in methods.load().items():
        assert methods.optimized(b) in ms
        assert all(a in ms and c in ms for a, c in methods.steps(b).values())


def test_the_tested_fix_prompt_is_the_guideline_prompt_and_fix_x2():
    guideline = yaml.safe_load(open(paths.PROMPTS / "cdb/guideline_prompt.yaml"))
    tested = yaml.safe_load(open(paths.PROMPTS / "cdb/tested_fix_prompt.yaml"))
    fix = yaml.safe_load(open(paths.PROMPTS / "cdb/fix_X2.yaml"))
    instructions = guideline["final"]["question"]["instructions"] + "\n" + fix["rule"]
    assert tested["final"]["question"]["instructions"] == instructions
    assert tested["final"]["options"] == guideline["final"]["options"] and tested["state"] == guideline["state"]
    loop = yaml.safe_load(open(paths.RESULTS / "self_improvement/cdb/specs/cdb_X2.yaml"))
    assert {k: v for k, v in tested.items() if k not in ("name", "dataset")} == \
        {k: v for k, v in loop.items() if k not in ("name", "dataset")}


def test_the_optimized_prompt_is_the_guideline_prompt_and_fix_x1():
    guideline = yaml.safe_load(open(paths.PROMPTS / "signor/guideline_prompt.yaml"))
    optimized = yaml.safe_load(open(paths.PROMPTS / "signor/optimized_prompt.yaml"))
    fix = yaml.safe_load(open(paths.PROMPTS / "signor/fix_X1.yaml"))
    assert optimized["final"]["question"]["instructions"] == guideline["final"]["question"]["instructions"] + "\n" + fix["rule"]
    assert optimized["final"]["options"] == guideline["final"]["options"] and optimized["state"] == guideline["state"]


def test_rule_sources_cover_every_line_in_order():
    for bench, rules in (("signor", 21), ("cdb", 14)):
        sources = yaml.safe_load(open(paths.PROMPTS / bench / "rule_sources.yaml"))
        lines = yaml.safe_load(open(paths.PROMPTS / bench / "guideline_prompt.yaml"))["final"]["question"]["instructions"].split("\n")
        assert [x["line"] for x in sources["lines"]] == list(range(1, len(lines) + 1))
        assert sum(x["role"] == "rule" for x in sources["lines"]) == rules


@pytest.mark.parametrize("name", sorted(AGENT_FACING))
def test_agent_facing_texts_are_byte_identical_to_what_ran(name):
    assert hashlib.sha256((paths.PROMPTS / name).read_bytes()).hexdigest() == AGENT_FACING[name]


def test_the_agents_messages_are_the_ones_that_ran():
    text = yaml.safe_load(open(paths.PROMPTS / "self_improvement/agent_messages.yaml"))
    assert text["start"].format(bench="signor") == "Your benchmark is signor. Run the loop in your instructions until signor is frozen."
    assert (text["resume"].format(status="cdb: kept none;", bench="cdb")
            == "The loop has not finished: cdb: kept none; Continue the loop in your instructions until cdb is frozen.")


def test_the_agent_reads_the_fix_format_that_ran_as_the_docstring_of_verifier_loop():
    from verifier.self_improvement import agent
    text = agent.loop_file()
    assert ast.get_docstring(ast.parse(text), clean=False) == (paths.PROMPTS / "self_improvement/fix_format.md").read_text()
    assert "def paired_gain" in text
