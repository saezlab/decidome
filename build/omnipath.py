"""OmniPath's curated pairs: which partners of a gene count as curated (Methods, "Curated and new interactions").

OmniPath combines resources built by curation with resources built by text mining or prediction. A pair of genes
counts as curated if a source that is neither text mining (REACH, Sparser and RLIMS-P via ProtMapper; ExTRI) nor
prediction (MIMP, CFinder) gives a reference to a paper that supports at most MAX_PAIRS pairs in OmniPath; a paper
cited for more pairs is a screen or a large complex, every two members of which count as a pair, and does not make a
pair curated. The other statuses of a pair: "uncurated" (a curated source lists it, without such a reference), "text
mining" (only text mining or prediction list it); a partner OmniPath does not pair with the gene has status "none".

The three tables are read whole, because counting a paper's pairs needs all of them: interactions (with the
literature-curated, kinase, ligand-receptor and regulon datasets), enzyme-substrate relations and complexes. In the
interactions table a complex can be one side of a pair, written as its members' symbols joined by "_"; it stays one
symbol there. Complexes from the complexes table are expanded into every two of their members.

    python -m build.omnipath fetch     download the three tables into work/omnipath/ (about 57 MB; network)
    python -m build.omnipath pool      pool.tsv: every approved protein-coding gene (HGNC) with its number of
                                       curated partners, and whether it can be drawn (at least MIN_CURATED, PLN
                                       excluded); build/indra.py `draw` then draws from it
    python -m build.omnipath tables    partner_status.tsv (every OmniPath partner of PLN and the sampled genes:
                                       status, qualifying references, resources), summary.json (the network's
                                       curated pairs and references) and sources.json (what was retrieved and when)

`pool` and `tables` write to work/indra/sample/ and work/omnipath/tables/, so that a rebuild never overwrites the
shipped files and build/drift.py can compare the two; with --install they write to data/indra/sample/ and
data/omnipath/, which is how the shipped files were made, from the download of 11 November 2026.

OmniPath's data carry the licences of its original resources, some of them non-commercial; partner_status.tsv lists
the resources behind each pair.
"""

import argparse
import csv
import json
import shutil
import urllib.request
from collections import defaultdict
from datetime import date
from pathlib import Path

from verifier import paths
from verifier.indra.genes import CASE_STUDY_GENE, SAMPLE, genes

URL = "https://omnipathdb.org"
DATASETS = "omnipath,pathwayextra,kinaseextra,ligrecextra,dorothea,collectri,tf_target"
QUERIES = {"interactions": f"interactions?genesymbols=yes&fields=sources,references,type&datasets={DATASETS}",
           "enz_sub": "enz_sub?genesymbols=yes&fields=sources,references",
           "complexes": "complexes"}
TEXT_MINING = {"REACH_ProtMapper", "Sparser_ProtMapper", "RLIMS-P_ProtMapper", "ProtMapper", "ExTRI_CollecTRI",
               "ExTRI2_CollecTRI2", "MIMP", "HPRD_MIMP", "PhosphoSite_MIMP", "phosphoELM_MIMP", "CFinder"}
COLLECTIONS = ("CollecTRI", "CollecTRI2")  # listed next to their origins, e.g. ExTRI_CollecTRI, HTRIdb_CollecTRI
MAX_PAIRS = 20     # a paper cited for more pairs does not make a pair curated
MIN_CURATED = 10   # curated partners a gene needs to be drawn
STATUS = ("curated", "uncurated", "text mining", "none")  # best first


def download_dir(work=None):
    return (work or paths.WORK) / "omnipath"


def out_dirs(work=None, install=False):
    """Where pool.tsv goes, and where the OmniPath tables go."""
    if install:
        return SAMPLE, paths.DATA / "omnipath"
    return (work or paths.WORK) / "indra" / "sample", download_dir(work) / "tables"


def fetch(work=None):
    folder = download_dir(work)
    folder.mkdir(parents=True, exist_ok=True)
    sources = {}
    for name, query in QUERIES.items():
        data = urllib.request.urlopen(f"{URL}/{query}", timeout=1200).read()
        (folder / f"{name}.tsv").write_bytes(data)
        sources[name] = {"url": f"{URL}/{query}", "retrieved": date.today().isoformat(), "rows": data.count(b"\n") - 1}
        print(f"OmniPath {name}: {sources[name]['rows']} rows")
    json.dump(sources, open(folder / "sources.json", "w"), indent=1)


def curated_sources(sources):
    """The sources of an OmniPath record that are neither text mining nor prediction. A collection whose listed
    origins are all text mining (CollecTRI from ExTRI alone) counts as text mining."""
    src = set(filter(None, sources.split(";")))
    good = src - TEXT_MINING
    for c in COLLECTIONS:
        origins = {x for x in src if x.endswith("_" + c)}
        if origins and not origins - TEXT_MINING:
            good.discard(c)
    return good


def network(work=None):
    """{(a, b): {"status", "references", "resources"}} for every pair in the three tables, a < b. `references`:
    the papers that make the pair curated (cited for it by a curated source, behind at most MAX_PAIRS pairs);
    `resources`: every source that lists the pair. Interaction and enzyme-substrate references name their source
    ("SIGNOR:22199120") and count when that source is curated; complex references carry no source and count when
    the complex has a curated source."""
    folder = download_dir(work)
    papers = defaultdict(set)     # pair -> papers a curated source cites for it
    pairs = defaultdict(set)      # paper -> pairs a curated source cites it for
    kind = {}                     # pair -> "uncurated" (a curated source lists it) or "text mining"
    resources = defaultdict(set)  # pair -> every source listing it

    def add(a, b, sources, good, pmids):
        if a == b:
            return
        pair = (a, b) if a < b else (b, a)
        resources[pair] |= set(filter(None, sources.split(";")))
        if good or pair not in kind:
            kind[pair] = "uncurated" if good else "text mining"
        for pm in pmids:
            papers[pair].add(pm)
            pairs[pm].add(pair)

    for name, a, b in (("interactions", "source_genesymbol", "target_genesymbol"),
                       ("enz_sub", "enzyme_genesymbol", "substrate_genesymbol")):
        for r in csv.DictReader(open(folder / f"{name}.tsv"), delimiter="\t"):
            good = curated_sources(r["sources"])
            add(r[a], r[b], r["sources"], good, {x.split(":", 1)[1] for x in filter(None, r["references"].split(";"))
                                                 if x.split(":")[0] in good})
    for r in csv.DictReader(open(folder / "complexes.tsv"), delimiter="\t"):
        good = curated_sources(r["sources"])
        members = r["components_genesymbols"].split("_")
        for i, a in enumerate(members):
            for b in members[i + 1:]:
                add(a, b, r["sources"], good, set(filter(None, r["references"].split(";"))) if good else ())
    out = {}
    for pair, status in kind.items():
        small = [pm for pm in papers[pair] if len(pairs[pm]) <= MAX_PAIRS]
        out[pair] = {"status": "curated" if small else status, "references": len(small),
                     "resources": sorted(resources[pair])}
    return out


def by_gene(net):
    """{gene: {partner: pair record}}, both directions."""
    out = defaultdict(dict)
    for (a, b), rec in net.items():
        out[a][b] = out[b][a] = rec
    return out


def pool(work=None, install=False):
    """Every approved protein-coding gene with its number of curated partners (any OmniPath symbol paired with it,
    complexes included) and whether it can be drawn."""
    partners = by_gene(network(work))
    groups = {g: d["groups"] for g, d in json.load(open(paths.DATA / "hgnc" / "names.json")).items()}
    folder = out_dirs(work, install)[0]
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / "pool.tsv", "w") as f:
        f.write("gene\tcurated_partners\teligible\tgene_groups\n")
        eligible = 0
        for g in sorted(groups):
            n = sum(rec["status"] == "curated" for rec in partners.get(g, {}).values())
            ok = n >= MIN_CURATED and g != CASE_STUDY_GENE
            eligible += ok
            f.write(f"{g}\t{n}\t{int(ok)}\t{'|'.join(groups[g])}\n")
    print(f"{len(groups)} protein-coding genes; {eligible} with at least {MIN_CURATED} curated partners "
          f"({CASE_STUDY_GENE} excluded)")


def tables(work=None, install=False):
    net = network(work)
    partners = by_gene(net)
    out = out_dirs(work, install)[1]
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "partner_status.tsv", "w", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(["gene", "partner", "status", "references", "resources"])
        for gene in genes():
            for partner, rec in sorted(partners.get(gene, {}).items()):
                w.writerow([gene, partner, rec["status"], rec["references"], ";".join(rec["resources"])])
    curated = {pair: rec for pair, rec in net.items() if rec["status"] == "curated"}
    complex_side = lambda pair: any("_" in x for x in pair)  # an OmniPath complex written as joined symbols
    summary = {"pairs": len(net), "curated_pairs": len(curated),
               "curated_pairs_with_a_complex": sum(complex_side(p) for p in curated),
               "curated_references": sum(rec["references"] for rec in curated.values()),
               "curated_gene_pairs": sum(not complex_side(p) for p in curated),
               "curated_gene_pair_references": sum(rec["references"] for p, rec in curated.items() if not complex_side(p)),
               "max_pairs_per_paper": MAX_PAIRS, "text_mining_and_prediction_sources": sorted(TEXT_MINING)}
    json.dump(summary, open(out / "summary.json", "w"), indent=1)
    shutil.copyfile(download_dir(work) / "sources.json", out / "sources.json")
    print(f"{summary['curated_pairs']:,} curated pairs ({summary['curated_pairs_with_a_complex']:,} with a complex), "
          f"{summary['curated_references']:,} references -> {out}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("command", choices=("fetch", "pool", "tables"))
    parser.add_argument("--work", type=Path, help="the work folder (default: work/)")
    parser.add_argument("--install", action="store_true",
                        help="write pool.tsv and the tables into data/, replacing the shipped files, instead of work/")
    args = parser.parse_args()
    if args.command == "fetch":
        fetch(args.work)
    else:
        {"pool": pool, "tables": tables}[args.command](args.work, args.install)


if __name__ == "__main__":
    main()
