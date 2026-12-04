"""The prompts: the plain question, and the guideline and optimised prompts as prompt specs.

The plain question (`prompts/plain_question.yaml`) is one yes/no question, "Does the paper support the claim:
{claim}?", on fields named paper_title, paper_abstract and, when the paper has them, paper_fulltext and
paper_figure_legends. Its score is P(yes); the verdict is SUPPORT when P(yes) >= 0.5, or a language model's stated
answer.

A prompt spec (`prompts/<benchmark>/guideline_prompt.yaml`, `prompts/signor/optimized_prompt.yaml`) has:
  name, dataset, labels   what it is called and the benchmark it is written for (not sent), the two verdicts
  state                   the text fields the model sees, as templates over the statement's fields ({claim}, {title}, ...);
                          a field whose template names a field the statement lacks is left out
  steps                   code steps run before the question: each node calls facts code ("file.py:function") with the
                          statement's fields and returns {"value": ..., "conclusion": a sentence or None}
  facts, code_fields      where the conclusions go (`facts: {key, after}`; default a field `established` after the others)
                          and which statement fields the facts code sees (default all)
  final                   the question, whose lines are the curation rules, and one option text per verdict
One request per statement: the state, the steps' conclusions, and the final question, named `verdict`. The verdict is
the label a language model states or, for a decision model (probabilities only), the label with the higher probability,
SUPPORT listed first, so a tie at 0.5 is SUPPORT. The score is P(SUPPORT).

A spec's content hash (`content_hash`) covers everything that reaches the model and nothing else: not its name,
dataset, YAML comments or notes for people, and facts code by its content, not its path. It is part of each method's
hash (`methods.py`), so the paper's hashes check that these files are the prompts that ran.
"""

import hashlib
import importlib.util
import json
import re
from functools import lru_cache
from pathlib import Path

import yaml

from verifier import paths

PLAIN_QUESTION = paths.PROMPTS / "plain_question.yaml"
FIELD = re.compile(r"\{(\w+)\}")
NOT_SENT = {"why", "backing", "backing_note"}  # notes for people inside a spec; never reach the model


class SpecError(ValueError):
    pass


class _Loader(yaml.SafeLoader):
    """YAML 1.2 booleans: only true/false (any case) are booleans; yes, no, on and off stay words."""


_Loader.yaml_implicit_resolvers = {k: [(tag, rx) for tag, rx in v if tag != "tag:yaml.org,2002:bool"]
                                   for k, v in yaml.SafeLoader.yaml_implicit_resolvers.items()}
_Loader.add_implicit_resolver("tag:yaml.org,2002:bool", re.compile(r"^(?:true|True|TRUE|false|False|FALSE)$"), list("tTfF"))


def _strings(x, where="spec"):
    """Reject keys and list items that YAML reads as booleans (true/false): quote them if the word is meant."""
    if isinstance(x, dict):
        for k in x:
            if isinstance(k, bool):
                raise SpecError(f"{where}: the key {str(k).lower()} reads as a boolean; quote it (\"{str(k).lower()}\") if you mean the word")
        return {k: _strings(v, f"{where} > {k}") for k, v in x.items()}
    if isinstance(x, list):
        if any(isinstance(v, bool) for v in x):
            raise SpecError(f"{where}: a list item reads as a boolean (true/false); quote it if you mean the word")
        return [_strings(v, where) for v in x]
    return x


def code_hash(ref):
    """'path/to/file.py:function' -> '<10 hex of the SHA-1 of the file's content>:function': a moved file keeps its hash."""
    path, name = ref.rsplit(":", 1)
    return hashlib.sha1(open(paths.ROOT / path, "rb").read()).hexdigest()[:10] + ":" + name


def content_hash(spec):
    """8 hex digits of the SHA-1 of what reaches the model: the spec without its name, dataset and notes, code by content."""
    def strip(x):
        if isinstance(x, dict):
            return {k: (code_hash(v) if k == "code" else strip(v)) for k, v in x.items() if k not in NOT_SENT}
        return [strip(v) for v in x] if isinstance(x, list) else x
    body = strip({k: v for k, v in spec.items() if k not in ("name", "dataset", "hash")})
    return hashlib.sha1(json.dumps(body, sort_keys=True).encode()).hexdigest()[:8]


def load(path):
    """A prompt spec, checked, with its content hash under `hash`."""
    spec = _strings(yaml.load(open(path).read(), Loader=_Loader))
    for key in ("name", "dataset", "labels", "steps", "final"):
        if key not in spec:
            raise SpecError(f"spec: missing '{key}'")
    ids = []
    for step in spec["steps"]:
        for node in step.get("nodes", []):
            where = f"node '{node.get('id', '?')}' of step '{step.get('id', '?')}'"
            if node.get("source") != "code" or "code" not in node or "id" not in node:
                raise SpecError(f"{where}: a step node needs an id, source: code and code: <file.py>:<function>")
            ids.append(node["id"])
    if len(ids) != len(set(ids)):
        raise SpecError(f"node ids must be unique: {ids}")
    if set(spec["final"].get("options", {})) != set(spec["labels"]):
        raise SpecError("final: 'options' must have exactly the labels")
    spec["hash"] = content_hash(spec)
    return spec


def render(template, statement):
    return FIELD.sub(lambda m: str(statement[m.group(1)]), template)


def base_state(spec, statement):
    """The statement's fields as the model sees them; a field whose template names a missing field is left out."""
    state = {}
    for key, template in spec.get("state", {}).items():
        try:
            state[key] = render(template, statement)
        except KeyError:
            pass
    return state


def with_facts(spec, state, facts):
    """The state with the code steps' conclusions added: last, under `established`, unless the spec's
    `facts: {key, after}` names the field and the state key it follows."""
    if not facts:
        return state
    where = spec.get("facts") or {}
    key, after = where.get("key", "established"), where.get("after")
    if after not in state:
        return state | {key: facts}
    out = {}
    for k, v in state.items():
        out[k] = v
        if k == after:
            out[key] = facts
    return out


def conclusions(spec, answers):
    """The code steps' conclusion sentences, in step order."""
    order = [n["id"] for s in spec["steps"] for n in s["nodes"]]
    return [answers[i]["conclusion"] for i in order if i in answers and answers[i].get("conclusion")]


def final_request(spec, statement, facts):
    """(state, questions): the one request a spec sends for a statement."""
    state = with_facts(spec, base_state(spec, statement), facts)
    final = spec["final"]
    question = {"type": "choice", "instructions": render(final["question"]["instructions"], statement),
                "criteria": {label: render(text, statement) for label, text in final["options"].items()}}
    return state, {"verdict": question}


@lru_cache(maxsize=None)
def facts_function(ref):
    """The function a code step names, loaded from its file (relative to the repository root, or absolute)."""
    path, name = ref.rsplit(":", 1)
    module_spec = importlib.util.spec_from_file_location(Path(path).stem, paths.ROOT / path)
    module = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(module)
    return getattr(module, name)


def request(spec, statement):
    """Run the code steps and build the request: (state, questions, the steps' answers)."""
    answers = {}
    seen = {k: statement[k] for k in spec["code_fields"] if k in statement} if "code_fields" in spec else statement
    for step in spec["steps"]:
        for node in step["nodes"]:
            answers[node["id"]] = facts_function(node["code"])(seen, answers)
            answers[node["id"]].setdefault("conclusion", None)
    state, questions = final_request(spec, statement, conclusions(spec, answers))
    return state, questions, answers


def ask(spec, statement, decide):
    """Ask the spec's one request: the verdict, the final answer and the code steps' answers."""
    state, questions, answers = request(spec, statement)
    final = decide(state, questions)["answers"]["verdict"]
    label = final.get("stated") or max(spec["labels"], key=lambda label: final["probabilities"].get(label, 0))
    return {"label": label, "final": final, "answers": answers, "calls": 1}


@lru_cache(maxsize=None)
def plain_question():
    """The plain question's file: `question`, and the fields read on the abstract (`abstract`) and on the full text."""
    return yaml.safe_load(open(PLAIN_QUESTION))


def plain_request(statement, text):
    """(state, questions) of the plain question; `text` is `abstract` or `fulltext` (the full-text fields only when the
    paper has them)."""
    q = plain_question()
    state = {key: render(template, statement) for key, template in q["abstract"].items()}
    if text == "fulltext" and statement.get("fulltext"):
        for key, template in q["fulltext"].items():
            if statement.get(template.strip("{}")):
                state[key] = render(template, statement)
    return state, {"supports": {"type": "noul", "instructions": render(q["question"], statement)}}


def ask_plain(statement, decide, text):
    """The plain question: SUPPORT when P(yes) >= 0.5, or when a language model answers yes."""
    answer = decide(*plain_request(statement, text))["answers"]["supports"]
    p, stated = answer["noul"], answer.get("stated")
    yes = stated == "yes" if stated else p >= 0.5
    return {"label": "SUPPORT" if yes else "REFUTE", "p": p, "calls": 1}
