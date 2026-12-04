"""The language models that built the SIGNOR benchmark (steps 3 and 4: Supplementary Note sn:signor): their settings, a
client, and a request cache that also replays a run offline.

Three models, all called through one endpoint that speaks the Anthropic Messages API (the paper used a LiteLLM gateway
that served all three; `anthropic` 0.77.0, anthropic-version 2023-06-01):
  EVIDENCE_CHECK_MODEL   the evidence check (step 3): Claude Sonnet 5.5, adaptive thinking, effort medium
  DECOY_MODEL            the decoy writer (step 4): Claude Opus 5.5, adaptive thinking, effort high
  REVIEW_MODEL           the decoy reviewer (step 4): Gemini 4 Argon, its own defaults
Their defaults are the route names of the paper's endpoint, which no other endpoint knows: with any other endpoint,
set all three to the names that endpoint gives these models. The name is part of every request (and of its cache key),
so such requests differ from the paper's in that field only. The Anthropic API alone serves the two Claude models but
not the reviewer, so step 4 needs an endpoint that also serves Gemini 4 Argon in the Anthropic format.

Settings (environment, else settings.env; `verifier.settings`):
  CONSTRUCTION_LM_URL                 the endpoint's base URL (empty: the Anthropic API, which has no Gemini model)
  CONSTRUCTION_LM_KEY                 its API key
  CONSTRUCTION_LM_ANTHROPIC_VERSION   a pinned anthropic-version header, for an endpoint that accepts only one
  EVIDENCE_CHECK_MODEL, DECOY_MODEL, REVIEW_MODEL

Every reply is stored under the SHA-256 of its request (the request as canonical JSON: keys sorted, no spaces), one
file per reply in the step's cache folder. A request sent before is answered from the cache; with `offline` (no
client) a request not in the cache stops the run (NotCached) instead of reaching a model. The paper's caches quote the
papers and are not shipped, so the paper's construction can be run again but not replayed: a new run asks the models
anew, and they write other false statements.
"""

import datetime
import json
import re

from build.signor.freeze import canonical, sha256, write_json
from verifier import settings

DEFAULTS = {"EVIDENCE_CHECK_MODEL": "vertex_ai/claude-sonnet-5-5-eu", "DECOY_MODEL": "vertex_ai/claude-opus-5-5-eu",
            "REVIEW_MODEL": "vertex_ai/gemini-4-argon-eu"}
READ_TIMEOUT = 300  # seconds without a byte from a streaming reply before it counts as stalled and is retried


class NotCached(RuntimeError):
    """An offline replay met a request that no cached reply answers."""


def model_names(**overrides):
    """{setting: model name}: the defaults, then the settings, then explicit overrides (command-line options)."""
    return {k: overrides.get(k) or settings.get(k, v) for k, v in DEFAULTS.items()}


def client():
    """An Anthropic client for the construction endpoint."""
    import anthropic
    key = settings.require("CONSTRUCTION_LM_KEY")
    version = settings.get("CONSTRUCTION_LM_ANTHROPIC_VERSION")
    return anthropic.Anthropic(base_url=settings.get("CONSTRUCTION_LM_URL") or None, api_key=key, max_retries=4,
                               timeout=anthropic.Timeout(1800, connect=30, read=READ_TIMEOUT),
                               default_headers={"anthropic-version": version} if version else None)


def run_settings(lm):
    """What a run record keeps about the endpoint: whether it was custom (never its URL), the SDK and API versions."""
    if lm is None:
        return {"endpoint": "offline replay from the request cache"}
    import anthropic
    return {"endpoint": "custom (CONSTRUCTION_LM_URL)" if settings.get("CONSTRUCTION_LM_URL") else "Anthropic API",
            "anthropic_sdk": anthropic.__version__,
            "anthropic_version": settings.get("CONSTRUCTION_LM_ANTHROPIC_VERSION") or "the SDK's"}


def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def strip_none(obj):
    if isinstance(obj, dict):
        return {k: strip_none(v) for k, v in obj.items() if v is not None}
    return [strip_none(v) for v in obj] if isinstance(obj, list) else obj


def request_key(request):
    """The request's cache key: the SHA-256 of its canonical JSON."""
    return sha256(canonical(request))


def ask(lm, request, cache):
    """(the request's key, the model's reply, whether it came from the cache): from the cache when this exact request
    was sent before; else from the model (lm: a client), or NotCached when lm is None (offline replay)."""
    key = request_key(request)
    path = cache / f"{key}.json"
    if path.exists():
        return key, json.load(open(path))["response"], True
    if lm is None:
        raise NotCached(f"request {key[:16]} is not in {cache}")
    with lm.messages.stream(**request) as stream:
        response = stream.get_final_message().to_dict()
    write_json(path, {"request_sha256": key, "received": now(), "response": response})
    return key, response, False


def reply_text(response):
    return "".join(b.get("text", "") for b in response["content"] if b["type"] == "text")


def read_json_object(text):
    """(the JSON object in a reply, None) or (None, what is wrong with it)."""
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None, "Your reply has no JSON object."
    try:
        data = json.loads(m.group(0))
    except json.JSONDecodeError as error:
        return None, f"Your reply isn't valid JSON ({error})."
    if not isinstance(data, dict):
        return None, "Your reply isn't a JSON object."
    return data, None
