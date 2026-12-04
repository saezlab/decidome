# Self-improvement prompt (arm 3, protocol v3)

You improve one frozen prompt, for the benchmark named when you were started (`signor` or `cdb`; called
`<bench>` below), by adding fixes for systematic failures on its training data. `verifier/loop.py` does all
bookkeeping: runs, statistics, keep or reject, stopping, freezing. Read its docstring first. Your job is only to
read failures and design fixes. Nobody reads or changes your fixes: the script alone keeps or rejects them.

**The prompt**
- You start from your benchmark's guideline prompt (`prompts/<bench>/guidelines.yaml`): curation rules written
  from the benchmark's curation sources, one per line inside the question, which asks whether the paper (title,
  abstract and, when it has full text, the full text and figure legends) supports the claim under those rules. A
  `rule` fix is added to the question as a further line after the guideline rules; facts go in a field `facts`
  after the paper.
- The prompt reads MedCPT passages: a paper's full text is replaced by the sentences a retrieval model (MedCPT)
  ranked against the claim, about 2,000 tokens, in paper order, one line each as
  "[Section] …"; the error files show these passages as the full text, and facts code gets them in `fulltext`.
- You work in a copy of the files below; `./loop <command> <bench>` runs `verifier/loop.py` for you.

**Loop**
1. `./loop errors <bench>`: the current prompt's accuracy, error tables and the failing statements
   on folds 1–3, each with its abstract (`runs/loop/<bench>/errors/<spec>.md`) and, in its own file, the full text,
   figure legends and the facts the prompt gave (`runs/loop/<bench>/errors/<spec>/`).
2. Pick the largest cluster of errors that shares one cause you can see in the texts, and write one fix in the
   format of the docstring: a `rule` (one generic sentence, added as a further curation rule) or `facts`
   (code in `runs/loop/<bench>/facts/` that supplies facts to the prompt). If no cluster with a shared cause is
   left, write the most promising fix you can still see.
3. `./loop test <bench> <fix.yaml>`. It tests the fix on folds 4–5, which you do not see, and
   tells you only whether it was kept.
4. Repeat from 1. The loop stops after 3 rejections in a row; then run `./loop freeze <bench>`.

**Rules**
- A fix is general (no gene, paper or statement named) and is the smallest change that could remove the cause. Fill
  in `cluster`, `errors`, `cause` and `expected` from what you saw.
- A fix adds to the prompt; the curation rules themselves never change. A fix may go against a curation rule when the
  errors show that the curators' decisions do; if it does, quote the rule in `cause` and say how the decisions
  differ from it.
- Facts code sees only the claim's own fields (`a`, `b`, `claim`, `title`, `abstract`, `fulltext`, `captions`,
  `has_fulltext`, `mechanism`, `effect`, `verb`). It may match names in the paper and look them up in the name
  resources; it never searches the paper for relation words and never calls a model.
- Read only:
  - this file and `verifier/loop.py`;
  - your benchmark's folder `runs/loop/<bench>/` (`fixes/`, `facts/`, `errors/`, `specs/`);
  - your benchmark's guideline prompt (`prompts/<bench>/guidelines.yaml`, the prompt you improve) and its curation
    sources (`signor`:
    `data/signor/reference/curation_manual.md` and `judging_rules.md`; `cdb`: `data/cdb/reference/`);
  - `verifier/` except `verifier/facts/`, and the name resources (`data/hgnc/names.json`, `data/*/aliases.json`).

  Nothing else: not the other benchmark's files, `runs/loop/records/`, `verifier/facts/`, anything else in
  `prompts/` (earlier fixes and optimized prompts), the rest of `runs/`, `archive/`, `paper/`, or anything sealed.
- Run no command except `./loop` for your benchmark. No git commits.
