"""SIGNOR's causal export: its relations between two human proteins (Supplementary Note sn:signor, "Curated relations").

The export is SIGNOR's causal table in MITAB format (`signor_causalTab.txt`, gzipped or plain), downloaded from
SIGNOR on 4 November 2026 for the paper; it is not shipped (data/signor/SOURCE.md: where to get it, SHA-256 of the
file the paper used). A record is kept when both interactors are human proteins with a gene name, the two differ, and
the causal statement up- or down-regulates; each record carries its SIGNOR id, the two gene symbols and UniProt
accessions, the sign, the causal statement (`effect`), the mechanism, the PubMed id, the curator's comment (the
sentence recorded as evidence) and the interaction type.

A relation is usable for the benchmark (`usable`) when it is not marked indirect and has a PubMed id and a curator
comment: 25,014 relations from 10,885 papers in the paper's export.

What can make a rebuild differ: SIGNOR adds, corrects and removes relations; an export downloaded on another day gives
other candidates, and its SHA-256 differs from the one in data/signor/SOURCE.md.
"""

import csv
import gzip
import re
import sys
from pathlib import Path

from build.signor import export_path


def open_export(path=None):
    path = Path(path or export_path())
    if not path.exists():
        raise SystemExit(f"SIGNOR's causal export is not at {path}: download it (data/signor/SOURCE.md) and set "
                         "SIGNOR_EXPORT or put it there")
    return gzip.open(path, "rt", encoding="utf-8-sig") if path.suffix == ".gz" else open(path, encoding="utf-8-sig")


def label_of(field):
    return re.sub(r'^.*\((.*)\)$', r"\1", field)


def gene_name(aliases):
    m = re.search(r"uniprotkb:([^|(]+)\(gene name\)", aliases)
    return m.group(1) if m else None


def _rows(path):
    csv.field_size_limit(sys.maxsize)
    rows = list(csv.reader(open_export(path), delimiter="\t"))
    col = {h.lstrip("#").strip(): i for i, h in enumerate(rows[0])}
    return rows[1:], lambda r, name: r[col[name]] if col[name] < len(r) else ""


def protein_records(path=None):
    """The export's records between two different human proteins with gene names whose causal statement up- or
    down-regulates."""
    rows, get = _rows(path)
    out = []
    for r in rows:
        if label_of(get(r, "Type(s) interactor A")) != "protein" or label_of(get(r, "Type(s) interactor B")) != "protein":
            continue
        if not get(r, "Taxid interactor A").startswith("taxid:9606") or not get(r, "Taxid interactor B").startswith("taxid:9606"):
            continue
        statement = label_of(get(r, "Causal statement"))
        sign = 1 if statement.startswith("up-regulates") else -1 if statement.startswith("down-regulates") else 0
        a, b = gene_name(get(r, "Alias(es) interactor A")), gene_name(get(r, "Alias(es) interactor B"))
        if not (a and b) or a == b or sign == 0:
            continue
        out.append({"signor_id": get(r, "Interaction identifier(s)").replace("SIGNOR:", ""),
                    "a": a, "b": b, "a_acc": get(r, "ID(s) interactor A").replace("uniprotkb:", ""),
                    "b_acc": get(r, "ID(s) interactor B").replace("uniprotkb:", ""), "sign": sign, "effect": statement,
                    "mechanism": label_of(get(r, "Causal Regulatory Mechanism")),
                    "pmid": get(r, "Publication Identifier(s)").replace("pubmed:", "")})
    return out


def signor_records(path=None):
    """protein_records() plus each record's curator comment (`comment`) and interaction type (`type`)."""
    rows, get = _rows(path)
    meta = {}
    for r in rows:
        m = re.search(r'comment:"(.*?)"(\||$)', get(r, "Interaction annotation(s)"))
        meta[get(r, "Interaction identifier(s)").replace("SIGNOR:", "")] = {
            "comment": m.group(1) if m else "", "type": label_of(get(r, "Interaction type(s)"))}
    return [{**r, **meta.get(r["signor_id"], {"comment": "", "type": ""})} for r in protein_records(path)]


def usable(records):
    """The relations the benchmark can use: not marked indirect, with a PubMed id and a curator comment."""
    return [r for r in records if r["mechanism"] != "indirect causal regulation" and r["pmid"] and r["comment"]]
