"""Build Research_draft.docx from Research Template.docx.

Fills the header fields, keeps the template's guidance text, and adds under each section:
highlighted placeholders for the students' own writing, results tables computed from the
CSVs in Results/raw, and the figures from Results/figures. No report prose is generated.
"""
import csv
import os
import re
import shutil
import struct
import sys
import tempfile
import zipfile
from collections import defaultdict
from xml.sax.saxutils import escape

PROJ = os.path.dirname(os.path.abspath(__file__))
SUB = os.path.join(PROJ, "A06_26i-7815_26i-7827")
RAW = os.path.join(SUB, "Results", "raw")
FIG = os.path.join(SUB, "Results", "figures")
TEMPLATE = os.path.join(PROJ, "Research Template.docx")
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(PROJ, "Research_draft.docx")
WORK = os.path.join(tempfile.gettempdir(), "a06_draft_build")

TEXT_W = 11906 - 2 * 1134  # page width minus margins, twips

# ---------------------------------------------------------------- XML helpers
def run(text, bold=False, italic=False, highlight=None, color=None, size=None):
    rpr = ""
    if bold:
        rpr += "<w:b/>"
    if italic:
        rpr += "<w:i/>"
    if color:
        rpr += f'<w:color w:val="{color}"/>'
    if size:
        rpr += f'<w:sz w:val="{size}"/><w:szCs w:val="{size}"/>'
    if highlight:
        rpr += f'<w:highlight w:val="{highlight}"/>'
    rpr = f"<w:rPr>{rpr}</w:rPr>" if rpr else ""
    return f'<w:r>{rpr}<w:t xml:space="preserve">{escape(text)}</w:t></w:r>'


def para(*runs, style=None, keep_next=False, align=None):
    ppr = ""
    if style:
        ppr += f'<w:pStyle w:val="{style}"/>'
    if keep_next:
        ppr += "<w:keepNext/>"
    if align:
        ppr += f'<w:jc w:val="{align}"/>'
    ppr = f"<w:pPr>{ppr}</w:pPr>" if ppr else ""
    return f"<w:p>{ppr}{''.join(runs)}</w:p>"


def write(label, hint=""):
    """A highlighted placeholder where the students write their own text."""
    out = para(run(f"[WRITE: {label}]", bold=True, highlight="yellow"))
    if hint:
        out += para(run("Evidence to use: " + hint, italic=True, color="556772", size=18))
    return out


def h2(text):
    return para(run(text), style="Heading2", keep_next=True)


def caption(text):
    return para(run(text), style="Caption")


def table(headers, rows, widths=None, note=None):
    n = len(headers)
    widths = widths or [TEXT_W // n] * n
    scale = TEXT_W / sum(widths)
    widths = [int(w * scale) for w in widths]
    grid = "".join(f'<w:gridCol w:w="{w}"/>' for w in widths)

    def cell(text, w, head=False):
        shade = '<w:shd w:val="clear" w:color="auto" w:fill="DCE6EC"/>' if head else ""
        return (f'<w:tc><w:tcPr><w:tcW w:w="{w}" w:type="dxa"/>{shade}</w:tcPr>'
                f'<w:p><w:pPr><w:spacing w:before="20" w:after="20"/></w:pPr>'
                f'{run(str(text), bold=head, size=18)}</w:p></w:tc>')

    head = "<w:tr><w:trPr><w:tblHeader/></w:trPr>" + "".join(
        cell(h, w, True) for h, w in zip(headers, widths)) + "</w:tr>"
    body = "".join("<w:tr>" + "".join(cell(c, w) for c, w in zip(r, widths)) + "</w:tr>"
                   for r in rows)
    tbl = (f'<w:tbl><w:tblPr><w:tblStyle w:val="TableGrid"/><w:tblW w:w="{TEXT_W}" w:type="dxa"/>'
           f'<w:tblLayout w:type="fixed"/></w:tblPr><w:tblGrid>{grid}</w:tblGrid>{head}{body}</w:tbl>')
    out = tbl
    if note:
        out += para(run(note, italic=True, color="556772", size=18))
    else:
        out += para(run(""))
    return out


IMAGES = []  # (rid, filename)


def png_size(path):
    with open(path, "rb") as f:
        head = f.read(24)
    return struct.unpack(">II", head[16:24])


def figure(fname, cap, width_frac=1.0):
    path = os.path.join(FIG, fname)
    w, h = png_size(path)
    rid = f"rIdImg{len(IMAGES) + 1}"
    IMAGES.append((rid, fname))
    cx = int(TEXT_W * width_frac * 635)  # twips -> EMU
    cy = int(cx * h / w)
    n = len(IMAGES)
    drawing = (
        f'<w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0">'
        f'<wp:extent cx="{cx}" cy="{cy}"/><wp:docPr id="{100 + n}" name="Figure {n}"/>'
        f'<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
        f'<a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
        f'<pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture">'
        f'<pic:nvPicPr><pic:cNvPr id="{100 + n}" name="{escape(fname)}"/><pic:cNvPicPr/></pic:nvPicPr>'
        f'<pic:blipFill><a:blip r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
        f'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
        f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic>'
        f'</a:graphicData></a:graphic></wp:inline></w:drawing></w:r>')
    return para(drawing, keep_next=True, align="center") + caption(cap)


def rows_of(path):
    with open(os.path.join(RAW, path), newline="") as f:
        return list(csv.DictReader(f))


# ---------------------------------------------------------------- data
POLICIES = ["ours", "vmbuddies_like", "comma_like", "equal", "proportional", "static_robust"]
LABEL = {"ours": "RCF (ours)", "vmbuddies_like": "VMbuddies-like", "comma_like": "COMMA-like",
         "equal": "equal", "proportional": "proportional", "static_robust": "static_robust"}


def x3s_table():
    r = rows_of("X3S/stop_time_minimax.csv")
    gammas = ["0", "1", "2", "3", "4", "box"]
    helped = [sum(1 for x in r if x["objective"] == "makespan" and x["gamma"] == g
                  and int(x["value_of_observation"]) > 0) for g in gammas]
    total = [sum(1 for x in r if x["objective"] == "makespan" and x["gamma"] == g) for g in gammas]
    return table(["Γ"] + gammas,
                 [["Online strictly better than best fixed plan"] + [f"{h}/{t}" for h, t in zip(helped, total)]],
                 widths=[3] + [1] * 6,
                 note="Source: Results/raw/X3S/stop_time_minimax.csv (objective = makespan).")


def x4_table():
    r = rows_of("X4/policies_vs_optimum.csv")
    out = []
    for s in ["held_out", "design_informed"]:
        rs = [x for x in r if x["set"] == s]
        seed = rs[0]["seed"]
        T = lambda x: int(re.search(r"T(\d+)", x["instance"]).group(1))
        fin = [x for x in rs if int(x["online_opt"]) <= T(x)]
        for p in POLICIES:
            at = sum(1 for x in rs if int(x[p]) == int(x["online_opt"]))
            atf = sum(1 for x in fin if int(x[p]) == int(x["online_opt"]))
            out.append([f"{s.replace('_', '-')} (seed {seed})", LABEL[p], f"{at}/{len(rs)}",
                        f"{atf}/{len(fin)}"])
    return table(["Instance set", "Policy", "At the online optimum", "At the optimum, where the optimum finishes"],
                 out, widths=[3, 2.5, 2, 3],
                 note="Source: Results/raw/X4/policies_vs_optimum.csv. An instance 'finishes' if the online "
                      "optimum stops every VM within the horizon T.")


def x5s_tables():
    r = rows_of("X5S/calibrated_stop_time.csv")
    worst = defaultdict(int)
    for x in r:
        k = (x["budget_fraction"], x["policy"])
        worst[k] = max(worst[k], int(x["makespan"]))
    fr = ["0.0", "0.02", "0.05", "0.1", "0.2", "box"]
    head = ["Policy"] + ["0" if f == "0.0" else ("box" if f == "box" else f"{float(f) * 100:g}%") for f in fr]
    t1 = table(head, [[LABEL[p]] + [worst[(f, p)] for f in fr] for p in POLICIES],
               widths=[2.5] + [1] * 6,
               note="Worst makespan in seconds over front_load, blocker, last_blocker, end_burst, late_burst and "
                    "30 random seeds (151 = not finished within 150 s). Source: Results/raw/X5S/calibrated_stop_time.csv.")
    pd = rows_of("X5S/paired_differences.csv")
    rows = []
    for b in [p for p in POLICIES if p != "ours"]:
        rows.append([LABEL[b]] + [next(f"{float(x['mean_diff']):+.1f} ± {float(x['ci95']):.2f}"
                                       for x in pd if x["baseline"] == b and x["budget_fraction"] == f)
                                  for f in fr])
    t2 = table(["RCF minus"] + head[1:], rows, widths=[2.5] + [1.2] * 6,
               note="Mean paired difference in makespan (s) under the random adversary, 30 seeds, ± 95% CI. "
                    "Negative = RCF finishes earlier. Source: Results/raw/X5S/paired_differences.csv.")
    return t1, t2


def x8_table():
    r = rows_of("X8/overhead.csv")
    ns = ["3", "10", "30", "100", "300", "1000"]
    rows = []
    for p in ["ours", "proportional", "equal", "vmbuddies_like"]:
        vals = {x["n"]: float(x["mean_ms"]) for x in r if x["kind"] == "policy" and x["name"] == p}
        rows.append([LABEL[p]] + [f"{vals[n]:.3g}" if n in vals else "–" for n in ns])
    return table(["Mean ms per decision, n VMs ="] + ns, rows, widths=[3] + [1] * 6,
                 note="Wall-clock time on one machine; indicative only. VMbuddies-like was run only up to n = 30. "
                      "Source: Results/raw/X8/overhead.csv.")


def x9_table():
    r = rows_of("X9/sensitivity.csv")
    g = defaultdict(dict)
    order = []
    for x in r:
        k = (x["parameter"], x["value"], x["budget_fraction"])
        if k not in g:
            order.append(k)
        g[k][x["policy"]] = int(x["makespan"])
    rows = []
    for k in order:
        v = g[k]
        best = min((m, p) for p, m in v.items() if p != "ours")
        rows.append([k[0], k[1], f"{float(k[2]) * 100:g}%", v["ours"], f"{best[0]} ({LABEL[best[1]]})"])
    return table(["Parameter", "Value", "Γ", "RCF worst makespan (s)", "Best baseline (s)"], rows,
                 widths=[2, 1.3, 1, 2, 2.6],
                 note="theta in pages (1229 / 2457 / 4915 = 150 / 300 / 600 ms); dmin_fraction = d_min as a fraction "
                      "of d_max. Source: Results/raw/X9/sensitivity.csv.")


# ---------------------------------------------------------------- section content
def sec1():
    return (
        write("the OS mechanism (pre-copy rounds, dirty pages, WWS, stop-and-copy, downtime) and why "
              "concurrent migrations compete for one link", "Handbook §1; Evidence pack §1")
        + h2("Worked scenario")
        + table(["", "VM A", "VM B"],
                [["Memory M (pages)", 5, 3], ["Writable working set W (pages)", 1, 1],
                 ["Dirty range [d_min, d_max] (pages/step)", "[0, 2]", "[0, 1]"],
                 ["Downtime threshold θ (pages)", 1, 0]],
                widths=[3, 1.5, 1.5],
                note="Link B = 2 pages/step, horizon T = 4, burst budget Γ = 1, WWS sent first. "
                     "Exact values: online optimum 4, best fixed plan 5 "
                     "(Simulation/tests/test_stopping.py::test_brief_style_case_by_hand).")
        + caption("Table 1. Parameters of the worked scenario.")
        + write("walk the reader through the scenario step by step in your own words",
                "Handbook §6 (counting argument and online strategy)")
    )


def sec2():
    lit = [
        ["GeoMig: Cerroni & Esposito", "IEEE TCC 6(4):1096–1109, 2018; conference version IC2EW 2016", ""],
        ["VMbuddies: Liu & He", "IEEE TPDS 26(4), 2015", ""],
        ["COMMA: Zheng et al.", "VEE '14, pp. 153–164", ""],
        ["Ayoub et al.", "JOCN 9(3), 2017", ""],
        ["Sun et al.", "IEEE TSC 11(2):279–291, 2018 (abstract only read)", ""],
        ["Singh & Singh", "FGCS 130, 2022 (model section not accessed)", ""],
        ["Singh & Singh", "SIMPAT, 2021", ""],
        ["Bertsimas & Sim (budgeted uncertainty)", "[add if you use the term]", ""],
    ]
    return (
        write("the closest work: what each paper establishes, how, and what remains open for this problem",
              "Literature_Notes.md §1–§5; Evidence pack §2. Read the sections yourselves before writing.")
        + table(["Paper", "Venue (VERIFY every field)", "Relation to our problem (your words)"], lit,
                widths=[2.6, 3.4, 3.4])
        + caption("Table 2. Closest literature. Fill the last column; verify authors, titles, venues and pages.")
        + h2("How the problem was refined")
        + write("why the fixed-deadline residual objective was abandoned and why the stop-time formulation "
                "was adopted (document the change and its reasons)", "Handbook §4; Evidence pack §2")
        + figure("x3_value_of_adaptation.png", "Figure 1. X3: value of adaptation under the fixed-deadline objective.", 0.85)
        + figure("x3s_value_of_observation.png", "Figure 2. X3S: value of observation in the stop-time formulation.", 0.85)
        + x3s_table()
        + caption("Table 3. X3S: instances (of 100 per Γ) where the online optimum strictly beats the best fixed plan.")
        + write("interpret Figures 1–2 and Table 3")
    )


def sec3():
    return (
        write("the gap, supported by the literature in Section 2", "Evidence pack §3")
        + write("the research objective and the question you answer")
        + write("scope: what is inside and outside the study")
        + h2("Formal propositions")
        + write("Proposition 1 (box uncertainty): statement, assumptions, proof",
                "Handbook §5; tests/test_solvers.py; tests/test_stopping.py::BoxCase; X2")
        + write("Proposition 2 (budgeted uncertainty): statement, assumptions, proof",
                "Handbook §6; tests/test_stopping.py::test_brief_style_case_by_hand")
        + h2("Hypotheses")
        + write("conjecture(s) about the rule's performance and the evidence that could contradict them",
                "Evidence pack §3 (H1, H2) and §4 'Formal results'")
    )


def sec4():
    hist = [
        ["Candidate rules on tiny instances", "equal 244/300; longest-first 266; finish-packing 274; robust longest-first 282", "Prototype runs, design seeds 2 and 7"],
        ["Hostage and sticky tie-breaks", "Worked scenario: 5 → 4", "tests/test_stopping.py"],
        ["X4 instance 387", "Useful-pages pass adopted; 'force' rule rejected (−9 to −13 per 300)", "Project_Plan.md"],
        ["v1 → v2", "v1 re-sent 152k pages vs proportional's 101k at calibrated scale; closed-last + commit with hostage exception", "Project_Plan.md; ours.py docstring"],
        ["Freeze and held-out test", "v2 frozen, run once on seed 31415", "X4"],
    ]
    return (
        write("the rule (RCF): what it computes each step and how it decides; include pseudocode",
              "Simulation/policies/ours.py; Handbook §7")
        + write("design decisions and the reason for each part (closed-last, commit, τ, hostage, packing, useful-pages pass)")
        + h2("Design history")
        + table(["Step", "What happened", "Evidence"], hist, widths=[2.2, 4.5, 2.6])
        + caption("Table 4. Design iterations, including rejected changes.")
        + write("what was developed in this project and what was adopted from existing work",
                "Evidence pack §4 'What was adopted vs developed'")
    )


def sec5():
    val = [
        ["Count model vs independent page-level simulator", "29,923 steps, 0 mismatches", "X1; model/pagelevel.py"],
        ["Hand-solved cases", "Single-VM case, brief examples, WWS-last case", "tests/test_hand_cases.py, tests/test_stopping.py"],
        ["Pruned exact solver vs brute force", "Agree on random instances, both objectives", "tests/test_stopping.py"],
        ["Proposition 1 on random instances", "200/200", "X2; tests/test_solvers.py"],
        ["Policy legality and replay agreement", "Holds", "tests/test_ours.py"],
        ["Heuristic adversaries vs exact worst case", "Never exceed it", "tests/test_stop_adversaries.py"],
        ["Invariants and edge cases", "Hold", "tests/test_model.py"],
        ["Whole suite", "43 tests pass", "Results/test_logs/test_log.txt"],
    ]
    base = [
        ["equal", "B/n per running VM, water-filled", "Debugging reference"],
        ["proportional", "Share ∝ last observed new dirty pages + 1", "Simple adaptive reference"],
        ["static_robust", "One split at t = 0 against d_max; not work-conserving", "Ayoub et al.; COMMA Eq. 3 style"],
        ["VMbuddies-like", "Window-mean rate prediction; equalize projected residual", "Liu & He 2015, simplified"],
        ["COMMA-like", "Bandwidth = estimated maximal dirty rate; leftover by size", "Zheng et al. 2014, simplified"],
    ]
    return (
        write("why a custom count-based Python model; state, step order, constraints, metric (worst-case makespan)",
              "Handbook §2–§4; Simulation/model/state.py")
        + write("the assumptions and their justification")
        + h2("Baselines")
        + table(["Baseline", "Allocation idea", "Origin"], base, widths=[2, 4.5, 3])
        + caption("Table 5. Baselines. List the simplifications from policies/literature.py.")
        + h2("Validation")
        + table(["Check", "Result", "Source"], val, widths=[4, 3, 3.5])
        + caption("Table 6. Validation evidence.")
        + write("how the model was independently verified and what the validation does not cover", "Handbook §9")
    )


def sec6():
    cal = [
        ["Link B", "8192 pages/s (256 Mbit/s)", "COMMA §4.6"],
        ["Memory per VM", "262,144 pages (1 GB)", "COMMA Table 4"],
        ["WWS web / app / db", "16,128 / 24,576 / 128,512 pages (63 / 96 / 502 MB)", "VMbuddies Table 2"],
        ["d_max web / app / db", "512 / 512 / 3840 pages/s (2 / 2 / 15 MB/s)", "COMMA Table 4"],
        ["d_min", "25% of d_max", "Assumption"],
        ["θ", "2457 pages (300 ms)", "Assumption"],
        ["Horizon", "150 s (unfinished = 151)", "Assumption"],
        ["Γ", "0, 2, 5, 10, 20% of maximum total excess; box", "Assumption"],
    ]
    exps = [
        ["X1", "Count model vs page-level simulator", "Random tiny instances", "Correctness"],
        ["X2", "Proposition 1", "200 instances, exact", "Exhaustive"],
        ["X3 / X3S", "Value of observation, both formulations", "100 instances per Γ, exact", "Exhaustive"],
        ["X4", "Policies vs online optimum", "400 design + 400 held-out instances, exact", "Exhaustive"],
        ["X5S", "Calibrated worst makespan", "5 heuristic adversaries + 30 paired random seeds", "Heuristic"],
        ["X6", "Late burst on one VM", "Burst start 0–90 s, Γ = 10%", "Heuristic"],
        ["X7", "Failure regimes", "n = 3–24 VMs; 5 link speeds; Γ = 5%", "Heuristic"],
        ["X8", "Overhead", "n up to 1000", "Timing"],
        ["X9", "Sensitivity to assumptions", "θ, WWS order, d_min, Γ", "Heuristic"],
    ]
    return (
        write("how the experiments answer the question; why exact on tiny instances and heuristic at scale",
              "Handbook §8, §10; Evidence pack §6")
        + table(["Parameter", "Value", "Source"], cal, widths=[2.2, 4.5, 2.5])
        + caption("Table 7. Calibrated scenario (Simulation/configs/x5_calibrated.json).")
        + table(["ID", "Question", "Coverage", "Evidence type"], exps, widths=[1, 3.5, 4, 1.6])
        + caption("Table 8. Experiments.")
        + write("justify baselines, adversaries, repetitions and the held-out protocol")
        + para(run("Software: Python 3.13.5 (Anaconda), standard library; matplotlib for figures; Windows 11. "
                   "Configurations and environment are recorded in Results/raw/<ID>/meta.json.", size=20))
    )


def sec7():
    t5, t5p = x5s_tables()
    return (
        h2("Exact comparison on small instances (X4)")
        + x4_table()
        + caption("Table 9. X4: policies against the exact online optimum.")
        + figure("x4_policies_vs_optimum.png", "Figure 3. X4: share of instances at the online optimum, where the optimum finishes.", 0.85)
        + write("interpret X4: why the 'where the optimum finishes' column matters; RCF's misses (instance 387)",
                "Handbook §10; Evidence pack §4a")
        + h2("Calibrated scale (X5S)")
        + t5
        + caption("Table 10. X5S: worst makespan over the adversary set.")
        + t5p
        + caption("Table 11. X5S: paired differences, RCF minus each baseline.")
        + figure("x5s_calibrated_worst_makespan.png", "Figure 4. X5S: worst makespan against Γ.", 0.85)
        + figure("x5s_random_boxplots.png", "Figure 5. X5S: makespan under the random adversary.", 0.85)
        + write("interpret X5S, including why every policy reaches 151 under box uncertainty",
                "Handbook §10")
        + h2("Wrong estimates (X6)")
        + figure("x6_wrong_estimates.png", "Figure 6. X6: makespan when one VM starts bursting late.", 0.85)
        + write("interpret X6 honestly (lower makespan, not greater robustness)", "Evidence pack §7 X6")
        + h2("Failure regimes (X7)")
        + figure("x7_failure_regimes.png", "Figure 7. X7: worst makespan relative to first-copy time.", 0.85)
        + write("interpret X7, including the regime where every policy fails")
        + h2("Overhead (X8)")
        + x8_table()
        + caption("Table 12. X8: decision time.")
        + figure("x8_overhead.png", "Figure 8. X8: time per decision against the number of VMs.", 0.75)
        + write("interpret X8; note the exact solver's cost (Results/raw/X8/overhead.csv, kind = exact_solver)")
        + h2("Sensitivity (X9)")
        + x9_table()
        + caption("Table 13. X9: sensitivity to assumed values.")
        + write("interpret X9")
        + h2("Contradictory or inconclusive evidence")
        + write("negative and inconclusive results", "Evidence pack §7 'Contradictory or inconclusive evidence'; Handbook §11")
    )


def sec8():
    return (
        write("answer the consolidated research question with its qualifiers")
        + write("the actual contribution")
        + write("limitations and further research", "Handbook §11; Evidence pack §8")
    )


def sec9():
    repro = [
        ["X1", "raw/X1/agreement.csv", "–"],
        ["X2", "raw/X2/box_minimax.csv", "–"],
        ["X3", "raw/X3/budget_minimax.csv", "figures/x3_value_of_adaptation.png"],
        ["X3S", "raw/X3S/stop_time_minimax.csv", "figures/x3s_value_of_observation.png"],
        ["X4", "raw/X4/policies_vs_optimum.csv", "figures/x4_policies_vs_optimum.png"],
        ["X5", "raw/X5/policy_comparison.csv", "–"],
        ["X5S", "raw/X5S/calibrated_stop_time.csv, paired_differences.csv",
         "figures/x5s_calibrated_worst_makespan.png, x5s_random_boxplots.png"],
        ["X6", "raw/X6/wrong_estimates.csv", "figures/x6_wrong_estimates.png"],
        ["X7", "raw/X7/failure_regimes.csv", "figures/x7_failure_regimes.png"],
        ["X8", "raw/X8/overhead.csv", "figures/x8_overhead.png"],
        ["X9", "raw/X9/sensitivity.csv", "–"],
    ]
    checks = ["Re-ran python run_tests.py", "Re-ran python run_experiments.py (full)",
              "Re-derived the worked scenario by hand", "Read the cited sections of each paper",
              "Verified every DOI, venue and page range", "Checked every number in this report against Results/"]
    return (
        h2("References")
        + write("complete, verified references (authors, title, venue, year, pages, DOI/link)", "Table 2; Literature_Notes.md")
        + h2("Reproducibility")
        + para(run("Execution instructions: README.md. Source: Simulation/. Tests: python run_tests.py. "
                   "Experiments: python run_experiments.py (about 31 min; --quick about 4 min).", size=20))
        + table(["Experiment", "Raw results (Results/)", "Figure (Results/)"], repro, widths=[1.2, 4.5, 4.5])
        + caption("Table 14. Raw results and figures per experiment.")
        + h2("Contributions")
        + write("Muhammad Usaid Javaid (26i-7815): contribution")
        + write("Syed Muhammad Rayyan (26i-7827): contribution")
        + h2("AI assistance")
        + write("which tools were used, for what, and what you checked", "Literature_Notes.md §10 (AI log)")
        + para(run("Checks performed (keep only those you actually did):", bold=True, size=20))
        + "".join(para(run("☐ " + c, size=20)) for c in checks)
    )


SECTIONS = {
    "1. Background and initial research direction": sec1,
    "2. Literature review and problem refinement": sec2,
    "3. Consolidated research problem": sec3,
    "4. Proposed research contribution": sec4,
    "5. System model and validation": sec5,
    "6. Experimental methodology": sec6,
    "7. Results and discussion": sec7,
    "8. Conclusions and limitations": sec8,
    "9. References and reproducibility": sec9,
}


def main():
    shutil.rmtree(WORK, ignore_errors=True)
    with zipfile.ZipFile(TEMPLATE) as z:
        z.extractall(WORK)
    docp = os.path.join(WORK, "word", "document.xml")
    doc = open(docp, encoding="utf-8").read()

    doc = doc.replace("[Axx]", "A06")
    doc = doc.replace("[Names and roll numbers]",
                      "Muhammad Usaid Javaid (26i-7815), Syed Muhammad Rayyan (26i-7827)")
    doc = doc.replace("Refined research title: [Title]",
                      "Refined research title: [WRITE: your refined title]")

    for title, fn in SECTIONS.items():
        i = doc.index(f"<w:t>{title}</w:t>")
        guide_end = doc.index("</w:p>", doc.index("</w:p>", i) + 6) + 6  # end of guidance paragraph
        doc = doc[:guide_end] + fn() + doc[guide_end:]

    open(docp, "w", encoding="utf-8").write(doc)

    os.makedirs(os.path.join(WORK, "word", "media"), exist_ok=True)
    rels_p = os.path.join(WORK, "word", "_rels", "document.xml.rels")
    rels = open(rels_p, encoding="utf-8").read()
    add = ""
    for rid, fname in IMAGES:
        shutil.copy(os.path.join(FIG, fname), os.path.join(WORK, "word", "media", fname))
        add += (f'<Relationship Id="{rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                f'relationships/image" Target="media/{fname}"/>')
    open(rels_p, "w", encoding="utf-8").write(rels.replace("</Relationships>", add + "</Relationships>"))

    ct_p = os.path.join(WORK, "[Content_Types].xml")
    ct = open(ct_p, encoding="utf-8").read()
    if 'Extension="png"' not in ct:
        ct = ct.replace("<Default Extension=\"rels\"", '<Default Extension="png" ContentType="image/png"/><Default Extension="rels"')
    open(ct_p, "w", encoding="utf-8").write(ct)

    if os.path.exists(OUT):
        os.remove(OUT)
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for root, _, files in os.walk(WORK):
            for f in files:
                full = os.path.join(root, f)
                arc = os.path.relpath(full, WORK).replace(os.sep, "/")
                z.write(full, arc)
    print("wrote", OUT, "with", len(IMAGES), "figures")


if __name__ == "__main__":
    main()
