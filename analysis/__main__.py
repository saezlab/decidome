"""Every number, results file and table of the paper from the shipped answers: `python -m analysis`.

Runs the analysis modules in a fixed order, each of which saves outputs/results/<module>.json and records the numbers
it computes in the ledger: first the benchmark areas, then INDRA and the PLN case study; then the numbers the paper
takes from the literature (analysis/external.yaml); then it writes the ledger (outputs/numbers.json and
outputs/numbers.tsv) and the Supplementary Tables (outputs/tables/*.tex; analysis/indra.py writes
indra_categories.tex itself). The figures are drawn afterwards from outputs/results/ by `python -m figures`.

Needs work/proclaim/labels.json, which `python -m build.proclaim labels` derives offline from the shipped ProClaim-eval
archive (`make paper` runs it first).

    python -m analysis                        every module, the ledger and the tables
    python -m analysis --only indra,pln       only these modules; the ledger keeps the other modules' numbers from
                                              the last full run, and the tables are rewritten when their inputs exist
    python -m analysis --list                 the modules, in the order they run
"""

import argparse
import importlib
import json
import sys
import time

import yaml

from analysis import ledger
from verifier import paths

MODULES = ("benchmarks", "comparison", "errors", "thresholds", "fulltext", "cost_time", "decision_models",
           "self_improvement", "later_runs", "batching", "indra", "pln")
EXTERNAL = paths.ROOT / "analysis" / "external.yaml"
EXTERNAL_SOURCE = "analysis/external.yaml"


def record_external():
    """Record the numbers taken from the literature and model cards, each with its citation key as the source."""
    for key, entry in yaml.safe_load(open(EXTERNAL)).items():
        value = tuple(entry["value"]) if isinstance(entry["value"], list) else entry["value"]
        ledger.record(key, value, fmt=entry["fmt"], source=f"{EXTERNAL_SOURCE}:{entry['cite']}")


def keep_previous(modules_run):
    """With --only: put back the entries of the modules that did not run, from the last outputs/numbers.json."""
    path = paths.OUTPUTS / "numbers.json"
    if not path.exists():
        return 0
    sources = {importlib.import_module(f"analysis.{m}").SOURCE for m in modules_run} | {EXTERNAL_SOURCE}
    kept = 0
    for e in json.load(open(path)):
        if e["source"].split(":")[0] in sources or e["key"] in {x["key"] for x in ledger.entries()}:
            continue
        value = tuple(e["value"]) if isinstance(e["value"], list) else e["value"]
        ledger.record(e["key"], value, fmt=e["fmt"], source=e["source"], ci=e["ci"], n=e["n"], inputs=e["inputs"],
                      level=e["level"])
        kept += 1
    return kept


def write_tables(complete):
    from analysis import tables
    needed = [paths.OUTPUT_RESULTS / f"{m}.json" for m in MODULES if m not in ("indra", "pln")]
    if not complete and not all(p.exists() for p in needed):
        print("tables: not written (run every module once first)")
        return []
    written = tables.write_all()
    for p in written:
        print("wrote", p.relative_to(paths.ROOT))
    return written


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m analysis", description=__doc__.split("\n\n")[0])
    parser.add_argument("--only", help="comma-separated modules to run (default: all, in order)")
    parser.add_argument("--list", action="store_true", help="print the modules in the order they run")
    args = parser.parse_args(argv)
    if args.list:
        print("\n".join(MODULES))
        return 0
    chosen = MODULES
    if args.only:
        wanted = [m.strip() for m in args.only.split(",") if m.strip()]
        unknown = [m for m in wanted if m not in MODULES]
        if unknown:
            parser.error(f"unknown module(s): {', '.join(unknown)}; known: {', '.join(MODULES)}")
        chosen = tuple(m for m in MODULES if m in wanted)
    ledger.clear()
    start = time.time()
    for name in chosen:
        t = time.time()
        importlib.import_module(f"analysis.{name}").main()
        print(f"{name}: {time.time() - t:.0f} s", flush=True)
    record_external()
    if chosen != MODULES:
        print(f"kept {keep_previous(chosen)} numbers of the other modules from the last full run")
    json_path, tsv_path = ledger.write()
    print(f"ledger: {len(ledger.entries())} numbers in {json_path.relative_to(paths.ROOT)} and "
          f"{tsv_path.relative_to(paths.ROOT)}")
    write_tables(chosen == MODULES)
    print(f"done in {time.time() - start:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
