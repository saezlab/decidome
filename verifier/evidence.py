"""What a method shows the model of the paper: the full text cut to the input limit, MedCPT passages, or the abstract.

Every method reads the title and abstract and, when the paper is in the open-access subset, its full text and figure
legends. Three ways of changing that, each applied before the request is built:

- The 120,000-character cut (`prepare`), applied to every method: when title, abstract, full text and legends together
  are longer than MAX_EVIDENCE characters, the full text is cut from its end so that they fit, and ends with the
  marker `[full text cut here]`. GLiDE takes at most 40,000 tokens.
- Passages (`with_passages`): the full text and legends are replaced by the sentences the MedCPT cross-encoder ranks
  highest for the statement, up to 2,000 GLiDE tokens, in paper order, one per line with its section
  (`build/passages.py` selects them; one file per set of statements, `passages_file`).
- Abstract only (`abstract_only`): the paper as if it had no full text, for the comparison of reading the paper against
  reading its abstract alone.

A decision model with a shorter input limit than GLiDE's (mammoth-1: 16,384 tokens; pplx-decider-v1.1: 8,192) refuses a
longer request rather than truncating it, so the same rule is applied at its limit (`fit`): the full text is cut from
its end to the longest text with which the request fits, measured with the model's own tokeniser (`counter`); if the
request is too long even with no full text, the figure legends are cut the same way, marked `[figure legends cut
here]`. The server stays the judge: a request it still refuses is fitted again STEP tokens lower (`methods.Method`).

EVIDENCE_VERSION names how full texts are turned into text (`build/texts.py`); it is part of every method's hash, as
are the cut markers, which reach the model.
"""

import hashlib
import json
from functools import lru_cache

from verifier import paths

EVIDENCE_VERSION = ("fulltext-3: the same text from PMC's XML and Europe PMC's rendering (no back matter, floats or "
                    "citation markers; legends by figure ID)")
MAX_EVIDENCE = 120_000  # characters of title, abstract, full text and legends
MARK = {"fulltext": "\n[full text cut here]", "captions": "\n[figure legends cut here]"}
RESERVE = 160  # tokens a server adds around a request (system prompt, template, option letters); measured, both servers add fewer
STEP = 256     # tokens: how much lower a request the server refused is fitted again


def prepare(statement):
    """Cut the full text from its end so that title, abstract, full text and legends fit MAX_EVIDENCE characters."""
    text = statement.get("fulltext") or ""
    rest = len(statement.get("title", "")) + len(statement.get("abstract", "")) + len(statement.get("captions", ""))
    if text and rest + len(text) > MAX_EVIDENCE:
        statement = {**statement, "fulltext": text[:max(0, MAX_EVIDENCE - rest)] + MARK["fulltext"], "truncated": True}
    return statement


def with_passages(statement, passages):
    """The statement with its full text and legends replaced by its selected passages; a statement whose paper has no
    full text is unchanged. `passages`: {statement id: {fulltext, captions}}."""
    if not statement.get("has_fulltext"):
        return statement
    if statement["claim_id"] not in passages:
        raise KeyError(f"no passages for {statement['claim_id']}, whose paper has a full text")
    picked = passages[statement["claim_id"]]
    statement = {k: v for k, v in statement.items() if k not in ("fulltext", "captions")}
    return statement | {k: picked[k] for k in ("fulltext", "captions") if picked.get(k)}


def abstract_only(statement):
    """The statement as if its paper had no full text: title and abstract only."""
    return {k: v for k, v in statement.items() if k not in ("fulltext", "captions")} | {"has_fulltext": False}


def passages_file(name, kind="medcpt"):
    """The passages of one set of statements (a benchmark, both halves; `proclaim`; `signor_excluded`), as
    `build/passages.py install` writes them: work/passages/<name>/<kind>.json."""
    return paths.WORK / "passages" / name / f"{kind}.json"


@lru_cache(maxsize=None)
def load_passages(path):
    return json.load(open(path))


def passages_digest(passages):
    """The 10-hex SHA-1 the paper's method hashes include for a passages file: of the passages as written by
    `install` (JSON, keys sorted, not ASCII-escaped). Applied to the training statements' passages, it gives the paper's
    value, so a rebuilt file can be checked against it."""
    return hashlib.sha1(json.dumps(passages, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:10]


def counter(tokenizer_file):
    """count(state, questions): the tokens of a request with the tokeniser in this file, RESERVE included."""
    from tokenizers import Tokenizer
    tokenizer = Tokenizer.from_file(str(tokenizer_file))

    def count(state, questions):
        parts = [json.dumps(state, ensure_ascii=False, indent=2)]
        for question in questions.values():
            parts.append(str(question.get("instructions") or ""))
            parts += [f"{name}: {text}" for name, text in (question.get("criteria") or {}).items()]
        return len(tokenizer.encode("\n".join(parts), add_special_tokens=False).ids) + RESERVE
    return count


def cut(statement, field, n):
    """The statement with this field cut to its first n characters and marked as cut."""
    return {**statement, field: statement[field].removesuffix(MARK[field])[:n] + MARK[field], "truncated": True}


def fit(statement, tokens, limit):
    """The statement with its evidence cut so that `tokens(statement)`, the tokens of the request a method sends for
    it, is at most `limit`; and what was kept, {field: [characters kept, characters it had]}, or None when nothing was
    cut. A statement too long even with no full text and no legends is returned so, and the server refuses it."""
    if tokens(statement) <= limit:
        return statement, None
    kept = {}
    for field in ("fulltext", "captions"):
        if not statement.get(field):
            continue
        whole = len(statement[field].removesuffix(MARK[field]))
        low, high = 0, whole  # the request fits with `low` characters (once checked) and not with `high`
        fits = tokens(cut(statement, field, 0)) <= limit
        while fits and high - low > 1:
            middle = (low + high) // 2
            if tokens(cut(statement, field, middle)) <= limit:
                low = middle
            else:
                high = middle
        statement, kept[field] = cut(statement, field, low), [low, whole]
        if fits:
            break
    return statement, kept
