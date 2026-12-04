"""Scan the repository before it is published: no keys, private hosts or paths, personal data, or files that must
not ship; and, when they are given, none of the maintainers' private words or patterns.

    python tools/scan_release.py                      scan every file git would publish (or every file, outside git)
    python tools/scan_release.py --private FILE       also fail on the words in FILE (one per line): the maintainers'
                                                      names, logins, groups and machines, kept outside the repository
    python tools/scan_release.py --patterns FILE      also fail on the regular expressions in FILE (one per line,
                                                      optionally "name<TAB>expression"), kept outside the repository
    SCAN_PRIVATE_WORDS=a,b, SCAN_PRIVATE_FILE=FILE, SCAN_PATTERNS_FILE=FILE   the same from the environment
                                                      (`make scan` passes the environment on)

What it checks (the patterns are below):
  - keys and credentials (API keys, tokens, private keys, bearer and header values, secret assignments, URLs with
    credentials or signatures);
  - private infrastructure (compute nodes, job ids, local servers, internal hosts, host:port pairs, IP addresses,
    batch-scheduler accounts and partitions, Overleaf projects) and any URL host outside an allow-list of public hosts;
  - private paths (home and scratch folders) and e-mail addresses;
  - files that must not ship (.env files, request caches, the papers' texts and passages);
  - the private words and patterns given, if any: without them, nothing that only the maintainers know is looked for,
    and the scan says so;
  - for review, not failure: text fields over 200 characters in JSON files, which a person reads once to see that none
    quotes a paper.
A hit fails the scan unless ALLOW lists its file and pattern with the reason. Binary files (PDF, PNG, zip, gzip) are
scanned for keys, paths, hosts, e-mail addresses and private words in their readable strings only. Exit status 1 on
any hit.
"""

import argparse
import fnmatch
import json
import os
import re
import subprocess
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

CREDENTIALS = {
    "anthropic key": r"sk-ant-[A-Za-z0-9_-]{20,}",
    "openai-style key": r"(?<![A-Za-z0-9])sk-[A-Za-z0-9_-]{16,}",
    "aws key id": r"(?<![A-Z0-9])(AKIA|ASIA)[0-9A-Z]{16}(?![A-Z0-9])",
    "bedrock key": r"ABSK[A-Za-z0-9+/=]{20,}",
    "aws variable": r"(AWS_BEARER_TOKEN_BEDROCK|AWS_SECRET_ACCESS_KEY|AWS_SESSION_TOKEN)[ \t]*=[ \t]*[^\s#]",
    "google key": r"AIza[0-9A-Za-z_-]{35}",
    "github token": r"gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{20,}",
    "hugging face token": r"(?<![A-Za-z0-9])hf_[A-Za-z0-9]{30,}",
    "slack token": r"xox[abposr]-[A-Za-z0-9-]{10,}",
    "jwt": r"eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}",
    "private key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "bearer": r"(?i)bearer\s+[A-Za-z0-9._~+/=-]{16,}",
    "header value": r"(?i)[\"']?(x-api-key|authorization|api-key)[\"']?\s*[:=]\s*[\"'][A-Za-z0-9._~+/=-]{16,}[\"']",
    "secret assignment": r"(?i)\b[A-Z0-9_]*(API_?KEY|SECRET|TOKEN|PASSWORD|PASSWD)\b[\"']?[ \t]*[:=][ \t]*[\"']?"
                         r"(?!\$|os\.|settings\.|None\b|\{)[A-Za-z0-9._~+/=-]{12,}",
    "url with credentials": r"https?://[^/\s:@]+:[^/\s@]+@",
    "signed url": r"(?i)[?&](x-amz-signature|x-amz-credential|x-amz-security-token|signature|sig|access_token|api_key|"
                  r"apikey|token|key)=[^&\s\"'<>]{8,}",
}
INFRASTRUCTURE = {
    "compute node": r"(?i)\b[a-z0-9]+(-[a-z0-9]+)*-(gpu|cn|node)-?\d{2,4}\b",
    "job id": r"(?i)\b(node|job|jobid)=\S+|(?i:\bjob \d{6,}\b)",
    "local server": r"(?i)\b(localhost|127\.0\.0\.1|0\.0\.0\.0)(:\d{2,5})?",
    "internal host": r"(?i)\b[a-z0-9.-]+\.(internal|local|lan|corp|svc|cluster)\b(?![\w(])(:\d{2,5})?",
    "host:port": r"\b[a-z0-9.-]+\.[a-z]{2,}:\d{4,5}\b",
    "private ip address": r"(?<![\d.])(10\.\d{1,3}|172\.(1[6-9]|2\d|3[01])|192\.168|127\.\d{1,3})(\.\d{1,3}){2}(?![\d.])",
    "overleaf": r"git\.overleaf\.com/[0-9a-f]{12,}|overleaf\.com/project/[0-9a-f]{12,}",
    "slurm account": r"#SBATCH\s+(--account|-A|--partition|-p|--qos|--reservation)",
    "gateway host": r"(?i)https?://[^\s\"'/]*(gateway|litellm|proxy|internal)[^\s\"'/]*",
}
PEOPLE = {
    "private path": r"/Users/[^/\s]+|/home/[^/\s]+|/homes/[^/\s]+|/(gpfs|hps|nfs|lustre|scratch)/|/private/(tmp|var)/"
                    r"|/Volumes/|[A-Z]:\\Users\\|~/(Projects|Code|Library|Desktop|Downloads|Documents)\b"
                    r"|~/[A-Za-z0-9._-]+\.sh\b",
    "e-mail": r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}",
    "github handle": r"(?i)github\.com/[A-Za-z0-9-]+",
}
BINARY = {".pdf", ".png", ".zip", ".gz", ".xlsx", ".docx", ".sqlite", ".jpg", ".jpeg"}
PUBLIC_HOSTS = {
    "www.ebi.ac.uk", "europepmc.org", "pubmed.ncbi.nlm.nih.gov", "www.ncbi.nlm.nih.gov", "eutils.ncbi.nlm.nih.gov",
    "www.uniprot.org", "rest.uniprot.org", "ftp.uniprot.org", "www.genenames.org", "storage.googleapis.com",
    "github.com", "raw.githubusercontent.com", "huggingface.co", "omnipathdb.org", "doi.org", "creativecommons.org",
    "signor.uniroma2.it", "web.archive.org", "zenodo.org", "www.nlm.nih.gov", "docs.fastino.ai", "docs.z.ai",
    "platform.claude.com", "developers.openai.com", "bioregistry.io", "semantic.farm", "omnipath.sysbioverse.org",
    "academic.oup.com", "www.gnu.org", "fsf.org", "indra.readthedocs.io", "docs.astral.sh", "matplotlib.org", "www.w3.org",
    "discovery.indra.bio", "db.indra.bio", "cairographics.org", "graphviz.org", "www.graphviz.org", "pypi.org",
    "download.pytorch.org", "files.pythonhosted.org", "astral.sh", "cdn.jsdelivr.net", "spdx.org", "citation-file-format.github.io",
    "www.python.org", "docs.github.com", "artificialanalysis.ai", "rest.ensembl.org", "www.ensembl.org",
    "bioportal.bioontology.org", "identifiers.org",
}
GITHUB_ORGS = {"saezlab", "bioinfo-ycu", "gyorilab", "sorgerlab", "indralab", "omnijev", "astral-sh",
               "huggingface", "citation-file-format", "fastino", "baselabs", "perplexity-ai"}
TEXT_FIELDS = {"abstract", "fulltext", "full_text", "paragraphs", "captions", "passages", "sentence", "sentences",
               "text", "evidence", "why_false", "reason", "comment", "curator_comment", "note", "no_answer", "quote"}
FORBIDDEN = re.compile(r"(^|/)(papers\.json|fulltext\.json|passages_[^/]*\.json|medcpt\.json|candidates\.jsonl|"
                       r"items\.jsonl|[^/]*_review\.csv|seed\.json|requests\.sqlite|\.env|[^/]*\.env|\.DS_Store|"
                       r"settings\.env)$|(^|/)(errors|\.claude|work|outputs)/")
ALLOWED_ENV = {"settings.example.env"}
SKIP = {".git", ".venv", "work", "outputs", "__pycache__", ".pytest_cache", ".ruff_cache", ".mypy_cache"}

ALLOW = [  # (file glob, pattern name, reason): hits that are intended. "private pattern" stands for any pattern
    #         of a --patterns file
    ("serving/*", "local server", "the servers listen on the loopback address by default"),
    ("serving/*", "private ip address", "the loopback address, the servers' default"),
    ("uv.lock", "private ip address", "package version numbers with four parts, not addresses"),
    ("settings.example.env", "local server", "explains the default address"),
    ("prompts/self_improvement/*", "private pattern", "the agent's texts, byte for byte as it read them"),
    ("verifier/self_improvement/loop.py", "private pattern", "the loop's forbidden-word list, as it was enforced"),
    ("data/proclaim/SOURCE.md", "secret assignment", "the archive password that ProClaim-eval's authors publish"),
    ("build/proclaim.py", "secret assignment", "the archive password that ProClaim-eval's authors publish"),
    ("tools/scan_release.py", "*", "the patterns themselves"),
    ("tests/acceptance/*", "*", "test strings of the patterns"),
]


def files_to_scan(root):
    """The files a publication would contain: git's tracked and untracked-but-not-ignored files, or, outside git,
    every file except the folders git ignores."""
    if (root / ".git").exists():
        out = subprocess.run(["git", "-C", str(root), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                             capture_output=True, text=True, check=True).stdout
        return sorted(p for p in out.split("\0") if p and (root / p).is_file())
    found = []
    for folder, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP]
        for n in names:
            rel = os.path.relpath(os.path.join(folder, n), root)
            if not n.endswith(".pyc") and n != ".DS_Store" and n != "settings.env":
                found.append(rel)
    return sorted(found)


def readable(path):
    """The text to scan and whether the file is binary."""
    data = path.read_bytes()
    if path.suffix == ".zip":
        try:
            return "\n".join(zipfile.ZipFile(path).namelist()), True
        except zipfile.BadZipFile:
            pass
    if path.suffix in BINARY or b"\0" in data[:4096]:
        return "\n".join(m.decode() for m in re.findall(rb"[\x20-\x7e]{16,}", data)), True
    return data.decode("utf-8", errors="replace"), False


def allowed(rel, name, private_patterns=()):
    return any(fnmatch.fnmatch(rel, g) and (p == "*" or p == name or (p == "private pattern" and name in
                                                                      private_patterns)) for g, p, _ in ALLOW)


def walk_json(x, key=""):
    if isinstance(x, dict):
        for k, v in x.items():
            yield from walk_json(v, k)
    elif isinstance(x, list):
        for v in x:
            yield from walk_json(v, key)
    else:
        yield key, x


def scan(root=ROOT, private=(), extra=None):
    """(files scanned, hits by pattern name, text fields to review, URL hosts). `private`: words to fail on;
    `extra`: {name: regular expression} of private patterns to fail on (`private_patterns`)."""
    extra = dict(extra or {})
    patterns = {**CREDENTIALS, **INFRASTRUCTURE, **PEOPLE, **extra}
    if private:
        patterns["private name"] = r"(?i)\b(" + "|".join(re.escape(w) for w in private) + r")\b"
    binary_ok = set(CREDENTIALS) | {"private path", "e-mail", "private name", "gateway host"}
    hits, review, hosts = defaultdict(list), Counter(), Counter()
    files = files_to_scan(root)
    for rel in files:
        if FORBIDDEN.search(rel) and Path(rel).name not in ALLOWED_ENV:
            hits["file that must not ship"].append(rel)
        text, binary = readable(root / rel)
        for name, pattern in patterns.items():
            if binary and name not in binary_ok:
                continue
            for m in re.finditer(pattern, text):
                s = m.group(0)
                if name == "github handle" and s.split("/")[-1].lower() in GITHUB_ORGS:
                    continue
                if name == "e-mail" and ("noreply" in s or s.endswith("@example.org")):
                    continue
                if allowed(rel, name, extra):
                    continue
                line = text.count("\n", 0, m.start()) + 1
                hits[name].append(f"{rel}:{line}: {s[:80]}")
        if not binary:
            for m in re.finditer(r"https?://([^/\s\"'<>)`\]}]+)", text):
                host = m.group(1).lower().rstrip(".,;:").split(":")[0]
                if host.startswith("$") or host.endswith(".example") or host in ("a", "b"):
                    continue  # a variable, or the reserved example domain of the tests
                hosts[host] += 1
                if host not in PUBLIC_HOSTS and not allowed(rel, "host") and \
                        f"{rel}: {host}" not in hits["host not on the public list"]:
                    hits["host not on the public list"].append(f"{rel}: {host}")
        if rel.endswith((".json", ".jsonl")) and not binary:
            try:
                records = [json.loads(x) for x in text.splitlines() if x.strip()] if rel.endswith(".jsonl") \
                    else [json.loads(text)]
            except json.JSONDecodeError:
                continue
            for r in records:
                for k, v in walk_json(r):
                    if isinstance(v, str) and len(v) > 200 and k.lower() in TEXT_FIELDS:
                        review[f"{rel} [{k}]"] += 1
    return files, hits, review, hosts


def private_words(path=None):
    """The private words: SCAN_PRIVATE_WORDS (comma-separated), and the lines of `path` or of SCAN_PRIVATE_FILE."""
    words = [w.strip() for w in os.environ.get("SCAN_PRIVATE_WORDS", "").split(",") if w.strip()]
    path = path or os.environ.get("SCAN_PRIVATE_FILE")
    if path:
        words += [w.strip() for w in Path(path).read_text().splitlines() if w.strip() and not w.startswith("#")]
    return words


def private_patterns(path=None):
    """{name: regular expression} from `path` or SCAN_PATTERNS_FILE: one per line, "name<TAB>expression" or the
    expression alone; lines starting with # are comments."""
    path = path or os.environ.get("SCAN_PATTERNS_FILE")
    found = {}
    for n, line in enumerate(Path(path).read_text().splitlines() if path else [], 1):
        if not line.strip() or line.startswith("#"):
            continue
        name, _, expression = line.partition("\t") if "\t" in line else (f"private pattern {n}", "", line)
        re.compile(expression)
        found[name.strip()] = expression.strip()
    return found


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", default=str(ROOT), help="the tree to scan (default: this repository)")
    parser.add_argument("--private", help="a file outside the repository with private words, one per line")
    parser.add_argument("--patterns", help="a file outside the repository with private regular expressions, one per line")
    args = parser.parse_args(argv)
    words, extra = private_words(args.private), private_patterns(args.patterns)
    files, hits, review, hosts = scan(Path(args.root).resolve(), words, extra)
    for name, found in sorted(hits.items()):
        print(f"FAIL {name}: {len(found)}")
        for h in found[:20]:
            print(f"     {h}")
        if len(found) > 20:
            print(f"     ... {len(found) - 20} more")
    if review:
        print("review, not a failure: JSON text fields over 200 characters, for a person to read once and see that none "
              "quotes a paper:")
        for k, n in sorted(review.items()):
            print(f"     {k}: {n}")
    print(f"scanned {len(files)} files; URL hosts: {len(hosts)}, all public" if not
          hits.get("host not on the public list") else f"scanned {len(files)} files")
    print(f"private words checked: {len(words)}" + ("" if words else
          " (none given, so names of people, groups and machines were not looked for: give them in a file outside the "
          "repository with --private FILE, or SCAN_PRIVATE_WORDS=a,b)"))
    print(f"private patterns checked: {len(extra)}" + ("" if extra else
          " (none given: --patterns FILE or SCAN_PATTERNS_FILE)"))
    print("clean" if not hits else f"{sum(len(v) for v in hits.values())} hits")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
