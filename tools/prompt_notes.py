"""The Supplementary Note on the benchmarks' prompts, from the prompt files: write its LaTeX, or check the manuscript's.

The note prints, as the decision model receives them, the plain question (prompts/plain_question.yaml), the SIGNOR and
connectomeDB2025 guideline prompts (prompts/<benchmark>/guideline_prompt.yaml) with each line's source and kind
(prompts/<benchmark>/rule_sources.yaml), and the fix the SIGNOR optimised prompt adds (prompts/signor/fix_X1.yaml).
Every other prompt of the study is documented in prompts/README.md and is not in the manuscript.

    python tools/prompt_notes.py                      write outputs/prompt_notes/prompts.tex (the note's prompt blocks)
    python tools/prompt_notes.py --check FILE.tex     check that the manuscript's note prints every element of the
                                                      prompt files, word for word and in order

The check compares text, not typesetting: both sides are reduced to plain words (LaTeX commands and braces removed,
quotes, dashes and ellipses unified, spaces collapsed), and each element (a question line, its source and kind, an
answer, a field of the fix) must occur in the note after the previous one. Exit status 1 if one does not.
"""

import argparse
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
PROMPTS = ROOT / "prompts"
OUT = ROOT / "outputs" / "prompt_notes" / "prompts.tex"
FIELDS = ("full_text", "figure_legends", "paper_title", "paper_abstract", "paper_fulltext", "paper_figure_legends",
          "claim", "title", "abstract")
FIX_FIELDS = ("id", "cluster", "errors", "cause", "kind", "rule", "expected")


def load(path):
    return yaml.safe_load(open(path))


def elements():
    """The note's elements in the order the note prints them: (label, text as in the prompt files)."""
    out = [("plain question", load(PROMPTS / "plain_question.yaml")["question"])]
    for bench in ("signor", "cdb"):
        prompt = load(PROMPTS / bench / "guideline_prompt.yaml")
        sources = load(PROMPTS / bench / "rule_sources.yaml")
        lines = prompt["final"]["question"]["instructions"].split("\n")
        if len(lines) != len(sources["lines"]):
            raise SystemExit(f"{bench}: {len(lines)} lines in the prompt, {len(sources['lines'])} in rule_sources.yaml")
        for text, src in zip(lines, sources["lines"]):
            out.append((f"{bench} line {src['line']}", text))
            out.append((f"{bench} line {src['line']} source", f"Source: {src['source']} Kind: {src['kind']}"))
        for key, text in prompt["final"]["options"].items():
            out.append((f"{bench} answer {key}", f"{key}: {text}"))
        if "answers" in sources:
            out.append((f"{bench} answers source", f"Source: {sources['answers']['source']}"))
    fix = load(PROMPTS / "signor" / "fix_X1.yaml")
    for field in FIX_FIELDS:
        out.append((f"fix X1 {field}", f"{field}: {fix[field]}"))
    return out


# ------------------------------------------------------------------------------------------------- plain words

def plain(text, tex=False):
    """Text reduced to plain words; tex: the text is LaTeX (commands and grouping braces are removed)."""
    t = text
    if tex:
        for a, b in (("\\{", "\x01"), ("\\}", "\x02"), ("\\_", "_"), ("\\%", "%"), ("\\&", "&"), ("\\#", "#"),
                     ("\\textbackslash", "\\"), ("\\ldots\\ ", "... "), ("\\ldots", "..."), ("\\S", "§"),
                     ("\\,", ""), ("\\\\", " "), ("~", " ")):
            t = t.replace(a, b)
        t = re.sub(r"\\(texttt|textit|textup|emph|textbf|textsc|mbox|small)\b\s*", "", t)
        t = re.sub(r"\\(item|quad|qquad|par|hspace\*?\{[^}]*\})", " ", t)
        t = t.replace("{", "").replace("}", "").replace("\x01", "{").replace("\x02", "}")
        t = t.replace("```", "\"'").replace("'''", "'\"")  # a single quote next to a double one
        t = t.replace("``", '"').replace("''", '"').replace("`", "'")
    for a, b in (("“", '"'), ("”", '"'), ("‘", "'"), ("’", "'"), ("—", "-"), ("–", "-"), ("--", "-"), ("…", "...")):
        t = t.replace(a, b)
    return re.sub(r"\s+", " ", t).strip()


def note_of(manuscript):
    """The text of the Supplementary Note that holds the benchmarks' prompts."""
    text = Path(manuscript).read_text()
    start = text.index("\\label{sn:prompts}")
    end = text.find("\\suppnote{", start)
    return text[start:end if end != -1 else len(text)]


def check(manuscript):
    """Elements the manuscript's note does not print in order: [(label, text)]."""
    note = plain(note_of(manuscript), tex=True)
    missing, at = [], 0
    for label, text in elements():
        want = plain(text)
        found = note.find(want, at)
        if found == -1:
            missing.append((label, want))
        else:
            at = found + len(want)
    return missing


# ------------------------------------------------------------------------------------------------- LaTeX

def latex(text):
    """A line of a prompt file typeset as the note prints it: placeholders and field names in typewriter type,
    quotes and ellipses as LaTeX writes them."""
    t = text.replace("\\", "\\textbackslash{}")
    for a, b in (("_", "\\_"), ("%", "\\%"), ("&", "\\&"), ("#", "\\#"), ("§", "\\S")):
        t = t.replace(a, b)
    t = re.sub(r"\{(\w+)\}", lambda m: "\x01" + m.group(1) + "\x02", t)
    t = t.replace("{", "\\{").replace("}", "\\}")
    t = re.sub("\x01(\\w+)\x02", r"\\texttt{\\{\1\\}}", t)
    for field in FIELDS:
        t = re.sub(r"(?<![\w{\\])" + re.escape(field.replace("_", "\\_")) + r"(?![\w}])",
                   lambda m: "\\texttt{" + m.group(0) + "}", t) if "_" in field else t
    t = t.replace("“", "``").replace("”", "''").replace("‘", "`").replace("’", "'")
    t = re.sub(r"(^|[\s(/])'", r"\1`", t)
    t = t.replace(" ... ", " \\ldots\\ ").replace("...", "\\ldots").replace("–", "--")
    return t


def write(path=OUT):
    parts = {}
    for label, text in elements():
        parts.setdefault(label.split(" ")[0], []).append((label, text))
    lines = ["% written by tools/prompt_notes.py from prompts/; the note's prompt blocks", ""]
    lines += ["\\paragraph{The plain question.}", "\\begin{quote}\\small", latex(parts["plain"][0][1]), "\\end{quote}", ""]
    for bench, name in (("signor", "SIGNOR"), ("cdb", "connectomeDB2025")):
        lines += [f"\\paragraph{{The {name} guideline prompt.}}", "\\begin{enumerate}[leftmargin=2em]\\small"]
        items = parts[bench]
        answers = [t for label, t in items if " answer " in label]
        answers_source = [t for label, t in items if label.endswith("answers source")]
        body = [(label, t) for label, t in items if " line " in label]
        for (label, text), (_, source) in zip(body[0::2], body[1::2]):
            lines += [f"  \\item {latex(text)}\\\\", f"  \\textit{{{latex(source)}}}"]
        lines += ["\\end{enumerate}", "Answers:", "\\begin{quote}\\small"]
        rows = [f"\\texttt{{{a.split(': ', 1)[0]}}}: {latex(a.split(': ', 1)[1])}" for a in answers]
        rows += [f"\\textit{{{latex(s)}}}" for s in answers_source]
        lines += [r + ("\\\\" if i < len(rows) - 1 else "") for i, r in enumerate(rows)]
        lines += ["\\end{quote}", ""]
    lines += ["\\paragraph{The fix in the SIGNOR optimised prompt.}", "\\begin{quote}\\small"]
    for label, text in parts["fix"]:
        field, value = text.split(": ", 1)
        lines += [f"\\texttt{{{field}:}} {latex(value)}", ""]
    lines[-1] = "\\end{quote}"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n")
    return path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--check", metavar="MAIN_TEX", help="check the manuscript's note against the prompt files")
    args = parser.parse_args(argv)
    if args.check:
        missing = check(args.check)
        n = len(elements())
        for label, text in missing:
            print(f"not in the manuscript's note (in order): {label}: {text[:160]}")
        print(f"{n - len(missing)} of {n} prompt elements printed word for word in the manuscript's note")
        return 1 if missing else 0
    print("wrote", write().relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
