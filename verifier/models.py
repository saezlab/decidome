"""The six models of the paper, by the names their answer folders carry (`results/answers/<model>/`), and GLM-5.3's
second run on the test halves (`glm-5.3-ebi`), whose tokens give GLM-5.3's cost.

Each entry builds a `decide(state, questions)` that returns a decision-model response, {"answers": {question name:
{"type": "noul", "noul": P(yes)} or {"type": "choice", "choice": key, "probabilities": {...}}}, "usage": {...}}; a
language model's answers also carry `stated`, the answer it gave. Methods only call `decide`, so they run on any model.

| name               | model                                            | reached through                                  |
|--------------------|--------------------------------------------------|--------------------------------------------------|
| glide              | GLiDE v1.2 (fastino/GLiDE), self-hosted           | decision_models.decide (GLIDE_URLS)              |
| mammoth-1          | baselabs/mammoth-1 at 61cec44, self-hosted        | decision_models.served (MAMMOTH_URLS)            |
| pplx-decider-v1.1  | perplexity-ai/pplx-decider-v1.1-27b at 14c9d90    | decision_models.served (PPLX_DECIDER_URLS)       |
| claude-opus-5-5    | Claude Opus 5.5, effort xhigh                     | language_models.anthropic, the gateway's Anthropic-compatible route to Amazon Bedrock |
| gpt-6.1-sol        | GPT-6.1 sol, reasoning effort xhigh               | language_models.bedrock_openai (Amazon Bedrock)  |
| glm-5.3            | GLM-5.3 (zai-org), reasoning effort max            | language_models.gateway (an OpenAI-compatible gateway) |
| glm-5.3-ebi        | the same model and effort, served by EMBL-EBI       | language_models.gateway (the same gateway)       |

GLM-5.3's scored answers are those of `glm-5.3`, whose server left the reasoning out of its token counts. `glm-5.3-ebi`
is a second run on the test halves with the same prompt and settings, on a server that counts the reasoning in the
output tokens (and gives it apart as `reasoning_tokens`) and states the tokens of a reply that reached the output limit;
analysis/cost_time.py prices GLM-5.3 by its tokens.

A language model is sent the id its endpoint knows it by: the setting in `CHAT_MODEL_IDS` (CLAUDE_OPUS_MODEL,
GPT_SOL_MODEL, GLM_MODEL, GLM_EBI_MODEL), else the id the paper's runs sent (Amazon Bedrock's global inference-profile
ids for Claude Opus 5.5 and GPT-6.1 sol; GLM-5.3's Hugging Face name and the second run's name on the paper's gateway).
Another provider names the same model otherwise, so set the id there.

`backend` and `model` are the model's identity in its request cache (`cache.key`): the route string, the effort and,
for a language model, the reply format, so answers at another effort or in another format are never reused. They are
written as the paper's runs wrote them and do not change with the id setting, so that a run's requests are keyed as
the paper's were.

`limit` is a model's input limit in tokens with the setting that holds the path of its tokenizer.json: a request over
the limit has its evidence cut to fit (`evidence.fit`). GLiDE takes 40,000 tokens, which the 120,000-character cut
keeps every request under.
"""

from verifier import decision_models, evidence, language_models, settings

MODELS = {
    "glide": {"backend": decision_models.GLIDE_BACKEND, "model": decision_models.GLIDE_MODEL, "kind": "decision",
              "build": lambda: decision_models.decide},
    "mammoth-1": {"backend": "qev", "model": "baselabs/mammoth-1@61cec44", "kind": "decision",
                  "build": lambda: decision_models.served("MAMMOTH_URLS", "mammoth-1"),
                  "limit": (16_384, "MAMMOTH_TOKENIZER")},
    "pplx-decider-v1.1": {"backend": "autojev", "model": "perplexity-ai/pplx-decider-v1.1-27b@14c9d90", "kind": "decision",
                          "build": lambda: decision_models.served("PPLX_DECIDER_URLS", "autojev-qwen3.8-27b"),
                          "limit": (8_192, "PPLX_DECIDER_TOKENIZER")},
    "claude-opus-5-5": {"backend": "anthropic-gateway", "model": "global.anthropic.claude-opus-5-5@xhigh", "kind": "language",
                        "build": lambda: language_models.ChatDecider(
                            language_models.anthropic(model_id("claude-opus-5-5"), "xhigh"), model_id("claude-opus-5-5"))},
    "gpt-6.1-sol": {"backend": "bedrock-openai", "model": "global.openai.gpt-6.1-sol@xhigh", "kind": "language",
                    "build": lambda: language_models.ChatDecider(
                        language_models.bedrock_openai(model_id("gpt-6.1-sol"), "xhigh"), model_id("gpt-6.1-sol"))},
    "glm-5.3": {"backend": "gateway", "model": "zai-org/GLM-5.3@max", "kind": "language",
                "build": lambda: language_models.ChatDecider(language_models.gateway(model_id("glm-5.3"), "max"),
                                                             model_id("glm-5.3"))},
    "glm-5.3-ebi": {"backend": "gateway", "model": "embl-ebi/glm-5.3-max@max", "kind": "language",
                    "build": lambda: language_models.ChatDecider(
                        language_models.gateway(model_id("glm-5.3-ebi"), "max"), model_id("glm-5.3-ebi"))},
}
# {language model: (the setting that overrides its id, the id the paper's runs sent)}
CHAT_MODEL_IDS = {"claude-opus-5-5": ("CLAUDE_OPUS_MODEL", "global.anthropic.claude-opus-5-5"),
                  "gpt-6.1-sol": ("GPT_SOL_MODEL", "global.openai.gpt-6.1-sol"),
                  "glm-5.3": ("GLM_MODEL", "zai-org/GLM-5.3"),
                  "glm-5.3-ebi": ("GLM_EBI_MODEL", "embl-ebi/glm-5.3-max")}


def model_id(name):
    """The id a language model's endpoint is asked for: its setting, else the id the paper's runs sent."""
    setting, paper = CHAT_MODEL_IDS[name]
    return settings.get(setting, paper)


def cache_identity(name):
    """(backend, model) under which the model's requests are cached."""
    entry = MODELS[name]
    model = entry["model"] + (f" reply:{language_models.REPLY}" if entry["kind"] == "language" else "")
    return entry["backend"], model


def get(name, client=True, fit=None):
    """The model's entry with its cache identity; with `client`, its `decide` built (which reads the settings); with
    `fit` (default: as `client`) and an input limit, `fit` = (limit, a token counter with the model's tokeniser)."""
    if name not in MODELS:
        raise SystemExit(f"unknown model {name!r}; known: {', '.join(MODELS)}")
    entry = dict(MODELS[name], name=name)
    entry["backend"], entry["model"] = cache_identity(name)
    if client:
        entry["decide"] = entry["build"]()
    if (client if fit is None else fit) and entry.get("limit"):
        entry["fit"] = (entry["limit"][0], evidence.counter(settings.require(entry["limit"][1])))
    return entry
