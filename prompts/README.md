# Prompts

[Back to the README](../README.md)

Every prompt of the study, as the models received it. The files are the ones the runs read: their text is unchanged,
and the code checks it (`tests/test_spec.py` holds the SHA-256 of the files that only an agent or a construction model
read, and the content hash of every prompt a method sends, as `results/methods.json` records it).

| File | What it is | Who received it |
|---|---|---|
| `methods.yaml` | the methods of each benchmark under the paper's names, the optimised prompt of each, the paper's steps (rules, passages, fix, primary endpoint, paper against abstract), and the two further methods asked on the test halves (`later_methods`) | read by `verifier/methods.py` |
| `plain_question.yaml` | the plain question | the decision models; the language models |
| `signor/guideline_prompt.yaml`, `cdb/guideline_prompt.yaml` | the guideline prompts: the curation rules, one per line of the question | the decision models; the language models |
| `signor/fix_X1.yaml` | the fix the self-improvement loop kept on SIGNOR | written by the agent |
| `signor/optimized_prompt.yaml` | the SIGNOR optimised prompt: the guideline prompt with the rule of fix X1 as a further line | the decision models; the language models |
| `cdb/fix_X2.yaml` | the fix with the largest validation gain among those the loop tested on connectomeDB2025 and did not keep | written by the agent |
| `cdb/tested_fix_prompt.yaml` | the connectomeDB2025 guideline prompt with the rule of fix X2 as a further line; asked on the test half in a run of its own (method `tested_fix`) | the decision model |
| `signor/rule_sources.yaml`, `cdb/rule_sources.yaml` | where each line of a guideline prompt comes from, and its kind | nobody: documentation |
| `indra/curation_question.json` | INDRA's curation question | the decision model, on INDRA's sentences |
| `indra/rule_sources.yaml` | where the curation question comes from | nobody: documentation |
| `signor_construction/evidence_check.md` | system prompt of the evidence check | Claude Sonnet 5.5 |
| `signor_construction/decoy_writer.md` | system prompt of the decoy writer | Claude Opus 5.5 |
| `signor_construction/decoy_reviewer.md` | system prompt of the decoy reviewer | Gemini 4 Argon |
| `self_improvement/protocol.md` | the protocol the self-improvement agent followed | Claude Code with Claude Opus 5.5 |
| `self_improvement/agent_messages.yaml` | the agent's first message, and the message that resumes it | Claude Code |
| `self_improvement/fix_format.md` | the format of a fix: the docstring of the loop's code, which the protocol tells the agent to read first | Claude Code |

## The benchmarks' prompts

The paper's Supplementary Note on the prompts of the two benchmarks (label `sn:prompts`; Supplementary Note 8) prints
the plain question, both guideline prompts with the source and kind of every line, and fix X1, as the decision model
receives them. `python tools/prompt_notes.py` typesets that note from these files
(`outputs/prompt_notes/prompts.tex`); `python tools/prompt_notes.py --check` with the manuscript's `.tex` file checks
that the manuscript prints every element of the files word for word.

A prompt file names the text fields of a request (`state` or, for the plain question, `abstract` and `fulltext`), the
question, and the answers it chooses between (`options`). Placeholders in braces (`{claim}`, `{a}`, `{b}`, `{title}`,
...) are filled by code with the statement, its first and second protein, and the paper's texts. Settings that do not
reach the model (`name`, `dataset`, `labels`, an empty `steps` list, comments) do not enter the prompt's content hash.
The score of the plain question is P(yes); for the guideline and optimised prompts it is the probability of the
answer that supports the statement (`SUPPORT`).

## The request to the language models

A language model receives one user message, with no system prompt and no tools (`verifier/language_models.py`,
`render`). Under the heading `# Text fields`, each field of the request is given as `## <field name>` followed by its
text. Under `# Questions`, a choice between two answers is given as

```
## <question name> (choose one: give label, the key of the option you choose, then p_support, the probability that SUPPORT is the right option)
<the question's text>
Options:
- <key>: <text>
- <key>: <text>
```

and the plain question as

```
## <question name> (yes/no: give answer, yes or no, then p_yes, the probability that the answer is yes)
<the question's text>
```

The reply is requested as a JSON object holding these two values (`schema`), through each API's setting for structured
output. The language model's verdict is the label it gives; its probability is scored separately.

## INDRA's curation question

`indra/curation_question.json` holds two questions, each a choice between the options listed. P(accept) from the
first, `decision` (`accepted` or `rejected`), is the score; the answer to the second, `rejectionReason` (`none` or one
of eleven of INDRA's curation error categories), is what the paper's table of INDRA error categories counts
(`indra_categories.tex`). The request's text fields (`verifier/indra/verify.py`) are:

- `statement`: the interaction's fields in INDRA, as JSON (`type`, `subj_name`, `obj_name`, `enz_name`, `sub_name`,
  `members`, `obj_activity`, `position`, `residue`);
- `grounding`: the paper facts below;
- `similarPapers`: the similar-papers sentences below;
- `primaryEvidence`: the sentence the reader extracted the interaction from.

The question was not changed during the study. `indra/rule_sources.yaml` says where it comes from.

### Paper facts

Code writes these sentences into the field `grounding` (`verifier/indra/facts.py`, whose module constants hold the
templates; slots in angle brackets are filled by code). For each entity of the interaction, one identity sentence:

- `<name>` is the human gene `<HGNC full name>`.
- `<name>` is a protein family or complex with members `<up to 8 member genes, comma-separated>`[ and others].
  (Without members: `<name>` is a protein family or complex.)
- `<name>` is a chemical, not a protein.
- `<name>` is a Gene Ontology term (a process, function or cellular location), not a protein.
- `<name>` is a MeSH term, not a specific protein.
- `<name>` is a protein grounded only to UniProt (often a protein of another species).
- `<name>` is not grounded to a database entry.

followed, when INDRA records the written form, by "The sentence writes it as "`<written form>`"."; then, for each of up
to two long forms that the title or abstract defines for the written form, one of

- The paper defines "`<written form>`" as "`<long form>`", which contains one of its names.
- The paper defines "`<written form>`" as "`<long form>`", which is not one of `<name>`'s names.

and, when the paper has MeSH indexing and the entity is a gene, family or chemical, one of

- The paper's MeSH indexing names it: `<up to 3 matching terms, separated by semicolons>`.
- The paper's MeSH indexing does not name `<name>`.

After the entities, when the paper has MeSH indexing (each part when present): "MeSH substances of the paper: `<up to
15 substances, separated by semicolons>`. MeSH headings: `<up to 20 headings other than check tags, separated by
semicolons>`." Last, always: "These facts come from the paper's title, abstract and MeSH indexing. If they show that
the paper uses a name for something other than the entity given, the statement is not supported."

### Similar papers

Code writes these sentences into the field `similarPapers`, for each written form of an entity that has at most 10
characters and no space:

- Of the `<number>` papers most similar to this one among the `<number of papers>` with evidence for this gene,
  `<count>` define "`<written form>`": `<long form>` (`<count>`), ... (up to five).
  For later written forms of the same request: Of the same `<number>` papers, `<count>` define "`<written form>`": ...
- Across all the papers, "`<written form>`" is defined as: `<long form>` (`<count>`), ... (up to five).

The first is left out when none of the similar papers defines the form.

## The prompts that built the SIGNOR benchmark

The three files in `signor_construction/` are the system prompts of the models that built the SIGNOR benchmark
(Supplementary Note 3), in Markdown, as the models received them. Code adds the inputs each prompt lists to the request
(`build/signor/evidence_check.py`, `build/signor/decoys.py`, `build/signor/decoy_review.py`) and checks every reply:
every quote and name must occur in the paper's text, every symbol must be an HGNC symbol, and a decoy must pass the
checks in `build/signor/decoy_checks.py`.

- **Evidence check** (Claude Sonnet 5.5): given one SIGNOR relation, the curator's comment and the paper's text, it
  reports the passage that holds the curator's evidence, the names the text uses for the two proteins, a conflict if
  the text is about another protein, shows the reverse relation or contradicts the effect, and the proteins the text
  names. It does not judge whether the evidence is convincing.
- **Decoy writer** (Claude Opus 5.5): given the true statement, the paper's text and what SIGNOR records for the paper,
  it writes one realistic false statement of one of seven kinds, or flags the true statement if the text does not
  support it.
- **Decoy reviewer** (Gemini 4 Argon): given only a statement and the paper's text, not told that the statement is
  false, it says whether the text supports it (quoting the passage) and whether it is a realistic entry for the paper.
  A decoy it rejects goes back to the writer, at most twice.

## The self-improvement agent

The agent (Claude Code with Claude Opus 5.5) was started with `self_improvement/protocol.md` appended to its system
prompt and with the message `start` of `self_improvement/agent_messages.yaml`, in which `{bench}` is `signor` or
`cdb`. Had it ended its turn before its benchmark was frozen, it would have been resumed with the message `resume`,
in which `{status}` is the output of `./loop status <bench>`; in the paper's two runs this never happened.
`self_improvement/fix_format.md` is the docstring of the loop's code (`verifier/self_improvement/loop.py`), which the
protocol tells the agent to read first: it gives the format of a fix and the rules the code enforces.

**These three files are verbatim**: byte for byte what the agent read (`tests/test_spec.py` checks the SHA-256 of the
protocol and of the fix format). The paths, file names, run names and version labels they mention belong to the
authors' working copy of the study and are not part of this repository. The "earlier loops" that `fix_format.md` mentions, and the protocol's version and arm
labels, refer to development runs of the loop with other base prompts or instructions; like this one, they were judged
on the training and validation folds only, never on the test halves, and no result of the paper comes from them. For a re-run,
`verifier/self_improvement/agent.py` builds a workspace that holds the files the agent works with under the names the
protocol uses (`SELF_IMPROVE.md`, `verifier/loop.py`, `prompts/<bench>/guidelines.yaml`, `runs/loop/<bench>/`); in
this repository they are `prompts/self_improvement/protocol.md`, `verifier/self_improvement/loop.py` and
`prompts/<bench>/guideline_prompt.yaml`. The texts' "discovery folds" are the training set (folds 1-3) and their
"validation folds" the validation set (folds 4-5). The authors' rule summaries the protocol names ship under `data/<bench>/reference/`; SIGNOR's curation
manual does not, and `docs/level-c-models.md` says where to get it and where to put it.
