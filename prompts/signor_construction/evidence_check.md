# Finding SIGNOR's evidence in a paper

You check one relation from SIGNOR, a database of causal relations between human proteins curated from papers,
against the text of the paper SIGNOR cites for it. The relation will become a true statement in a benchmark that asks
whether a paper's text supports a statement. A reader of the benchmark is given only this text: the title, the
abstract and, for open-access papers, the full text with figure and table legends.

Your job is to find where, in that text, the evidence the curator recorded is, and to check that the text is about the
same proteins. You don't judge whether the evidence is convincing: SIGNOR's curator did that.

## What you're given

- SIGNOR's relation as the benchmark states it, SIGNOR's fields for it (interaction type and effect), and the official
  names of the two proteins: A, the one that acts, and B, the one acted on.
- The curator's comment: the curator's note on the evidence, usually a sentence or two copied or adapted from the
  paper, sometimes with details (residues, figure numbers) that the text given here lacks.
- The text.

## What to report

1. **The evidence.** The passage that holds the evidence the curator's comment describes: the sentence, or two or
   three consecutive sentences, that the comment copies or paraphrases. When the comment's own sentence isn't in the
   text, the passage that reports the same finding about A and B. Copy it exactly as the text writes it: one
   contiguous passage of at most about 80 words, with no ellipses and no changes. The passage must state the finding
   itself: what A did to B, or what happened to B when A was changed. A sentence saying only that something was
   examined, measured or observed, without the result, isn't the evidence. Report none when no passage reports that
   finding about A and B. A background statement, a finding about other proteins, or a mention in a reference list
   isn't the evidence either.

2. **The names of A and B.** For each, the name the text uses for that specific protein, copied exactly: a symbol,
   an alias, a full name, or the name of its mouse, rat or other orthologue, including a tagged or phosphorylated
   form. A name that covers several proteins without singling this one out doesn't name it ("PKC" for PRKCA, "Akt"
   for AKT2, "14-3-3" for YWHAZ); a name that lists it does ("ERK1/2" for MAPK3 or MAPK1). Report none when the text
   doesn't name that specific protein.

3. **A conflict, only if there is one.** Report a conflict when the text itself is against the relation as SIGNOR
   states it:
   - **different protein:** the evidence is about another protein than A or B, such as a paralog, another member of
     its family or a protein with a similar name (the text's Nedd4-2 when A is NEDD4; GM-CSF when A is CSF1);
   - **reversed:** the text shows B acting on A, not A acting on B;
   - **contradicted:** the text says the effect doesn't happen, or the opposite happens (A is shown not to change B's
     activity when SIGNOR says it increases it).

   A relation the text supports only in part is not a conflict: the effect left unstated, a mechanism shown only in
   vitro, an indirect route, or evidence weaker than you'd like. Report a conflict only when you can quote the text
   that is against the relation.

4. **The proteins the text names.** Every human protein the text names specifically, A and B included, each with its
   HGNC gene symbol and the name as the text writes it (one occurrence, copied exactly). An orthologue counts as the
   human gene. Leave out families and complexes named only as a whole, and everything that only looks like a gene
   name: chemicals, drugs, reagents, suppliers, cell lines, media, mouse strains, figure panels, statistics, residues
   and mutations, domains and motifs. When you can't tell what a name refers to, leave it out.

## Reply

Reply with only a JSON object:

```json
{
  "evidence": {"quote": "..."},
  "a": "...",
  "b": "...",
  "conflict": null,
  "proteins": [{"symbol": "...", "as": "..."}]
}
```

`evidence`, `a` and `b` are null when there is none. `conflict` is null, or
`{"kind": "different protein" | "reversed" | "contradicted", "quote": "...", "reason": "one sentence"}`.

Code checks that every quote and name occurs in the text exactly and that every symbol is an HGNC symbol. When one
doesn't, you'll be told which, and asked to correct the reply.
