"""Client for the decision models: GLiDE, mammoth-1 and pplx-decider-v1.1, each self-hosted (`serving/`).

A decision model answers closed questions about named text fields and writes no text. A request sends a `state`
(named text fields) and named `questions`; a question is `noul` (yes/no, answered with P(yes)) or `choice` (one of
named options, answered with a probability per option). The three models answer the same request at the same route,
`/v1/systemone`, so every method runs unchanged on each of them; only the name the server answers to differs.

GLiDE's servers are listed in the setting GLIDE_URLS (comma-separated base URLs, asked round-robin), those of the other
two in MAMMOTH_URLS and PPLX_DECIDER_URLS. A server that refuses a request as longer than its input limit (HTTP 422
naming the token limit; it never truncates) raises TooLong, and the method cuts the evidence to fit
(`evidence.fit`). A busy or failing server is asked again after a wait.

GLIDE_BACKEND and GLIDE_MODEL are part of the key of every cached GLiDE request (`cache.py`); they stay as the paper's
runs wrote them, so the request caches replay.
"""

import itertools
import json
import threading
import time
import urllib.error
import urllib.request

from verifier import settings

GLIDE_BACKEND = "glide"
GLIDE_MODEL = "fastino/GLiDE"   # the name sent to GLiDE's server and part of its cache key
RETRIED = (429, 500, 502, 503, 504, 529)  # 529: a server that answers one request at a time is busy
TIMEOUT = 300


class TooLong(RuntimeError):
    """The server refused the request as longer than the model's input limit."""


class _RoundRobin:
    """The systemone routes of the servers a setting lists, one after the other; read when first needed."""

    def __init__(self, setting):
        self.setting, self.urls, self.lock = setting, None, threading.Lock()

    def __next__(self):
        with self.lock:
            if self.urls is None:
                self.urls = itertools.cycle(u.strip().rstrip("/") + "/v1/systemone"
                                            for u in settings.require(self.setting).split(","))
            return next(self.urls)


def _ask(state, questions, retries, url, model):
    """POST one request and check that every question has an answer of its type; the full response dict."""
    body = json.dumps({"model": model, "state": state, "questions": questions}).encode()
    for attempt in range(retries + 1):
        request = urllib.request.Request(next(url), data=body, headers={"Content-Type": "application/json"})
        try:
            response = json.load(urllib.request.urlopen(request, timeout=TIMEOUT))
            break
        except urllib.error.HTTPError as error:
            text = error.read().decode()
            if error.code == 422 and "token" in text and "limit" in text:
                raise TooLong(text) from error
            if error.code not in RETRIED or attempt == retries:
                raise RuntimeError(f"{error.code}: {text}") from error
            time.sleep(2 ** attempt)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
            if attempt == retries:
                raise RuntimeError(f"network error: {error}") from error
            time.sleep(2 ** attempt)
    for name, question in questions.items():
        answer = response["answers"].get(name)
        if answer is None or answer.get("type") != question["type"]:
            raise RuntimeError(f"bad answer for {name}: {answer}")
    response.setdefault("usage", {}).setdefault("cost", 0)
    return response


_glide_urls = _RoundRobin("GLIDE_URLS")


def decide(state, questions, retries=4):
    """GLiDE's answer to one request, from the servers in GLIDE_URLS."""
    return _ask(state, questions, retries, _glide_urls, GLIDE_MODEL)


def served(urls_setting, name):
    """`decide` for another decision model served like GLiDE: the servers in the setting `urls_setting`, asked under
    `name`, the model name its server answers to."""
    urls = _RoundRobin(urls_setting)
    return lambda state, questions, retries=4: _ask(state, questions, retries, urls, name)


def gpu_stats(urls_setting="GLIDE_URLS"):
    """Requests answered and busy GPU-seconds, summed over the servers (GLiDE's server reports both at /health)."""
    total = {"requests": 0, "busy_s": 0.0}
    for url in settings.require(urls_setting).split(","):
        stats = json.load(urllib.request.urlopen(url.strip().rstrip("/") + "/health", timeout=10))["stats"]
        total["requests"] += stats["requests"]
        total["busy_s"] += stats["busy_s"]
    return total
