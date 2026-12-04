"""Language models as verifiers: Claude Opus 5.5, GPT-6.1 sol and GLM-5.3 answer the decision models' request.

The request a method builds for a decision model (named text fields and named questions) becomes one user message
(`render`): each text field under its name, then each question with what to answer. A yes/no question asks for the
answer (yes or no) and p_yes, the probability that the answer is yes; a choice between two options lists the options
by key and asks for the label of the option chosen and p_<first key>, the probability that the first option is right
(for a verdict, p_support). The reply is requested as JSON in a schema built from the questions (`schema`), answer
before probability, through each API's setting for structured output. There is no system prompt: the model sees the
request a decision model sees, written out, and nothing else. Where a route shows the schema to the model without
enforcing it, the reply may wrap the JSON in a code fence or in prose; the parser takes the JSON object out of it
(`extract_json`). Probabilities are clipped to [0, 1].

The stated answer is kept as `stated`: it is the model's verdict, and its probability is scored on its own (AUPRC,
Brier), so the two can disagree (SUPPORT with p_support < 0.5).

A statement the model leaves without an answer that can be scored raises NoAnswer, is recorded with the verdict
NO_ANSWER and the error's message (which names the reason and the tokens the reply used) and counts as wrong; it is not
asked again. The reason (`NoAnswer.reason`) is one of: `output_cap` (the reply reached the output cap, as a reasoning
model can by thinking through its whole budget), `refused` (the model declined) or `no_valid_answer` (a reply the model
finished holds no answer in the schema). Failures of the connection are not the
model's: they raise other errors, are not recorded, and the run asks again.

REPLY names this reply format. It is part of a language model's request-cache identity (`models.py`), so replies in
another format are never reused or mixed with these.

Transports, one function each; a transport takes (message, schema) and returns (text, usage, stop reason):
  anthropic(model, effort)        the Anthropic SDK (anthropic 0.77.0 in the paper's run), streamed, against the
                                  Anthropic-compatible /v1/messages of the gateway in CHAT_GATEWAY_URL (key
                                  CHAT_GATEWAY_KEY); schema and effort in `output_config`, no temperature (Claude Opus 5.5
                                  takes no sampling parameters, so its answers are not exactly repeatable: the request
                                  cache keeps them). No fallback model: a refusal is recorded as such.
  gateway(model, effort)          an OpenAI-compatible gateway (CHAT_GATEWAY_URL, CHAT_GATEWAY_KEY), streamed, temperature
                                  0, `reasoning_effort`; the thinking trace is not kept, only its length (`reasoning_chars`).
  bedrock_openai(model, effort)   Amazon Bedrock's OpenAI-compatible chat completions (BEDROCK_OPENAI_URL, a Bedrock API key
                                  in AWS_BEARER_TOKEN_BEDROCK): streamed, the schema strict (enforced), `reasoning_effort`,
                                  `max_completion_tokens`, no temperature (these models take only the default). Output
                                  tokens include the reasoning tokens, also given apart (`reasoning_tokens`).
"""

import json
import re
import time
import urllib.error
import urllib.request

from verifier import settings

REPLY = "verdict-p"
MAX_OUTPUT_TOKENS = 64_000  # at the highest effort a reasoning model can think past 16,000 tokens and then give no answer
FINISHED = ("stop", "end_turn", "stop_sequence")  # the model ended its reply itself


class NoAnswer(RuntimeError):
    """The model gave no answer that can be scored; recorded as NO_ANSWER (wrong), not asked again."""

    def __init__(self, message, reason):
        super().__init__(message)
        self.reason = reason


class Refused(NoAnswer):
    """The model declined the request (stop reason "refusal", or OpenAI's `refusal` field)."""

    def __init__(self, message):
        super().__init__(message, "refused")


def p_key(question):
    """The probability field of a choice question: p_<first option key>, lower case (a verdict: p_support)."""
    keys = list(question["criteria"])
    if len(keys) != 2:
        raise ValueError(f"a language model answers a choice between two options, not {len(keys)}")
    return "p_" + keys[0].lower()


def render(state, questions):
    """The one user message a language model receives for a request."""
    parts = ["# Text fields"]
    for name, text in state.items():
        body = "\n".join(f"- {t}" for t in text) if isinstance(text, list) else str(text)
        parts.append(f"## {name}\n{body}")
    parts.append("# Questions")
    for name, q in questions.items():
        if q["type"] == "noul":
            parts.append(f"## {name} (yes/no: give answer, yes or no, then p_yes, the probability that the answer is yes)\n"
                         f"{q['instructions']}")
        else:
            first = next(iter(q["criteria"]))
            options = "\n".join(f"- {key}: {text}" for key, text in q["criteria"].items())
            parts.append(f"## {name} (choose one: give label, the key of the option you choose, then {p_key(q)}, the "
                         f"probability that {first} is the right option)\n{q['instructions']}\nOptions:\n{options}")
    return "\n\n".join(parts)


def schema(questions):
    """The JSON schema of the reply: per question, the answer then its probability, all required."""
    props = {}
    for name, q in questions.items():
        if q["type"] == "noul":
            fields = {"answer": {"type": "string", "enum": ["yes", "no"]}, "p_yes": {"type": "number"}}
        else:
            fields = {"label": {"type": "string", "enum": list(q["criteria"])}, p_key(q): {"type": "number"}}
        props[name] = {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}
    return {"type": "object", "properties": props, "required": list(questions), "additionalProperties": False}


def extract_json(text, keys):
    """The reply's JSON object: the whole text, or else the last object in it, inside a code fence or prose, that has
    every question's name as a key."""
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    decoder, found, i = json.JSONDecoder(), None, text.find("{")
    while i != -1:
        try:
            obj, end = decoder.raw_decode(text, i)
        except json.JSONDecodeError:
            i = text.find("{", i + 1)
            continue
        if isinstance(obj, dict) and all(k in obj for k in keys):
            found = obj
        i = text.find("{", end)
    if found is None:
        raise ValueError("no JSON object with the answers in the reply")
    return found


def parse(text, questions):
    """The answers, decision-model style, with the stated answer kept as `stated`."""
    data = extract_json(text.strip(), list(questions))
    answers = {}
    for name, q in questions.items():
        got = data[name]
        if q["type"] == "noul":
            if got["answer"] not in ("yes", "no"):
                raise ValueError(f"{name}: the answer {got['answer']!r} is neither yes nor no")
            answers[name] = {"type": "noul", "noul": min(1.0, max(0.0, float(got["p_yes"]))), "stated": got["answer"]}
            continue
        first, second = q["criteria"]
        if got["label"] not in q["criteria"]:
            raise ValueError(f"{name}: the label {got['label']!r} is not an option")
        p = min(1.0, max(0.0, float(got[p_key(q)])))
        answers[name] = {"type": "choice", "choice": got["label"], "stated": got["label"],
                         "probabilities": {first: p, second: 1 - p}}
    return answers


class ChatDecider:
    """A language model behind a transport, answering requests as a decision model does."""

    def __init__(self, transport, model):
        self.transport, self.model = transport, model

    def __call__(self, state, questions):
        start = time.time()
        text, usage, stop = self.transport(render(state, questions), schema(questions))
        tokens = f"{usage.get('input_tokens')} input tokens, {usage.get('output_tokens')} output tokens"
        if stop == "refusal":  # Anthropic gives a category, OpenAI a refusal message
            why = usage.get("refusal_category") or usage.get("refusal")
            raise Refused(f"refused: {self.model} declined the request (category {why}), {tokens}")
        if stop in ("length", "max_tokens"):
            raise NoAnswer(f"output cap reached: finish {stop}, {usage.get('output_tokens')} output tokens, "
                           f"{usage.get('reasoning_chars', 'unknown')} reasoning characters", "output_cap")
        if not text.strip():
            raise RuntimeError(f"empty reply: finish {stop}, {usage.get('reasoning_chars', 'unknown')} reasoning characters")
        try:
            answers = parse(text, questions)
        except (ValueError, KeyError, TypeError) as error:
            if stop in FINISHED:  # the model ended its reply: what it wrote is its answer
                raise NoAnswer(f"no valid answer in the reply: {error}; {tokens}", "no_valid_answer") from error
            raise RuntimeError(f"unreadable reply: finish {stop}: {error}") from error
        return {"model": self.model, "answers": answers,
                "usage": usage | {"cost": 0}, "latency_ms": round(1000 * (time.time() - start))}


def anthropic(model, effort, max_tokens=MAX_OUTPUT_TOKENS):
    import anthropic as sdk  # imported here so the decision-model runs need no SDK
    client = sdk.Anthropic(max_retries=4, timeout=sdk.Timeout(1800, connect=30),
                           base_url=re.sub(r"/v1/?$", "", settings.require("CHAT_GATEWAY_URL").rstrip("/")),
                           api_key=settings.require("CHAT_GATEWAY_KEY"))  # the SDK adds /v1/messages to the base URL

    def send(user, json_schema):
        with client.messages.stream(model=model, max_tokens=max_tokens, messages=[{"role": "user", "content": user}],
                                    output_config={"effort": effort,
                                                   "format": {"type": "json_schema", "schema": json_schema}}) as stream:
            details = stop_details(stream)  # reads every event of the stream
            r = stream.get_final_message()
        usage = {"input_tokens": r.usage.input_tokens, "output_tokens": r.usage.output_tokens}  # output includes thinking
        if r.stop_reason == "refusal":
            details = details or {}
            usage["refusal_category"] = details.get("category")
            usage["refusal_explanation"] = details.get("explanation")
        return "".join(b.text for b in r.content if b.type == "text"), usage, r.stop_reason
    return send


def stop_details(events):
    """The stop details of a streamed Claude reply (type, category, explanation) as a dict, or None.

    The API sends them in the stream's `message_delta` event, as `delta.stop_details`, when the model refuses; the
    SDK's final message (anthropic 0.77.0) does not keep them, so a refusal's category is read here, while the events
    are read."""
    found = None
    for event in events:
        if getattr(event, "type", None) != "message_delta":
            continue
        details = getattr(event.delta, "stop_details", None)
        if details is None:
            continue
        if isinstance(details, dict):
            found = details
        elif hasattr(details, "model_dump"):
            found = details.model_dump()
        else:
            found = {k: getattr(details, k, None) for k in ("type", "category", "explanation")}
    return found


def read_stream(lines):
    """(text, usage, finish reason) from the server-sent events of a streamed chat completion. A reply that is only a
    refusal (OpenAI's `refusal` field) comes back with finish "refusal" and its message in usage["refusal"]."""
    text, refusal, reasoning, usage, finish = [], [], 0, {}, None
    for raw in lines:
        line = raw.decode() if isinstance(raw, bytes) else raw
        line = line.strip()
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            break
        chunk = json.loads(data)
        usage = chunk.get("usage") or usage
        for choice in chunk.get("choices") or []:
            delta = choice.get("delta") or {}
            text.append(delta.get("content") or "")
            refusal.append(delta.get("refusal") or "")
            reasoning += len(delta.get("reasoning_content") or "")
            finish = choice.get("finish_reason") or finish
    out = {"input_tokens": usage.get("prompt_tokens", 0), "output_tokens": usage.get("completion_tokens", 0),
           "reasoning_chars": reasoning}
    if (usage.get("completion_tokens_details") or {}).get("reasoning_tokens") is not None:
        out["reasoning_tokens"] = usage["completion_tokens_details"]["reasoning_tokens"]
    if "".join(refusal).strip() and not "".join(text).strip():
        out["refusal"], finish = "".join(refusal)[:300], "refusal"
    return "".join(text), out, finish


def _post_stream(url, key, body, tries=4):
    """POST a streamed chat completion and read it, asking again after a failure of the connection (not after a
    request the server rejects as wrong)."""
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=900) as r:
                return read_stream(r)
        except urllib.error.HTTPError as error:
            if error.code in (400, 401, 403, 404) or attempt == tries - 1:
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if attempt == tries - 1:
                raise
        time.sleep(10 * 2 ** attempt)


def gateway(model, effort=None, tries=4):
    def send(user, json_schema):
        url, key = settings.require("CHAT_GATEWAY_URL").rstrip("/") + "/chat/completions", settings.require("CHAT_GATEWAY_KEY")
        body = {"model": model, "temperature": 0, "max_tokens": MAX_OUTPUT_TOKENS, "stream": True,
                "stream_options": {"include_usage": True}, "messages": [{"role": "user", "content": user}],
                "response_format": {"type": "json_schema", "json_schema": {"name": "answers", "schema": json_schema}}}
        if effort:
            body["reasoning_effort"] = effort
        return _post_stream(url, key, body, tries)
    return send


def bedrock_openai(model, effort, max_tokens=MAX_OUTPUT_TOKENS, tries=4):
    def send(user, json_schema):
        url = settings.require("BEDROCK_OPENAI_URL").rstrip("/") + "/chat/completions"
        body = {"model": model, "max_completion_tokens": max_tokens, "stream": True, "stream_options": {"include_usage": True},
                "messages": [{"role": "user", "content": user}], "reasoning_effort": effort,
                "response_format": {"type": "json_schema", "json_schema": {"name": "answers", "strict": True, "schema": json_schema}}}
        return _post_stream(url, settings.require("AWS_BEARER_TOKEN_BEDROCK"), body, tries)
    return send
