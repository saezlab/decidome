"""MedCPT passages: the sentences of a statement's paper that the MedCPT cross-encoder ranks highest for the statement,
up to 2,000 tokens of the decision model's tokeniser (Methods, "MedCPT passages").

For a statement whose paper has a full text, a method on passages (`passages: medcpt` in prompts/methods.yaml) reads
these sentences instead of the body and legends; title and abstract are unchanged (`verifier.evidence.with_passages`).
Three steps, each writing into work/passages/<set>/ (a set: `signor` or `cdb`, both halves in one file; `proclaim`;
`signor_excluded`):

  segment   (CPU; nltk) each statement whose paper has a full text (the texts of `build/texts.py`) is cut into blocks
            (one per paragraph, tagged with its section title, and one per figure or table legend, tagged with its
            position), sentences (nltk's punkt, with ABBREVIATIONS so that "Fig. 2" never ends one) and scoring windows
            (each sentence with the one before and the one after it in the same block). The query is the statement
            followed by up to MAX_NAMES other names of each protein (data/<benchmark>/aliases.json; for ProClaim-eval
            work/proclaim/aliases.json). -> segments.jsonl
  score     (a GPU, or slowly a CPU; torch and transformers) the MedCPT cross-encoder (MEDCPT_CROSS_ENCODER, revision
            MEDCPT_REVISION; bfloat16) scores every window against the query; windows are taken from the highest score
            down, skipping any that would bring the total over BUDGET tokens of the decision model's tokeniser
            (GLIDE_TOKENIZER: a tokenizer.json, a folder, or a Hugging Face id, loaded at GLIDE_REVISION, the paper's
            revision); a paper that fits whole keeps every sentence. The chosen sentences are written in paper order,
            a run of consecutive sentences of one block as one line headed by the block's tag ("[Results] ...",
            "[Legend 3] ..."); body lines become the statement's full text, legend lines its legends. -> passages.json,
            trail.jsonl (what was chosen, with scores), stats.json
  install   passages.json -> work/passages/<set>/medcpt.json ({statement id: {fulltext, captions}}, keys sorted), which
            `verifier.evidence.passages_file` reads. For a benchmark it prints the digest of the training statements'
            passages (`evidence.passages_digest`) against the paper's (prompts/methods.yaml).

The test halves' passages are computed from the statements' text, proteins and papers, never their labels: `segment`
reads only claim_id, claim, a, b and pmid.

What can make a rebuild differ: the texts (`build/texts.py`); the protein names (shipped as used); nltk's punkt
model; the cross-encoder and tokeniser files; bfloat16 arithmetic on another device, which can reorder windows whose
scores differ in the last bits. `python -m build.drift passages` compares rebuilt passages with the paper's: the digest
of the training statements' passages, and per statement the fingerprints of the self-improvement loop's answers
(which fingerprint the statement with its passages in place).

Usage:
  python -m build.passages segment <set>
  python -m build.passages score <set or folder> [--device cuda|mps|cpu] [--ids id1,id2 | --sample N]
  python -m build.passages install <set>
  python -m build.passages all          (segment, score, install for every set)
"""

import argparse
import json
import random
import sys
from pathlib import Path

from verifier import evidence, paths, settings, statements

BUDGET, BATCH, MAX_NAMES = 2000, 256, 5
ABBREVIATIONS = {"fig", "figs", "ref", "refs", "suppl", "supp", "eq", "eqs", "approx", "ca", "vs", "al", "e.g", "i.e",
                 "cf", "resp", "no", "nos", "vol", "max", "min", "conc", "temp"}
MEDCPT = "ncbi/MedCPT-Cross-Encoder"
MEDCPT_REVISION = "71caf65d4927987813984f54c284405a13fcca49"
GLIDE_REVISION = "d199b6d7e04523d87986b8b68cd62272ed1cefc0"  # tag glide-v1.2 of fastino/GLiDE-27B (serving/glide/setup.sh)
SETS = ("signor", "cdb", "proclaim", "signor_excluded")


def folder(name):
    return paths.WORK / "passages" / name


def aliases_file(name):
    if name in ("signor", "signor_excluded"):
        return paths.DATA / "signor" / "aliases.json"
    if name == "cdb":
        return paths.DATA / "cdb" / "aliases.json"
    return paths.WORK / "proclaim" / "aliases.json"


def statements_of(name):
    """([{claim_id as a method sees it, claim, a, b, pmid}], {pmid: full text}) of a set; labels are never read."""
    fields = ("claim_id", "claim", "a", "b", "pmid")
    if name in statements.BENCHMARKS:
        rows = [{"claim_id": statements.statement_id(name, r["claim_id"]), **{k: r[k] for k in fields[1:]}}
                for split in statements.SPLITS for r in statements.records(name, split)]
    else:
        rows = [{k: s[k] for k in fields} for s in statements.built(name)]
    texts = statements.texts_dir(name) / "fulltext.json"
    if not texts.exists():
        raise SystemExit(f"{texts.relative_to(paths.ROOT)} is missing: run `python -m build.texts {name}` first")
    return rows, json.load(open(texts))


def segment(name, rows=None, texts=None, out=None):
    """segments.jsonl: per statement with a full text, its query, blocks, sentences and windows."""
    from nltk.tokenize.punkt import PunktTokenizer

    punkt = PunktTokenizer("english")
    punkt._params.abbrev_types.update(ABBREVIATIONS)
    if rows is None:
        rows, texts = statements_of(name)
    aliases = json.load(open(aliases_file(name)))

    def names(symbol):
        return [n for n in aliases.get(symbol, []) if n != symbol][:MAX_NAMES]

    out = Path(out or folder(name))
    out.mkdir(parents=True, exist_ok=True)
    n = 0
    with open(out / "segments.jsonl", "w") as f:
        for c in rows:
            paper = texts.get(c["pmid"])
            if not paper:
                continue
            query = c["claim"] + "." + "".join(f" {s}: {', '.join(names(s))}." for s in (c["a"], c["b"]) if names(s))
            blocks, sents = [], []
            for s in paper["sections"]:
                for p in s["paragraphs"]:
                    blocks.append({"tag": f"[{s['title']}]" if s["title"] else "[Body]", "part": "body"})
                    sents += [{"b": len(blocks) - 1, "text": x} for x in punkt.tokenize(p)]
            for k, cap in enumerate(paper["captions"], 1):
                blocks.append({"tag": f"[Legend {k}]", "part": "legend"})
                sents += [{"b": len(blocks) - 1, "text": x} for x in punkt.tokenize(cap)]
            windows = []
            for i, s in enumerate(sents):
                lo = i - 1 if i > 0 and sents[i - 1]["b"] == s["b"] else i
                hi = i + 1 if i + 1 < len(sents) and sents[i + 1]["b"] == s["b"] else i
                windows.append([lo, hi])
            f.write(json.dumps({"id": c["claim_id"], "query": query, "blocks": blocks, "sents": sents, "windows": windows},
                               ensure_ascii=False) + "\n")
            n += 1
    where = out / "segments.jsonl"
    print(f"{name}: {n} statements with a full text segmented -> "
          f"{where.relative_to(paths.ROOT) if where.is_relative_to(paths.ROOT) else where}")


def glide_tokenizer(where):
    """The decision model's tokeniser: a tokenizer.json file, a folder (AutoTokenizer), or a Hugging Face id, which is
    loaded at the paper's revision of GLiDE (GLIDE_REVISION, tag glide-v1.2) unless it names one as `id@revision`:
    the repository's main branch now holds a later model."""
    from transformers import AutoTokenizer, PreTrainedTokenizerFast
    if Path(where).is_file():
        return PreTrainedTokenizerFast(tokenizer_file=str(where))
    if Path(where).is_dir():
        return AutoTokenizer.from_pretrained(where)
    repository, _, revision = where.partition("@")
    return AutoTokenizer.from_pretrained(repository, revision=revision or GLIDE_REVISION)


def select(seg, sc, ntok):
    """(passages {fulltext, captions}, the sentences kept, the windows taken) from a statement's segments, the windows'
    scores and the sentences' token counts."""
    if sum(ntok) <= BUDGET:
        kept, taken = set(range(len(ntok))), []
    else:
        kept, used, taken = set(), 0, []
        for w in sorted(range(len(sc)), key=lambda w: -sc[w]):
            new = [i for i in range(seg["windows"][w][0], seg["windows"][w][1] + 1) if i not in kept]
            cost = sum(ntok[i] for i in new)
            if not new or used + cost > BUDGET:
                continue
            kept.update(new)
            used += cost
            taken.append(w)
    lines, prev = {"body": [], "legend": []}, None
    for i in sorted(kept):
        s = seg["sents"][i]
        part = seg["blocks"][s["b"]]["part"]
        if prev is not None and i == prev + 1 and seg["sents"][prev]["b"] == s["b"]:
            lines[part][-1] += " " + s["text"]
        else:
            lines[part].append(f"{seg['blocks'][s['b']]['tag']} {s['text']}")
        prev = i
    return {"fulltext": "\n".join(lines["body"]), "captions": "\n".join(lines["legend"])}, kept, taken


def score(where, device=None, ids=None, sample=None):
    """passages.json, trail.jsonl and stats.json from the segments in `where` (a set's folder or any folder)."""
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    out = Path(where) if Path(where).is_dir() else folder(where)
    segs = [json.loads(line) for line in open(out / "segments.jsonl")]
    if ids:
        segs = [s for s in segs if s["id"] in ids]
    if sample:
        segs = random.Random(0).sample(segs, min(sample, len(segs)))
    device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    ce_name = settings.get("MEDCPT_CROSS_ENCODER", MEDCPT)
    pinned = {} if Path(ce_name).exists() else {"revision": MEDCPT_REVISION}
    tok_ce = AutoTokenizer.from_pretrained(ce_name, **pinned)
    ce = AutoModelForSequenceClassification.from_pretrained(ce_name, torch_dtype=torch.bfloat16, **pinned).to(device).eval()
    tok_g = glide_tokenizer(settings.require("GLIDE_TOKENIZER"))

    @torch.no_grad()
    def scores(query, texts):
        res = []
        for i in range(0, len(texts), BATCH):
            enc = tok_ce([[query, t] for t in texts[i:i + BATCH]], truncation=True, padding=True, max_length=512,
                         return_tensors="pt").to(device)
            res += ce(**enc).logits.squeeze(-1).float().tolist()
        return res

    passages, stats = {}, []
    with open(out / "trail.jsonl", "w") as trail:
        for n, seg in enumerate(segs, 1):
            texts = [" ".join(seg["sents"][i]["text"] for i in range(w[0], w[1] + 1)) for w in seg["windows"]]
            sc = scores(seg["query"], texts)
            ntok = [len(x) for x in tok_g([s["text"] for s in seg["sents"]], add_special_tokens=False)["input_ids"]]
            passages[seg["id"]], kept, taken = select(seg, sc, ntok)
            stats.append({"id": seg["id"], "tokens_paper": sum(ntok), "tokens_kept": sum(ntok[i] for i in kept),
                          "whole_paper": not taken})
            trail.write(json.dumps({"id": seg["id"], "query": seg["query"], "tokens_paper": sum(ntok), "whole_paper": not taken,
                                    "windows": [{"score": round(sc[w], 3), "tag": seg["blocks"][seg["sents"][w]["b"]]["tag"],
                                                 "text": texts[w]} for w in taken]}, ensure_ascii=False) + "\n")
            if n % 50 == 0:
                print(n, "statements scored", flush=True)
    json.dump(passages, open(out / "passages.json", "w"), ensure_ascii=False)
    kept = sorted(s["tokens_kept"] for s in stats)
    summary = {"statements": len(stats), "budget": BUDGET, "whole_paper": sum(s["whole_paper"] for s in stats),
               "tokens_kept_median": kept[len(kept) // 2] if kept else None, "tokens_kept_max": kept[-1] if kept else None,
               "device": device, "cross_encoder": ce_name, "revision": pinned.get("revision", "local files")}
    json.dump({"summary": summary, "statements": stats}, open(out / "stats.json", "w"), indent=1)
    print(json.dumps(summary, indent=1))


def install(name):
    picked = json.load(open(folder(name) / "passages.json"))
    dest = evidence.passages_file(name)
    dest.write_text(json.dumps(picked, ensure_ascii=False, sort_keys=True))
    print(f"{len(picked)} statements' passages -> {dest.relative_to(paths.ROOT)}")
    if name in statements.BENCHMARKS:
        import yaml
        train = {statements.statement_id(name, r["claim_id"]) for r in statements.records(name, "train")}
        digest = evidence.passages_digest({k: v for k, v in picked.items() if k in train})
        paper = yaml.safe_load(open(paths.PROMPTS / "methods.yaml"))["benchmarks"][name]["passages"]["medcpt"]
        print(f"training statements' passages digest {digest}: "
              + ("the paper's" if digest == paper else f"differs from the paper's {paper} (python -m build.drift passages)"))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("command", choices=["segment", "score", "install", "all"])
    ap.add_argument("set", nargs="?", help=f"one of {', '.join(SETS)} (score: or a folder with segments.jsonl)")
    ap.add_argument("--device", help="score: cuda, mps or cpu (default: cuda when available)")
    ap.add_argument("--ids", default="", help="score: only these statement ids (comma-separated)")
    ap.add_argument("--sample", type=int, help="score: only a seeded random sample of this many statements")
    a = ap.parse_args(argv)
    if a.command == "all":
        for name in SETS:
            segment(name)
            score(name, a.device)
            install(name)
    elif a.set is None:
        ap.error("name a set")
    elif a.command == "segment":
        segment(a.set)
    elif a.command == "score":
        score(a.set, a.device, {i for i in a.ids.split(",") if i} or None, a.sample)
    else:
        install(a.set)


if __name__ == "__main__":
    main(sys.argv[1:])
