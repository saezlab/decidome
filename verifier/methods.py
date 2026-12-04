"""The paper's methods: what is asked for each statement, defined in `prompts/methods.yaml`.

Per benchmark, a method is the plain question (`kind: plain`) or a prompt spec (`kind: spec`), on the full text (the
default), on MedCPT passages (`passages: medcpt`) or on the abstract alone (`evidence: abstract`):

  plain               the plain question, on the full text when the paper has one
  guideline           the guideline prompt, on the full text
  guideline_passages  the guideline prompt, on MedCPT passages
  optimized           SIGNOR's optimised prompt (the guideline prompt and fix X1), on MedCPT passages
  optimized_abstract  SIGNOR's optimised prompt, on the abstract alone
  guideline_abstract  connectomeDB2025's guideline prompt, on the abstract alone

The optimised prompt is `optimized` on SIGNOR and `guideline_passages` on connectomeDB2025, where the
self-improvement loop kept no fix (`optimized_prompt` in the file). The file also lists the paper's steps (`steps`),
each a pair of methods compared on the same statements: rules, passages, fix, primary (optimised prompt against the
plain question) and paper (full text against abstract).

Two further methods were asked of the decision model on the test half in runs of their own (`later_methods` in the
file; analysis/later_runs.py): `optimized_fulltext`, SIGNOR's optimised prompt on all available text in place of the
MedCPT passages, and `tested_fix`, connectomeDB2025's guideline prompt with the fix the self-improvement loop tested
and did not keep, on MedCPT passages. `load` leaves them out unless asked (`later=True`), so that everything that
iterates over a benchmark's methods sees the methods of the evaluation.

Every method returns {"label", "p", "calls"}: the verdict (SUPPORT or REFUTE), P(SUPPORT) and the number of requests.
A statement a language model leaves without an answer is recorded with the verdict NO_ANSWER, p None and what
happened (`no_answer`: the reason, and the tokens the reply used); it counts as wrong. A model with a shorter input limit than GLiDE's also records `kept`, the characters
of full text (and legends) kept after its cut ({field: [kept, available]}).

A method's `hash` is the paper's identity of the method: the SHA-1 of its kind, its settings, EVIDENCE_VERSION, the
prompt (the plain question's content or the spec's content hash) and, for a method on passages, the digest of the
training statements' passages file the paper used. It is the same on every model and does not depend on file names
or comments; `results/methods.json` holds the paper's values.
"""

import hashlib
import json
from functools import lru_cache

import yaml

from verifier import evidence, paths, prompts
from verifier.cache import NotCached
from verifier.decision_models import TooLong
from verifier.language_models import NoAnswer

MANIFEST = paths.PROMPTS / "methods.yaml"
NOT_HASHED = ("spec", "passages")  # a spec is hashed by its content and passages by the digest of their file


class Method:
    def __init__(self, bench, name, cfg, passages_digests=None):
        self.bench, self.name, self.cfg, self.kind = bench, name, cfg, cfg["kind"]
        if self.kind not in ("plain", "spec"):
            raise ValueError(f"method {name}: kind must be plain or spec, not {self.kind!r}")
        if cfg.get("evidence") not in (None, "abstract") or (cfg.get("evidence") and cfg.get("passages")):
            raise ValueError(f"method {name}: evidence may only be 'abstract', and not with passages")
        self.spec = prompts.load(paths.ROOT / cfg["spec"]) if self.kind == "spec" else None
        self.prompt_hash = self.spec["hash"] if self.spec else None
        self.passages_kind = cfg.get("passages")
        self.passages_digest = (passages_digests or {}).get(self.passages_kind) if self.passages_kind else None
        if self.passages_kind and not self.passages_digest:
            raise ValueError(f"method {name}: no digest for the passages {self.passages_kind!r} in {MANIFEST.name}")
        self._passages = None
        self.hash = self._hash()

    def _hash(self):
        cfg = {k: v for k, v in self.cfg.items() if k not in NOT_HASHED}
        prompt = self.spec["hash"] if self.spec else prompts.plain_question()
        parts = [self.kind, cfg, evidence.EVIDENCE_VERSION, prompt]
        if self.passages_kind:
            parts.append(self.passages_digest)
        return hashlib.sha1(json.dumps(parts, sort_keys=True).encode()).hexdigest()[:10]

    @property
    def passages(self):
        """{statement id: {fulltext, captions}}: by default the benchmark's passages file, read when first needed; a
        set built outside the benchmarks assigns its own."""
        if self.passages_kind and self._passages is None:
            self._passages = evidence.load_passages(evidence.passages_file(self.bench, self.passages_kind))
        return self._passages

    @passages.setter
    def passages(self, value):
        self._passages = value

    def describe(self):
        """What identifies the method, as `results/methods.json` records it."""
        return {"kind": self.kind, "hash": self.hash, "prompt_hash": self.prompt_hash, "spec": self.cfg.get("spec"),
                "text": self.cfg.get("text"), "evidence": self.cfg.get("evidence") or "paper",
                "passages": self.passages_kind, "passages_digest": self.passages_digest}

    def shown(self, statement):
        """The statement as the model is shown it: abstract only or passages, then the 120,000-character cut."""
        if self.cfg.get("evidence") == "abstract":
            statement = evidence.abstract_only(statement)
        if self.passages_kind:
            statement = evidence.with_passages(statement, self.passages)
        return evidence.prepare(statement)

    def __call__(self, statement, decide):
        statement = self.shown(statement)
        try:
            return self._fitted(statement, decide) if getattr(decide, "fit", None) else self._ask(statement, decide)
        except NoAnswer as error:
            print(f"  {statement['claim_id']} no answer: {error}", flush=True)
            return {"label": "NO_ANSWER", "p": None, "calls": 1, "no_answer": str(error)}

    def _ask(self, statement, decide):
        if self.kind == "plain":
            return prompts.ask_plain(statement, decide, self.cfg.get("text", "abstract"))
        record = prompts.ask(self.spec, statement, decide)
        return {"label": record["label"], "p": record["final"]["probabilities"].get("SUPPORT", 0.0), "calls": record["calls"]}

    def _request(self, shown):
        if self.kind == "plain":
            return prompts.plain_request(shown, self.cfg.get("text", "abstract"))
        return prompts.request(self.spec, shown)[:2]

    def request(self, statement):
        """(state, questions) the method sends for the statement before any cut to a model's token limit."""
        return self._request(self.shown(statement))

    def _fitted(self, shown, decide):
        """Ask a model with a short input limit (`decide.fit` = (limit, count)): the evidence is cut to the limit first.
        A request the server still refuses as too long is fitted again to a limit evidence.STEP tokens lower. When
        answers come from a cache only (a replay), a fitted request the cache lacks is one the server refused, so the
        method steps down in the same way."""
        limit, count = decide.fit
        sent = None
        for lower in range(0, limit, evidence.STEP):
            fitted, kept = evidence.fit(shown, lambda s: count(*self._request(s)), limit - lower)
            if fitted == sent:
                break  # nothing left to cut
            try:
                return self._ask(fitted, decide) | ({"kept": kept} if kept else {})
            except (TooLong, NotCached) as error:
                print(f"  {shown['claim_id']} not answered when fitted to {limit - lower} tokens: {error}", flush=True)
                sent = fitted
        raise TooLong(f"{shown['claim_id']}: too long for the model with no full text and no figure legends")


@lru_cache(maxsize=None)
def manifest(path=MANIFEST):
    return yaml.safe_load(open(path))


def load(path=MANIFEST, benchmarks=None, later=False):
    """{benchmark: {method name: Method}}, in the file's order: the methods of the evaluation and, with `later`, the
    further methods asked on the test half in runs of their own (`later_methods`)."""
    m = manifest(path)
    configs = lambda spec: spec["methods"] | (spec.get("later_methods", {}) if later else {})
    return {b: {name: Method(b, name, cfg, spec.get("passages")) for name, cfg in configs(spec).items()}
            for b, spec in m["benchmarks"].items() if benchmarks is None or b in benchmarks}


def optimized(bench, path=MANIFEST):
    """The method that is the benchmark's optimised prompt."""
    return manifest(path)["benchmarks"][bench]["optimized_prompt"]


def steps(bench, path=MANIFEST):
    """{step: (method a, method b)}: the paper's steps, each the gain of a over b on the same statements."""
    return {k: tuple(v) for k, v in manifest(path)["benchmarks"][bench]["steps"].items()}
