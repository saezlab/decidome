"""Where the models are served and the keys to reach them: never in the code.

Each setting is read from the environment or, failing that, from the settings file: `settings.env` at the repository
root, or the file `$VERIFIER_SETTINGS` names (`settings.example.env` lists every name, all empty). The file is read
the first time a setting is asked for, which happens only when a model client is built, so analyses that read shipped
answers never touch it. The file holds one NAME=value per line; blank lines and lines starting with # are skipped.

Settings this package reads:
  GLIDE_URLS                    GLiDE servers, comma-separated base URLs, used round-robin
  MAMMOTH_URLS, PPLX_DECIDER_URLS   the other decision models' servers
  MAMMOTH_TOKENIZER, PPLX_DECIDER_TOKENIZER   path of each model's tokenizer.json (its input limit is counted with it)
  CHAT_GATEWAY_URL, CHAT_GATEWAY_KEY   the endpoint of Claude Opus 5.5 (Anthropic Messages API) and GLM-5.3 (OpenAI
                                chat completions); the paper used one gateway that served both
  BEDROCK_OPENAI_URL, AWS_BEARER_TOKEN_BEDROCK   the OpenAI-compatible endpoint of GPT-6.1 sol (the paper: Amazon Bedrock)
  CLAUDE_OPUS_MODEL, GPT_SOL_MODEL, GLM_MODEL   the id each endpoint knows the model by (default: the paper's ids)
  VERIFIER_WORKERS              statements answered in parallel (default 8)
  CLAUDE_CODE_CLI               the Claude Code executable the self-improvement agent runs in (default: `claude`)
"""

import os
from functools import lru_cache
from pathlib import Path

from verifier import paths


def settings_file():
    return Path(os.environ.get("VERIFIER_SETTINGS") or paths.ROOT / "settings.env")


@lru_cache(maxsize=None)
def _file_values():
    path = settings_file()
    if not path.exists():
        return {}
    values = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, _, value = line.partition("=")
        value = value.strip().strip('"').strip("'")
        if value:
            values[name.strip()] = value
    return values


def get(name, default=None):
    """The setting from the environment, else from the settings file, else `default`."""
    return os.environ.get(name) or _file_values().get(name) or default


def require(name):
    """The setting, or a stop that names it and where to put it."""
    value = get(name)
    if not value:
        raise SystemExit(f"{name} is not set: add it to {settings_file()} (see settings.example.env) or to the environment")
    return value
