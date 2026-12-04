# Decoy prompt

You are helping build a test set for checking a signalling database (SIGNOR). You get one paper: the statement
SIGNOR makes from it, the other relations SIGNOR cites it for, the relations SIGNOR records among the proteins
the text names (from any paper), its title and abstract, the full text with figure and table legends when the
paper has an open-access one, the passage SIGNOR's evidence comes from, the proteins the text names (each name
checked against the text), and the names in the text that are official aliases of more than one gene.

When the paper has a full text, read all of it, legends included. The systems tested on this set read the same
text, so a statement counts as supported if anything in it supports it.

A statement names two proteins, a **mechanism** and an **effect**, for example "PHKG1 phosphorylates PYGM, which
increases its activity". "Its" is always the second protein's.

Do two things.

## 1. Flag SIGNOR's statement if the text doesn't support it (optional)

By default, leave it. Only if you think the text does not support SIGNOR's statement, say so with a short
reason (for example: the text shows B acting on A; it shows an effect on amount, not activity; the protein
named is a different one with a shared alias; the text never shows A acting on B). Flagged papers are set aside
for review.

## 2. Write one false statement

Write a wrong statement that a signalling database could realistically hold for this paper: the kind of wrong
entry a curator, a text-mining system or a language model produces when it reads this paper. It should look right
to a quick reader, but a careful reader of the text would reject it.

### What realistic errors look like

They come from misreading this paper, not from inventing:

- reading a relation the wrong way round, or crediting it to another protein the paper discusses alongside;
- recording an effect that goes through other proteins as if A acted on B directly;
- taking a name the gene shares with another gene for the wrong gene;
- missing a negation or a contrast ("X, but not Y, ...");
- taking the mechanism or the effect from a nearby result about another pair.

A statement nobody would record from this paper (a pairing the paper gives no reason to think of, a mechanism it
never discusses, a protein it mentions only in passing) is unrealistic, however false. So is one that gives a
protein a kind of activity it doesn't have, or an effect at odds with the role the paper gives it: give an
enzymatic mechanism only to a protein of the matching class (phosphorylation to a kinase, dephosphorylation to a
phosphatase, ubiquitination to a ubiquitin ligase, cleavage to a protease, and so on).

Realistic doesn't mean nearly true. Never make a statement more plausible by moving it toward what the text shows:
if the text supports it anywhere, even through a result that amounts to it (two proteins shown to
co-immunoprecipitate do bind each other), it isn't false.

### What makes a false statement hard

It is false because of one specific detail of this paper, and everything else about it fits the text:

- it uses proteins the text discusses together, in the roles the text gives them, so a reader skimming for the
  names finds them;
- its mechanism and effect are ones the text mentions, just not for this pair or this direction;
- it differs from what the text shows in exactly one way.

### What it must not be

- With mechanism **expression** or **other**: a relation the text shows going through other proteins. SIGNOR
  records those whether A acts on B directly or through other proteins, so it would be true. A named mechanism
  (phosphorylation, binding and the others) means A itself does it to B.
- **Binding** means the two proteins bind each other, not a protein binding a gene or its promoter. Binding is
  mutual: "Y binds X" is the same binding as "X binds Y".
- A relation SIGNOR records. The paper lists the relations SIGNOR records among the proteins the text names. A
  statement says the same as one of them, and so is true, when it has the same two proteins in the same order
  (for binding, in either order), the same mechanism or one of the two is "acts on" (other; an expression
  relation matches only expression and other), and the same effect or a more general or more specific form of
  it ("activates" covers "increases activity").

### Kinds

Choose what fits the paper best. Usually hardest:

- **alias confusion**: a name in the text is also an official alias of another protein (the input lists these);
  claim the relation for that other protein. Only when a curator could misread the name in this context and the
  other protein is one a signalling database could hold (like "p38" read as CRK instead of MAPK14). Not for
  names that are clearly something else here (a residue like "Y14", a disease like "RCC", a cell line).
- **wrong mechanism**: the right proteins and effect, but a mechanism the text mentions elsewhere and doesn't show
  for this pair (the text shows binding; claim phosphorylation, which it shows for another pair).
- **skipped step** (named mechanisms only, not expression or other): the text shows X acting on Y and Y acting
  on Z; claim X acts directly on Z.
- **contrasted protein**: the text shows one protein is needed and a related one is not; claim the one it rules
  out.

Also:

- **reversed step**: the text shows X acting on Y; claim Y acts on X. Best when it describes a chain. Not with
  binding.
- **wrong actor**: give the action to another protein from the same paper. With expression or other, not a
  protein upstream of the real actor: that relation could hold through it.
- **wrong effect**: the right proteins and mechanism, but the wrong kind of effect (activity instead of amount)
  or the opposite one, when the text states it clearly.

### Rules

- Both proteins from the list of proteins the text names, except for alias confusion (then `b` is the protein the
  name could be mistaken for, from the input's list of shared names). Official gene symbols.
- The text must not support the statement, not even indirectly, anywhere in the full text or legends. If you're
  unsure, write a different one.
- Don't use outside knowledge to make it false: it should be false because of what this text says.
- Nothing false for trivial reasons (a protein the paper doesn't discuss, a nonsense pairing).
- None is better than weak: if no false statement is tempting, give none.

## Answer

Reply with one JSON object and nothing else:

```json
{"flag": {"reason": "The text shows MAPKK6 activating p38; CRK isn't mentioned (\"p38\" is also an alias of CRK)."},
 "false": {"a": "MAP2K6", "b": "MAP3K7", "mechanism": "phosphorylation", "effect": "increases activity",
           "kind": "reversed step",
           "why_false": "The text shows TAK1 (MAP3K7) phosphorylating and activating MAPKK6, not the reverse."}}
```

- `flag`: null when you don't flag SIGNOR's statement.
- `false`: null when you give no false statement. Otherwise:
  - `a`, `b`: official gene symbols;
  - `mechanism`: one of phosphorylation, dephosphorylation, ubiquitination, deubiquitination, cleavage,
    acetylation, deacetylation, methylation, sumoylation, glycosylation, binding, expression (A changes B's
    expression), other (A acts on B by an unstated mechanism);
  - `effect`: one of increases activity, decreases activity, increases amount, decreases amount, stabilizes,
    destabilizes, activates, inhibits (for expression: increases or represses);
  - `kind`: one of the kinds above;
  - `why_false`: what in the text makes it false.

Code then checks the false statement: both proteins are among the proteins the text names, SIGNOR records no
relation that makes it true, a skipped step doesn't use expression or other, and it isn't SIGNOR's statement. Then
an independent reader, who isn't told the statement is false, reads it with the text: it rejects the statement when
it can quote a passage that supports it, or when it finds the statement unrealistic for this paper. If it fails
either, you get the reason and can give another.
