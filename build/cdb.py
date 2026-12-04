"""The connectomeDB2025 benchmark from its Supplementary Tables, and the statistics of Table 1 the Introduction quotes
(Methods, "connectomeDB2025" and "Training, validation and test sets").

Sources: Supplementary Table 1 of Liu et al., Nucleic Acids Research 2025 (connectomeDB2025; doi:10.1093/nar/gkaf1108),
whose "ConnectomeDB2025" sheet lists the ligand-receptor-paper triplets the curators accepted and whose six
source-database sheets list every pair-paper they checked, with "Supported_in_ConnectomeDB2025" and the rejection
reason; Supplementary Table 2 (the per-species orthologue tables; its mouse sheet maps mouse symbols to human ones).
Both come with the paper's supplementary files on Europe PMC (PMC12807709); data/cdb/SOURCE.md gives Table 1's
SHA-256. ProClaim-eval's connectomeDB2025 subset (read from data/proclaim/proclaim_eval.zip) is kept out of the
benchmark: no paper and no protein pair of it is used.

Every statement is one curation decision, written "L as ligand directly interacts extracellularly with R as
receptor": an accepted interaction from primary research (Review = No; SUPPORT), or one rejected for "No primary
literature support" or "Not a ligand-receptor pair" (REFUTE, with the curators' comment). The statements were made in
four steps, run here in the same order with the same seeds:

  1. first_draw (seed 0)    400 training statements, one per paper: 200 accepted, 100 per rejection reason, each pool
                            shuffled and walked scarcest first, a paper used once and only with a PubMed abstract
  2. extend (seed 1)        PMID cells holding exactly one id of at most 8 digits; a rejected interaction dropped when its
                            pair (that direction) is accepted through another paper; no pair anywhere twice (unordered),
                            nor in ProClaim-eval; accepted statements one per paper, rejected up to 10 per paper; the
                            training half grown to 500 + 500 and every other usable rejection, with as many accepted
                            statements, to the test half, split by paper with each reason in proportion; five folds that
                            keep papers and pairs together (`build.signor.papers.folds`)
  3. human_symbols          every mouse-style symbol mapped to its human symbol: Table 2's orthologue, else the
                            upper-cased symbol when HGNC has it, else the single HGNC gene that lists it as an alias or
                            previous symbol (data/hgnc/names.json); training statements whose mapped pair equals a test
                            pair are dropped (2 in the paper); claim_id keeps the source symbols
  4. replacements (seed 2)  one accepted and one "no primary support" statement drawn by the same rules into the two
                            folds that lost one, so the training half is again 1,000 statements, 200 per fold

and then `check` compares the result with data/cdb/{train,test}.jsonl: statement ids, order, labels and folds.

What can make a rebuild differ: a statement is taken only when PubMed returns an abstract for its paper, so the papers
PubMed has (with an abstract) today decide, through the seeded walks, which statements are drawn; the paper's build
ran from 22 October to 3 November 2026. The tables themselves are stable (check their SHA-256). UniProt's names (the
optional `--names`, for aliases.json) change between releases.

source-stats: the Introduction's "they found no primary evidence for 37% of the pairs these listed (16-50% per
collection), more than 2,900 distinct pairs in all", from Table 1's source-database sheets -> work/cdb/source_stats.json
(data/cdb/source_stats.json with --install). Per collection, the distinct ligand-receptor pairs it listed and those
the curators supported with no paper; totals over the six human collections (37.2%, 15.8-49.7%: 6,140 of 16,505) and
over all seven sheets with the mouse table; distinct pairs by reason and curators' comment (2,929 pairs commented "No
primary evidence" over the seven sheets). Each count is named by its definition.

Usage:
  python -m build.cdb fetch [--zip FILE]         Tables 1 and 2 from Europe PMC into work/cdb/raw/ (network, 10 MB;
                                                 always from the public API, which alone serves supplementary files)
  python -m build.cdb source-stats [--install]
  python -m build.cdb build [--names]            steps 1-4 -> work/cdb/{train,test}.jsonl, symbol_map.json; then check
  python -m build.cdb check
"""

import argparse
import hashlib
import io
import json
import random
import re
import sys
import urllib.parse
import urllib.request
import zipfile
from collections import Counter, defaultdict

from build import proclaim, texts
from build.signor.papers import folds as regroup_folds
from verifier import paths

PMCID = "PMC12807709"
RAW = paths.WORK / "cdb" / "raw"
TABLE1, TABLE2 = RAW / "Supplementary_table_1.xlsx", RAW / "Supplementary_table_2.xlsx"
TABLE1_SHA256 = "58233347c579808956d8d2922cadbd40df3da48636bbad9a92f724c0a40e08d3"
OUT = paths.WORK / "cdb"
UNIPROT = "https://rest.uniprot.org/uniprotkb/search"
TEMPLATE = "{a} as ligand directly interacts extracellularly with {b} as receptor"
REASONS = {"No primary literature support": "no_support", "Not a ligand-receptor pair": "not_lr_pair"}
NOT_SOURCES = ("README", "ConnectomeDB2025")  # the sheets that are not source collections
MOUSE = "CellTalkDB_Mm"                        # the one source sheet that is a mouse table
FIRST_PER_LABEL = 200            # step 1
PER_LABEL = {"train": 500, "test": 500}  # step 2
MAX_REJECTED_PER_PAPER = 10      # a paper's rejected interactions stay in one half and one fold
SEEDS = {"first_draw": 0, "extend": 1, "replacements": 2}


# ------------------------------------------------------------------------------------------------------- the tables
def fetch(archive=None):
    """Supplementary Tables 1 and 2 from the paper's supplementary files on Europe PMC: a zip holding the figures and
    a second zip with the supplementary files (`archive`: that download, already on disk). The download always comes
    from Europe PMC's public API, even when EUROPEPMC_BASE names a mirror (`texts.supplementary_files`)."""
    data = open(archive, "rb").read() if archive else texts.supplementary_files(PMCID)
    RAW.mkdir(parents=True, exist_ok=True)
    found = 0

    def unpack(z):
        nonlocal found
        for info in z.infolist():
            name = info.filename.rsplit("/", 1)[-1]
            if name.lower().endswith(".zip"):
                unpack(zipfile.ZipFile(io.BytesIO(z.read(info))))
                continue
            m = re.search(r"(?i)table[_ ]?([12])(?!\d).*\.xlsx$", name)
            if m:
                target = TABLE1 if m.group(1) == "1" else TABLE2
                target.write_bytes(z.read(info))
                found += 1
                print(f"{name} -> {target.relative_to(paths.ROOT)}")
    unpack(zipfile.ZipFile(io.BytesIO(data)))
    if found < 2:
        raise SystemExit("Supplementary Tables 1 and 2 not both found in the supplementary files")
    check_table1()


def check_table1():
    if not TABLE1.exists():
        raise SystemExit(f"{TABLE1.relative_to(paths.ROOT)} is missing: `python -m build.cdb fetch`, or put the file there")
    digest = hashlib.sha256(TABLE1.read_bytes()).hexdigest()
    print(f"Supplementary Table 1 SHA-256 {digest}: " + ("the paper's" if digest == TABLE1_SHA256 else "NOT the paper's"))


def workbook(path):
    import openpyxl
    return openpyxl.load_workbook(path, read_only=True)


def sheet_rows(wb, name):
    it = wb[name].iter_rows(values_only=True)
    head = [str(h) for h in next(it)]
    for r in it:
        yield dict(zip(head, r))


def source_sheets(wb):
    return [s for s in wb.sheetnames if s not in NOT_SOURCES]


def proclaim_subset():
    """ProClaim-eval's connectomeDB2025 statements (kept out of the benchmark)."""
    return proclaim.csv_rows("connectomedb.csv")


def pubmed(pmids):
    return texts.pubmed(pmids)


def names_for(symbols):
    """UniProt gene and protein names (human, reviewed), 40 symbols per query: {symbol: names}, the symbol alone when
    none matches."""
    out, symbols = {}, sorted(symbols)
    for i in range(0, len(symbols), 40):
        chunk = [s for s in symbols[i:i + 40] if re.fullmatch(r"[A-Za-z0-9-]+", s)]
        if not chunk:
            continue
        query = "(" + " OR ".join(f"gene_exact:{s}" for s in chunk) + ") AND organism_id:9606 AND reviewed:true"
        url = f"{UNIPROT}?" + urllib.parse.urlencode({"query": query, "format": "json", "size": 200})
        for entry in json.load(urllib.request.urlopen(url, timeout=120))["results"]:
            found = []
            for gene in entry.get("genes", []):
                found.append(gene["geneName"]["value"])
                found += [s["value"] for s in gene.get("synonyms", [])]
            protein = entry.get("proteinDescription", {})
            for block in [protein.get("recommendedName", {})] + protein.get("alternativeNames", []):
                found.append(block.get("fullName", {}).get("value"))
                found += [s["value"] for s in block.get("shortNames", [])]
            found = list(dict.fromkeys(n for n in found if n))
            for s in chunk:
                if s.upper() in {n.upper() for n in found[:8]}:
                    out.setdefault(s, found)
    return {s: out.get(s, [s]) for s in symbols}


def pmid_of(value):
    """Step 1's reading of a PMID cell: its digits, if at least 5."""
    pm = re.sub(r"\D", "", str(value or ""))
    return pm if len(pm) >= 5 else None


def one_pmid(value):
    """Steps 2 and 4: the cell's id when it holds exactly one of at most 8 digits."""
    ids = re.findall(r"\d+", str(value or ""))
    return ids[0] if len(ids) == 1 and 1 <= len(ids[0]) <= 8 else None


def pair(l, r):
    """Unordered: the same two proteins in either role count as one pair (for duplicates and leakage)."""
    return frozenset((str(l).upper(), str(r).upper()))


def directed(l, r):
    """Ordered: connectomeDB records each direction of a bidirectional pair separately."""
    return (str(l).upper(), str(r).upper())


# ------------------------------------------------------------------------------------------------------ step 1
def first_draw(wb, per_label=FIRST_PER_LABEL):
    """(statements, papers): the first training statements, one per paper, folds dealt in turn."""
    held = proclaim_subset()
    held_pmids = {r["pmid"].removeprefix("PMID:").strip() for r in held}
    held_pairs = {(r["ligand"].strip().upper(), r["receptor"].strip().upper()) for r in held}
    outside = lambda l, r, pmid: pmid not in held_pmids and (str(l).upper(), str(r).upper()) not in held_pairs

    accepted = set()
    for r in sheet_rows(wb, "ConnectomeDB2025"):
        pmid = pmid_of(r["PMID"])
        if r["Supported_in_ConnectomeDB2025"] == "Yes" and pmid and r["Review"] == "No" and outside(r["Ligand"], r["Receptor"], pmid):
            accepted.add((str(r["Ligand"]), str(r["Receptor"]), pmid, str(r["Interaction ID"])))
    rejected = {}
    for sheet in source_sheets(wb):
        for r in sheet_rows(wb, sheet):
            pmid = pmid_of(r["PMID"])
            kind = REASONS.get(str(r["Rejection_reason"]))
            if r["Supported_in_ConnectomeDB2025"] == "No" and pmid and kind and outside(r["Ligand"], r["Receptor"], pmid):
                rejected.setdefault((str(r["Ligand"]), str(r["Receptor"]), pmid), (kind, str(r.get("Curator comments")), sheet))
    accepted_triplets = {(l, r, p) for l, r, p, _ in accepted}
    rejected = {k: v for k, v in rejected.items() if k not in accepted_triplets}

    rng = random.Random(SEEDS["first_draw"])
    pools = {"positive": sorted(accepted), "no_support": sorted(k for k, v in rejected.items() if v[0] == "no_support"),
             "not_lr_pair": sorted(k for k, v in rejected.items() if v[0] == "not_lr_pair")}
    for pool in pools.values():
        rng.shuffle(pool)
    wanted = {"positive": per_label, "no_support": per_label // 2, "not_lr_pair": per_label - per_label // 2}
    used_papers, picks = set(), {k: [] for k in pools}
    papers = pubmed(sorted({t[2] for k in pools for t in pools[k][: wanted[k] * 4]}))
    for kind in ("not_lr_pair", "no_support", "positive"):  # scarcest first
        for t in pools[kind]:
            if len(picks[kind]) >= wanted[kind]:
                break
            pmid = t[2]
            if pmid in used_papers or pmid not in papers or not papers[pmid]["abstract"]:
                continue
            used_papers.add(pmid)
            picks[kind].append(t)
    claims = []
    for kind in ("positive", "no_support", "not_lr_pair"):
        for t in picks[kind]:
            l, r, pmid = t[0], t[1], t[2]
            detail = rejected.get((l, r, pmid), ("", "", ""))
            claims.append({"claim_id": f"{pmid}-{l}-{r}", "a": l, "b": r, "pmid": pmid, "claim": TEMPLATE.format(a=l, b=r),
                           "label": "SUPPORT" if kind == "positive" else "REFUTE", "kind": kind,
                           "curator_comment": detail[1] if kind != "positive" else "", "source_db": detail[2],
                           "retracted": papers[pmid]["retracted"]})
    rng.shuffle(claims)
    for i, c in enumerate(claims):
        c["fold"] = i % 5 + 1
    return claims, {c["pmid"]: papers[c["pmid"]] for c in claims}


# ------------------------------------------------------------------------------------------------------ step 2
def extend(wb, old, old_papers):
    """(training statements, test statements, papers): step 1's statements kept where the stricter rules allow, the
    training half grown to PER_LABEL, the rest of the usable rejections and as many accepted statements to the test
    half."""
    rng = random.Random(SEEDS["extend"])
    accepted_pairs, accepted = set(), []
    for r in sheet_rows(wb, "ConnectomeDB2025"):
        if r["Supported_in_ConnectomeDB2025"] != "Yes":
            continue
        accepted_pairs.add(directed(r["Ligand"], r["Receptor"]))
        pmid = one_pmid(r["PMID"])
        if pmid and r["Review"] == "No":
            accepted.append((str(r["Ligand"]), str(r["Receptor"]), pmid, "positive", ""))
    rejected = {}
    for sheet in source_sheets(wb):
        for r in sheet_rows(wb, sheet):
            pmid, kind = one_pmid(r["PMID"]), REASONS.get(str(r["Rejection_reason"]))
            if r["Supported_in_ConnectomeDB2025"] == "No" and pmid and kind and directed(r["Ligand"], r["Receptor"]) not in accepted_pairs:
                rejected.setdefault((str(r["Ligand"]), str(r["Receptor"]), pmid), (kind, str(r.get("Curator comments")), sheet))

    held = proclaim_subset()
    held_pairs = {pair(r["ligand"].strip(), r["receptor"].strip()) for r in held}
    kept_old = [c for c in old if not (c["label"] == "REFUTE" and directed(c["a"], c["b"]) in accepted_pairs)
                and pair(c["a"], c["b"]) not in held_pairs]
    used_papers = {r["pmid"].removeprefix("PMID:").strip() for r in held} | {c["pmid"] for c in kept_old}
    used_pairs = held_pairs | {pair(c["a"], c["b"]) for c in kept_old}

    pools = {"positive": [t for t in accepted]}
    for k, v in rejected.items():
        pools.setdefault(v[0], []).append((*k, v[0], v[1]))
    for name in pools:
        pools[name] = sorted(set(t for t in pools[name] if t[2] not in used_papers and pair(t[0], t[1]) not in used_pairs))
        rng.shuffle(pools[name])

    old_kinds = Counter(c["kind"] for c in kept_old)
    need_pos = PER_LABEL["train"] - old_kinds["positive"] + PER_LABEL["test"]
    need_neg = PER_LABEL["train"] - (old_kinds["no_support"] + old_kinds["not_lr_pair"]) + PER_LABEL["test"]
    papers = pubmed(sorted({t[2] for k in pools for t in pools[k][: (need_pos if k == "positive" else need_neg) * 2]}))
    per_paper = defaultdict(int)

    def take(kinds, n, max_per_paper=1):
        out = []
        streams = {k: iter(pools[k]) for k in kinds}
        while len(out) < n and streams:
            for k in list(streams):
                t = next(streams[k], None)
                if t is None:
                    del streams[k]
                    continue
                l, r, pmid = t[0], t[1], t[2]
                if (pmid in used_papers and per_paper[pmid] == 0) or per_paper[pmid] >= max_per_paper \
                        or pair(l, r) in used_pairs or pmid not in papers or not papers[pmid]["abstract"]:
                    continue
                used_papers.add(pmid)
                per_paper[pmid] += 1
                used_pairs.add(pair(l, r))
                out.append(t)
                if len(out) >= n:
                    break
        return out

    negatives = take(["not_lr_pair", "no_support"], need_neg, MAX_REJECTED_PER_PAPER)  # scarce reason first
    positives = take(["positive"], need_pos)
    train_neg_need = PER_LABEL["train"] - (old_kinds["no_support"] + old_kinds["not_lr_pair"])
    if len(negatives) < train_neg_need:
        raise SystemExit(f"short: {len(negatives)} rejected links, training alone needs {train_neg_need}")
    test_n = len(negatives) - train_neg_need  # every remaining rejection goes to the test half, with as many accepted
    positives = positives[: PER_LABEL["train"] - old_kinds["positive"] + test_n]

    def claim(t):
        l, r, pmid, kind, comment = t[0], t[1], t[2], t[3], t[4]
        return {"claim_id": f"{pmid}-{l}-{r}", "a": l, "b": r, "pmid": pmid, "claim": TEMPLATE.format(a=l, b=r),
                "label": "SUPPORT" if kind == "positive" else "REFUTE", "kind": kind,
                "curator_comment": comment, "source_db": rejected.get((l, r, pmid), ("", "", ""))[2],
                "retracted": papers[pmid]["retracted"]}

    # Rejections, split by paper: each reason's total (kept training + new) divided between the halves in proportion
    # to their sizes; the kept training statements already count towards training, so a scarce reason goes to the
    # test half first.
    by_paper = defaultdict(list)
    for t in negatives:
        by_paper[t[2]].append(t)
    groups = sorted(by_paper.values(), key=lambda g: g[0][2])
    rng.shuffle(groups)
    total_neg = len(negatives) + old_kinds["no_support"] + old_kinds["not_lr_pair"]
    train_share = PER_LABEL["train"] / total_neg
    target = {k: max(0, round((sum(t[3] == k for t in negatives) + old_kinds[k]) * train_share) - old_kinds[k])
              for k in ("no_support", "not_lr_pair")}
    train_neg, test_neg = [], []
    for g in sorted(groups, key=lambda g: g[0][3] != "not_lr_pair"):  # scarce reason first
        kinds = {t[3] for t in g}
        fits = all(sum(t[3] == k for t in train_neg) + sum(t[3] == k for t in g) <= target[k] for k in kinds)
        (train_neg if fits and len(train_neg) + len(g) <= train_neg_need else test_neg).extend(g)
    for g in groups:  # fill training to its exact size with whole "no primary support" papers
        if len(train_neg) >= train_neg_need:
            break
        if g[0] in test_neg and all(t[3] == "no_support" for t in g) and len(train_neg) + len(g) <= train_neg_need:
            for t in g:
                test_neg.remove(t)
            train_neg.extend(g)
    while len(train_neg) < train_neg_need:  # last resort: any whole paper that fits
        g = next(x for x in groups if x[0] in test_neg and len(train_neg) + len(x) <= train_neg_need)
        for t in g:
            test_neg.remove(t)
        train_neg.extend(g)
    train_pos_need = PER_LABEL["train"] - old_kinds["positive"]
    train = [{k: v for k, v in c.items() if k != "fold"} for c in kept_old]
    train += [claim(t) for t in positives[:train_pos_need] + train_neg]
    test = [claim(t) for t in positives[train_pos_need:] + test_neg]
    assert not ({c["pmid"] for c in train} & {c["pmid"] for c in test}), "a paper spans training and test"
    regroup_folds(train)
    all_papers = {**old_papers, **{c["pmid"]: papers[c["pmid"]] for c in train + test if c["pmid"] in papers}}
    return train, test, all_papers


# ------------------------------------------------------------------------------------------------------ step 3
def mouse_style(symbol):
    return symbol != symbol.upper()


def table2_map(path=TABLE2):
    """{mouse symbol: human symbol} from Table 2's mouse sheet, where a mouse symbol maps to exactly one human one."""
    rows = list(workbook(path)["Mouse"].iter_rows(values_only=True))
    head = next(i for i, r in enumerate(rows) if r and "ligand_orig" in r)
    col = {h: i for i, h in enumerate(rows[head]) if h}
    seen = defaultdict(set)
    for r in rows[head + 1:]:  # "LR Pair Card" is the human pair; Mouse_ligand / Mouse_receptor the mouse orthologues
        card = str(r[col["LR Pair Card"]] or "").split()
        if len(card) != 2:
            continue
        for mouse, human in ((r[col["Mouse_ligand"]], card[0]), (r[col["Mouse_receptor"]], card[1])):
            if mouse and str(mouse) not in ("None", "N/A", "-", ""):
                seen[str(mouse).strip()].add(human.strip())
    return {o: hs.pop() for o, hs in seen.items() if len(hs) == 1}


def hgnc_map():
    hgnc = json.load(open(paths.DATA / "hgnc" / "names.json"))
    owners = defaultdict(set)
    for sym, rec in hgnc.items():
        for n in [*rec.get("aliases", []), *rec.get("previous", [])]:
            owners[n.upper()].add(sym)
    return set(hgnc), owners


def human_mapper():
    """human(symbol): the human symbol of a mouse-style one (Table 2, else HGNC symbol, else a unique HGNC alias),
    the symbol itself otherwise; and how each was mapped."""
    t2, (symbols, owners) = table2_map(), hgnc_map()

    def human(s):
        if not mouse_style(s):
            return s, None
        if s in t2:
            return t2[s], "connectomeDB table 2"
        if s.upper() in symbols:
            return s.upper(), "HGNC symbol"
        if len(owners.get(s.upper(), ())) == 1:
            return next(iter(owners[s.upper()])), "HGNC alias/previous"
        return s, "unmapped"
    return human


def human_symbols(train, test):
    """(train, test, symbol map): every statement with human symbols; training statements whose mapped pair equals a
    test pair dropped."""
    human = human_mapper()
    found = sorted({c[k] for c in train + test for k in ("a", "b") if mouse_style(c[k])})
    mapping, unmapped = {}, []
    for s in found:
        h, how = human(s)
        if how == "unmapped":
            unmapped.append(s)
        else:
            mapping[s] = h
    mapped_pair = lambda c: frozenset(mapping.get(c[k], c[k]).upper() for k in ("a", "b"))
    test_pairs = {mapped_pair(c) for c in test}
    dropped = [c["claim_id"] for c in train if mapped_pair(c) in test_pairs]
    train = [c for c in train if mapped_pair(c) not in test_pairs]
    for c in train + test:
        a, b = mapping.get(c["a"], c["a"]), mapping.get(c["b"], c["b"])
        c.update(a=a, b=b, claim=TEMPLATE.format(a=a, b=b))
    return train, test, {"mapped": mapping, "unmapped": unmapped, "dropped_training": dropped}


# ------------------------------------------------------------------------------------------------------ step 4
def replacements(wb, train, test, papers):
    """The training half with one accepted and one "no primary support" statement added, each into one of the two
    folds that lost a statement in step 3, drawn by the rules of step 2."""
    mapper = human_mapper()
    human = lambda s: mapper(s)[0]
    held = proclaim_subset()
    used_papers = {c["pmid"] for c in train + test} | {r["pmid"].removeprefix("PMID:").strip() for r in held}
    used_pairs = {pair(c["a"], c["b"]) for c in train + test} | \
                 {pair(human(r["ligand"].strip()), human(r["receptor"].strip())) for r in held}
    accepted_pairs, pools = set(), {"positive": [], "no_support": []}
    for r in sheet_rows(wb, "ConnectomeDB2025"):
        if r["Supported_in_ConnectomeDB2025"] != "Yes":
            continue
        accepted_pairs.add(directed(r["Ligand"], r["Receptor"]))
        pmid = one_pmid(r["PMID"])
        if pmid and r["Review"] == "No":
            pools["positive"].append((str(r["Ligand"]), str(r["Receptor"]), pmid, "", ""))
    for sheet in source_sheets(wb):
        for r in sheet_rows(wb, sheet):
            pmid, kind = one_pmid(r["PMID"]), REASONS.get(str(r["Rejection_reason"]))
            if r["Supported_in_ConnectomeDB2025"] == "No" and pmid and kind == "no_support" \
                    and directed(r["Ligand"], r["Receptor"]) not in accepted_pairs:
                pools["no_support"].append((str(r["Ligand"]), str(r["Receptor"]), pmid, str(r.get("Curator comments")), sheet))

    rng = random.Random(SEEDS["replacements"])
    sizes = {f: sum(c["fold"] == f for c in train) for f in range(1, 6)}
    short = sorted(f for f, n in sizes.items() if n < 200)
    if len(short) != 2:
        raise SystemExit(f"expected two folds with 199 statements, found sizes {sizes}")
    new = []

    def add(t, kind, fold, paper):
        l, r, pmid, comment, sheet = t
        a, b = human(l), human(r)
        new.append(({"claim_id": f"{pmid}-{l}-{r}", "a": a, "b": b, "pmid": pmid, "claim": TEMPLATE.format(a=a, b=b),
                     "label": "SUPPORT" if kind == "positive" else "REFUTE", "kind": kind,
                     "curator_comment": comment if kind != "positive" else "",
                     "source_db": sheet if kind != "positive" else "", "retracted": paper["retracted"], "fold": fold},
                    paper))
        used_papers.add(pmid)
        used_pairs.add(pair(a, b))

    # The rejection: from a training paper that already has a rejected interaction in a short fold (up to 10 per
    # paper, all of a paper's in one fold); every usable rejection in a new paper is already in the benchmark.
    rej_count, fold_of = Counter(), {}
    for c in train:
        fold_of[c["pmid"]] = c["fold"]
        if c["label"] == "REFUTE":
            rej_count[c["pmid"]] += 1
    pos_papers = {c["pmid"] for c in train if c["label"] == "SUPPORT"}
    test_papers = {c["pmid"] for c in test}
    pool = sorted({t for t in pools["no_support"]
                   if t[2] in rej_count and rej_count[t[2]] < MAX_REJECTED_PER_PAPER and fold_of[t[2]] in short
                   and t[2] not in pos_papers and t[2] not in test_papers and pair(human(t[0]), human(t[1])) not in used_pairs})
    rng.shuffle(pool)
    if not pool:
        raise SystemExit("no usable no_support interaction")
    add(pool[0], "no_support", fold_of[pool[0][2]], papers[pool[0][2]])
    # The accepted interaction: a new paper with an abstract, into the other short fold.
    other = [f for f in short if f != new[0][0]["fold"]][0]
    pool = sorted({t for t in pools["positive"] if t[2] not in used_papers and pair(human(t[0]), human(t[1])) not in used_pairs})
    rng.shuffle(pool)
    for start in range(0, len(pool), 50):
        batch = pool[start:start + 50]
        found = pubmed(sorted({t[2] for t in batch}))
        pick = next((t for t in batch if t[2] in found and found[t[2]]["abstract"]), None)
        if pick:
            add(pick, "positive", other, found[pick[2]])
            break
    else:
        raise SystemExit("no usable positive interaction")
    return train + [c for c, _ in new], {**papers, **{c["pmid"]: p for c, p in new}}


# ------------------------------------------------------------------------------------------------------ build, check
def build(with_names=False):
    check_table1()
    wb = workbook(TABLE1)
    first, papers = first_draw(wb)
    print(f"step 1: {len(first)} statements from {len(papers)} papers")
    train, test, papers = extend(wb, first, papers)
    print(f"step 2: training {len(train)}, test {len(test)}")
    train, test, symbol_map = human_symbols(train, test)
    print(f"step 3: {len(symbol_map['mapped'])} symbols mapped, {len(symbol_map['unmapped'])} unmapped; "
          f"training statements dropped: {symbol_map['dropped_training']}")
    if len(train) == 998:
        train, papers = replacements(wb, train, test, papers)
        print(f"step 4: training {len(train)}")
    else:  # step 4 replaces the paper's two dropped statements (one accepted, one "no primary support")
        print(f"step 4 not run: it replaces two dropped training statements, and this build has {len(train)} "
              "training statements after step 3, not 998; the halves are written as step 3 left them")
    OUT.mkdir(parents=True, exist_ok=True)
    for split, rows in (("train", train), ("test", test)):
        (OUT / f"{split}.jsonl").write_text("".join(json.dumps(c) + "\n" for c in rows))
    (OUT / "symbol_map.json").write_text(json.dumps(symbol_map, indent=1, sort_keys=True))
    if with_names:
        (OUT / "aliases.json").write_text(json.dumps(names_for({c[k] for c in train + test for k in ("a", "b")})))
    check()


def check():
    """The rebuilt statements against the shipped ones: ids, order, labels, folds, and every other shipped field."""
    report = {}
    for split in ("train", "test"):
        rebuilt = [json.loads(line) for line in open(OUT / f"{split}.jsonl")]
        shipped = [json.loads(line) for line in open(paths.DATA / "cdb" / f"{split}.jsonl")]
        ra, sa = {c["claim_id"]: c for c in rebuilt}, {c["claim_id"]: c for c in shipped}
        both = set(ra) & set(sa)
        report[split] = {"rebuilt": len(rebuilt), "shipped": len(shipped), "same ids": len(both),
                         "same order": [c["claim_id"] for c in rebuilt] == [c["claim_id"] for c in shipped],
                         "only rebuilt": sorted(set(ra) - set(sa))[:20], "only shipped": sorted(set(sa) - set(ra))[:20],
                         "label differs": sum(ra[k]["label"] != sa[k]["label"] for k in both),
                         "fold differs": sum(ra[k].get("fold") != sa[k].get("fold") for k in both),
                         "other fields differ": dict(Counter(f for k in both for f in sa[k]
                                                             if f not in ("has_fulltext",) and ra[k].get(f) != sa[k][f]))}
    (OUT / "check.json").write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps(report, indent=1))


# ------------------------------------------------------------------------------------------------------ source stats
def source_stats():
    """How many of the pairs each source collection listed the curators found unsupported (Table 1's source-database
    sheets), counted by distinct ligand-receptor pair (`LR_pair`) within a collection: a pair is not supported when
    every row of it (one per paper) says "No" in Supported_in_ConnectomeDB2025, and without primary support when every
    row gives "No primary literature support" as the reason. Totals over the six human collections (CellTalkDB_Mm, the
    mouse table, apart: MOUSE) and over all seven sheets; pairs listed by two collections count once per collection in
    the summed totals and once in the distinct counts."""
    wb = workbook(TABLE1)
    rows = {s: list(sheet_rows(wb, s)) for s in source_sheets(wb)}
    no = lambda r: r.get("Supported_in_ConnectomeDB2025") == "No"
    nps = lambda r: no(r) and str(r.get("Rejection_reason")) == "No primary literature support"
    per, sets = {}, {}
    for sheet, rs in rows.items():
        by_pair = defaultdict(list)
        for r in rs:
            by_pair[str(r["LR_pair"])].append(r)
        unsupported = {p for p, prs in by_pair.items() if all(map(no, prs))}
        no_primary = {p for p, prs in by_pair.items() if all(map(nps, prs))}
        sets[sheet] = (unsupported, no_primary)
        per[sheet] = {"entries": len(rs), "entries_not_supported": sum(map(no, rs)),
                      "pairs": len(by_pair), "pairs_not_supported": len(unsupported),
                      "pairs_not_supported_share": len(unsupported) / len(by_pair),
                      "pairs_without_primary_support": len(no_primary),
                      "pairs_without_primary_support_share": len(no_primary) / len(by_pair)}

    def total(sheets):
        listed = sum(per[s]["pairs"] for s in sheets)
        unsupported = sum(per[s]["pairs_not_supported"] for s in sheets)
        shares = [per[s]["pairs_not_supported_share"] for s in sheets]
        combos = Counter((reason, comment) for _, reason, comment in
                         {(str(r["LR_pair"]), str(r.get("Rejection_reason")), str(r.get("Curator comments")))
                          for s in sheets for r in rows[s] if no(r)})
        return {"collections": list(sheets), "pairs_listed": listed, "pairs_not_supported": unsupported,
                "pairs_not_supported_share": unsupported / listed, "pairs_not_supported_share_range": [min(shares), max(shares)],
                "distinct_pairs_not_supported": len(set().union(*(sets[s][0] for s in sheets))),
                "distinct_pairs_without_primary_support": len(set().union(*(sets[s][1] for s in sheets))),
                "distinct_pairs_by_reason_and_comment": {f"{r} | {c}": n for (r, c), n in combos.most_common()}}

    human = [s for s in rows if s != MOUSE]
    return {"source": f"Supplementary Table 1 of connectomeDB2025 ({PMCID}), SHA-256 "
                      f"{hashlib.sha256(TABLE1.read_bytes()).hexdigest()}",
            "per_collection": per, "six_human_collections": total(human), "all_seven_sheets": total(list(rows)),
            "entry_reasons": dict(Counter(str(r.get("Rejection_reason")) for rs in rows.values() for r in rs if no(r)))}


def cmd_source_stats(install=False):
    check_table1()
    stats = source_stats()
    dest = paths.DATA / "cdb" / "source_stats.json" if install else OUT / "source_stats.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(stats, indent=1, ensure_ascii=False) + "\n")
    print(f"-> {dest.relative_to(paths.ROOT)}")
    for name in ("six_human_collections", "all_seven_sheets"):
        t = stats[name]
        print(f"{name}: {t['pairs_not_supported']:,} of {t['pairs_listed']:,} pairs not supported "
              f"({t['pairs_not_supported_share']:.1%}; per collection {t['pairs_not_supported_share_range'][0]:.1%} to "
              f"{t['pairs_not_supported_share_range'][1]:.1%}); distinct pairs not supported {t['distinct_pairs_not_supported']:,}, "
              f"without primary support {t['distinct_pairs_without_primary_support']:,}; distinct pairs whose comment is "
              f"'No primary evidence': {t['distinct_pairs_by_reason_and_comment'].get('No primary literature support | No primary evidence', 0):,}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("command", choices=["fetch", "source-stats", "build", "check"])
    ap.add_argument("--install", action="store_true", help="source-stats: write data/cdb/source_stats.json")
    ap.add_argument("--zip", help="fetch: the supplementary files' zip, already downloaded from Europe PMC")
    ap.add_argument("--names", action="store_true", help="build: also fetch UniProt names into work/cdb/aliases.json")
    a = ap.parse_args(argv)
    if a.command == "fetch":
        fetch(a.zip)
    elif a.command == "source-stats":
        cmd_source_stats(a.install)
    elif a.command == "build":
        build(a.names)
    else:
        check()


if __name__ == "__main__":
    main(sys.argv[1:])
