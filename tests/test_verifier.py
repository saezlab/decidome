"""Offline tests of the request path: the language models' request wrapper and reply parsing (fake transports), the
plain question, the evidence cuts, a method's fitting to a short input limit, the decision models' client (a fake
server) and the request cache with recorded replies."""

import io
import json
import urllib.error

import pytest

from verifier import cache, decision_models, evidence, language_models as lm, methods as M, models, prompts
from verifier.cache import RequestCache

QUESTIONS = {"supports": {"type": "noul", "instructions": "Does it?"},
             "verdict": {"type": "choice", "instructions": "Which?", "criteria": {"SUPPORT": "yes", "REFUTE": "no"}}}


def fake(reply, stop="end_turn"):
    seen = {}

    def send(user, schema):
        seen.update(user=user, schema=schema)
        return json.dumps(reply), {"input_tokens": 10, "output_tokens": 5}, stop
    return send, seen


def test_prompt_and_schema_name_every_field_and_question():
    send, seen = fake({"supports": {"answer": "yes", "p_yes": 0.7}, "verdict": {"label": "SUPPORT", "p_support": 0.75}})
    out = lm.ChatDecider(send, "m")({"abstract": "text", "established": ["a.", "b."]}, QUESTIONS)
    assert "## abstract\ntext" in seen["user"] and "- a.\n- b." in seen["user"]
    assert "- SUPPORT: yes" in seen["user"] and "p_support, the probability that SUPPORT is the right option" in seen["user"]
    assert seen["schema"]["required"] == ["supports", "verdict"]
    assert seen["schema"]["properties"]["supports"]["required"] == ["answer", "p_yes"]  # the answer before the probability
    assert seen["schema"]["properties"]["verdict"]["required"] == ["label", "p_support"]
    assert seen["schema"]["properties"]["verdict"]["properties"]["label"]["enum"] == ["SUPPORT", "REFUTE"]
    assert out["answers"]["supports"] == {"type": "noul", "noul": 0.7, "stated": "yes"}
    assert out["answers"]["verdict"] == {"type": "choice", "choice": "SUPPORT", "stated": "SUPPORT",
                                         "probabilities": {"SUPPORT": 0.75, "REFUTE": 0.25}}


def test_the_wrapper_is_the_one_the_paper_printed():
    text = lm.render({"claim": "A binds B"}, {"verdict": QUESTIONS["verdict"]})
    assert text == ("# Text fields\n\n## claim\nA binds B\n\n# Questions\n\n## verdict (choose one: give label, the key of "
                    "the option you choose, then p_support, the probability that SUPPORT is the right option)\nWhich?\n"
                    "Options:\n- SUPPORT: yes\n- REFUTE: no")


def test_probabilities_are_clipped_and_bad_answers_and_refusals_raise():
    send, _ = fake({"supports": {"answer": "no", "p_yes": 1.4}, "verdict": {"label": "REFUTE", "p_support": -0.2}})
    out = lm.ChatDecider(send, "m")({"x": "y"}, QUESTIONS)
    assert out["answers"]["supports"]["noul"] == 1.0
    assert out["answers"]["verdict"]["probabilities"] == {"SUPPORT": 0.0, "REFUTE": 1.0}
    for reply in ({"supports": {"answer": "maybe", "p_yes": 0.5}, "verdict": {"label": "SUPPORT", "p_support": 0.5}},
                  {"supports": {"answer": "yes", "p_yes": 0.5}, "verdict": {"label": "UNSURE", "p_support": 0.5}}):
        with pytest.raises(lm.NoAnswer, match="no valid answer") as error:
            lm.ChatDecider(fake(reply)[0], "m")({"x": "y"}, QUESTIONS)
        assert error.value.reason == "no_valid_answer"
    with pytest.raises(lm.Refused, match="10 input tokens, 5 output tokens") as error:
        lm.ChatDecider(fake({}, stop="refusal")[0], "m")({"x": "y"}, QUESTIONS)
    assert isinstance(error.value, lm.NoAnswer) and error.value.reason == "refused"
    # a reply cut without a finish reason is the connection's failure: asked again, not recorded
    with pytest.raises(RuntimeError, match="unreadable reply") as error:
        lm.ChatDecider(lambda user, schema: ('{"verdict": {"lab', {}, None), "m")({"x": "y"}, QUESTIONS)
    assert not isinstance(error.value, lm.NoAnswer)


def test_the_answer_is_taken_out_of_a_fence_or_prose():
    answer = {"supports": {"answer": "yes", "p_yes": 0.8}, "verdict": {"label": "REFUTE", "p_support": 0.3}}
    keys = list(QUESTIONS)
    assert lm.extract_json(json.dumps(answer), keys) == answer
    assert lm.extract_json("```json\n" + json.dumps(answer) + "\n```", keys) == answer
    other = {"supports": {"answer": "no", "p_yes": 0.1}, "verdict": {"label": "SUPPORT", "p_support": 0.9}}
    prose = f"For example {{\"a\": 1}} or {json.dumps(other)}. My answer:\n{json.dumps(answer)}\nDone."
    assert lm.extract_json(prose, keys) == answer  # the last object with every question's name
    with pytest.raises(ValueError):
        lm.extract_json("I cannot tell from this text.", keys)
    out = lm.ChatDecider(lambda user, schema: ("Here it is:\n```json\n" + json.dumps(answer) + "\n```", {}, "end_turn"), "m")(
        {"x": "y"}, QUESTIONS)
    assert out["answers"]["verdict"]["stated"] == "REFUTE"


def test_claude_is_asked_through_the_gateway_streamed_with_effort_and_schema(monkeypatch):
    import types
    sdk = pytest.importorskip("anthropic")
    seen = {}

    class Stream:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def __iter__(self):
            return iter(())

        def get_final_message(self):
            blocks = [types.SimpleNamespace(type="thinking", thinking=""),
                      types.SimpleNamespace(type="text", text='{"verdict": {"label": "SUPPORT", "p_support": 0.9}}')]
            return types.SimpleNamespace(content=blocks, stop_reason="end_turn", stop_details=None,
                                         usage=types.SimpleNamespace(input_tokens=100, output_tokens=40))

    class Client:
        def __init__(self, **options):
            seen["options"] = options
            self.messages = types.SimpleNamespace(stream=lambda **kw: seen.update(request=kw) or Stream())

    monkeypatch.setattr(sdk, "Anthropic", Client)
    monkeypatch.setenv("CHAT_GATEWAY_URL", "https://gw.example/v1")
    monkeypatch.setenv("CHAT_GATEWAY_KEY", "k")
    text, usage, stop = lm.anthropic("some-claude", "xhigh")("the prompt", {"type": "object"})
    assert seen["options"]["base_url"] == "https://gw.example" and seen["options"]["api_key"] == "k"
    request = seen["request"]
    assert request["output_config"] == {"effort": "xhigh", "format": {"type": "json_schema", "schema": {"type": "object"}}}
    assert "temperature" not in request and request["max_tokens"] == 64000
    assert json.loads(text)["verdict"]["label"] == "SUPPORT" and usage["output_tokens"] == 40 and stop == "end_turn"


REFUSAL_STREAM = """event: message_start
data: {"type": "message_start", "message": {"id": "msg_0", "type": "message", "role": "assistant", "model": "some-claude", "content": [], "stop_reason": null, "stop_sequence": null, "usage": {"input_tokens": 5878, "output_tokens": 0}}}

event: message_delta
data: {"type": "message_delta", "delta": {"stop_reason": "refusal", "stop_sequence": null, "stop_details": {"type": "refusal", "category": "bio", "explanation": null}}, "usage": {"output_tokens": 0}}

event: message_stop
data: {"type": "message_stop"}

"""


def test_a_claude_refusal_keeps_its_category_from_the_streams_message_delta(monkeypatch):
    """The refusal category is in the message_delta event only; the SDK's final message drops it. A refusal stream in
    the API's event format is replayed through the SDK's own client, with no network."""
    sdk = pytest.importorskip("anthropic")
    import httpx
    real = sdk.Anthropic

    def replay(request):
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, text=REFUSAL_STREAM)

    def client(**options):
        return real(**options, http_client=httpx.Client(transport=httpx.MockTransport(replay)))

    monkeypatch.setattr(sdk, "Anthropic", client)
    monkeypatch.setenv("CHAT_GATEWAY_URL", "https://gw.example/v1")
    monkeypatch.setenv("CHAT_GATEWAY_KEY", "k")
    send = lm.anthropic("some-claude", "xhigh")
    text, usage, stop = send("the prompt", {"type": "object"})
    assert (text, stop) == ("", "refusal")
    assert usage == {"input_tokens": 5878, "output_tokens": 0, "refusal_category": "bio", "refusal_explanation": None}
    with pytest.raises(lm.Refused, match=r"declined the request \(category bio\), 5878 input tokens"):
        lm.ChatDecider(send, "some-claude")({"x": "y"}, QUESTIONS)


def test_an_answer_cut_at_the_output_cap_is_recorded_wrong_and_other_failures_are_not():
    with pytest.raises(lm.NoAnswer, match="output cap reached: finish length"):
        lm.ChatDecider(fake({}, stop="length")[0], "m")({"x": "y"}, QUESTIONS)
    method = M.Method("signor", "plain", {"kind": "plain", "text": "abstract"})
    statement = {"claim_id": "c", "claim": "A binds B", "title": "T", "abstract": "Abs", "fulltext": "", "captions": ""}
    record = method(statement, lm.ChatDecider(fake({}, stop="length")[0], "m"))
    assert record["label"] == "NO_ANSWER" and record["p"] is None and record["no_answer"].startswith("output cap reached")
    with pytest.raises(RuntimeError, match="empty reply"):  # not recorded, so the run asks again
        method(statement, lm.ChatDecider(lambda user, schema: ("", {}, "stop"), "m"))


def test_a_streamed_reply_is_read_with_its_usage():
    events = ['data: {"choices": [{"delta": {"reasoning_content": "think"}}]}', "",
              'data: {"choices": [{"delta": {"content": "{\\"verdict\\": "}}]}',
              'data: {"choices": [{"delta": {"content": "{\\"SUPPORT\\": 0.9, \\"REFUTE\\": 0.1}}"}, "finish_reason": "stop"}]}',
              'data: {"choices": [], "usage": {"prompt_tokens": 12, "completion_tokens": 7}}', "data: [DONE]"]
    text, usage, finish = lm.read_stream(e.encode() for e in events)
    assert json.loads(text) == {"verdict": {"SUPPORT": 0.9, "REFUTE": 0.1}} and finish == "stop"
    assert usage == {"input_tokens": 12, "output_tokens": 7, "reasoning_chars": 5}


def test_a_streamed_refusal_and_the_reasoning_tokens_are_read():
    events = ['data: {"choices": [{"delta": {"refusal": "I can\'t help with that."}}]}',
              'data: {"choices": [{"delta": {}, "finish_reason": "stop"}]}',
              'data: {"choices": [], "usage": {"prompt_tokens": 50, "completion_tokens": 30, "completion_tokens_details": {"reasoning_tokens": 20}}}',
              "data: [DONE]"]
    text, usage, finish = lm.read_stream(e.encode() for e in events)
    assert text == "" and finish == "refusal" and usage["refusal"] == "I can't help with that."
    assert usage["output_tokens"] == 30 and usage["reasoning_tokens"] == 20
    with pytest.raises(lm.Refused, match="I can't help with that.") as error:
        lm.ChatDecider(lambda user, schema: (text, usage, finish), "m")({"x": "y"}, QUESTIONS)
    assert "50 input tokens, 30 output tokens" in str(error.value)


def test_openai_models_on_bedrock_get_a_strict_schema_effort_and_no_temperature(monkeypatch):
    seen = []
    monkeypatch.setattr(lm, "_post_stream", lambda url, key, body, tries: seen.append((url, key, body)) or ("{}", {}, "stop"))
    monkeypatch.setenv("BEDROCK_OPENAI_URL", "https://bedrock.example/openai/v1/")
    monkeypatch.setenv("AWS_BEARER_TOKEN_BEDROCK", "bk")
    monkeypatch.setenv("CHAT_GATEWAY_URL", "https://gw.example/v1")
    monkeypatch.setenv("CHAT_GATEWAY_KEY", "gk")
    lm.bedrock_openai("some-gpt", "xhigh")("the prompt", {"type": "object"})
    url, key, body = seen[0]
    assert url == "https://bedrock.example/openai/v1/chat/completions" and key == "bk"
    assert "temperature" not in body and body["max_completion_tokens"] == 64000 and body["reasoning_effort"] == "xhigh"
    assert body["response_format"]["json_schema"]["strict"] is True and body["stream"] is True
    lm.gateway("glm", "max")("the prompt", {"type": "object"})
    url, key, body = seen[1]
    assert url == "https://gw.example/v1/chat/completions" and key == "gk" and body["temperature"] == 0
    assert body["max_tokens"] == 64000 and "strict" not in body["response_format"]["json_schema"]


def test_a_guideline_prompt_runs_on_a_language_model():
    spec = prompts.load(prompts.paths.PROMPTS / "cdb/guideline_prompt.yaml")
    statement = {"claim_id": "c", "claim": "WNT3A as ligand directly interacts extracellularly with FZD1 as receptor",
                 "a": "WNT3A", "b": "FZD1", "title": "T", "abstract": "Wnt3a binds Frizzled-1.", "fulltext": "", "captions": ""}
    send, seen = fake({"verdict": {"label": "SUPPORT", "p_support": 0.8}})
    record = prompts.ask(spec, statement, lm.ChatDecider(send, "m"))
    assert record["label"] == "SUPPORT" and record["calls"] == 1 and "Wnt3a" in seen["user"]
    send, _ = fake({"verdict": {"label": "REFUTE", "p_support": 0.7}})  # the stated verdict, even against its probability
    record = prompts.ask(spec, statement, lm.ChatDecider(send, "m"))
    assert record["label"] == "REFUTE" and record["final"]["probabilities"]["SUPPORT"] == 0.7


def test_plain_question_asks_once_with_legends_only_for_full_text():
    statement = {"claim_id": "c", "claim": "A binds B", "title": "T", "abstract": "Abs", "fulltext": "Body", "captions": "Fig. 1"}
    asked = []

    def decide(state, questions):
        asked.append((state, questions))
        return {"answers": {"supports": {"type": "noul", "noul": 0.6}}}
    out = prompts.ask_plain(statement, decide, "abstract")
    prompts.ask_plain(statement, decide, "fulltext")
    prompts.ask_plain({**statement, "captions": ""}, decide, "fulltext")
    assert out == {"label": "SUPPORT", "p": 0.6, "calls": 1}
    assert asked[0][1]["supports"]["instructions"] == "Does the paper support the claim: A binds B?"
    assert list(asked[0][0]) == ["paper_title", "paper_abstract"]
    assert list(asked[1][0]) == ["paper_title", "paper_abstract", "paper_fulltext", "paper_figure_legends"]
    assert list(asked[2][0]) == ["paper_title", "paper_abstract", "paper_fulltext"]
    stated = prompts.ask_plain(statement, lambda s, q: {"answers": {"supports": {"type": "noul", "noul": 0.6, "stated": "no"}}}, "abstract")
    assert stated == {"label": "REFUTE", "p": 0.6, "calls": 1}  # a language model's stated answer is the verdict
    half = prompts.ask_plain(statement, lambda s, q: {"answers": {"supports": {"type": "noul", "noul": 0.5}}}, "abstract")
    assert half["label"] == "SUPPORT"  # P(yes) >= 0.5


def test_language_models_are_cached_under_their_reply_format():
    assert models.cache_identity("glide") == ("glide", "fastino/GLiDE")
    assert models.cache_identity("claude-opus-5-5") == ("anthropic-gateway", "global.anthropic.claude-opus-5-5@xhigh reply:verdict-p")
    assert models.cache_identity("glm-5.3") == ("gateway", "zai-org/GLM-5.3@max reply:verdict-p")
    assert models.cache_identity("glm-5.3-ebi") == ("gateway", "embl-ebi/glm-5.3-max@max reply:verdict-p")
    assert models.cache_identity("mammoth-1") == ("qev", "baselabs/mammoth-1@61cec44")


def test_a_setting_changes_the_id_sent_to_a_language_models_endpoint_but_not_its_cache_identity(monkeypatch):
    from verifier import settings
    monkeypatch.setattr(settings, "_file_values", lambda: {})
    for name in ("CLAUDE_OPUS_MODEL", "GPT_SOL_MODEL", "GLM_MODEL"):
        monkeypatch.delenv(name, raising=False)
    assert [models.model_id(m) for m in ("claude-opus-5-5", "gpt-6.1-sol", "glm-5.3")] == \
        ["global.anthropic.claude-opus-5-5", "global.openai.gpt-6.1-sol", "zai-org/GLM-5.3"]
    monkeypatch.setenv("GLM_MODEL", "glm-5.3")
    assert models.model_id("glm-5.3") == "glm-5.3"
    assert models.cache_identity("glm-5.3") == ("gateway", "zai-org/GLM-5.3@max reply:verdict-p")


def test_the_120000_character_cut_keeps_evidence_under_the_limit():
    statement = {"title": "t", "abstract": "a" * 100, "captions": "", "fulltext": "x" * (evidence.MAX_EVIDENCE + 5000)}
    cut = evidence.prepare(statement)
    assert cut["truncated"] and cut["fulltext"].endswith("\n[full text cut here]")
    assert len(cut["fulltext"]) - len(evidence.MARK["fulltext"]) + 101 == evidence.MAX_EVIDENCE
    assert evidence.prepare({"title": "t", "abstract": "a", "fulltext": "short"})["fulltext"] == "short"


def test_passages_replace_the_full_text_and_the_abstract_arm_drops_it():
    s = {"claim_id": "c", "has_fulltext": True, "fulltext": "body", "captions": "legends", "title": "T"}
    assert evidence.with_passages(s, {"c": {"fulltext": "[Results] one", "captions": ""}}) == \
        {"claim_id": "c", "has_fulltext": True, "fulltext": "[Results] one", "title": "T"}
    assert evidence.with_passages({**s, "has_fulltext": False}, {}) == {**s, "has_fulltext": False}
    with pytest.raises(KeyError):
        evidence.with_passages(s, {})
    assert evidence.abstract_only(s) == {"claim_id": "c", "has_fulltext": False, "title": "T"}


def test_evidence_is_cut_to_the_longest_text_that_fits_a_model_limit():
    tokens = lambda c: 100 + len(c.get("fulltext", "")) + len(c.get("captions", ""))  # one token per character
    statement = {"claim_id": "c", "fulltext": "f" * 1000, "captions": "l" * 200}
    assert evidence.fit(statement, tokens, 2000) == (statement, None)
    mark = len(evidence.MARK["fulltext"])
    cut, kept = evidence.fit(statement, tokens, 800)
    assert kept == {"fulltext": [500 - mark, 1000]} and tokens(cut) == 800 and cut["captions"] == statement["captions"]
    assert cut["fulltext"] == "f" * (500 - mark) + evidence.MARK["fulltext"] and cut["truncated"]
    again, kept = evidence.fit({**statement, "fulltext": "f" * 900 + evidence.MARK["fulltext"]}, tokens, 800)
    assert again["fulltext"] == cut["fulltext"] and kept == {"fulltext": [500 - mark, 900]}
    cut, kept = evidence.fit(statement, tokens, 250)  # too long even with no full text: the legends are cut next
    assert cut["fulltext"] == evidence.MARK["fulltext"] and kept["fulltext"] == [0, 1000] and tokens(cut) == 250
    assert kept["captions"][1] == 200 and cut["captions"].endswith(evidence.MARK["captions"])
    cut, kept = evidence.fit(statement, tokens, 50)  # nothing fits: both emptied, left to the server to refuse
    assert kept == {"fulltext": [0, 1000], "captions": [0, 200]}


def test_a_method_fits_its_request_to_a_short_limit_and_again_if_the_server_refuses():
    method = M.load()["signor"]["plain"]
    statement = {"claim_id": "c", "claim": "A activates B", "title": "T", "abstract": "abstract", "fulltext": "word " * 4000,
                 "captions": "legend", "has_fulltext": True}
    count = lambda state, questions: len(json.dumps(state)) // 4  # a stand-in tokeniser
    asked, refuse = [], []

    def decide(state, questions):
        asked.append(len(json.dumps(state)) // 4)
        if refuse:
            raise decision_models.TooLong(refuse.pop())
        return {"answers": {"supports": {"type": "noul", "noul": 0.8}}}
    whole = method(statement, decide)  # no limit: the request is sent as it is
    assert "kept" not in whole and asked[-1] > 4000
    asked.clear()
    decide.fit = (1000, count)
    refuse.append("state plus longest question is 1100 tokens, limit is 1000")
    out = method(statement, decide)
    assert asked[0] <= 1000 and asked[1] <= 1000 - evidence.STEP  # fitted, refused, fitted to a lower limit
    assert out["label"] == "SUPPORT" and out["kept"]["fulltext"][1] == 20000 and out["kept"]["fulltext"][0] < 4000
    assert "kept" not in method({**statement, "fulltext": "short text"}, decide)
    state, questions = method.request(statement)
    assert list(state) == ["paper_title", "paper_abstract", "paper_fulltext", "paper_figure_legends"] and "supports" in questions


def test_a_served_decision_model_is_asked_like_glide_and_a_length_refusal_is_told_apart(monkeypatch):
    monkeypatch.setenv("SOME_URLS", "http://a:1/,http://b:2")
    monkeypatch.setattr(decision_models.time, "sleep", lambda s: None)
    replies = [urllib.error.HTTPError("u", 529, "busy", {}, io.BytesIO(b'{"detail": "The model is busy."}')),
               io.BytesIO(json.dumps({"answers": {"supports": {"type": "noul", "noul": 0.9}}}).encode())]
    sent = []

    def urlopen(request, timeout):
        sent.append((request.full_url, json.loads(request.data)))
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply
    monkeypatch.setattr(decision_models.urllib.request, "urlopen", urlopen)
    decide = decision_models.served("SOME_URLS", "some-model")
    out = decide({"x": "y"}, {"supports": QUESTIONS["supports"]})
    assert out["answers"]["supports"]["noul"] == 0.9 and out["usage"]["cost"] == 0
    assert [u for u, _ in sent] == ["http://a:1/v1/systemone", "http://b:2/v1/systemone"]  # a busy server is asked again
    assert sent[0][1] == {"model": "some-model", "state": {"x": "y"}, "questions": {"supports": QUESTIONS["supports"]}}
    for body in (b'{"detail":[{"msg":"state plus longest question is 20000 tokens, limit is 16384"}]}',
                 b'{"detail":"Question branch exceeds the 8192-token limit; no input was truncated."}'):
        replies.append(urllib.error.HTTPError("u", 422, "x", {}, io.BytesIO(body)))
        with pytest.raises(decision_models.TooLong):
            decide({"x": "y"}, {"supports": QUESTIONS["supports"]})


def test_the_cache_key_and_the_recorded_replies_answer_offline(tmp_path):
    state, questions = {"x": "y"}, {"supports": QUESTIONS["supports"]}
    k = cache.key("glide", "fastino/GLiDE", state, questions)
    # the key the paper's runs used: SHA-1 of [backend, model, state, questions] as JSON, keys sorted
    assert k == "1af2016746a676bb5637f4d9aab5191808c55813"
    replies = tmp_path / "replies.jsonl"
    replies.write_text(json.dumps({"key": k, "response": {"answers": {"supports": {"type": "noul", "noul": 0.25}}}}) + "\n")
    offline = RequestCache(None, offline=True, replies=[replies])
    assert offline(state, questions)["answers"]["supports"]["noul"] == 0.25 and offline.cached == 1
    with pytest.raises(cache.NotCached):
        offline({"x": "z"}, questions)
    calls = []
    live = RequestCache(tmp_path / "c.sqlite", decide=lambda s, q: calls.append(1) or {"answers": {}, "usage": {"input_tokens": 3}})
    live({"x": "z"}, questions)
    live({"x": "z"}, questions)
    assert len(calls) == 1 and live.new == 1 and live.cached == 1 and live.tokens_in == 3


def test_the_loops_keep_rule_uses_the_papers_draws():
    """The loop's one-sided bound (scoring.bootstrap at 0.05) equals the paper loop's own bootstrap: per-paper sums of
    the paired differences, random.Random(0).choices over papers, the ratio of sums, the 100th of 2,000 sorted values."""
    import random
    from verifier.self_improvement.loop import paired_gain
    rng = random.Random(7)
    shown = [{"claim_id": f"s{i}", "label": rng.choice(["SUPPORT", "REFUTE"]), "groups": {"paper": f"p{i // 3}"}} for i in range(90)]
    new = {s["claim_id"]: {"label": rng.choice(["SUPPORT", "REFUTE"])} for s in shown}
    old = {s["claim_id"]: {"label": rng.choice(["SUPPORT", "REFUTE"])} for s in shown}
    n, a0, a1, gain, lower = paired_gain(shown, new, old)
    right = lambda r, s: float(r[s["claim_id"]]["label"] == s["label"])
    by_paper = {}
    for s in shown:
        by_paper.setdefault(s["groups"]["paper"], []).append(right(new, s) - right(old, s))
    totals = [(sum(v), len(v)) for v in by_paper.values()]
    draws, means = random.Random(0), []
    for _ in range(2000):
        picked = draws.choices(totals, k=len(totals))
        means.append(sum(t for t, _ in picked) / sum(k for _, k in picked))
    assert n == 90 and lower == sorted(means)[100] and abs(gain - (a1 - a0)) < 1e-12
