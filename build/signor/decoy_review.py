"""The blinded review of a decoy (step 4, called by `decoys.py`; Supplementary Note sn:signor, "Decoys": "A model of
another family (Gemini 4 Argon), shown only the decoy and the text, rejected it if a passage supports it or if it is
unrealistic for the paper").

The reviewer is given only the statement and the text a method is given (title, abstract and, when there is one, the
full text with legends); it is not told the statement is false, and sees neither SIGNOR's statement, the curator's
comment nor the writer's reasons. System prompt: prompts/signor_construction/decoy_reviewer.md. It replies with a JSON
object: whether the text supports the statement (with the supporting passage), and whether the statement is a
realistic entry for this paper.

Verdicts, by code:
  supported    the reviewer says the text supports it and quotes a passage that occurs in the text (ignoring case,
               spacing and dash and quote styles; `evidence_check.norm`). A quote that is not in the text is sent back
               once; a claim of support without a quote found in the text does not reject the decoy, and is recorded.
  unrealistic  the reviewer finds it unrealistic for this paper.
  pass         neither.
  bad format   no usable reply after one correction.
  error        the endpoint failed (the SDK has retried), or an offline replay lacks the request.
Every reply is cached under the SHA-256 of its request, in the same cache as the writer's.
"""

from build.signor import evidence_check
from build.signor.construction_lm import ask, read_json_object, reply_text, strip_none
from verifier import paths

PROMPT = paths.PROMPTS / "signor_construction" / "decoy_reviewer.md"
MAX_TOKENS, MAX_CORRECTIONS = 16000, 1


def render(claim, paper):
    p = evidence_check.parts(paper)
    out = [f"**Statement:** {claim}", "", "---", "", f"**Title:** {p['title']}", "", f"**Abstract:** {p['abstract']}", ""]
    if "body" in p:
        out += ["**Full text:**", "", p["body"], "", "**Figure and table legends:**", "", p["legend"]]
    else:
        out += ["**Full text:** none (title and abstract only)"]
    return "\n".join(out)


def read_reply(text):
    """(the answer, None) or (None, what is wrong with its format)."""
    data, problem = read_json_object(text)
    if problem:
        return None, problem
    if not isinstance(data.get("supported"), bool) or not isinstance(data.get("realistic"), bool):
        return None, "`supported` and `realistic` must be true or false."
    quote = data.get("quote")
    if data["supported"] and not (isinstance(quote, str) and quote.strip()):
        return None, "When `supported` is true, `quote` must be the passage that supports the statement."
    return {"supported": data["supported"], "quote": quote if data["supported"] else None,
            "reason": str(data.get("reason", "")), "realistic": data["realistic"],
            "realistic_reason": str(data.get("realistic_reason", ""))}, None


def request_of(model, system, messages):
    request = {"model": model, "max_tokens": MAX_TOKENS, "system": system, "messages": messages}
    if "claude" in model:  # other families take their own defaults
        request |= {"thinking": {"type": "adaptive", "display": "summarized"}, "output_config": {"effort": "high"}}
    return request


def review(lm, claim, paper, model, cache):
    """The review of one decoy: {"verdict", "problem" (for the writer), "turns", "answer"}."""
    system, user = PROMPT.read_text(), render(claim, paper)
    given = {w: evidence_check.norm(t) for w, t in evidence_check.parts(paper).items()}
    messages, turns, answer = [{"role": "user", "content": user}], [], None
    for turn in range(MAX_CORRECTIONS + 1):
        try:
            key, response, cached = ask(lm, request_of(model, system, messages), cache)
        except Exception as error:
            return {"model": model, "verdict": "error", "error": f"{type(error).__name__}: {str(error)[:500]}", "turns": turns}
        reply = reply_text(response)
        turns.append({"request_sha256": key, "cached": cached, "stop_reason": response["stop_reason"],
                      "usage": response["usage"], "reply": reply})
        answer, problem = read_reply(reply)
        if answer is not None and answer["supported"] and not any(evidence_check.norm(answer["quote"]) in t
                                                                  for t in given.values()):
            problem = ("The passage you quoted isn't in the text exactly as you copied it. Copy the supporting passage "
                       "exactly, or say the text doesn't support the statement.")
        elif answer is not None:
            break
        turns[-1]["problem"] = problem
        if turn == MAX_CORRECTIONS:
            break
        messages = messages + [{"role": "assistant", "content": strip_none(response["content"])},
                               {"role": "user", "content": f"{problem}\n\nReply with the whole JSON object again."}]
    out = {"model": model, "turns": turns, "answer": answer}
    if answer is None:
        return out | {"verdict": "bad format"}
    grounded = answer["supported"] and any(evidence_check.norm(answer["quote"]) in t for t in given.values())
    if grounded:
        return out | {"verdict": "supported", "problem": (
            f"An independent reader of the text, not told the statement is false, found that the text supports it: "
            f"\"{answer['quote']}\" ({answer['reason']}) So it isn't false.")}
    if not answer["realistic"]:
        return out | {"verdict": "unrealistic", "problem": (
            f"An independent reader of the text found the statement unrealistic for this paper: "
            f"{answer['realistic_reason']}")}
    return out | {"verdict": "pass", "supported_unquoted": bool(answer["supported"])}
