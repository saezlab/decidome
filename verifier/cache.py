"""The request cache: every request a model answered, keyed by the request's content.

A request is the model's identity (backend and model strings, `models.cache_identity`), the state and the questions.
Its key is the SHA-1 of their JSON with keys sorted (`key`), so an identical request is answered once and from the
cache afterwards: two methods that send the same request share the answer, and a repeated request cannot get a
different one. The key is the one the paper's runs used, so their caches, shipped as the recorded replies
(results/replies/), answer the release's requests whenever the requests are byte for byte the same; that is the replay
(`python -m verifier replay`).

A cache is a SQLite file with one table, requests(key, response), written as answers arrive. Read-only caches can be
added (`replies`): SQLite files, or JSON-lines files of {"key", "response"} as results/replies/ ships them. With
`offline`, the model is never asked and a request in no cache raises NotCached. An unanswered statement (a language
model's NO_ANSWER) is not cached: there is no answer to keep.
"""

import hashlib
import json
import sqlite3
import threading
import time
from pathlib import Path

from verifier import decision_models


class NotCached(RuntimeError):
    """An offline cache was asked a request that no cache holds."""


def key(backend, model, state, questions):
    return hashlib.sha1(json.dumps([backend, model, state, questions], sort_keys=True).encode()).hexdigest()


def _read_only(path):
    """A lookup function over one read-only cache file."""
    path = Path(path)
    if path.suffix == ".jsonl":
        table = {}
        with open(path) as f:
            for line in f:
                row = json.loads(line)
                table[row["key"]] = row["response"]
        return lambda k: table.get(k)
    db, lock = sqlite3.connect(f"file:{path}?mode=ro", uri=True, check_same_thread=False), threading.Lock()

    def lookup(k):
        with lock:
            row = db.execute("SELECT response FROM requests WHERE key = ?", (k,)).fetchone()
        return row[0] if row else None
    return lookup


class RequestCache:
    """A model behind a request cache. `decide` defaults to GLiDE's, `backend` and `model` to GLiDE's identity."""

    def __init__(self, path, decide=None, backend=decision_models.GLIDE_BACKEND, model=decision_models.GLIDE_MODEL,
                 offline=False, replies=()):
        self.decide, self.backend, self.model, self.offline = decide or decision_models.decide, backend, model, offline
        self.db = None
        if path is not None:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            self.db = sqlite3.connect(path, check_same_thread=False)
            self.db.execute("CREATE TABLE IF NOT EXISTS requests (key TEXT PRIMARY KEY, response TEXT)")
        self.lookups = [_read_only(p) for p in replies]
        self.lock = threading.Lock()
        self.new = self.cached = self.tokens_in = self.tokens_out = 0
        self.start = time.time()

    def find(self, k):
        """The cached response (JSON text) for a key, or None."""
        if self.db is not None:
            with self.lock:
                row = self.db.execute("SELECT response FROM requests WHERE key = ?", (k,)).fetchone()
            if row:
                return row[0]
        for lookup in self.lookups:
            found = lookup(k)
            if found is not None:
                return found
        return None

    def __call__(self, state, questions):
        k = key(self.backend, self.model, state, questions)
        found = self.find(k)
        if found is not None:
            with self.lock:
                self.cached += 1
            return json.loads(found) if isinstance(found, str) else found
        if self.offline:
            raise NotCached(f"request {k} is in no cache")
        response = self.decide(state, questions)
        with self.lock:
            if self.db is not None:
                self.db.execute("INSERT OR REPLACE INTO requests VALUES (?, ?)", (k, json.dumps(response)))
                self.db.commit()
            self.new += 1
            self.tokens_in += response.get("usage", {}).get("input_tokens", 0)
            self.tokens_out += response.get("usage", {}).get("output_tokens", 0)
        return response

    def summary(self):
        return (f"{self.new} model calls ({self.cached} more answered from the cache), "
                f"{self.tokens_in:,} input and {self.tokens_out:,} output tokens, {time.time() - self.start:.0f} s")
