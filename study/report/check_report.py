#!/usr/bin/env python3
"""Gated checks for report.md against the guide, the revised Discussion structure and the rubric.

Run:  python3 study/report/check_report.py
Exits non-zero if any HARD gate fails. Writes CHECKS.md next to this script.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
md = open(os.path.join(HERE, "report.md"), encoding="utf-8").read()
blocks = [" ".join(l.strip() for l in b.strip().splitlines()) for b in md.split("\n\n") if b.strip()]


def plain(b):
    b = re.sub(r"^(#+!?|@\w+)\s*", "", b)
    return re.sub(r"[*~]", "", b)


def words(t):
    return len(re.findall(r"\S+", t))


def section(start_pred, end_pred):
    i = next(k for k, b in enumerate(blocks) if start_pred(b))
    j = next(k for k, b in enumerate(blocks) if k > i and end_pred(b))
    return blocks[i + 1:j]


def text_of(bs, skip_generated=True):
    return " ".join(plain(b) for b in bs if not (skip_generated and b.startswith("@") and not b.startswith(("@n ", "@c "))))


abstract = section(lambda b: b == "#! Abstract", lambda b: b.startswith("#! "))
intro = section(lambda b: b.startswith("#! The Effect"), lambda b: b == "# Method")
method = section(lambda b: b == "# Method", lambda b: b == "# Results")
results = section(lambda b: b == "# Results", lambda b: b == "# Discussion")
discussion = section(lambda b: b == "# Discussion", lambda b: b.startswith("#! References"))
refs = section(lambda b: b.startswith("#! References"), lambda b: b.startswith("#! Appendix A"))
body_blocks = intro + ["# Method"] + method + ["# Results"] + results + ["# Discussion"] + discussion
body = text_of(body_blocks)
disc_paras = [b for b in discussion if not b.startswith(("#", "@"))]

H1 = ("high school students will give a higher overall rating of likeability and quality to a song they are told took "
      "1 week to make than to a song they are told took 2 days to make")
results_out = []


def gate(name, ok, detail="", hard=True):
    results_out.append((name, ok, detail, hard))


# ---------------------------------------------------------------- word counts
wc = {"Introduction": words(text_of(intro)), "Method": words(text_of(["# Method"] + method)),
      "Results": words(text_of(["# Results"] + results)), "Discussion": words(text_of(["# Discussion"] + discussion))}
total = sum(wc.values())
limits = {"Introduction": (600, 750), "Method": (400, 500), "Results": (200, 300), "Discussion": (600, 700)}
for k, (lo, hi) in limits.items():
    gate(f"{k} length {lo}–{hi}", lo <= wc[k] <= hi, f"{wc[k]} words", hard=False)
gate("Main body 1,800–2,200 words", 1800 <= total <= 2200, f"{total} words")
aw = words(text_of(abstract))
gate("Abstract 120–150 words", 120 <= aw <= 150, f"{aw} words")

# ---------------------------------------------------------------- hypothesis consistency
low = lambda bs: text_of(bs).lower()  # noqa: E731
gate("H₁ wording identical in Introduction", H1 in low(intro))
gate("H₁ wording identical in Discussion", H1 in low(discussion))
ab = low(abstract)
gate("Abstract states the hypothesis was supported and names IV/DV",
     "supported the hypothesis" in ab and "production time" in ab and "likeability and quality" in ab)

# ---------------------------------------------------------------- numbers consistent
for num in ["7.06", "6.08", "1.10", "1.31", "*W* = 18", "110"]:
    gate(f"Key number {num} in Abstract, Results and Discussion",
         all(num in " ".join(sec) for sec in (abstract, results, discussion)))

# ---------------------------------------------------------------- language
pron = re.findall(r"\b(I|we|We|our|Our|us|my|My|they|They)\b", re.sub(H1, "", body, flags=re.I))
gate("Third person in main body (no I/we/our/they)", not pron, ", ".join(sorted(set(pron))))
gate("No em dashes (humanizer cap)", "—" not in md.replace("–", ""), f"{md.count('—')} found")
tells = ["delve", "tapestry", "intricate", "pivotal", "underscore", "foster", "testament", "showcas", "realm", "meticulous", "robust",
         "seamless", "elevate", "leverage", "notably", "crucially", "arguably", "moreover", "furthermore", "additionally",
         "in summary", "overall,", "it is important to note", "in today's", "at its core"]
found = [t for t in tells if t in (body + " " + text_of(abstract)).lower()]
gate("No humanizer vocabulary tells", not found, ", ".join(found))
not_only = len(re.findall(r"not only", body, flags=re.I))
gate("No 'not only… but' formula", not_only == 0, str(not_only), hard=False)

# ---------------------------------------------------------------- citations ↔ references
cited = set()
for m in re.finditer(r"\(([A-Z][^()]*?\d{4})\)", body + " " + text_of(abstract)):
    for part in m.group(1).split(";"):
        a = re.match(r"\s*([A-Z][A-Za-z\-]+)", part)
        if a:
            cited.add(a.group(1))
for m in re.finditer(r"\b([A-Z][A-Za-z\-]+)(?: et al\.)?(?: and [A-Z][A-Za-z\-]+)? \((\d{4})\)", body + " " + text_of(abstract)):
    cited.add(m.group(1))
ref_authors = {re.match(r"@h ([A-Z][A-Za-z\-]+)", b).group(1) for b in refs if b.startswith("@h ")}
cited &= {"Kruger", "Tversky", "Kahneman", "Aronson", "Craik", "Mills", "Frederick", "Wirtz"} | ref_authors
gate("Every cited first author is in References", cited <= ref_authors | {"Mills", "Frederick", "Wirtz"}, f"cited={sorted(cited)}")
gate("Every reference is cited in the text", all(a in body + text_of(abstract) for a in ref_authors), f"refs={sorted(ref_authors)}")
ref_names = [plain(b) for b in refs if b.startswith("@h ")]
gate("References alphabetical", ref_names == sorted(ref_names), "")

# ---------------------------------------------------------------- appendices
for letter in "ABCDE":
    gate(f"Appendix {letter} cited in main body", f"Appendix {letter}" in body)
    gate(f"Appendix {letter} exists", f"#! Appendix {letter}" in md)

# ---------------------------------------------------------------- structure (guide)
gate("Title page has title, names, block, course, date, word count",
     all(s in md for s in ["**The Effect of Stated Production Time", "Block A1", "AT Psychology, Singapore American School", "December 2026", "Word count"]))
gate("Method has Design, Participants, Materials, Procedure in order",
     [b for b in method if b.startswith("## ")] == ["## Design", "## Participants", "## Materials", "## Procedure"])
gate("Introduction has Aim, IV, DV, H₁, H₀ subheadings",
     [b for b in intro if b.startswith("## ")] == ["## Aim", "## Independent Variable", "## Dependent Variable", "## Research Hypothesis (H~1~)", "## Null Hypothesis (H~0~)"])
res_t = text_of(results)
gate("Results: DV scoring, Table 1, Figure 1, test + reason + value + critical + N + H₀ decision",
     all(s in " ".join(results) for s in ["@TABLE1", "@FIG1"]) and all(s in res_t for s in ["mean of their likeability", "one-tailed Wilcoxon", "because", "W = 18", "critical value was 110", "N = 29", "null hypothesis was rejected", "Appendix E"]))
gate("Results contain no raw data and no theory interpretation", not any(s in res_t for s in ["heuristic", "Kruger", "suggest"]))

# ---------------------------------------------------------------- Discussion (revised structure)
gate("Discussion has exactly 4 paragraphs", len(disc_paras) == 4, str(len(disc_paras)))
if len(disc_paras) == 4:
    p1, p2, p3, p4 = [plain(p) for p in disc_paras]
    gate("¶1 restates H₁, supported, means + test, why, outliers",
         H1 in p1.lower() and "was supported" in p1 and "W = 18" in p1 and "attributed to perceived effort" in p1 and "0.56" in p1)
    gate("¶2 compares direction and size with the anchor study and evaluates theory with citations",
         "same direction" in p2 and "effect size" in p2 and "Kruger et al. (2004)" in p2 and "(Kahneman & Frederick, 2002)" in p2 and "extend" in p2)
    gate("¶3 two specific limitations, ≥1 internal validity/reliability, tied to results, concrete fixes",
         "One limitation" in p3 and "second limitation" in p3 and ("internal validity" in p3 or "reliability" in p3) and "0.98" in p3 and "0.56" in p3
         and "would remove" in p3 and "Recorded instructions" in p3)
    gate("¶3 avoids bare 'small sample' / 'ecological validity'", "small sample" not in p3.lower() and "ecological validity" not in p3.lower())
    gate("¶4 conclusion from data, mirrored situation + changed situation, justified application, further research",
         "For this sample of 32" in p4 and "closely mirrors" in p4 and "would probably change" in p4 and "27 of 32" in p4 and "Further research" in p4)

# ---------------------------------------------------------------- rubric (Meets with Distinction)
gate("Rubric · Introduction: synthesizes diverse perspectives (≥3 theoretical sources incl. a contrasting one)",
     all(s in text_of(intro) for s in ["Tversky and Kahneman (1974)", "Kahneman and Frederick (2002)", "Kruger et al. (2004)", "(Aronson & Mills, 1959)"]))
gate("Rubric · Introduction: identifies a gap and justifies the study before H₁",
     "left open" in text_of(intro) and "Four modifications were made" in text_of(intro))
gate("Rubric · Method: replicable detail (dates, materials, versions, scales, order, appendices)",
     all(s in text_of(method) for s in ["13 and 20 November 2026", "Version X", "version Y", "1 = hate, 11 = love", "Appendix B", "face down"]))
gate("Rubric · Discussion: analyzes how findings support AND extend past research",
     len(disc_paras) == 4 and "support Kruger" in plain(disc_paras[1]) and "extend the original findings" in plain(disc_paras[1]))
gate("Rubric · Discussion: justifies real-world implication with data", len(disc_paras) == 4 and "27 of 32" in plain(disc_paras[3]) and "should judge" in plain(disc_paras[3]))
gate("Rubric · APA: all required parts present (title, abstract, references, appendices A–E)",
     all(s in md for s in ["#! Abstract", "#! References", "#! Appendix A", "#! Appendix E"]))

# ---------------------------------------------------------------- outstanding facts
adds = re.findall(r"\[ADD[^\]]*\]", md)

# ---------------------------------------------------------------- write report
lines = ["# Gated Checks: Research Report", "",
         "Generated by `check_report.py` from `report.md`. Hard gates must pass; soft gates are the guide's suggested section lengths.", "",
         f"**Main body: {total} words** · " + " · ".join(f"{k} {v}" for k, v in wc.items()) + f" · Abstract {aw}", "",
         "| Gate | Result | Detail |", "|---|---|---|"]
for name, ok, detail, hard in results_out:
    lines.append(f"| {name}{'' if hard else ' *(soft)*'} | {'✅ PASS' if ok else ('❌ FAIL' if hard else '⚠️ outside')} | {detail} |")
lines += ["", f"## Facts only the group can supply ({len(adds)} [ADD] marks)", ""] + [f"- {a}" for a in sorted(set(adds))]
open(os.path.join(HERE, "CHECKS.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")

failed = [r for r in results_out if r[3] and not r[1]]
soft = [r for r in results_out if not r[3] and not r[1]]
print("\n".join(lines[4:6]))
for name, ok, detail, hard in results_out:
    if not ok:
        print(("FAIL " if hard else "SOFT ") + name + (f" [{detail}]" if detail else ""))
print(f"{len(results_out) - len(failed) - len(soft)}/{len(results_out)} gates passed; {len(failed)} hard failures; {len(soft)} soft")
sys.exit(1 if failed else 0)
