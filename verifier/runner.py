"""Answer statements in parallel and keep each answer as a JSON line with a fingerprint of its statement.

Each answer line carries `input`, a fingerprint of the statement it answered (`fingerprint`: every field as passed to
the method, texts included). An answer is reused only while its statement is unchanged: a statement whose text or
fields changed (after a rebuild, for example) is answered again and its old line dropped; lines without a fingerprint
count as changed. Lines of statements not in this call (other folds) are kept. The same fingerprint lets a rebuilt
statement be compared with the shipped answers (`input`), statement by statement.
"""

import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from verifier import settings


def fingerprint(statement):
    """12 hex digits of the SHA-1 of the statement as passed to the method: every field, keys sorted."""
    return hashlib.sha1(json.dumps(statement, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:12]


def load(out_path, statements):
    """{statement id: answer} from out_path, only for these statements and only where the statement is unchanged."""
    out_path = Path(out_path)
    if not out_path.exists():
        return {}
    current = {s["claim_id"]: fingerprint(s) for s in statements}
    done = {}
    for line in open(out_path):
        record = json.loads(line)
        cid = record["claim_id"]
        if cid in current and record.get("input") == current[cid]:
            done[cid] = record
    return done


def run_cached(statements, fn, out_path, workers=None):
    """Call fn(statement) -> dict for the statements without a current answer in out_path; {statement id: answer}.
    `workers` (default: the setting VERIFIER_WORKERS, else 8) statements are answered at a time; a statement whose
    call fails is reported and left out, so running again asks it again."""
    workers = workers or int(settings.get("VERIFIER_WORKERS", 8))
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    current = {s["claim_id"]: fingerprint(s) for s in statements}
    done, kept, stale = {}, [], 0
    if out_path.exists():
        for line in open(out_path):
            record = json.loads(line)
            cid = record["claim_id"]
            if cid not in current:
                kept.append(line)
            elif record.get("input") == current[cid]:
                done[cid] = record
                kept.append(line)
            else:
                stale += 1
        if stale:
            out_path.write_text("".join(kept))
            print(f"  {out_path.name}: {stale} answers to changed statements dropped; they are asked again")
    todo = [s for s in statements if s["claim_id"] not in done]
    with open(out_path, "a") as f, ThreadPoolExecutor(workers) as pool:
        futures = {pool.submit(fn, s): s for s in todo}
        for i, future in enumerate(as_completed(futures), 1):
            s = futures[future]
            try:
                record = {"claim_id": s["claim_id"], "input": current[s["claim_id"]], **future.result()}
            except Exception as error:
                print(f"  {s['claim_id']} failed: {error}")
                continue
            done[s["claim_id"]] = record
            f.write(json.dumps(record) + "\n")
            f.flush()
            if sys.stderr.isatty():
                print(f"  {i}/{len(todo)} {s['claim_id']}", end="\r", file=sys.stderr)
    if todo and sys.stderr.isatty():
        print(file=sys.stderr)
    return {s["claim_id"]: done[s["claim_id"]] for s in statements if s["claim_id"] in done}
