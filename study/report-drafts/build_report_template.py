#!/usr/bin/env python3
"""Build the research report template as a Word file (for upload to Google Docs).

Modelled on the sample report's layout:
  * Times New Roman 12, double-spaced, 1" margins, page number top right
  * title page → abstract → introduction → method → results → discussion
  * references and appendices A–E, each on a new page

Data-only parts (Table 1, Figure 1, Appendix E tables and working) are computed
from study/data/raw_data.csv with the same validated functions as analyze.py.
Everything the group must write is a grey, italic, bracketed prompt.

Run:  python3 study/report-drafts/build_report_template.py   (needs python-docx)
Writes study/report-drafts/report-template.docx
"""
import os
import statistics as st
import sys

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data")
sys.path.insert(0, DATA)
import analyze  # noqa: E402

rows = analyze.load()
analyze.verify(rows)

hi = [r["combined_1wk"] for r in rows]
lo = [r["combined_2d"] for r in rows]
M1, M2, S1, S2 = st.mean(hi), st.mean(lo), st.stdev(hi), st.stdev(lo)
W = analyze.wilcoxon([r["d_combined"] for r in rows])
assert (round(M1, 2), round(M2, 2), round(S1, 2), round(S2, 2), W["T"], W["n"], W["crit01"]) == (7.06, 6.08, 1.10, 1.31, 18, 29, 110)

GREY = RGBColor(0x7F, 0x7F, 0x7F)
TITLE = "The Effect of Stated Production Time on Ratings of Song Likeability and Quality in High School Students"


def g(x):
    return f"{x:g}".replace("-", "−")


# ---------------------------------------------------------------- document setup
doc = Document()
for s in doc.sections:
    s.top_margin = s.bottom_margin = s.left_margin = s.right_margin = Inches(1)
normal = doc.styles["Normal"]
normal.font.name = "Times New Roman"
normal.element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
normal.font.size = Pt(12)
pf = normal.paragraph_format
pf.line_spacing_rule = WD_LINE_SPACING.DOUBLE
pf.space_before = pf.space_after = Pt(0)

# page number, top right
hp = doc.sections[0].header.paragraphs[0]
hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
run = hp.add_run()
run.font.name = "Times New Roman"
run.font.size = Pt(12)
for tag, attr in (("w:fldChar", {"w:fldCharType": "begin"}), ("w:instrText", None), ("w:fldChar", {"w:fldCharType": "end"})):
    el = OxmlElement(tag)
    if attr:
        for k, v in attr.items():
            el.set(qn(k), v)
    else:
        el.set(qn("xml:space"), "preserve")
        el.text = "PAGE"
    run._r.append(el)


# ---------------------------------------------------------------- helpers

def _font(run, size=None):
    """Set Times New Roman on the run itself (Google Docs ignores the style default)."""
    run.font.name = "Times New Roman"
    rpr = run._r.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    for k in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rfonts.set(qn(k), "Times New Roman")
    run.font.size = Pt(size or 12)

def add(segments, kind="body", page_break=False, keep=False):
    """segments: list of (text, fmt) where fmt uses b/i/p(prompt)/sub; or a plain string."""
    if isinstance(segments, str):
        segments = [(segments, "")]
    p = doc.add_paragraph()
    f = p.paragraph_format
    if kind == "body":
        f.first_line_indent = Inches(0.5)
    elif kind in ("center", "h1"):
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    elif kind == "hanging":
        f.left_indent = Inches(0.5)
        f.first_line_indent = Inches(-0.5)
    if page_break:
        f.page_break_before = True
    if kind in ("h1", "h2") or keep:
        f.keep_with_next = True
    for text, fmt in segments:
        r = p.add_run(text)
        _font(r)
        if "b" in fmt or kind in ("h1", "h2"):
            r.bold = True
        if "i" in fmt or "p" in fmt:
            r.italic = True
        if "p" in fmt:
            r.font.color.rgb = GREY
        if "sub" in fmt:
            r.font.subscript = True
    return p


def prompt(text, kind="body"):
    return add([(f"[{text}]", "p")], kind)


def h1(text, page_break=False):
    return add([(text, "b")], "h1", page_break)


def h2(text):
    return add([(text, "b")], "h2")


def set_border(cell, **edges):
    tcPr = cell._tc.get_or_add_tcPr()
    borders = tcPr.find(qn("w:tcBorders"))
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        tcPr.append(borders)
    for edge, val in edges.items():
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), val)
        el.set(qn("w:sz"), "6" if val == "single" else "0")
        el.set(qn("w:color"), "000000")
        borders.append(el)


def apa_table(header, body, widths=None, font_size=11):
    """APA style: horizontal rules above and below the header and below the last row only."""
    t = doc.add_table(rows=1 + len(body), cols=len(header))
    t.alignment = WD_TABLE_ALIGNMENT.LEFT
    for ri, values in enumerate([header] + body):
        for ci, val in enumerate(values):
            cell = t.cell(ri, ci)
            cell.text = ""
            p = cell.paragraphs[0]
            p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
            p.paragraph_format.first_line_indent = Inches(0)
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT if ci == 0 else WD_ALIGN_PARAGRAPH.CENTER
            for text, fmt in (val if isinstance(val, list) else [(str(val), "")]):
                r = p.add_run(text)
                _font(r, font_size)
                r.bold = "b" in fmt
                r.italic = "i" in fmt
            edges = {"left": "nil", "right": "nil", "top": "nil", "bottom": "nil"}
            if ri == 0:
                edges.update(top="single", bottom="single")
            if ri == len(body):
                edges.update(bottom="single")
            set_border(cell, **edges)
            if widths:
                cell.width = Inches(widths[ci])
    return t


def caption(number, title):
    add([(number, "b")], "left", keep=True)
    add([(title, "i")], "left", keep=True)


def note(segments):
    add([("Note.", "i"), (" ", "")] + segments, "left")


# ================================================================ TITLE PAGE
for _ in range(3):
    add("", "center")
add([(TITLE, "b")], "center")
add([("A Partial Replication of Kruger, Wirtz, Van Boven and Altermatt (2004)", "b")], "center")
add("", "center")
add([("Leonard Roi, Sasha ", ""), ("[surname]", "p"), (", Leon ", ""), ("[surname]", "p"), (" and Kyte ", ""), ("[surname]", "p")], "center")
add("Block A1", "center")
add("AT Psychology, Singapore American School", "center")
add("December 2026", "center")
add([("Word count (Introduction to Discussion): ", ""), ("[final count, after deleting all grey prompts]", "p")], "center")
add("", "center")
prompt("Template: delete every grey prompt as you write. Page numbers are already set in the top-right header.", "center")

# ================================================================ ABSTRACT
h1("Abstract", page_break=True)
prompt("WRITE LAST. One paragraph, 120–150 words, no first-line indent. 1–2 sentences each: "
       "(1) Context & aim: This experiment partially replicated Kruger et al. (2004) to investigate the effect of a song's stated production time on ratings of its likeability and quality, based on the effort heuristic… "
       "(2) Participants & design: A sample of 32 high school students was recruited using opportunity sampling in a repeated measures design… "
       "(3) Procedure: Participants heard two songs, one described as taking 1 week to make and the other 2 days, and rated each… "
       "(4) Findings: Songs described as taking 1 week were rated higher (M = 7.06, SD = 1.10) than songs described as taking 2 days (M = 6.08, SD = 1.31). A Wilcoxon signed-ranks test indicated that this difference was significant (W = 18, critical value = 110, p < .01). "
       "(5) Conclusion & application: These findings supported the hypothesis that [identical H₁ wording], suggesting that…", "left")

# ================================================================ INTRODUCTION
h1(TITLE, page_break=True)
prompt("PART 1: THEORY, 150–200 words. Sample move: open with the phenomenon in plain words (people judge work as better when they believe more effort went into it), THEN name and cite the theory. "
       "Cover: heuristics as mental shortcuts that usually work but cause predictable errors; attribute substitution (a hard question, \"how good is it?\", replaced by an easier one, \"how much effort went in?\"); "
       "stronger effects when information is ambiguous; the effort heuristic (Kruger et al., 2004). Define key terms. Textbook source? Use a secondary citation: (Original, Year, as cited in Textbook, Year).")
prompt("PART 2: ANCHOR STUDY, 200–250 words. Four things: "
       "(1) Aim: whether the time a poet supposedly spent on a poem affects liking, judged quality and perceived worth. "
       "(2) Method: experiment with random allocation; 138 Williams College intro psychology students (89 women, 45 men, 4 undeclared); everyone read the same poem; half were told it took 18 hours and half 4 hours; participants wrote about it, then rated liking, quality and monetary value. Name the IV and DV explicitly. "
       "(3) Findings, with numbers: liking and quality significantly higher in the 18-hour condition [ADD their means]; monetary value marginal (p = .059); no gender effect. "
       "(4) LINK TO THEORY, the part most often left out: \"These results supported the effort heuristic because the poem was identical in both conditions, so…\"")
prompt("PART 3: WHY REPLICATE + MODIFICATIONS, 150–200 words. Why: does the effect hold for high school students, for music, and when each person judges both effort levels? "
       "Sample move: \"[Number] modifications were made, and each preserved the core manipulation…\" then First / Second / Third, each with its (category): "
       "songs instead of a poem (construct adaptation and access); 1 week vs 2 days instead of 18 vs 4 hours, after the pilot (construct validity and measurement); "
       "repeated measures with counterbalancing instead of independent groups (methodological control); combined liking + quality DV, monetary value dropped (feasibility and standardization).")
h2("Aim")
prompt("One sentence: To investigate the effect of a song's stated production time on ratings of its likeability and quality in high school students.", "left")
h2("Independent Variable")
prompt("Stated production time, operationalized as each participant hearing two songs, one described as taking 1 week to make (high effort) and the other 2 days (low effort).", "left")
h2("Dependent Variable")
prompt("Perceived quality, operationalized as the mean of two ratings given after each song: likeability (1 = hate, 11 = love) and quality (1 = bad, 11 = great).", "left")
add([("Research Hypothesis (H", "b"), ("1", "bsub"), (")", "b")], "h2")
prompt("Your ONE agreed wording, pasted identically in the Abstract and Discussion: High school students will give a higher overall rating of likeability and quality to a song they are told took 1 week to make than to a song they are told took 2 days to make.", "left")
add([("Null Hypothesis (H", "b"), ("0", "bsub"), (")", "b")], "h2")
prompt("There will be no significant difference in the overall likeability and quality ratings between the song students are told took 1 week to make and the song they are told took 2 days to make; any difference is due to chance.", "left")

# ================================================================ METHOD
h1("Method")
h2("Design")
prompt("About 100 words. Experiment with a repeated measures design (each participant rated both songs). Controls participant variables (music taste, rating harshness). "
       "Weaknesses and how they were controlled: song quality as a confound → which song was labelled 1 week was counterbalanced (answer-sheet versions X/Y handed out alternately); order effects → order of songs counterbalanced.")
h2("Participants")
prompt("About 100 words. N = 32 high school students [ADD ages, gender split, number of advisories]. Target population. Opportunity sampling of SAS advisories whose advisors agreed, and why (practical, varied backgrounds). "
       "Controlled characteristic: AT Psychology students' data excluded, because they could guess the IV (demand characteristics).")
prompt("About 50 words, ethics. Informed consent (see Appendix C) described the study in general terms without mentioning effort or time; voluntary; confidential (no names); right to withdraw. "
       "Deception: the production times were invented. Debriefing (see Appendix D): true aim, real song information, right to withdraw data, request not to tell other advisories.")
h2("Materials")
prompt("About 80 words. Two songs, SoR and CYFI [ADD titles/artists], of similar genre, style and duration, and two answer-sheet versions, X and Y (see Appendix A). "
       "Explain the material you created: versions identical except which song was labelled 2 days; handed out alternately (counterbalancing); filler details hide that time is the IV (demand characteristics); face down; rating anchors printed.")
h2("Procedure")
prompt("About 140 words, chronological, past tense. Testing in advisory sessions on 13 and 20 November 2026 → consent collected → participants sat apart, silent (AT Psychology students' data not used) → numbered answer sheets (X/Y alternating) face down → "
       "standardized instructions read (see Appendix B) → participants wrote down the song information, including the production time → song 1 played and rated, then song 2 [ADD song length / rating time] → sheets collected → debrief (see Appendix D). "
       "Pilot sentence: Following a pilot study, the stated production times were changed from 2 and 20 hours to 2 days and 1 week, and participants were asked to write down the production information.")

# ================================================================ RESULTS
h1("Results")
prompt("No interpretation here, and no raw data. Step 1, how the DV was scored: Each participant's score for each song was the mean of their likeability and quality ratings, giving a score from 1 to 11. Raw scores are presented in Appendix E.")
prompt("Step 2, one sentence on Table 1: As shown in Table 1, songs described as taking 1 week received higher ratings on average, a difference of 0.98 points; ratings in the 2-day condition were more widely spread.")
caption("Table 1", "Mean and Standard Deviation of Combined Likeability and Quality Ratings in Each Condition")
apa_table(["Condition", [("n", "i")], [("M", "i")], [("SD", "i")]],
          [["1 week (high effort)", "32", f"{M1:.2f}", f"{S1:.2f}"],
           ["2 days (low effort)", "32", f"{M2:.2f}", f"{S2:.2f}"]],
          widths=[2.6, 0.8, 0.8, 0.8], font_size=12)
note([("Ratings could range from 1 to 11.", "")])
caption("Figure 1", "Mean Combined Likeability and Quality Rating for Songs Described as Taking 1 Week or 2 Days to Make")
doc.add_picture(os.path.join(DATA, "figure1_mean_rating_by_effort.png"), width=Inches(5.5))
note([("Error bars show ±1 standard deviation; ", ""), ("N", "i"), (" = 32.", "")])
prompt("Step 3, one sentence under Figure 1, e.g.: Figure 1 shows that mean ratings were higher in the 1-week condition.")
prompt("Step 4, inferential test (the sample's three-part justification): A one-tailed Wilcoxon signed-ranks test was used because the hypothesis was directional, the design was repeated measures and the ratings were treated as ordinal. "
       "The calculated value was W = 18, the critical value was 110 (N = 29 after three tied scores were excluded, p < .01), and the null hypothesis was therefore rejected. The calculations are presented in Appendix E.")

# ================================================================ DISCUSSION
h1("Discussion")
prompt("¶1 FINDINGS & HYPOTHESIS. Restate H₁ (identical wording) and say whether it was supported. Key numbers: M = 7.06 vs 6.08; W = 18, critical value = 110, N = 29, p < .01. "
       "Why it was supported (only the stated time differed). Unexpected results / outliers: the 2 reversals were in one group, whose mean difference was 0.56 vs 1.00–1.25; ratings in the 2-day condition were more spread out.")
prompt("¶2 ANCHOR STUDY & THEORY. Same direction as Kruger et al. (2004)? Similar effect size [ADD their means]? Ours: about 1 point on an 11-point scale. "
       "Differences explained by the modifications, sample or procedure. Support / challenge / partly support the effort heuristic, citing your Introduction sources. "
       "Supporting evidence: the between-student check was significant for both songs (U = 77, U = 69.5, critical value 83); the songs were rated almost identically when labels are ignored (6.53 vs 6.61).")
prompt("¶3 LIMITATIONS & IMPROVEMENTS. Two SPECIFIC limitations of the design, materials or procedure, at least one on internal validity or reliability. No bare \"small sample\" or \"ecological validity\". "
       "Tie each to the ¶1 numbers and give a concrete fix. E.g. (1) demand characteristics from seeing both production times → the uniform 1–2 point shift → independent measures plus a question about the aim, excluding those who guessed; "
       "(2) inconsistent testing conditions between group sessions → the group with a 0.56 difference → recorded instructions, headphones, logging the session and order on every sheet.")
prompt("¶4 CONCLUSION & IMPLICATIONS. A specific conclusion supported by the data. Generalisation: one real-world situation the task mirrors well (e.g. an unfamiliar song with a caption stating production time) AND one where real-world factors would change the outcome (e.g. musical expertise, well-known artists). "
       "A justified application (e.g. blind judging of creative work, since 27 of 32 participants rated an identical song higher). One direction for further research.")
prompt("Already drafted: study/report-drafts/discussion.md in the repo (about 670 words). Fill its [INSERT] placeholder and match the H₁ wording.")

# ================================================================ REFERENCES
h1("References", page_break=True)
add([("Kruger, J., Wirtz, D., Van Boven, L., & Altermatt, T. W. (2004). The effort heuristic. ", ""),
     ("Journal of Experimental Social Psychology, 40", "i"), ("(1), 91–98. ", ""), ("[ADD DOI: https://doi.org/…]", "p")], "hanging")
add([("[Add in alphabetical order: your course textbook (if you used a secondary citation); the two songs (Artist. (Year). Title [Song]. Label.); any online calculator used. "
      "Every entry must be cited in the text, and every citation listed here.]", "p")], "hanging")

# ================================================================ APPENDICES
h1("Appendix A", page_break=True)
h1("Materials")
h2("Songs")
prompt("The two songs used in both conditions: SoR [full title, artist, year, length] and CYFI [full title, artist, year, length]. Say why they were chosen (similar genre, style and duration).")
h2("Answer Sheet: Version X")
prompt("Paste version X: song information with filler details, stating that the FIRST song took 2 days to make (the other 1 week), followed by the likeability (1 = hate, 11 = love) and quality (1 = bad, 11 = great) scales for each song.")
h2("Answer Sheet: Version Y")
prompt("Paste version Y: identical to version X except that the SECOND song is the one described as taking 2 days.")

h1("Appendix B", page_break=True)
h1("Standardized Instructions")
add("The following script was read verbatim to every group. Text in italics in brackets was an instruction to the researchers and was not read aloud.")
prompt("Paste the script in order: greeting → consent → sit apart, silent → hand out sheets face down → turn over and write down the song information → song 1, rate → song 2, rate → collect → debrief. "
       "Put stage directions in italics in brackets, e.g. [Hand out answer sheets, alternating versions X and Y.]")

h1("Appendix C", page_break=True)
h1("Informed Consent Form")
prompt("Paste the consent form: purpose in general terms (no mention of effort or time); what participation involves and how long it takes; voluntary; confidential and anonymous; right to withdraw at any time; signature and date lines.")

h1("Appendix D", page_break=True)
h1("Debriefing Statement")
prompt("Paste the debrief: the true aim (effort heuristic; partial replication of Kruger et al., 2004); the production times were invented (deception); the real information about the songs; "
       "right to withdraw data; request not to tell other advisories; question about whether they guessed the aim; contact details.")

h1("Appendix E", page_break=True)
h1("Raw Data and Calculations")
h2("Raw Data")
add("Table E1 presents every participant's ratings. Participants were numbered within each data sheet (S1–S4). Combined scores are the mean of the likeability and quality ratings; the difference is the 1-week score minus the 2-day score.")
caption("Table E1", "Likeability, Quality and Combined Ratings for Each Participant in Each Condition")
e1 = [[f"S{r['sheet']}-{r['participant']}", r["stimulus_1wk"],
       str(r["liking_1wk"]), str(r["quality_1wk"]), g(r["combined_1wk"]),
       str(r["liking_2d"]), str(r["quality_2d"]), g(r["combined_2d"]), g(r["d_combined"])] for r in rows]
e1.append([[("Mean", "b")], "",
           [(f"{st.mean(r['liking_1wk'] for r in rows):.2f}", "b")], [(f"{st.mean(r['quality_1wk'] for r in rows):.2f}", "b")], [(f"{M1:.2f}", "b")],
           [(f"{st.mean(r['liking_2d'] for r in rows):.2f}", "b")], [(f"{st.mean(r['quality_2d'] for r in rows):.2f}", "b")], [(f"{M2:.2f}", "b")],
           [(f"{st.mean(r['d_combined'] for r in rows):.2f}", "b")]])
apa_table(["Participant", "Song labelled 1 week", "1 wk liking", "1 wk quality", "1 wk combined", "2 d liking", "2 d quality", "2 d combined", "Difference"], e1,
          widths=[0.85, 0.75, 0.6, 0.65, 0.75, 0.6, 0.65, 0.75, 0.75], font_size=10)
note([("SoR and CYFI are the two songs (see Appendix A). Ratings could range from 1 to 11.", "")])

h2("Descriptive Statistics")
add([("The mean was calculated as ", ""), ("M", "i"), (" = Σ", ""), ("x", "i"), (" ÷ ", ""), ("n", "i"), (". The sample standard deviation was calculated as ", ""),
     ("SD", "i"), (" = √[(Σ", ""), ("x", "i"), ("² − (Σ", ""), ("x", "i"), (")² ÷ ", ""), ("n", "i"), (") ÷ (", ""), ("n", "i"), (" − 1)], with ", ""), ("n", "i"),
     (" = 32 in each condition. Table E2 shows the working for the combined scores.", "")])
caption("Table E2", "Calculation of the Mean and Standard Deviation of Combined Ratings for Each Condition")


def working(xs):
    n = len(xs)
    sx, sx2 = sum(xs), sum(x * x for x in xs)
    corr = sx * sx / n
    var = (sx2 - corr) / (n - 1)
    return [g(sx), f"{sx / n:.2f}", g(sx2), f"{corr:.2f}", f"{var:.2f}", f"{var ** 0.5:.2f}"]


labels = ["Σx", "M = Σx ÷ 32", "Σx²", "(Σx)² ÷ 32", "Variance = (Σx² − (Σx)² ÷ 32) ÷ 31", "SD = √variance"]
apa_table(["Step", "1 week", "2 days"], [[l, a, b] for l, a, b in zip(labels, working(hi), working(lo))], widths=[3.4, 1.2, 1.2], font_size=12)

h2("Wilcoxon Signed-Ranks Test")
add(f"For each participant, the 2-day combined score was subtracted from the 1-week combined score. {W['zeros']} participants had a difference of zero and were excluded, leaving n = {W['n']}. "
    "The absolute differences were ranked from lowest to highest, and tied values were given the mean of the ranks they occupied. Table E3 shows the ranking.")
caption("Table E3", "Ranking of Absolute Differences and Rank Sums for Positive and Negative Differences")
e3, pos = [], 1
for val in sorted(set(abs(d) for d in W["nz"])):
    k = sum(abs(d) == val for d in W["nz"])
    kp = sum(d == val for d in W["nz"])
    km = sum(d == -val for d in W["nz"])
    rk = W["ranks"][val]
    e3.append([g(val), str(k), f"{pos}" if k == 1 else f"{pos}–{pos + k - 1}", g(rk), str(kp), str(km), g(rk * kp), g(rk * km)])
    pos += k
e3.append([[("Total", "b")], [(str(W["n"]), "b")], "", "", "", "", [(g(W["tpos"]), "b")], [(g(W["tneg"]), "b")]])
apa_table(["|d|", "Count", "Ranks occupied", "Mean rank", "Number positive", "Number negative", "Rank sum (+)", "Rank sum (−)"], e3,
          widths=[0.6, 0.7, 0.9, 0.8, 0.9, 0.9, 0.8, 0.8], font_size=11)
n = W["n"]
note([(f"As a check, {g(W['tpos'])} + {g(W['tneg'])} = {g(W['tpos'] + W['tneg'])}, which equals {n} × {n + 1} ÷ 2.", "")])
add([("The observed value of ", ""), ("W", "i"), (f" is the smaller rank sum, {g(W['T'])}. For a one-tailed test at ", ""), ("p", "i"), (f" < .01 with ", ""), ("n", "i"),
     (f" = {n}, the critical value is {W['crit01']} (at ", ""), ("p", "i"), (f" < .05 it is {W['crit05']}). The observed value is less than or equal to the critical value, "
                                                                              "so the result is significant and the null hypothesis was rejected. ", ""),
     ("[If you used an online calculator, add its output here as Figure E1, with a Note citing it, and add it to the References.]", "p")])

dest = os.path.join(HERE, "report-template.docx")
doc.save(dest)
print("wrote", dest)
