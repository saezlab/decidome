"""The self-improvement loop's commands: an agent reads failures and writes fixes; this code does everything else.

The optimised prompt is the guideline prompt plus a list of fixes, found on the training set and kept only when they
help on the validation set. The loop is the same on both benchmarks. Its base is the benchmark's guideline prompt on
MedCPT passages (the method `guideline_passages`). A fix is either a rule, one generic sentence added as a further line
of the question, or facts code, a Python function whose conclusions go into a field `facts` after the paper.

The agent (`agent.py`; its protocol is prompts/self_improvement/protocol.md, the format of a fix
prompts/self_improvement/fix_format.md) works in a folder of its own, `--folder`, with one subfolder per benchmark
(fixes/, facts/, errors/, specs/), and runs only these commands, through its `./loop`:

    python -m verifier.self_improvement.loop [--folder DIR --records DIR] status <signor|cdb>
    python -m verifier.self_improvement.loop errors <signor|cdb>       # failures of the current prompt, folds 1-3
    python -m verifier.self_improvement.loop test <signor|cdb> <fix.yaml>
    python -m verifier.self_improvement.loop freeze <signor|cdb>       # after the benchmark stops

Rules the code enforces:
- the agent sees failures on the training set (folds 1-3) only; every keep decision is made on the validation set
  (folds 4-5), whose statements, scores and answers the agent never sees;
- keep a fix if the paired accuracy gain over the current prompt on folds 4-5 has a one-sided 95% lower bound above 0
  (the paper bootstrap: 2,000 resamples of papers, seed 0); the agent is told only kept or rejected;
- at most 2 fixes per cluster of errors; a benchmark stops after 3 rejections in a row, and only then;
- freeze: leave-one-out of the kept fixes on folds 4-5 by the same rule (the weakest failing fix is removed and the rest
  tested again), then a gate: the frozen prompt must beat the base on folds 4-5 by the same rule, or the base is frozen;
- fixes are checked before any run: the required fields, no gene from the statements named, a rule is one sentence,
  facts code is in the benchmark's facts/ and mentions none of FORBIDDEN, and reads no file but the name lists;
  kept fixes never change; the test halves are never loaded.

State, the log, every command and every answer (validation folds included) go to the records folder, `--records`,
outside the agent's reach. Each composed prompt is written to the benchmark's specs/. A composed prompt's hash covers
its content hash and the evidence it reads (`compose`), as the paper's loop computed it.
"""

import argparse
import ast
import hashlib
import json
import re
import sys
import time
from functools import lru_cache
from pathlib import Path

import yaml

from verifier import evidence, methods, paths, scoring, statements
from verifier.cache import RequestCache
from verifier.prompts import ask, conclusions
from verifier.prompts import load as load_spec
from verifier.runner import run_cached

BENCH = {b: f"prompts/{b}/guideline_prompt.yaml" for b in statements.BENCHMARKS}   # the base: guideline_passages
TEXT, PASSAGES = "fulltext", "medcpt"
FACTS = {"key": "facts"}                       # the facts' conclusions: a field `facts`, after the paper
DISCOVER, VALIDATE = (1, 2, 3), (4, 5)        # the training set and the validation set
MAX_REJECTS, PER_CLUSTER, MIN_STAR = 3, 2, 10
LEVEL, RESAMPLES, SEED = 0.05, 2000, 0        # one-sided 95% lower bound
CODE_FIELDS = ["a", "b", "claim", "title", "abstract", "fulltext", "captions", "has_fulltext", "mechanism", "effect", "verb"]
TABLE_FIELDS = {"signor": ["mechanism", "effect", "kind", "evidence_in", "has_fulltext"], "cdb": ["kind", "comment", "has_fulltext"]}
NAME_FILES = {"data/hgnc/names.json", "data/cdb/aliases.json", "data/signor/aliases.json"}
FORBIDDEN = ["label", "fold", "groups", "claim_id", "pmid", "kind", "comment", "why_false", "curator", "evidence",
             "sealed", "claims.jsonl", "signor_human", "records", "jev", "decide", "glide", "anthropic", "openai",
             "urllib", "requests", "http", "socket", "subprocess", "os.system", "eval(", "exec(", "__import__", "importlib"]
DEFAULT = paths.WORK / "self_improvement"


class Loop:
    """The loop on one folder of fixes (`folder`/<bench>/) and one records folder."""

    def __init__(self, folder=DEFAULT / "loop", records=DEFAULT / "records", texts=None, replies=()):
        self.folder, self.records = Path(folder), Path(records)
        self.results = self.records / "results"
        self.texts, self.replies = texts, list(replies)

    # ------------------------------------------------------------------------------------------------- bookkeeping
    def state(self):
        path = self.records / "state.json"
        s = json.loads(path.read_text()) if path.exists() else {}
        for b in BENCH:
            s.setdefault(b, {"kept": [], "tests": 0, "rejects_in_row": 0, "per_cluster": {}, "stopped": False, "frozen": None})
        return s

    def save(self, s):
        self.records.mkdir(parents=True, exist_ok=True)
        (self.records / "state.json").write_text(json.dumps(s, indent=1))

    def log(self, entry):
        self.records.mkdir(parents=True, exist_ok=True)
        with open(self.records / "log.jsonl", "a") as f:
            f.write(json.dumps({"time": time.strftime("%Y-%m-%dT%H:%M:%S"), **entry}) + "\n")

    def cache(self):
        """The loop's own request cache; GLiDE's run cache, when there is one, is read too (the base's requests are
        the method guideline_passages's requests)."""
        glide_run = paths.WORK / "runs" / "glide" / "requests.sqlite"
        return RequestCache(self.results / "requests.sqlite",
                            replies=self.replies + ([glide_run] if glide_run.exists() else []))

    # -------------------------------------------------------------------------------------------------- statements
    def statements(self, bench, folds):
        """Training statements of these folds, on the base's passages and cut as every method cuts them."""
        assert set(folds) <= set(DISCOVER) | set(VALIDATE)
        picked = evidence.load_passages(evidence.passages_file(bench, PASSAGES))
        texts = self.texts or statements.texts_dir(bench)
        return [evidence.prepare(evidence.with_passages(s, picked))
                for s in statements.load(bench, "train", texts) if s["fold"] in folds]

    @staticmethod
    def hidden(bench):
        """statement id -> the kind of statement and the curator's comment: for the error tables only."""
        return {statements.statement_id(bench, r["claim_id"]): {"kind": r.get("kind"), "comment": r.get("curator_comment") or ""}
                for r in statements.records(bench, "train")}

    # ------------------------------------------------------------------------------------------------------- specs
    def fix(self, bench, fid):
        return yaml.safe_load(open(self.folder / bench / "fixes" / f"{fid}.yaml"))

    def compose(self, bench, fixes):
        """The guideline prompt with these fixes: rules as further lines at the end of its question, facts code as code
        steps whose conclusions go into `facts`; written to specs/. With no fixes it is the guideline prompt itself, so
        its requests are those of the method guideline_passages. The hash covers the spec's content hash and the
        evidence (full text, and the digest of the training statements' passages)."""
        path = paths.ROOT / BENCH[bench]
        rules = [str(e["rule"]).strip() for e in fixes if e["kind"] == "rule"]
        steps = [{"id": f"s_{e['id']}", "nodes": [{"id": e["id"].lower(), "ref": e["facts"],
                                                    "code": f"{self.folder / bench / e['facts'].split(':')[0]}:{e['facts'].split(':')[1]}"}]}
                 for e in fixes if e["kind"] == "facts"]
        digest = methods.manifest()["benchmarks"][bench]["passages"][PASSAGES]
        name = f"{bench}_" + "+".join(e["id"] for e in fixes) if fixes else "guideline_passages"
        if fixes:
            raw = yaml.safe_load(open(path))
            if rules:
                q = raw["final"]["question"]
                q["instructions"] = q["instructions"].rstrip("\n") + "".join(f"\n{r}" for r in rules)
            raw["steps"] = list(raw["steps"]) + [{"id": s["id"], "nodes": [{"id": n["id"], "source": "code", "code": n["code"]}
                                                                           for n in s["nodes"]]} for s in steps]
            raw["facts"], raw["code_fields"], raw["name"] = FACTS, CODE_FIELDS, name
            (self.folder / bench / "specs").mkdir(parents=True, exist_ok=True)
            path = self.folder / bench / "specs" / f"{name}.yaml"
            path.write_text(f"# Composed by verifier/self_improvement/loop.py: {BENCH[bench]} + "
                            f"{', '.join(e['id'] for e in fixes)}. Do not edit.\n"
                            + yaml.safe_dump(raw, sort_keys=False, allow_unicode=True, width=10**6))
        spec = load_spec(path)
        h = hashlib.sha1(json.dumps([spec["hash"], [TEXT, digest]]).encode()).hexdigest()[:10]
        return {"name": name, "hash": h, "bench": bench, "rules": rules, "steps": steps, "spec": spec}

    def current(self, bench, s):
        return self.compose(bench, [self.fix(bench, i) for i in s[bench]["kept"]])

    def run(self, prompt, shown, folds):
        """The prompt's answers to these statements, kept in the records as <spec>_folds<first>-<last>.jsonl
        (folds1-3, the training set; folds4-5, the validation set)."""
        self.results.mkdir(parents=True, exist_ok=True)
        cache = self.cache()

        def answer(statement):
            record = ask(prompt["spec"], statement, cache)
            return {"label": record["label"], "p": record["final"]["probabilities"].get("SUPPORT", 0.0),
                    "calls": record["calls"], "final": record["final"], "answers": record["answers"]}
        return run_cached(shown, answer, self.results / f"{prompt['name']}_folds{folds[0]}-{folds[-1]}.jsonl")

    # -------------------------------------------------------------------------------------------------- statistics
    def paired(self, new, old, bench):
        """Paired accuracy of new against old on the validation set: (n, accuracy old, accuracy new, gain, one-sided
        95% lower bound of the gain from the paper bootstrap over papers)."""
        shown = self.statements(bench, VALIDATE)
        r_new, r_old = self.run(new, shown, VALIDATE), self.run(old, shown, VALIDATE)
        return paired_gain(shown, r_new, r_old)

    # ------------------------------------------------------------------------------------------------------ checks
    def check_code(self, bench, path, fn):
        if not path.exists() or path.parent != self.folder / bench / "facts":
            sys.exit(f"fix: facts code must be a file in the benchmark's facts/ ({path})")
        text = path.read_text()
        tree = ast.parse(text)
        if not any(isinstance(n, ast.FunctionDef) and n.name == fn for n in tree.body):
            sys.exit(f"fix: {path.name} has no top-level function {fn}")
        bad = [w for w in FORBIDDEN if w in text.lower()]
        if bad:
            sys.exit(f"fix: facts code mentions {bad}; it may use only the claim fields {CODE_FIELDS} and the name resources")
        files = {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)
                 and re.search(r"\.(json|jsonl|tsv|csv|gz|txt|md|yaml|sqlite)$", n.value)}
        if files - NAME_FILES:
            sys.exit(f"fix: facts code may read only {sorted(NAME_FILES)} (found {sorted(files - NAME_FILES)})")
        return text

    def check_fix(self, bench, e, s):
        need = {"id", "cluster", "errors", "cause", "kind", "expected"} | ({"rule"} if e.get("kind") == "rule" else {"facts"})
        missing = need - set(e)
        if missing or e.get("kind") not in ("rule", "facts"):
            sys.exit(f"fix: needs {sorted(need)} and kind rule or facts (missing {sorted(missing)})")
        if not re.fullmatch(r"X\d+", str(e["id"])) or (self.folder / bench / "fixes" / f"{e['id']}.yaml").exists():
            sys.exit(f"fix: id must be a new X<n> (taken or malformed: {e['id']})")
        if s[bench]["per_cluster"].get(e["cluster"], 0) >= PER_CLUSTER:
            sys.exit(f"fix: cluster '{e['cluster']}' already had {PER_CLUSTER} fixes; pick another cluster")
        if e["kind"] == "rule":
            text = str(e["rule"]).strip()
            if "\n" in text or "{" in text or "}" in text:
                sys.exit("fix: a rule is one generic sentence, without {a}, {b} or line breaks")
        else:
            ref = str(e["facts"])
            if not re.fullmatch(r"facts/[\w-]+\.py:\w+", ref):
                sys.exit("fix: facts must be facts/<file>.py:<function>")
            file, fn = ref.split(":")
            text = self.check_code(bench, self.folder / bench / file, fn)
        named = named_genes(text, symbols())
        if named:
            sys.exit(f"fix: names genes from the statements ({named}); fixes must be general")

    # ---------------------------------------------------------------------------------------------------- commands
    def status(self, s, bench):
        t = s[bench]
        print(f"{bench}: kept {t['kept'] or 'none'}; tests {t['tests']}; rejections in a row {t['rejects_in_row']}/{MAX_REJECTS}; "
              f"stopped: {'yes' if t['stopped'] else 'no'}; frozen: {t['frozen'] if t['frozen'] is not None else 'no'}; "
              f"base: {BENCH[bench]} (the guideline prompt), evidence: MedCPT passages")

    def errors(self, s, bench):
        spec, shown = self.current(bench, s), self.statements(bench, DISCOVER)
        res = self.run(spec, shown, DISCOVER)
        meta = self.hidden(bench)
        shown = [{**c, **meta.get(c["claim_id"], {})} for c in shown]  # for the tables only; prompts never see these
        wrong = [c for c in shown if c["claim_id"] in res and res[c["claim_id"]]["label"] != c["label"]]
        done = [c for c in shown if c["claim_id"] in res]
        acc = sum(res[c["claim_id"]]["label"] == c["label"] for c in done) / len(done)
        print(f"{spec['name']} on folds 1-3: accuracy {acc:.3f} ({len(wrong)} errors of {len(done)}; {len(shown) - len(done)} failed to run)")
        for field in TABLE_FIELDS[bench]:
            print(f"\nerrors by {field} (false SUPPORT = gold REFUTE judged SUPPORT; * = at least {MIN_STAR} errors):")
            rows = []
            for v in sorted({str(c.get(field)) for c in shown}):
                n = sum(str(c.get(field)) == v for c in shown)
                fs = sum(str(c.get(field)) == v and c["label"] == "REFUTE" for c in wrong)
                fr = sum(str(c.get(field)) == v and c["label"] == "SUPPORT" for c in wrong)
                rows.append((fs + fr, v, n, fs, fr))
            for total, v, n, fs, fr in sorted(rows, reverse=True):
                if total:
                    print(f"  {'*' if total >= MIN_STAR else ' '} {v[:60]:<60} n {n:>4}  errors {total:>3}  (false SUPPORT {fs}, false REFUTE {fr})")
        folder = self.folder / bench / "errors" / spec["name"]
        folder.mkdir(parents=True, exist_ok=True)
        index = [f"# Errors of {spec['name']} on folds 1-3 ({len(wrong)} of {len(done)})", "",
                 "One file per error in this folder, with the full text, figure legends and the facts the prompt gave.", ""]
        for c in sorted(wrong, key=lambda c: (c["label"], str(c.get("kind")), c["claim_id"])):
            r = res[c["claim_id"]]
            p = r.get("final", {}).get("probabilities", {}).get("SUPPORT", float("nan"))
            facts = conclusions(spec["spec"], r.get("answers", {}))
            head = (f"## {c['claim_id']}  gold {c['label']}  P(SUPPORT) {p:.2f}  kind {c.get('kind')}  {c.get('comment', '')}\n"
                    f"claim: {c['claim']}\nfull text: {'yes' if c.get('has_fulltext') else 'no'}\n")
            index += [head + f"title: {c.get('title', '')}\nabstract: {c.get('abstract', '')}\n"]
            (folder / f"{c['claim_id']}.md").write_text(
                head + f"facts given: {json.dumps(facts, ensure_ascii=False) if facts else 'none'}\n\n# Title\n{c.get('title', '')}\n\n"
                f"# Abstract\n{c.get('abstract', '')}\n\n# Full text\n{c.get('fulltext') or '(none)'}\n\n# Figure legends\n{c.get('captions') or '(none)'}\n")
        (self.folder / bench / "errors" / f"{spec['name']}.md").write_text("\n".join(index))
        print(f"\nall {len(wrong)} errors with their abstracts: {(self.folder / bench / 'errors' / (spec['name'] + '.md'))}; "
              f"one file each, with full text: {folder}/")
        self.log({"bench": bench, "errors": spec["name"], "accuracy_discovery": round(acc, 4), "n_errors": len(wrong)})

    def test(self, s, bench, path):
        t = s[bench]
        if t["stopped"]:
            sys.exit(f"{bench} has stopped ({MAX_REJECTS} rejections in a row); next: freeze {bench}")
        e = yaml.safe_load(open(path))
        self.check_fix(bench, e, s)
        old = self.current(bench, s)
        new = self.compose(bench, [self.fix(bench, i) for i in t["kept"]] + [e])
        stats = self.paired(new, old, bench)
        keep = keeps(stats)
        (self.folder / bench / "fixes").mkdir(parents=True, exist_ok=True)
        (self.folder / bench / "fixes" / f"{e['id']}.yaml").write_text(yaml.safe_dump(e, sort_keys=False, allow_unicode=True, width=10**6))
        t["tests"] += 1
        t["per_cluster"][e["cluster"]] = t["per_cluster"].get(e["cluster"], 0) + 1
        t["rejects_in_row"] = 0 if keep else t["rejects_in_row"] + 1
        if keep:
            t["kept"].append(e["id"])
        t["stopped"] = t["rejects_in_row"] >= MAX_REJECTS
        self.save(s)
        n, a0, a1, gain, lo = stats
        self.log({"bench": bench, "id": e["id"], "cluster": e["cluster"], "kind": e["kind"], "kept": keep, "against": old["name"],
                  "validation": {"n": n, "accuracy": [round(a0, 4), round(a1, 4)], "gain": round(gain, 4), "lower_one_sided_95": round(lo, 4)}})
        print(f"{e['id']} ({e['cluster']}): {'KEPT' if keep else 'rejected'}")
        if t["stopped"]:
            print(f"{bench} stops: {MAX_REJECTS} rejections in a row. Next: freeze {bench}")

    def freeze(self, s, bench):
        t = s[bench]
        if not t["stopped"]:
            sys.exit(f"{bench} has not stopped yet ({t['rejects_in_row']}/{MAX_REJECTS} rejections in a row)")
        if t["frozen"] is not None:
            sys.exit(f"{bench} is already frozen with {t['frozen'] or 'no fixes'}")
        ids = list(t["kept"])
        while ids:
            full = self.compose(bench, [self.fix(bench, i) for i in ids])
            tests = {i: self.paired(full, self.compose(bench, [self.fix(bench, j) for j in ids if j != i]), bench) for i in ids}
            for i in ids:
                self.log({"bench": bench, "leave_one_out": i, "with": ids, "kept": keeps(tests[i]),
                          "gain": round(tests[i][3], 4), "lower_one_sided_95": round(tests[i][4], 4)})
            failing = [i for i in ids if not keeps(tests[i])]
            if not failing:
                break
            ids.remove(min(failing, key=lambda i: tests[i][3]))
        if ids:
            gate = self.paired(self.compose(bench, [self.fix(bench, i) for i in ids]), self.compose(bench, []), bench)
            self.log({"bench": bench, "gate": ids, "passed": keeps(gate), "gain": round(gate[3], 4), "lower_one_sided_95": round(gate[4], 4)})
            if not keeps(gate):
                ids = []
        t["frozen"] = ids
        self.save(s)
        final = self.compose(bench, [self.fix(bench, i) for i in ids])
        print(f"{bench} frozen with {ids or 'no fixes (the base)'}: {final['name']} ({final['hash']})")


def paired_gain(shown, r_new, r_old):
    """(n, accuracy old, accuracy new, gain, one-sided lower bound): the gain is the mean over statements of right
    with new minus right with old; its bound is the LEVEL quantile of the paper bootstrap over papers."""
    both = [c for c in shown if c["claim_id"] in r_new and c["claim_id"] in r_old]
    if len(both) < len(shown):
        sys.exit(f"{len(shown) - len(both)} validation statements failed to run; run the command again")
    right = lambda r, c: float(r[c["claim_id"]]["label"] == c["label"])
    diff = {c["claim_id"]: right(r_new, c) - right(r_old, c) for c in both}
    ids = [c["claim_id"] for c in both]
    groups = {c["claim_id"]: c["groups"]["paper"] for c in both}
    (lower,) = scoring.bootstrap(ids, groups, lambda ks: sum(diff[k] for k in ks) / len(ks), n=RESAMPLES, seed=SEED,
                                 bounds=(LEVEL,))
    acc_old = sum(right(r_old, c) for c in both) / len(both)
    gain = sum(diff.values()) / len(both)
    return len(both), acc_old, acc_old + gain, gain, lower


def keeps(stats):
    return stats[4] > 0


@lru_cache(maxsize=None)
def symbols():
    return frozenset(r[k] for b in BENCH for r in statements.records(b, "train") for k in ("a", "b"))


def named_genes(text, genes):
    return sorted({w for w in re.findall(r"[A-Za-z0-9-]+", text) if len(w) >= 3 and not w.islower()} & genes)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m verifier.self_improvement.loop", description=__doc__.splitlines()[0])
    ap.add_argument("--folder", default=str(DEFAULT / "loop"), help="the agent's folder: <folder>/<bench>/{fixes,facts,errors,specs}")
    ap.add_argument("--records", default=str(DEFAULT / "records"), help="state, log, commands and answers (outside the agent's reach)")
    ap.add_argument("command", choices=["status", "errors", "test", "freeze"])
    ap.add_argument("bench", choices=sorted(BENCH))
    ap.add_argument("fix", nargs="?", help="test: the fix's YAML file")
    args = ap.parse_args(argv)
    loop = Loop(args.folder, args.records)
    loop.records.mkdir(parents=True, exist_ok=True)
    with open(loop.records / "commands.log", "a") as f:
        f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}\t{args.command} {args.bench}{' ' + args.fix if args.fix else ''}\n")
    s = loop.state()
    if args.command == "test" and not args.fix:
        sys.exit("test needs the fix's YAML file")
    {"status": lambda: loop.status(s, args.bench), "errors": lambda: loop.errors(s, args.bench),
     "test": lambda: loop.test(s, args.bench, args.fix), "freeze": lambda: loop.freeze(s, args.bench)}[args.command]()


if __name__ == "__main__":
    main()
