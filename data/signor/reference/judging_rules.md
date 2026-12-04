# Judging a SIGNOR record against its paper

The parts of SIGNOR's curation manual ([curation_manual.md](curation_manual.md), July 2021) that say
what a record claims, and so what the paper must show for the record to be correct. Instructions for
filling in the spreadsheet (column names, ID formats, database names, BRENDA codes, how to create new
entities) are left out.

Lines marked **Judging:** are our reading of the rule, not the manual's words.

## 1. What a record claims

A record says that a **regulator** (A) acts on a **target** (B), in that direction.

- A is the entity doing the regulating. B is the entity being regulated.
- **Judging:** the record is wrong if the paper only shows B acting on A.

## 2. Which proteins are meant

- **Animal results count as human.** An interaction found in an animal model is always recorded as
  the human orthologue.
  **Judging:** a mouse or rat paper can support a record about human proteins. That is not an error.
- **Transcription targets are recorded as the protein.** "P53 binds the MDM2 promoter and activates
  MDM2" is recorded as TP53 up-regulates MDM2 (the protein).
  **Judging:** a record about protein B can rest on evidence about B's gene or mRNA.
- **Family vs. member.** If the paper names only a family ("akt increased ESR1 activity"), the record
  must use the family. If it names a member ("akt2 …"), the record must use that protein. If all
  members are shown to act, the family is also recorded.
  **Judging:** a record that names a specific member when the paper only names the family is wrong
  under SIGNOR's rules.
- **Complex vs. subunit.** If the paper names only a complex ("mTORC1 increased ESR1 activity"), the
  record must use the complex. If it names a subunit ("mTOR …"), the record must use that protein.
  If the subunit acts as part of the complex, the record names the subunit and notes the complex
  separately.
  **Judging:** as with families, a subunit record needs the paper to name that subunit.
- **Isoforms and processed chains** have their own IDs (`P12345_P12345-2`, `…-PRO_…`).
  **Judging:** a record about the canonical protein should not rest on evidence for a specific isoform
  or chain. (The manual gives only the ID format.)

## 3. Effect: the sign and what is changed

Each record has a sign (up or down). It may also say whether A changes B's **activity** or its
**amount**, and how the amount changes.

| Effect | Meaning |
|---|---|
| up-regulates | Positive. The paper gives no further detail. |
| up-regulates activity | A increases B's activity. |
| up-regulates quantity | A increases B's amount. How is not stated. |
| up-regulates quantity by expression | A increases B's transcription or translation. |
| up-regulates quantity by stabilization | A protects B from degradation. |
| down-regulates | Negative. The paper gives no further detail. |
| down-regulates activity | A decreases B's activity. |
| down-regulates quantity | A decreases B's amount. How is not stated. |
| down-regulates quantity by repression | A represses B's transcription or translation. |
| down-regulates quantity by destabilization | A causes B's degradation. |
| form complex | A is a subunit of complex B (B is a complex entity). |

**Judging:**

- The sign must match the paper.
- Activity and amount are different claims. A paper that shows A raising B's protein level does not
  support "up-regulates activity", and the reverse also holds.
- The plain terms ("up-regulates", "down-regulates quantity") are for papers that give no further
  detail. They are not wrong just because they say less.

## 4. Mechanism and "direct"

The mechanism says how A acts on B. It decides whether the record counts as direct.

| Mechanism | Direct |
|---|---|
| catalytic activity | yes |
| modifications and enzyme reactions (see below) | yes |
| chemical inhibition / chemical activation | yes |
| GTPase-activating protein, guanine nucleotide exchange factor | yes |
| binding | yes |
| relocalization (including transport and recruitment) | yes |
| transcriptional regulation | yes only if A is shown to bind B's promoter or DNA; otherwise no |
| post-transcriptional regulation, translation regulation | no |
| none given | no (only allowed for indirect records) |

Modifications and enzyme reactions: phosphorylation, dephosphorylation, ubiquitination,
deubiquitination, acetylation, deacetylation, methylation, trimethylation, demethylation,
sumoylation, desumoylation, neddylation, glycosylation, hydroxylation, lipidation, palmitoylation,
farnesylation, S-nitrosylation, tyrosination, oxidation, cleavage, destabilization, oxidoreductase
activity, small-molecule catalysis.

**Direct** means A acts immediately upstream of B, with no intermediate step that can be inferred
from the sentence or the evidence. **Indirect** means intermediate steps are implied.

**Judging:**

- A direct record needs evidence that A itself does the reported thing to B, e.g. that A
  phosphorylates B, not just that A's activity leads to B being phosphorylated.
- If the paper implies a step in between, the record should be indirect.
- A direct transcription record needs evidence that A binds B's promoter. Without it, the record
  should be indirect.
- Our export uses different mechanism names (e.g. "phosphorylation reaction", "physical
  association", "functional association"). We have not checked how they map onto the manual's names.

## 5. Modified residue

- If the paper identifies the residue, the record gives it (e.g. `Ser2093`), numbered against the
  human UniProt sequence. Numbering can differ in non-human experiments.
- Each residue is its own record. A paper showing GSK3B phosphorylates NOTCH2 at four sites gives
  four records.
- A separate field can say that A or B must already carry a modification for the interaction to
  happen (e.g. `Phosphorylation:Ser443`).

**Judging:** a residue record needs the paper to show that residue. A non-human residue number that
was not converted to human numbering is an error.

## 6. Organism, cells, tissue

Recommended, not required. In-vitro results use organism ID −1.
**Judging:** these fields rarely decide whether a record is correct. An in-vitro result can still
support a direct record.

## 7. Evidence

Each record has a PMID and a sentence from that paper containing all or most of what the record
says.

| Rank | Evidence | Manual's view |
|---|---|---|
| 1 | Experiments showing the effect of A on B | Highly encouraged |
| 2 | A review discussing the effect of A on B | Acceptable |
| 3 | A passing mention with no further discussion (e.g. "we treated cells with AKT inhibitor X") | Highly discouraged |

The minimum is that the paper discusses the interaction.

**Judging:**

- The record should be supported by the paper behind its PMID. Supporting knowledge from elsewhere
  does not count.
- A review is enough under SIGNOR's rules, so "this is a review" is not an error by itself.
- A record that rests only on a passing mention is weak evidence but does not break the rules.

## Errors in the manual

- In the TP53 → MDM2 example, the two UniProt IDs are swapped: Q00987 is MDM2 and P04637 is TP53.
- The heading "Modulator and Target COMPLEX" appears twice. The second one is about the modification
  fields (section 5 above), and its example ("EGFR phosphorylates GRB2 when") is cut off.
- The manual says "SIGNOR 2.0" throughout, so some terms may have changed since.
