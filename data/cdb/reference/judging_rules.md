# Judging a connectomeDB pair against its paper

connectomeDB publishes no curation manual. These are the rules its papers and its curators' rejection
vocabulary state or imply about what a ligand–receptor pair is and what a paper must show, compressed from
[sources.md](sources.md). Section numbers in brackets point to sources.md (§1 connectomeDB2025, §2 its
Supplementary Table 1 rejection vocabulary, §3 connectomeDB2020, §4 connectomeDB 2015).

Each rule is marked **stated** (said in the papers' text) or **inferred** (from a rejection category or
curator comment in §2, or from an example). Lines marked **Judging:** are our reading, not the sources' words.

## 1. What a pair claims

A pair says that a **ligand** (A) binds a **receptor** (B), in that direction.

- **Stated.** "connectomeDB models all ligand–receptor pairs as simplex directional interactions." [§1]
- **Inferred.** "Wrong direction" is a curator comment on rejected pairs (15 pairs). [§2]
  **Judging:** the pair is wrong if the paper only shows B acting as the ligand for A.
- **Stated.** "In the case of bidirectional signalling, where signals are triggered in both cells, the pair
  is modelled as two directional interactions." [§1]
  **Judging:** if the paper shows signalling in both directions, it supports the pair in either direction.

## 2. What counts as a ligand–receptor pair

- **Stated (background description in the 2025 paper, not a stated curation criterion).** A
  ligand–receptor interaction is one "in which a ligand produced by one cell binds to a receptor on another,
  triggering intracellular signalling cascades". [§1]
  The 2015 paper: "interactions between secreted ligands and cell surface receptors". [§4]
  **Judging:** this describes what kind of proteins a pair must be. The paper need not show the signalling
  itself: the curators' own criterion asks for evidence that the two "directly bind to or interact with each
  other" (§1, section 4 below), and no rejection category says "signalling not shown"; the "Not a
  ligand-receptor pair" comments are all about what the proteins are (intracellular, in cis, not a
  protein–protein interaction). See open_questions.md Q-C2.
  **Judging:** the 2015 word "secreted" is not used: the 2025 sources do not require secretion, and
  bidirectional signalling "in both cells" (§1) implies membrane-bound ligands (our inference; Q-C3).
- **Stated.** "The second most common reason for rejection was that the interaction did not represent a true
  ligand–receptor relationship." [§1] 2015: pairs were excluded "as the partners were not a genuine ligand
  or receptor". [§4]
- **Inferred.** "Intracellular interaction" (289 pairs) is a rejection comment under "Not a ligand-receptor
  pair". [§2] The 2025 paper gives an example: FGF11–FGF14 "are intracellular proteins not involved in
  cell–cell signalling". [§1]
  **Judging:** an interaction that takes place inside a cell does not support the pair. We read the word
  "extracellularly" in our statements as excluding this.
- **Inferred.** "In-cis interaction" (64 pairs) is a rejection comment under "Not a ligand-receptor
  pair". [§2]
  **Judging:** binding between two proteins on the same cell does not support the pair. This agrees with
  the definition's "one cell … another".
- **Stated.** "The current version of connectomeDB does not model signalling via non-peptide ligands";
  the database holds "peptide-based ligand–receptor pairs". [§1]
- **Inferred.** "Not a protein-protein interaction" (25 pairs) is a rejection comment under "Not a
  ligand-receptor pair". [§2]
  **Judging:** both partners must be proteins that interact with each other; signalling through a
  non-peptide ligand does not support the pair.

## 3. Complexes

- **Stated (2025).** "For heteromeric receptors and ligands, connectomeDB splits complexes into simplex
  pairs", e.g. "TNFSF13:TNFSF13B binding to TNFRSF17 is split into TNFSF13–TNFRSF17 and
  TNFSF13B–TNFRSF17." [§1]
  **Judging (from the example):** evidence that a heteromeric ligand containing A binds B, or that A binds
  a heteromeric receptor containing B, supports the pair A–B.
- **Stated (2020).** "Heteromeric complexes were excluded" (2020 build). [§3]
  **Judging:** the two releases differ. We follow 2025, the current one (see open_questions.md).

## 4. Evidence

- **Stated.** "each pair requires primary experimental evidence in a research article or preprint". [§1]
  Each entry is "an assertion that a specific publication provides primary evidence for a given
  ligand–receptor pair". [§1]
  **Judging:** the paper behind the entry must itself give the experimental evidence; a mention of the pair
  that rests on other work does not count.
- **Stated.** "references were screened to exclude review articles, and only those citing original
  experimental evidence were retained." [§1] The table marks each article `Review: Yes/No` [§2] (sources.md
  adds, in its compiler's own words, that reviews do not count as support).
- **Stated.** The curators' literature-search prompt: "Give me the literatures with primary evidence that
  {ligand} and {receptor} directly bind to or interact with each other as a ligand-receptor pair." [§1]
  **Judging:** the evidence must show A and B binding or interacting directly with each other, not only
  that each takes part in the same pathway or effect.
- **Stated / inferred.** "Expansion of ligand–receptor catalogues using high-throughput protein–protein
  interaction data without direct experimental validation should be approached with caution." [§1]
  "High throughput" (154 pairs) is a rejection comment under "No primary literature support". [§2] 2015:
  high-throughput pairs were only "putative". [§4]
  **Judging:** a high-throughput screen alone, without direct validation of the pair, does not support it.
- **Inferred.** "Negligible binding" (1 pair) is a rejection comment. [§2]
  **Judging:** a paper that reports the binding as negligible does not support the pair. A single case;
  not used in the prompt (Q-C6).
- **Inferred.** "Interaction not tested" (1 pair) is a rejection comment. [§2]
  **Judging:** covered by the primary-evidence rule above.
- **Inferred.** "Retracted article" (8 pairs), "Interaction was challenged by a later paper" (1 pair). [§2]
  **Judging:** these depend on facts outside the paper and cannot be judged from its text.
- **Stated (2020).** Pairs whose cited PubMed ID "was incorrect and did not support the interaction" were
  removed. [§3]
  **Judging:** covered by the primary-evidence rule: the cited paper itself must support the pair.

## 5. Which proteins are meant

- **Stated.** "the curator recorded the species of origin for both ligand and receptor, retaining only
  those derived from vertebrate species." [§1] "1199 pairs were supported by cross-species experiments,
  where the ligand and receptor were derived from different organisms (e.g. porcine RLN2 binding to human
  RXFP1)." [§1]
  **Judging:** only evidence from vertebrate species counts; evidence from non-vertebrates does not.
  Cross-species experiments between vertebrates count. The build "is anchored to 3550 human ortholog
  pairs and 29 mouse-specific pairs not conserved in humans" [§1], so a pair named by human symbols can
  rest on evidence about the orthologues in any vertebrate. Our statements use human symbols (mouse
  symbols mapped to the human orthologue, 2026-11-02; see open_questions.md Q-C4).
- **Inferred.** "Non-conserved sheep gene ligand binding to rat receptor" (1 pair) is a rejection
  comment. [§2]
  **Judging:** cross-species evidence may not count when the gene is not conserved. A single case; not
  used in the prompt.
- **Stated / inferred.** Rejections for "incorrect gene symbols" [§1]; curator comments "Wrong gene
  symbol" (4 pairs) and "Old paper without gene symbol" (18 pairs). [§2]
  **Judging:** the paper must study proteins that can be identified as the genes A and B; a paper whose
  proteins cannot be tied to a gene does not support the pair.

## 6. Process (not used for judging)

- "All newly identified literature was independently reviewed by a second curator, and only those pairs
  for which both curators agreed on the evidence were included". [§1]
- The search excluded "reviews, uniprot, wiki, genecards, PIPS, iuphar as evidence sources". [§1] Only the
  review exclusion bears on a paper; the rest are databases, not papers.
