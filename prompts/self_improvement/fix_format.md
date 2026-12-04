Self-improvement loop, protocol v3: the agent reads failures and writes fixes; this script does the rest.

The optimized prompt is a base plus a list of fixes. The loop is the same on both benchmarks: the base is the
benchmark's curator prompt (prompts/<bench>/guidelines.yaml, a spec run by verifier/spec.py as the manifest's `kind:
spec` method), whose curation rules are lines of its question. A rule fix is added as a further line at the end of the
question, and facts code puts its conclusions in a field `facts` after the paper. The base reads each statement's
MedCPT passages (data/<bench>/passages_medcpt.json: the full text and legends cut to what the MedCPT cross-encoder ranks
highest), as the manifest's guidelines_medcpt method does. This is the loop of the SIGNOR run of 2026-11-06
(signor_v1_2026-11-06), ported to the curator prompts on MedCPT passages; earlier loops (other bases, other
instructions) are described in runs/FREEZE.md.

Each benchmark is optimized by its own agent (prompt: runs/loop/SELF_IMPROVE.md; runner: verifier/loop_agent.py, which
gives it a copy of the files it may read and ./loop as its only command), which reads and writes only that
benchmark's folder runs/loop/<bench>/ (fixes/, facts/, errors/, specs/). Folds: the agent sees failures on the discovery folds 1-3 only; every keep decision is made on the validation
folds 4-5, whose statements, scores and results the agent never sees. A fix is a YAML file, saved by `test` in runs/loop/<bench>/fixes/:

    id: X1                    # X1, X2, ... per benchmark, new each time
    cluster: <what the failing statements share, in a few words>
    errors: <how many of the errors on folds 1-3 it addresses, and where (for example by verb or by kind)>
    cause: <the shared cause seen in the texts, and why this fix should remove it; a fix may go against a curation
           rule (the rules themselves never change): then quote the rule and say how the decisions differ>
    kind: rule                # or: facts
    rule: <kind rule: one generic sentence (no gene names, no {a}/{b}: say "the regulator", "the target",
           "the ligand", "the receptor"); added as a further line of the question, after the curation rules. A scope goes in the
           sentence ("For a claim whose verb is 'binds': ...")>
    facts: <kind facts: facts/<file>.py:<function> (in runs/loop/<bench>/), a function (claim, answers) -> {"value": ..., "conclusion": text or
            None}. It sees only the claim's fields listed in CODE_FIELDS; it may read the name resources and match
            names in the paper; it never searches the paper for relation words and never calls a model. Its text is
            shown in a field "facts".>
    expected: <which errors it should turn right, and which right answers it could turn wrong>

Commands (prefix: GLIDE_URLS=<the GLiDE servers> VERIFIER_WORKERS=<n>; LOOP_DIR and LOOP_RECORDS move the benchmark
folders and the records elsewhere, as verifier/loop_agent.py does for a run):

    python3 -m verifier.loop status <signor|cdb>
    python3 -m verifier.loop errors <signor|cdb>     # failures of the current prompt, folds 1-3
    python3 -m verifier.loop test <signor|cdb> <fix.yaml>
    python3 -m verifier.loop freeze <signor|cdb>     # after the benchmark stops

Rules the script enforces:
- keep a fix if the paired accuracy gain over the current prompt on folds 4-5 has a one-sided 95% lower bound above 0
  (2,000 resamples of papers, seed 0); the agent is told only kept or rejected;
- at most 2 fixes per cluster; a benchmark stops after 3 rejections in a row, and only then;
- freeze: leave-one-out of the kept fixes on folds 4-5 with the same rule (the weakest failing fix is removed and the
  rest re-tested), then a gate: the frozen prompt must beat the base on folds 4-5 by the same rule, or the base is
  frozen;
- fixes are checked before any run: required fields, no gene from the statements named, rules generic, facts code in
  facts/ and free of label, fold and model access; kept fixes never change; the test halves are never loaded.

State, the log, run results (validation folds included) and every command go to runs/loop/records/, outside the
agents' reading lists. Each composed prompt is written to runs/loop/<bench>/specs/. To use a frozen prompt, copy its
composed spec to prompts/<bench>/optimized/, its kept fixes to prompts/<bench>/fixes/ and its facts code to
verifier/facts/<bench>/ (the spec's code paths pointing there), and name it in runs/methods.yaml as a kind: spec method,
with the same passages (optimized_medcpt).
