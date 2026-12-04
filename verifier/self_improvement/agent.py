"""Run the self-improvement agent for one benchmark: Claude Code, headless, in a workspace of its own.

The agent is Claude Code (model claude-opus-5-5, effort high in the paper's runs) started with the protocol
(prompts/self_improvement/protocol.md) appended to its system prompt and the start message of
prompts/self_improvement/agent_messages.yaml. If it ends its turn before the benchmark is frozen, its session is resumed
with the resume message and the loop's status (at most MAX_RESUMES times).

The workspace holds the files the protocol lets the agent read, at the paths the protocol names: the protocol as
SELF_IMPROVE.md; a copy of verifier/ in which verifier/loop.py carries, as its docstring, the format of a fix the paper's
agent read (prompts/self_improvement/fix_format.md) above the loop's code; the guideline prompt as
prompts/<bench>/guidelines.yaml; the name lists; the benchmark's curation sources (`SOURCES`, looked up in data/ and then
in work/reference/, where level c puts the documents that cannot be shipped); the benchmark's folder runs/loop/<bench>/
(fixes/, facts/, errors/, specs/); and ./loop, its only command, which runs `loop.py` on that folder and on this run's
records. Claude Code runs with --restricted, which keeps its file tools inside the workspace, and a tool allowlist
(dontAsk), so the records stay out of its reach; Bash's working directory returns to the workspace after each command.
The child process gets HOME, USER, PATH, LANG and TERM only: the agent runs on a Claude Code subscription login.

    python -m verifier.self_improvement.agent run signor [--run NAME] [--model M] [--effort E]

Workspace and records: work/self_improvement/work/<run>/ and work/self_improvement/records/<run>/; at the end the
benchmark's fixes/, facts/ and specs/ are copied to the records. Settings: CLAUDE_CODE_CLI (the `claude` executable),
GLIDE_URLS and VERIFIER_WORKERS (passed to ./loop).
"""

import argparse
import ast
import json
import os
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

import yaml

from verifier import paths, settings
from verifier.self_improvement import loop

AGENT_TEXTS = paths.PROMPTS / "self_improvement"
TOOLS = "Read,Write,Edit,Glob,Grep,Bash"
ALLOWED = ["Read(/{ws}/**)", "Edit(/{ws}/**)", "Bash(./loop *)"]  # //<absolute path>; Edit rules cover Write
MAX_RESUMES = 8
SOURCES = {"signor": ["signor/reference/curation_manual.md", "signor/reference/judging_rules.md"],
           "cdb": ["cdb/reference"]}
NAME_LISTS = ["hgnc/names.json", "signor/aliases.json", "cdb/aliases.json"]
RECORDS, WORKSPACES = loop.DEFAULT / "records", loop.DEFAULT / "work"


def messages():
    return yaml.safe_load(open(AGENT_TEXTS / "agent_messages.yaml"))


def source(rel):
    """A curation source the agent reads: shipped under data/, or placed under work/reference/."""
    for root in (paths.DATA, paths.WORK / "reference"):
        if (root / rel).exists():
            return root / rel
    raise SystemExit(f"{rel} not found in data/ or work/reference/: put the benchmark's curation sources in "
                     "work/reference/ first (docs/level-c-models.md, \"The self-improvement loop's inputs\")")


def loop_file():
    """verifier/loop.py as the agent reads it: the docstring that ran (the format of a fix), then the loop's code."""
    code = (paths.ROOT / "verifier" / "self_improvement" / "loop.py").read_text()
    body = ast.parse(code).body[0]
    rest = "\n".join(code.splitlines()[body.end_lineno:])
    return '"""' + (AGENT_TEXTS / "fix_format.md").read_text() + '"""\n' + rest + "\n"


def workspace(ws, records, bench):
    """The agent's files, at the paths the protocol names."""
    ws.mkdir(parents=True, exist_ok=True)
    shutil.copy(AGENT_TEXTS / "protocol.md", ws / "SELF_IMPROVE.md")
    shutil.copytree(paths.ROOT / "verifier", ws / "verifier", dirs_exist_ok=True,
                    ignore=lambda d, names: [n for n in names if n in ("indra", "__pycache__")])
    (ws / "verifier" / "loop.py").write_text(loop_file())
    (ws / "prompts" / bench).mkdir(parents=True, exist_ok=True)
    shutil.copy(paths.ROOT / loop.BENCH[bench], ws / "prompts" / bench / "guidelines.yaml")
    for rel in [n for n in NAME_LISTS if (paths.DATA / n).exists()] + SOURCES[bench]:
        src, dst = (paths.DATA / rel if rel in NAME_LISTS else source(rel)), ws / "data" / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        (shutil.copytree(src, dst, dirs_exist_ok=True) if src.is_dir() else shutil.copy(src, dst))
    for sub in ("fixes", "facts", "errors", "specs"):
        (ws / "runs" / "loop" / bench / sub).mkdir(parents=True, exist_ok=True)
    env = " ".join(f"{k}={settings.get(k)}" for k in ("GLIDE_URLS", "VERIFIER_WORKERS") if settings.get(k))
    (ws / "loop").write_text(f"#!/bin/sh\n# The loop's commands for this run: ./loop status|errors|test|freeze {bench} [fix.yaml]\n"
                             f"cd '{paths.ROOT}' && exec env {env} '{sys.executable}' -m verifier.self_improvement.agent "
                             f"cmd '{ws}' '{records}' {bench} \"$@\"\n")
    (ws / "loop").chmod(0o755)


def cmd(ws, records, bench, *args):
    """./loop: the loop's command on the workspace's benchmark folder and this run's records; facts code reads the name
    lists in the workspace."""
    if len(args) > 1 and args[1] != bench:
        sys.exit(f"this run is for {bench} only")
    os.chdir(ws)
    loop.main(["--folder", str(Path(ws) / "runs" / "loop"), "--records", str(records), *args])


def status(ws, bench):
    return subprocess.run(["./loop", "status", bench], cwd=ws, capture_output=True, text=True).stdout.strip()


def frozen(records, bench):
    path = Path(records) / "state.json"
    return path.exists() and json.loads(path.read_text()).get(bench, {}).get("frozen") is not None


def call(ws, records, n, message, session, resume, model, effort):
    """One headless Claude Code call; its transcript goes to the records, its seconds and tokens to calls.jsonl."""
    claude = settings.get("CLAUDE_CODE_CLI") or shutil.which("claude")
    if not claude:
        sys.exit("Claude Code (`claude`) not found: install it or set CLAUDE_CODE_CLI")
    env = {k: os.environ[k] for k in ("HOME", "USER", "PATH") if k in os.environ}
    env |= {"LANG": "en_US.UTF-8", "TERM": "xterm-256color",
            "BASH_DEFAULT_TIMEOUT_MS": "5400000", "BASH_MAX_TIMEOUT_MS": "5400000",  # an errors run or a test can be long
            "CLAUDE_BASH_MAINTAIN_PROJECT_WORKING_DIR": "1"}                          # a cd never outlives its command
    command = [claude, "-p", message, "--model", model, "--effort", effort, "--output-format", "json", "--restricted",
               "--safe-mode", "--permission-mode", "dontAsk", "--tools", TOOLS, "--allowedTools", *[a.format(ws=ws) for a in ALLOWED]]
    command += ["--resume", session] if resume else \
        ["--session-id", session, "--append-system-prompt", (ws / "SELF_IMPROVE.md").read_text()]
    start = time.time()
    p = subprocess.run(command, cwd=ws, env=env, capture_output=True, text=True)
    (records / f"agent_{n}.json").write_text(p.stdout or "[]")
    if p.returncode != 0 and not p.stdout:
        sys.exit(f"claude failed ({p.returncode}): {p.stderr[-2000:]}")
    msgs = json.loads(p.stdout)
    result = next(m for m in msgs if m.get("type") == "result")
    tools = {}
    for m in msgs:
        for b in m["message"]["content"] if m.get("type") == "assistant" else []:
            if b.get("type") == "tool_use":
                tools[b["name"]] = tools.get(b["name"], 0) + 1
    u = result.get("usage", {})
    summary = {"call": n, "seconds": round(time.time() - start), "turns": result.get("num_turns"), "subtype": result.get("subtype"),
               "error": result.get("is_error"), "cost_equiv_usd": round(result.get("total_cost_usd") or 0, 2),
               "input": u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0) + u.get("cache_read_input_tokens", 0),
               "output": u.get("output_tokens", 0), "tools": tools,
               "denied": [d.get("tool_name") for d in result.get("permission_denials") or []]}
    with open(records / "calls.jsonl", "a") as f:
        f.write(json.dumps(summary) + "\n")
    print(f"agent call {n}: {summary['seconds']} s, {summary['turns']} turns, {summary['input']:,} in / "
          f"{summary['output']:,} out, tools {tools}, denied {summary['denied']}", flush=True)


def run(args):
    name = args.run or f"{args.bench}_{time.strftime('%Y-%m-%d_%H%M')}"
    ws, records = WORKSPACES / name, RECORDS / name
    records.mkdir(parents=True, exist_ok=True)
    workspace(ws, records, args.bench)
    session, text = str(uuid.uuid4()), messages()
    print(f"run {name}: session {session}, model {args.model}, effort {args.effort}", flush=True)
    call(ws, records, 0, text["start"].format(bench=args.bench), session, False, args.model, args.effort)
    for n in range(1, MAX_RESUMES + 1):
        print(f"  {status(ws, args.bench)}", flush=True)
        if frozen(records, args.bench):
            break
        call(ws, records, n, text["resume"].format(status=status(ws, args.bench), bench=args.bench),
             session, True, args.model, args.effort)
    for sub in ("fixes", "facts", "specs"):
        shutil.copytree(ws / "runs" / "loop" / args.bench / sub, records / sub, dirs_exist_ok=True)
    print(f"end: {status(ws, args.bench)}; fixes, facts and specs copied to {records}/", flush=True)


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "cmd":
        return cmd(*sys.argv[2:])
    parser = argparse.ArgumentParser(prog="python -m verifier.self_improvement.agent", description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="what", required=True)
    r = sub.add_parser("run")
    r.add_argument("bench", choices=sorted(loop.BENCH))
    r.add_argument("--run", help="run name (default: <bench>_<date>_<time>)")
    r.add_argument("--model", default="claude-opus-5-5")
    r.add_argument("--effort", default="high")
    run(parser.parse_args())


if __name__ == "__main__":
    main()
