"""The Supplementary Tables of the benchmark analyses as LaTeX, from the results the analysis modules saved.

Each table is one or more booktabs tabulars with no table environment or caption (the manuscript inputs them under its
own captions), and every value followed by its 95% interval is written \\ci{value}{low--high} (in calibration.tex
\\ci{value}{low to high}, as printed), a macro the manuscript defines. Files, as the manuscript inputs them from
tables/:

  metrics.tex   ed:metrics   every metric of every model and prompt, rejection positive (analysis/comparison.py)
  paired.tex    ed:paired    paired differences: the steps of the prompt, and each language model minus the decision
                             model (analysis/comparison.py)
  calibration.tex  st:calibration  the decision model and the three language models, each on the statements it
                             answered: mean confidence, accuracy and calibration error, against the decision model's
                             calibration error on the same statements (analysis/thresholds.py)
  tokens.tex    st:tokens    tokens read and written per statement, cost and time (analysis/cost_time.py)
  models.tex    st:models    the two other decision models against GLiDE (analysis/decision_models.py, and GLiDE's
                             steps from analysis/comparison.py)
  fixes.tex     st:fixes     the fixes the self-improvement loop tested (analysis/self_improvement.py)
  proclaim.tex  st:proclaim  ProClaim-eval by kind of statement (analysis/errors.py)
  proclaim_models.tex  st:proclaimmodels  the decision model and the three language models on ProClaim-eval, each with
                             the plain question and the optimised prompt; an asterisk on the prompt each is shown with
                             (analysis/comparison.py)
  excluded.tex  st:excluded  the excluded SIGNOR records (analysis/errors.py)
  fulltext.tex  st:fulltext  every model on statements with and without an open-access full text (analysis/fulltext.py)

The table of INDRA's error categories (indra_categories.tex) is written by analysis/indra.py. Labels are British
English, as printed. Reads outputs/results/*.json; writes outputs/tables/*.tex, and all_tables.tex, a standalone LaTeX
file that defines \\ci as the manuscript does and prints every table under a short title (`pdflatex all_tables.tex`
in outputs/tables/; needs LaTeX).

    python -m analysis.tables
"""

import json

from analysis.comparison import BENCHMARK, NAME
from verifier import paths

HEADER = "% written by analysis/tables.py; do not edit"
PROMPT = {"plain": "Plain question", "guideline": "Guideline prompt", "guideline_passages": "Guideline, MedCPT",
          "optimized": "Optimised prompt", "optimized_abstract": "Optimised prompt, abstract alone",
          "guideline_abstract": "Guideline, abstract alone"}
STEP = {"rules": "Rules: guideline prompt $-$ plain question", "passages": "Passages: MedCPT passages $-$ full text",
        "fix": "Fix: optimised $-$ guideline, MedCPT", "primary": "Optimised prompt $-$ plain question",
        "paper": "Paper $-$ abstract alone"}
METRICS = ["accuracy", "sensitivity", "specificity", "precision", "auprc", "auroc", "brier"]
SHARES = ("accuracy", "sensitivity", "specificity", "precision")  # printed as percentages
TABLE_STEPS = ("rules", "passages", "fix")


def results(name):
    return json.load(open(paths.OUTPUT_RESULTS / f"{name}.json"))


def num(x, signed=False):
    """A share as a percentage with one decimal, the minus sign in LaTeX."""
    x = round(100 * x, 1) + 0.0
    return (f"{x:+.1f}" if signed else f"{x:.1f}").replace("-", "$-$")


def ci(value, interval, signed=False):
    return rf"\ci{{{num(value, signed)}}}{{{num(interval[0])}--{num(interval[1])}}}"


def tabular(spec, header, body):
    return "\n".join([rf"\begin{{tabular}}{{{spec}}}", r"\toprule", header, r"\midrule"] + body
                     + [r"\bottomrule", r"\end{tabular}"]) + "\n"


def optimized_method(bench):
    return "optimized" if bench == "signor" else "guideline_passages"


# ------------------------------------------------------------------------------------------------- ed:metrics

def shown(row, m):
    """A metric as printed: percentages to one decimal, AUPRC, AUROC and Brier to three."""
    return f"{100 * row[m]:.1f}" if m in SHARES else f"{row[m]:.3f}"


def marks(rows):
    """{(row index, metric): "best" | "second"} within a block of rows: per metric, the best printed value (ties all
    best) and the next one; lower is better for Brier, higher for the rest."""
    out = {}
    for m in METRICS:
        values = sorted({float(shown(r, m)) for r in rows}, reverse=m != "brier")
        for i, r in enumerate(rows):
            v = float(shown(r, m))
            if v == values[0]:
                out[i, m] = "best"
            elif len(values) > 1 and v == values[1]:
                out[i, m] = "second"
    return out


def metric_cell(row, m, mark=None):
    lo, hi = row[m + "_ci"]
    f = (lambda v: f"{100 * v:.1f}") if m in SHARES else (lambda v: f"{v:.3f}")
    v = {"best": rf"\textbf{{{shown(row, m)}}}", "second": rf"\underline{{{shown(row, m)}}}"}.get(mark, shown(row, m))
    return rf"\ci{{{v}}}{{{f(lo)}--{f(hi)}}}"


def metrics():
    """Per benchmark, the validation set then the test half; each model's name on its first row; in each block and
    column the best value bold and the second underlined."""
    c = results("comparison")
    lines = [r"\begin{tabular}{@{}ll*{7}{l}@{}}", r"\toprule",
             r"Model & Prompt & Accuracy (\%) & Sensitivity (\%) & Specificity (\%) & Precision (\%) & AUPRC & AUROC "
             r"& Brier \\"]
    for bench, title in BENCHMARK.items():
        lines += [r"\midrule", rf"\multicolumn{{9}}{{@{{}}l}}{{\textbf{{{title}}}}} \\"]
        validation = [("glide", m, s) for m, s in c["validation"][bench].items()]
        test = [(model, m, runs[m]["reject"]) for model, runs in c["test"][bench].items() for m in runs
                if "reject" in runs[m]]
        for block, title_, rows in (("validation", "Validation: training folds 4--5", validation),
                                    ("test", "Test half", test)):
            scores = [s for _, _, s in rows]
            lines.append(rf"\multicolumn{{9}}{{@{{}}l}}{{\textit{{{title_}, {scores[0]['n']:,} statements}}}} \\")
            best, last = marks(scores), None
            for i, (model, method, s) in enumerate(rows):
                label = PROMPT[method] if model == "glide" else ("Plain question" if method == "plain"
                                                                  else PROMPT["optimized"])
                lines.append(f"{NAME[model] if model != last else ''} & {label} & "
                             + " & ".join(metric_cell(s, m, best.get((i, m))) for m in METRICS) + r" \\")
                last = model
            if block == "validation":
                lines.append(r"\addlinespace[2pt]")
    return "\n".join(lines + [r"\bottomrule", r"\end{tabular}"]) + "\n"


# ------------------------------------------------------------------------------------------------- ed:paired

def paired():
    c = results("comparison")["steps"]
    lm = results("comparison")["against_decision_model"]
    cols = [("signor", "test"), ("signor", "validation"), ("signor", "proclaim"), ("cdb", "test"), ("cdb", "validation")]
    head = (r" & \multicolumn{3}{c}{SIGNOR} & \multicolumn{2}{c}{connectomeDB2025} \\" + "\n"
            r"\cmidrule(lr){2-4}\cmidrule(l){5-6}" + "\n"
            r"Difference in accuracy (points) & Test half & Folds 4--5 & ProClaim-eval & Test half & Folds 4--5 \\")
    cell = {("test", b, s): c["test"][b]["glide"].get(s) for b in BENCHMARK for s in TABLE_STEPS}
    cell |= {("validation", b, s): c["validation"][b].get(s) for b in BENCHMARK for s in TABLE_STEPS}
    cell |= {("proclaim", "signor", s): c["proclaim"].get(s) for s in TABLE_STEPS}
    body = [r"\multicolumn{6}{@{}l}{\textit{Steps of the prompt, decision model}} \\"]
    for step in TABLE_STEPS:
        cells = [ci(p["accuracy_diff"], p["accuracy_diff_ci"], True) if (p := cell.get((s, b, step))) else "--"
                 for b, s in cols]
        body.append(f"{STEP[step]} & " + " & ".join(cells) + r" \\")
    body += [r"\addlinespace[2pt]",
             r"\multicolumn{6}{@{}l}{\textit{Language model $-$ decision model, with the optimised prompt}} \\"]
    for i, row in enumerate(lm["signor"]):
        label = f"{NAME[row['model']]}, " + ("plain question" if row["method"] == "plain" else "optimised prompt")
        by_bench = {b: lm[b][i] for b in BENCHMARK}
        assert all(r["model"] == row["model"] for r in by_bench.values())
        cells = [ci(by_bench[b]["accuracy_diff"], by_bench[b]["accuracy_diff_ci"], True) if s == "test" else "--"
                 for b, s in cols]
        body.append(f"{label} & " + " & ".join(cells) + r" \\")
    return tabular("@{}l*{5}{l}@{}", head, body)


# ------------------------------------------------------------------------------------------------- st:tokens

def tokens():
    """Tokens read and written per statement, the cost per million statements and the seconds per statement (both
    test halves), each with its interval."""
    r = results("cost_time")
    runs = r["cost"]["runs"]
    seconds = {(d["model"], d["method"]): d for d in r["latency"] if d["benchmark"] == "both"}
    head = (r" & & \multicolumn{2}{c}{SIGNOR} & \multicolumn{2}{c}{connectomeDB2025} & \multicolumn{4}{c}{Both "
            r"benchmarks} \\" "\n" r"\cmidrule(lr){3-4}\cmidrule(lr){5-6}\cmidrule(l){7-10}" "\n"
            r"Model & Prompt & Read & Written & Read & Written & Read & Written & Cost (US\$) & Time (s) \\")
    rows = [("glide", m) for m in ("plain", "guideline", "guideline_passages", "optimized")]
    rows += [(m, "optimized") for m in ("claude-opus-5-5", "gpt-6.1-sol", "glm-5.3")]
    body, last = [], None
    for model, method in rows:
        cells = []
        for scope in ("signor", "cdb", "both"):
            m = optimized_method(scope) if method == "optimized" and scope != "both" else method
            e = runs[model][scope][m]
            cells += [f"{round(e['input_tokens']):,}", f"{round(e['output_tokens']):,}"]
        usd, lo, hi = e["usd"], *e["usd_ci"]
        cost = rf"\ci{{{usd:,.0f}}}{{{lo:,.0f}--{hi:,.0f}}}"
        t = seconds[model, method]
        s, s_lo, s_hi = t["median_s"], *t["median_s_ci"]
        time = rf"\ci{{{s:.2g}}}{{{s_lo:.2g}--{s_hi:.2g}}}"
        prompt = PROMPT[method] if model == "glide" else PROMPT["optimized"]
        body.append(f"{NAME[model] if model != last else ''} & {prompt} & " + " & ".join(cells)
                    + f" & {cost} & {time}" + r" \\")
        last = model
    return tabular("@{}ll*{6}{r}ll@{}", head, body)


# ------------------------------------------------------------------------------------------------- st:models

def models():
    """Three tabulars: each prompt's accuracy on the three decision models; the steps of the prompt within each model;
    and, with the optimised prompt, paper against abstract, rejection, thresholds and confidence."""
    d = results("decision_models")
    glide_steps = results("comparison")["steps"]["test"]
    others = list(d["methods"]["signor"])
    order = ["glide"] + others
    top = [r"\begin{tabular}{@{}l*{5}{l}@{}}", r"\toprule",
           r" & GLiDE & \multicolumn{2}{c}{mammoth-1} & \multicolumn{2}{c}{pplx-decider-v1.1} \\",
           r"\cmidrule(lr){3-4}\cmidrule(l){5-6}",
           r"Prompt & Accuracy (\%) & Accuracy (\%) & Difference & Accuracy (\%) & Difference \\", r"\midrule"]
    for i, (bench, name) in enumerate(BENCHMARK.items()):
        top.append(rf"\multicolumn{{6}}{{@{{}}l}}{{\textit{{{name}}}}} \\")
        for method in d["methods"][bench][others[0]]:
            rows = [d["methods"][bench][m][method] for m in others]
            g = rows[0]["against_glide"]
            cells = [ci(g["glide_accuracy"], g["glide_accuracy_ci"])]
            for x in rows:
                cells += [ci(x["scores"]["accuracy"], x["scores"]["accuracy_ci"]),
                          ci(x["against_glide"]["accuracy_diff"], x["against_glide"]["accuracy_diff_ci"], True)]
            top.append(f"{PROMPT[method]} & " + " & ".join(cells) + r" \\")
        if i < len(BENCHMARK) - 1:
            top.append(r"\addlinespace[2pt]")
    top += [r"\bottomrule", r"\end{tabular}"]
    bottom = [r"\begin{tabular}{@{}l*{3}{l}@{}}", r"\toprule",
              r"Difference in accuracy (points) & GLiDE & mammoth-1 & pplx-decider-v1.1 \\", r"\midrule"]
    for i, (bench, name) in enumerate(BENCHMARK.items()):
        bottom.append(rf"\multicolumn{{4}}{{@{{}}l}}{{\textit{{{name}}}}} \\")
        for step in glide_steps[bench]["glide"]:
            ps = [glide_steps[bench]["glide"][step]] + [d["steps"][bench][m][step] for m in others]
            bottom.append(f"{STEP[step]} & " + " & ".join(ci(p["accuracy_diff"], p["accuracy_diff_ci"], True)
                                                       for p in ps) + r" \\")
        if i < len(BENCHMARK) - 1:
            bottom.append(r"\addlinespace[2pt]")
    bottom += [r"\bottomrule", r"\end{tabular}"]
    x = d["optimized_prompt"]
    pct = lambda v: f"{100 * v:.0f}"
    last = [r"\begin{tabular}{@{}l*{3}{l}@{}}", r"\toprule",
            r"Optimised prompt & GLiDE & mammoth-1 & pplx-decider-v1.1 \\", r"\midrule"]
    for bench, name in BENCHMARK.items():
        n = x["glide"][bench]["fulltext"]["n"]
        last.append(rf"\multicolumn{{4}}{{@{{}}l}}{{\textit{{{name}, the {n} statements whose paper has a full "
                    r"text}} \\")
        last.append(r"Accuracy, abstract alone $\rightarrow$ paper (\%) & " + " & ".join(
            f"{num(x[m][bench]['fulltext']['accuracy_abstract'])} $\\rightarrow$ "
            f"{num(x[m][bench]['fulltext']['accuracy_paper'])}" for m in order) + r" \\")
        last.append("Verdicts the paper fixed, broke & " + " & ".join(
            f"{x[m][bench]['fulltext']['fixed']}, {x[m][bench]['fulltext']['broke']}" for m in order) + r" \\")
        last.append(r"\addlinespace[2pt]")
    last.append(r"\multicolumn{4}{@{}l}{\textit{connectomeDB2025, rejecting false statements}} \\")
    last.append("AUPRC & " + " & ".join(
        rf"\ci{{{x[m]['cdb']['auprc_rejection']:.3f}}}{{{x[m]['cdb']['auprc_rejection_ci'][0]:.3f}--"
        rf"{x[m]['cdb']['auprc_rejection_ci'][1]:.3f}}}" for m in order) + r" \\")
    for t in ("0.5", "0.8"):
        last.append(rf"P(supported) $\geq {t}$: accepted that are true, true kept (\%) & " + " & ".join(
            f"{pct(x[m]['cdb']['thresholds'][t]['accepted_true'])}, {pct(x[m]['cdb']['thresholds'][t]['true_kept'])}"
            for m in order) + r" \\")
    last.append(r"\addlinespace[2pt]")
    last.append(r"\multicolumn{4}{@{}l}{\textit{Confidence, both benchmarks}} \\")
    last.append(r"Mean confidence, accuracy & " + " & ".join(
        f"{x[m]['confidence']['mean_confidence']:.2f}, {x[m]['confidence']['accuracy']:.2f}" for m in order) + r" \\")
    last.append(r"Confidence $\geq 0.95$: share of verdicts, correct (\%) & " + " & ".join(
        f"{pct(x[m]['confidence']['share_095'])}, {pct(x[m]['confidence']['right_095'])}" for m in order) + r" \\")
    last.append(r"Confidence $< 0.7$: share of verdicts, correct (\%) & " + " & ".join(
        f"{pct(x[m]['confidence']['share_below_07'])}, {pct(x[m]['confidence']['right_below_07'])}" for m in order)
                + r" \\")
    last += [r"\bottomrule", r"\end{tabular}"]
    return "\n\n\\bigskip\n\n".join("\n".join(part) for part in (top, bottom, last)) + "\n"


# ------------------------------------------------------------------------------------------------- st:fixes

def fixes():
    rows = results("self_improvement")["fixes"]
    head = r"Fix & Kind & Before (\%) & After (\%) & Difference (points) & Lower bound & Kept \\"
    body, last = [], None
    for r in rows:
        if r["bench"] != last:
            body += ([r"\addlinespace[2pt]"] if last else []) + \
                    [rf"\multicolumn{{7}}{{@{{}}l}}{{\textbf{{{BENCHMARK[r['bench']]}}}}} \\"]
            last = r["bench"]
        body.append(f"{r['says']} & {r['kind']} & {num(r['before'])} & {num(r['after'])} & "
                    f"{ci(r['diff'], r['diff_ci'], True)} & {num(r['lower_bound'], True)} & "
                    f"{'yes' if r['kept'] else 'no'}" + r" \\")
    return tabular(r"@{}>{\raggedright\arraybackslash}p{0.36\linewidth}lrrlrl@{}", head, body)


# ------------------------------------------------------------------------------------------------- st:proclaim

def proclaim():
    p = results("errors")["proclaim"]["methods"]
    columns = [("signor_record_supported", "SIGNOR record"), ("reversed_supported", "Reversed sign"),
               ("true_statements", "All true"), ("signor_record_unsupported", "SIGNOR record"),
               ("reversed_unsupported", "Reversed sign"), ("all", "All")]
    first = next(iter(p.values()))
    head = (r" & \multicolumn{3}{c}{True statements} & \multicolumn{2}{c}{False statements} & \\" "\n"
            r"\cmidrule(lr){2-4}\cmidrule(lr){5-6}" "\n"
            "Correct, number (\\%) & " + " & ".join(f"{label} ($n={first[k]['n']}$)" for k, label in columns) + r" \\")
    body = []
    for method, rows in p.items():
        cells = []
        for k, _ in columns:
            s = rows[k]
            cells.append(f"{s['k']} ({num(s['value'])})" if s["n"] < 5 else
                         rf"\ci{{{s['k']} ({num(s['value'])})}}{{{num(s['ci'][0])}--{num(s['ci'][1])}}}")
        body.append(f"{PROMPT[method]} & " + " & ".join(cells) + r" \\")
    return tabular("@{}l*{6}{l}@{}", head, body)


# ------------------------------------------------------------------------------------------------- st:proclaimmodels

PROCLAIM_MODELS = ("glide", "gpt-6.1-sol", "claude-opus-5-5", "glm-5.3")  # the table's order of rows


def proclaim_models():
    """One row per model and prompt: statements judged right among the true, the false and all statements, with
    intervals; statements left unanswered; right of those answered; and the difference from the decision model with
    the optimised prompt. An asterisk marks the prompt each model is shown with."""
    p = results("comparison")["proclaim_models"]
    n = p["n"]
    head = (rf"Model & Prompt & True ($n={n['true_statements']}$) & False ($n={n['false_statements']}$) & "
            rf"All ($n={n['all']}$) & Unanswered & Correct of those answered & Difference (points) \\")
    cell = lambda s: rf"\ci{{{s['k']} ({num(s['value'])})}}{{{num(s['ci'][0])}--{num(s['ci'][1])}}}"  # noqa: E731
    body = []
    for i, model in enumerate(PROCLAIM_MODELS):
        if i:
            body.append(r"\addlinespace[2pt]")
        m = p["models"][model]
        for j, (method, r) in enumerate(m["methods"].items()):
            a = r["answered"]
            body.append(" & ".join([
                NAME[model] if j == 0 else "", PROMPT[method] + (r"$^{\ast}$" if method == m["shown"] else ""),
                cell(r["true_statements"]), cell(r["false_statements"]), cell(r["all"]), str(r["unanswered"]["n"]),
                f"{a['k']} of {a['n']} ({num(a['value'])})",
                "--" if r["diff"] is None else ci(r["diff"]["value"], r["diff"]["ci"], True)]) + r" \\")
    return tabular("@{}ll*{3}{l}rll@{}", head, body)


# ------------------------------------------------------------------------------------------------- st:calibration

CALIBRATION_MODELS = ("glide", "gpt-6.1-sol", "glm-5.3", "claude-opus-5-5")  # the table's order of rows


def num3(x, signed=False):
    """A number with three decimals, the minus sign in LaTeX."""
    x = round(x, 3) + 0.0
    return (f"{x:+.3f}" if signed else f"{x:.3f}").replace("-", "$-$")


def calibration():
    """Over all 1,811 statements, then the two test halves alone: for each model with the optimised prompt, on the
    statements it answered, their number, its mean confidence, accuracy and calibration error, the decision model's
    calibration error on the same statements, and the difference with its interval."""
    t = results("thresholds")
    head = (r"Model & Statements answered & Mean confidence & Accuracy (\%) & Calibration error & "
            r"Decision model, same statements & Difference \\")
    body = []
    for i, (part, title) in enumerate((("calibration_all", "All statements"), ("calibration", "Test halves"))):
        c = t[part]
        body += ([r"\addlinespace[2pt]"] if i else []) + \
                [rf"\multicolumn{{7}}{{@{{}}l}}{{\textit{{{title}, {c['statements']:,}}}}} \\"]
        for model in CALIBRATION_MODELS:
            r = c[model]
            same = diff = "--"
            if model != "glide":
                lo, hi = r["diff_ci"]
                same = num3(r["calibration_error_decision_model"])
                diff = rf"\ci{{{num3(r['diff'], True)}}}{{{num3(lo)} to {num3(hi)}}}"
            body.append(f"{NAME[model]} & {r['n_answered']:,} & {r['mean_confidence']:.2f} & {num(r['accuracy'])} & "
                        f"{num3(r['calibration_error'])} & {same} & {diff}" + r" \\")
    return tabular("@{}l*{6}{l}@{}", head, body)


# ------------------------------------------------------------------------------------------------- st:excluded

def excluded():
    rows = results("errors")["excluded"][optimized_method("signor")]
    groups = ("evidence_not_found", "protein_not_named", "conflict", "decoy_writer_flagged")
    head = r"Group & Records & Mean P(supported) & Accepted (\%) \\"
    body = []
    for r in rows:
        lo, hi = r["mean_p_ci"]
        indent = "\\quad " if r["group"] in groups else ""
        body.append(f"{indent}{r['label']} & {r['n']:,} & "
                    + rf"\ci{{{r['mean_p']:.2f}}}{{{lo:.2f}--{hi:.2f}}} & "
                    + ci(r["accepted"]["value"], r["accepted"]["ci"]) + r" \\")
    return tabular("@{}lrll@{}", head, body)


# ------------------------------------------------------------------------------------------------- st:fulltext

def fulltext():
    t = results("fulltext")["by_fulltext"]
    head = (r" & \multicolumn{3}{c}{Paper with an open-access full text} & \multicolumn{3}{c}{Other papers} & \\" "\n"
            r"\cmidrule(lr){2-4}\cmidrule(lr){5-7}" "\n"
            r"Model & Statements & Unanswered & Accuracy (\%) & Statements & Unanswered & Accuracy (\%) & "
            r"Difference (points) \\")
    body = []
    for i, (bench, title) in enumerate(BENCHMARK.items()):
        body += ([r"\addlinespace[2pt]"] if i else []) + [rf"\multicolumn{{8}}{{@{{}}l}}{{\textbf{{{title}}}}} \\"]
        for model, r in t[bench].items():
            w, o = r["with"], r["without"]
            body.append(f"{NAME[model]} & {w['n']} & {w['unanswered']} & {ci(w['accuracy'], w['accuracy_ci'])} & "
                        f"{o['n']} & {o['unanswered']} & {ci(o['accuracy'], o['accuracy_ci'])} & "
                        f"{ci(r['diff'], r['diff_ci'], True)}" + r" \\")
    return tabular("@{}lrrlrrll@{}", head, body)


TABLES = {"metrics": metrics, "paired": paired, "calibration": calibration, "tokens": tokens, "models": models,
          "fixes": fixes, "proclaim": proclaim, "proclaim_models": proclaim_models, "excluded": excluded,
          "fulltext": fulltext}


# The tables in the order of the Supplementary Tables (the one place that numbers them), each with a short title and
# whether it is printed in landscape, for the standalone file
VIEW = [("models", "Supplementary Table 1, other decision models", False),
        ("proclaim_models", "Supplementary Table 2, the four models on ProClaim-eval", False),
        ("paired", "Supplementary Table 3, paired differences", False),
        ("metrics", "Supplementary Table 4, every model and prompt", True),
        ("calibration", "Supplementary Table 5, calibration of the four models", False),
        ("tokens", "Supplementary Table 6, tokens, cost and time", False),
        ("proclaim", "Supplementary Table 7, the decision model's prompts on ProClaim-eval", True),
        ("fixes", "Supplementary Table 8, the loop's fixes", False),
        ("fulltext", "Supplementary Table 9, accuracy by full-text access", False),
        ("indra_categories", "Supplementary Table 10, INDRA error categories", False),
        ("excluded", "Supplementary Table 11, excluded SIGNOR records", False)]
# \ci{value}{interval}, as the manuscript defines it: the value, then its interval, small and in grey
CI_MACRO = r"\newcommand{\ci}[2]{#1\,{\fontsize{7}{8}\selectfont\color{black!60}#2}}"
FIT = r"\resizebox{\ifdim\width>\linewidth\linewidth\else\width\fi}{!}"  # shrink a table wider than the page only


def viewer():
    """A standalone LaTeX file that prints every table under a short title, one table per page (the two widest, metrics
    and proclaim, in landscape), with \\ci defined as in the manuscript; the manuscript's captions are not in it.
    `pdflatex all_tables.tex` in outputs/tables/ (needs LaTeX)."""
    lines = ["% written by analysis/tables.py: every Supplementary Table under a short title, to look at them",
             "% (cd outputs/tables && pdflatex all_tables.tex); the manuscript prints each under its own caption",
             r"\documentclass[10pt]{article}", r"\usepackage[a4paper,margin=2cm]{geometry}", r"\usepackage[T1]{fontenc}",
             r"\usepackage{booktabs,tabularx,array,graphicx,xcolor,pdflscape}", r"\renewcommand{\arraystretch}{1.15}",
             CI_MACRO, r"\pagestyle{empty}", r"\begin{document}"]
    for name, title, landscape in VIEW:
        body = [rf"\section*{{\normalsize {title}}}", r"{\centering\footnotesize", FIT + rf"{{\input{{{name}}}}}",
                r"\par}", r"\clearpage"]
        lines += [r"\begin{landscape}", *body, r"\end{landscape}"] if landscape else body
    return "\n".join(lines + [r"\end{document}"]) + "\n"


def write_all():
    """Write every table to outputs/tables/<name>.tex, and the standalone all_tables.tex; return the paths."""
    paths.OUTPUT_TABLES.mkdir(parents=True, exist_ok=True)
    out = []
    for name, make in TABLES.items():
        path = paths.OUTPUT_TABLES / f"{name}.tex"
        path.write_text(HEADER + "\n" + make())
        out.append(path)
    path = paths.OUTPUT_TABLES / "all_tables.tex"
    path.write_text(viewer())
    out.append(path)
    return out


if __name__ == "__main__":
    for path in write_all():
        print("wrote", path)
