# connectomeDB curation rules: the published sources

connectomeDB publishes no curation manual. These are the passages from its papers, its online Methods page
(§5), and the curators' rejection vocabulary from its supplementary table, that say what a ligand–receptor pair
must be and what evidence a paper must give. Collected 2026-11-02 from Europe PMC full texts. Quotes are verbatim; the
papers are cited below. Nothing here comes from individual statements in our benchmark.

## 1. connectomeDB2025 (Liu et al., NAR 2025, doi:10.1093/nar/gkaf1108, PMC12807709)

**What is modelled**
- "an open-access database of peptide-based ligand–receptor pairs comprising 3579 vertebrate interactions
  supported by primary experimental evidence"
- "connectomeDB models all ligand–receptor pairs as simplex directional interactions."
- "In the case of bidirectional signalling, where signals are triggered in both cells, the pair is modelled
  as two directional interactions."
- "For heteromeric receptors and ligands, connectomeDB splits complexes into simplex pairs." Example: "for a
  heteromeric ligand, TNFSF13:TNFSF13B binding to TNFRSF17 is split into TNFSF13–TNFRSF17 and
  TNFSF13B–TNFRSF17."
- "The current version of connectomeDB does not model signalling via non-peptide ligands"
- Background definition: "ligand–receptor interactions, in which a ligand produced by one cell binds to a
  receptor on another, triggering intracellular signalling cascades"
- Example of a wrong ligand: other databases "incorrectly include FGF11–FGF14; these are intracellular
  proteins not involved in cell–cell signalling."

**Evidence**
- "To be included in connectomeDB2025, each pair requires primary experimental evidence in a research
  article or preprint"
- "references were screened to exclude review articles, and only those citing original experimental
  evidence were retained."
- Each triplet is "an assertion that a specific publication provides primary evidence for a given
  ligand–receptor pair"
- Rejected pairs "originated from review articles, UniProt, pathway annotations, or high-throughput
  protein–protein interaction datasets. In most cases, tracing these references back to the original
  sources failed to uncover direct experimental evidence."
- "Expansion of ligand–receptor catalogues using high-throughput protein–protein interaction data without
  direct experimental validation should be approached with caution."
- The literature-search prompt the curators used: "Give me the literatures with primary evidence that
  {ligand} and {receptor} directly bind to or interact with each other as a ligand-receptor pair." with
  "Exclude reviews, uniprot, wiki, genecards, PIPS, iuphar as evidence sources."

**Species**
- "the curator recorded the species of origin for both ligand and receptor, retaining only those derived
  from vertebrate species."
- "The current build is anchored to 3550 human ortholog pairs and 29 mouse-specific pairs not conserved in
  humans"; "Each row includes the mapped human gene pair and orthologs across 13 additional species".
- "1199 pairs were supported by cross-species experiments, where the ligand and receptor were derived from
  different organisms (e.g. porcine RLN2 binding to human RXFP1)."

**Process**
- "All newly identified literature was independently reviewed by a second curator, and only those pairs
  for which both curators agreed on the evidence were included"
- Rejection reasons: "The majority of rejected pairs had no identifiable primary literature support." "The
  second most common reason for rejection was that the interaction did not represent a true
  ligand–receptor relationship. Other reasons included incorrect gene symbols and, rarely, retracted
  publications."

## 2. Rejection vocabulary (connectomeDB2025 Supplementary Table 1)

Each rejected pair has a `Rejection_reason` and a `Curator comments` entry. Unique (pair, comment)
combinations across the table's database sheets:

| Rejection_reason | Curator comment | Pairs |
|---|---|---:|
| No primary literature support | No primary evidence | 2929 |
| No primary literature support | High throughput | 154 |
| No primary literature support | Old paper without gene symbol | 18 |
| No primary literature support | Wrong direction | 15 |
| No primary literature support | Retracted article | 8 |
| No primary literature support | Wrong gene symbol | 4 |
| No primary literature support | Negligible binding | 1 |
| No primary literature support | Interaction not tested | 1 |
| No primary literature support | Interaction was challenged by a later paper | 1 |
| No primary literature support | Non-conserved sheep gene ligand binding to rat receptor | 1 |
| Not a ligand-receptor pair | Intracellular interaction | 289 |
| Not a ligand-receptor pair | Not a ligand-receptor pair | 191 |
| Not a ligand-receptor pair | In-cis interaction | 64 |
| Not a ligand-receptor pair | Not a protein-protein interaction | 25 |

The table also marks each article `Review: Yes/No`; reviews do not count as support.

## 3. connectomeDB2020 (Hou et al., Nat Commun 2020, NATMI, PMC7538930)

- "connectomeDB2020, an updated set of 2293 ligand–receptor pairs with primary literature support"
- "Heteromeric complexes were excluded" (2020 build).
- Pairs whose cited PubMed ID "was incorrect and did not support the interaction" were removed.

## 4. connectomeDB 2015 (Ramilowski et al., Nat Commun 2015, PMC4525178)

- "Cell-to-cell communication relies upon interactions between secreted ligands and cell surface receptors."
- Curation "excluded 135 pairs, as the partners were not a genuine ligand or receptor".
- Pairs with "primary literature support" were the reference set; pairs from high-throughput PPI data
  between secreted and plasma-membrane proteins were only "putative".

## 5. connectomeDB online Methods page (connectomedb.org)

Source: `docs/methods.qmd` in GitHub bioinfo-YCU/ConnectomeDB, commit `9e09cb9fa9f3` (2026-03-16), read
2026-11-04. The paper says "curation logs" are in this repository; none were found there.

- "ConnectomeDB models ligand–receptor interactions involving peptide ligands (non-peptide ligands are
  excluded). All ligand–receptor pairs are treated as simplex interactions with a direction from a
  ligand-expressing cell to a receptor-expressing cell."
- Heteromers, second example: "IFNB1 which binds to the IFNAR1:IFNAR2 complex, is modelled as two separate
  pairs IFNB1–IFNAR1 and IFNB1–IFNAR2."
- Why reviews are excluded: "literature reviews are excluded, as they often overgeneralize (e.g. “Eph
  receptors interact with ephrins”) without specifying direct evidence for individual pairs."
- Process: "For entries from existing databases with a PubMed ID, a single curator manually assessed the
  cited article. If it contained primary evidence for the interaction, the triplet was retained"; for
  interactions lacking primary evidence, "two independent curators conducted manual literature searches",
  with "a third expert curator" as tie-breaker.
- Localization: "The vast majority of ligand–receptor pairs involve ligands that are secreted or located on
  the plasma membrane of the sending cell, interacting with a receptor on the plasma membrane of the
  receiving cell." Named exceptions: "The PENK–OGFR pair involves interaction of an endogenous opioid peptide
  (OGF processed from PENK) that binds to OGFR, which is localized to the nuclear membrane." "The S100A1–TLR4
  pair involves interaction of S100A1, which is normally intracellular but released via non-canonical means
  upon cellular stress or damage."

Not used as prompt rules (prompt review, 2026-11-04): the review sentence explains the exclusion that C3
already states; the two localization exceptions are single pairs (PENK–OGFR is the only one at odds with C8).
