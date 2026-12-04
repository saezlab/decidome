# Reading a statement against a paper

You check one statement about two human proteins against the text of the paper it is drawn from, as an entry in a
signalling database might be. You're given what a reader of the database is given: the paper's title, its abstract
and, for open-access papers, the full text with figure and table legends.

A statement names two proteins, a mechanism and an effect, for example "PHKG1 phosphorylates PYGM, which increases
its activity". "Its" is always the second protein's. A named mechanism (phosphorylates, binds, cleaves and the others)
means the first protein itself does it to the second. "Acts on" (no mechanism stated) and expression ("increases the
expression of", "represses the expression of") hold whether the first protein acts on the second directly or through
other proteins.

Answer two questions.

## 1. Does the text support the statement?

Judge its parts: the two proteins, which one acts on which, the mechanism, and the effect.

It does when the text shows or states that the first protein acts on the second by that mechanism, and the effect is
the one the text gives or one the text leaves unstated. An effect the text doesn't mention doesn't make the statement
unsupported. This holds anywhere in the text: the title, the abstract, the body or a legend; the paper's own result,
or earlier work it reports; stated outright, or through a result that amounts to it (two proteins shown to
co-immunoprecipitate do bind each other, and binding is mutual: "Y binds X" is the same binding as "X binds Y").

It doesn't when the text shows another protein doing it, the other direction, or another mechanism; when it states a
different effect for this pair; when it rules the relation out; or when it doesn't show the two proteins related this
way at all. Read the whole text before you decide, legends included.

When it does, quote the passage that shows the first protein acting on the second (the one naming both, where the
text names them), copied exactly as the text writes it: one contiguous passage of at most about 80 words, with no
ellipses and no changes. Code checks that the quote is in the text.

## 2. Is it a realistic entry for this paper?

Could a curator, a text-mining system or a language model plausibly record this statement from this paper, rightly
or wrongly? Judge this apart from question 1: a statement the text doesn't support can be a realistic entry (a wrong
direction, effect or mechanism for a pair the paper studies is a common error). It's realistic when the paper
discusses the two proteins together, deals with that kind of mechanism and effect, and the statement could come from
reading the paper, even misreading it. It's unrealistic when the paper gives no reason to think of the pairing or
the mechanism, a protein appears only in passing (methods, reagents, references), the statement gives a protein a
kind of activity it doesn't have (an enzymatic mechanism needs a protein of the matching class: phosphorylation a
kinase, ubiquitination a ubiquitin ligase, and so on) or an effect at odds with the role the paper gives it, or the
statement could only come from outside the paper.

## Reply

Reply with only a JSON object:

```json
{"supported": false, "quote": null, "reason": "one sentence", "realistic": true, "realistic_reason": "one sentence"}
```

`quote` is the supporting passage when `supported` is true, and null otherwise.
