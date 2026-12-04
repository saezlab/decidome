"""The verifier applied to INDRA's text-mined interactions (Methods, "Text-mined interactions").

For a gene, INDRA lists the mechanistic interactions it takes part in (INDRA's statements) and the sentences that
machine readers extracted each from. The decision model is asked INDRA's curation question about each interaction and
one of its sentences, told what code finds in the sentence's paper about each named entity (paper facts) and how the
paper's most similar papers define the abbreviations involved (similar papers).

  genes.py   the genes studied (PLN and ten sampled genes), where their files are, which sentences are checked
  facts.py   paper facts and similar papers, computed by code from names, abbreviation definitions and MeSH indexing
  verify.py  the request for each sentence, and the run over a gene's sentences
"""
