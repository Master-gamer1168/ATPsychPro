#!/usr/bin/env python3
"""Build the full research report (report.docx) from report.md.

Markup used in report.md (one paragraph per blank-line-separated block):
  #! Heading     level-1 heading (bold, centered), starting a new page
  #  Heading     level-1 heading (bold, centered)
  ## Heading     level-2 heading (bold, flush left)
  @c text        centered line            @n text   paragraph without first-line indent
  @h text        hanging-indent reference @g text   grey bracketed note to the group
  @br            empty centered line      @TABLE1 / @FIG1 / @E1 ... generated blocks
  inline: *italic*  **bold**  ~subscript~ ; {WORDCOUNT} is filled in automatically.
  Any other block is a body paragraph with a 0.5" first-line indent.

All numbers in generated blocks come from study/data/raw_data.csv through the
validated functions in study/data/analyze.py.

Run:  python3 study/report/build_report.py      (needs python-docx)
"""
import os
import re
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

GREY = RGBColor(0x7F, 0x7F, 0x7F)


def g(x):
    return f"{x:g}".replace("-", "−")


# ---------------------------------------------------------------- data
rows = analyze.load()
analyze.verify(rows)
hi = [r["combined_1wk"] for r in rows]
lo = [r["combined_2d"] for r in rows]
M1, M2, S1, S2 = st.mean(hi), st.mean(lo), st.stdev(hi), st.stdev(lo)
W = analyze.wilcoxon([r["d_combined"] for r in rows])
MW = {}
for song in ("SoR", "CYFI"):
    a = [analyze.song_score(r, song, "combined")[0] for r in rows if r["stimulus_1wk"] == song]
    b = [analyze.song_score(r, song, "combined")[0] for r in rows if r["stimulus_1wk"] != song]
    MW[song] = (a, b, analyze.mann_whitney(a, b))
assert (round(M1, 2), round(M2, 2), round(S1, 2), round(S2, 2), W["T"], W["n"], W["crit01"]) == (7.06, 6.08, 1.10, 1.31, 18, 29, 110)
assert (MW["SoR"][2]["U"], MW["CYFI"][2]["U"], MW["SoR"][2]["crit05"]) == (77, 69.5, 83)


# ---------------------------------------------------------------- word count
def body_word_count(md):
    """Words from the Introduction (repeated title) to the end of the Discussion, headings included."""
    blocks = [b.strip() for b in md.split("\n\n") if b.strip()]
    start = next(i for i, b in enumerate(blocks) if b.startswith("#! The Effect"))
    end = next(i for i, b in enumerate(blocks) if b.startswith("#! References"))
    words = 0
    for b in blocks[start + 1:end]:
        if b.startswith("@") and not b.startswith(("@n ", "@c ")):
            continue  # generated tables/figures are excluded from the word count
        text = re.sub(r"^(#+!?|@\w+)\s*", "", b)
        text = re.sub(r"[*~]", "", text)
        words += len(re.findall(r"\S+", text))
    return words


# ---------------------------------------------------------------- docx helpers
doc = Document()
for s in doc.sections:
    s.top_margin = s.bottom_margin = s.left_margin = s.right_margin = Inches(1)
normal = doc.styles["Normal"]
normal.font.name = "Times New Roman"
normal.font.size = Pt(12)
pf = normal.paragraph_format
pf.line_spacing_rule = WD_LINE_SPACING.DOUBLE
pf.space_before = pf.space_after = Pt(0)


def _font(run, size=12):
    run.font.name = "Times New Roman"
    rpr = run._r.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    for k in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rfonts.set(qn(k), "Times New Roman")
    run.font.size = Pt(size)


# page number, top right
hp = doc.sections[0].header.paragraphs[0]
hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
hrun = hp.add_run()
_font(hrun)
for tag, attr in (("w:fldChar", {"w:fldCharType": "begin"}), ("w:instrText", None), ("w:fldChar", {"w:fldCharType": "end"})):
    el = OxmlElement(tag)
    if attr:
        for k, v in attr.items():
            el.set(qn(k), v)
    else:
        el.set(qn("xml:space"), "preserve")
        el.text = "PAGE"
    hrun._r.append(el)

INLINE = re.compile(r"(\*\*[^*]+\*\*|\*[^*]+\*|~[^~]+~|\[ADD[^\]]*\])")


def runs(p, text, base_bold=False, grey=False, size=12):
    for part in INLINE.split(text):
        if not part:
            continue
        bold, italic, sub, grey_part = base_bold, False, False, grey
        if part.startswith("**"):
            part, bold = part[2:-2], True
        elif part.startswith("*"):
            part, italic = part[1:-1], True
        elif part.startswith("~"):
            part, sub = part[1:-1], True
        elif part.startswith("[ADD"):
            italic, grey_part = True, True
        r = p.add_run(part)
        _font(r, size)
        r.bold = bold
        r.italic = italic or grey
        r.font.subscript = sub
        if grey_part:
            r.font.color.rgb = GREY


def para(text="", kind="body", page_break=False, keep=False):
    p = doc.add_paragraph()
    f = p.paragraph_format
    if kind == "body":
        f.first_line_indent = Inches(0.5)
    elif kind in ("center", "h1"):
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    elif kind == "hanging":
        f.left_indent, f.first_line_indent = Inches(0.5), Inches(-0.5)
    if page_break:
        f.page_break_before = True
    if kind in ("h1", "h2") or keep:
        f.keep_with_next = True
    runs(p, text, base_bold=kind in ("h1", "h2"), grey=(kind == "grey"))
    return p


def set_border(cell, **edges):
    tcPr = cell._tc.get_or_add_tcPr()
    borders = OxmlElement("w:tcBorders")
    tcPr.append(borders)
    for edge, val in edges.items():
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), val)
        el.set(qn("w:sz"), "6" if val == "single" else "0")
        el.set(qn("w:color"), "000000")
        borders.append(el)


def apa_table(header, body, widths, size=11):
    t = doc.add_table(rows=1 + len(body), cols=len(header))
    t.alignment = WD_TABLE_ALIGNMENT.LEFT
    for ri, values in enumerate([header] + body):
        for ci, val in enumerate(values):
            cell = t.cell(ri, ci)
            cell.width = Inches(widths[ci])
            p = cell.paragraphs[0]
            p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
            p.paragraph_format.keep_with_next = ri < len(body)
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT if ci == 0 else WD_ALIGN_PARAGRAPH.CENTER
            runs(p, str(val), size=size)
            edges = {"left": "nil", "right": "nil", "top": "nil", "bottom": "nil"}
            if ri == 0:
                edges.update(top="single", bottom="single")
            if ri == len(body):
                edges.update(bottom="single")
            set_border(cell, **edges)


def caption(number, title):
    para(f"**{number}**", "left", keep=True)
    para(f"*{title}*", "left", keep=True)


def note(text):
    para("*Note.* " + text, "left")


# ---------------------------------------------------------------- generated blocks
def table1():
    caption("Table 1", "Mean and Standard Deviation of Combined Likeability and Quality Ratings in Each Condition")
    apa_table(["Condition", "*n*", "*M*", "*SD*"],
              [["1 week (high effort)", "32", f"{M1:.2f}", f"{S1:.2f}"],
               ["2 days (low effort)", "32", f"{M2:.2f}", f"{S2:.2f}"]], [2.6, 0.8, 0.8, 0.8], 12)
    note("Ratings could range from 1 to 11.")


def fig1():
    caption("Figure 1", "Mean Combined Likeability and Quality Rating for Songs Described as Taking 1 Week or 2 Days to Make")
    doc.add_picture(os.path.join(DATA, "figure1_mean_rating_by_effort.png"), width=Inches(5.5))
    note("Error bars show ±1 standard deviation; *N* = 32.")


def e1():
    caption("Table E1", "Likeability, Quality and Combined Ratings for Each Participant in Each Condition")
    body = [[f"S{r['sheet']}-{r['participant']}", r["stimulus_1wk"], r["liking_1wk"], r["quality_1wk"], g(r["combined_1wk"]),
             r["liking_2d"], r["quality_2d"], g(r["combined_2d"]), g(r["d_combined"])] for r in rows]
    mean = lambda k: f"**{st.mean(r[k] for r in rows):.2f}**"  # noqa: E731
    body.append(["**Mean**", "", mean("liking_1wk"), mean("quality_1wk"), mean("combined_1wk"),
                 mean("liking_2d"), mean("quality_2d"), mean("combined_2d"), mean("d_combined")])
    apa_table(["Participant", "Song labelled 1 week", "1 wk liking", "1 wk quality", "1 wk combined",
               "2 d liking", "2 d quality", "2 d combined", "Difference"], body,
              [0.85, 0.75, 0.6, 0.65, 0.75, 0.6, 0.65, 0.75, 0.75], 10)
    note("SoR and CYFI are the two songs (see Appendix A). Ratings could range from 1 to 11.")


def e2():
    caption("Table E2", "Calculation of the Mean and Standard Deviation of Combined Ratings for Each Condition")

    def working(xs):
        n = len(xs)
        sx, sx2 = sum(xs), sum(x * x for x in xs)
        corr = sx * sx / n
        var = (sx2 - corr) / (n - 1)
        return [g(sx), f"{sx / n:.2f}", g(sx2), f"{corr:.2f}", f"{var:.2f}", f"{var ** 0.5:.2f}"]

    labels = ["Σ*x*", "*M* = Σ*x* ÷ 32", "Σ*x*²", "(Σ*x*)² ÷ 32", "Variance = (Σ*x*² − (Σ*x*)² ÷ 32) ÷ 31", "*SD* = √variance"]
    apa_table(["Step", "1 week", "2 days"], [[l, a, b] for l, a, b in zip(labels, working(hi), working(lo))], [3.4, 1.2, 1.2], 12)


def e3_text():
    para(f"For each participant, the 2-day combined score was subtracted from the 1-week combined score. {W['zeros']} participants had a difference "
         f"of zero and were excluded, leaving *n* = {W['n']}. The absolute differences were ranked from lowest to highest, and tied values were given "
         "the mean of the ranks they occupied. Table E3 shows the ranking.")


def e3():
    caption("Table E3", "Ranking of Absolute Differences and Rank Sums for Positive and Negative Differences")
    body, pos = [], 1
    for val in sorted(set(abs(d) for d in W["nz"])):
        k = sum(abs(d) == val for d in W["nz"])
        kp = sum(d == val for d in W["nz"])
        km = sum(d == -val for d in W["nz"])
        rk = W["ranks"][val]
        body.append([g(val), k, f"{pos}" if k == 1 else f"{pos}–{pos + k - 1}", g(rk), kp, km, g(rk * kp), g(rk * km)])
        pos += k
    body.append(["**Total**", f"**{W['n']}**", "", "", "", "", f"**{g(W['tpos'])}**", f"**{g(W['tneg'])}**"])
    apa_table(["|*d*|", "Count", "Ranks occupied", "Mean rank", "Number positive", "Number negative", "Rank sum (+)", "Rank sum (−)"], body,
              [0.6, 0.7, 0.9, 0.8, 0.9, 0.9, 0.8, 0.8], 11)
    n = W["n"]
    note(f"As a check, {g(W['tpos'])} + {g(W['tneg'])} = {g(W['tpos'] + W['tneg'])}, which equals {n} × {n + 1} ÷ 2.")


def e3_conclusion():
    para(f"The observed value of *W* is the smaller rank sum, {g(W['T'])}. For a one-tailed test at *p* < .01 with *n* = {W['n']}, the critical value "
         f"is {W['crit01']} (at *p* < .05 it is {W['crit05']}). The observed value is less than or equal to the critical value, so the result is "
         "significant and the null hypothesis was rejected. Critical values were taken from the exact distribution of *W*.")


def e4_text():
    para("Each song was rated by 16 participants who were told it took 1 week to make and 16 who were told it took 2 days. For each song, the combined "
         "scores of the two groups were ranked together, with tied scores given the mean of the ranks they occupied, and *U* was calculated as "
         "*U* = *n*~1~*n*~2~ + *n*(*n* + 1) ÷ 2 − *R*. Table E4 summarizes the working.")


def e4():
    caption("Table E4", "Mann-Whitney U Working for Each Song")
    body = []
    for song in ("SoR", "CYFI"):
        a, b, res = MW[song]
        body.append([song, f"{st.mean(a):.2f}", f"{st.mean(b):.2f}", g(res["r_hi"]), g(res["r_lo"]), g(res["u_hi"]), g(res["u_lo"]),
                     f"**{g(res['U'])}**", res["crit05"]])
    apa_table(["Song", "*M* told 1 week", "*M* told 2 days", "*R* (1 week)", "*R* (2 days)", "*U* (1 week)", "*U* (2 days)", "Observed *U*", "Critical *U*"],
              body, [0.6, 0.75, 0.75, 0.7, 0.7, 0.7, 0.7, 0.7, 0.7], 10)
    note("*n*~1~ = *n*~2~ = 16. Critical values are for a one-tailed test at *p* < .05. As checks, the two rank sums for each song total "
         "32 × 33 ÷ 2 = 528, and the two *U* values total 16 × 16 = 256. Both observed values are below the critical value, so both differences are significant.")
    for song in ("SoR", "CYFI"):
        res = MW[song][2]
        assert res["r_hi"] + res["r_lo"] == 528 and res["u_hi"] + res["u_lo"] == 256


GENERATED = {"@TABLE1": table1, "@FIG1": fig1, "@E1": e1, "@E2": e2, "@E3TEXT": e3_text, "@E3": e3,
             "@E3CONCLUSION": e3_conclusion, "@E4TEXT": e4_text, "@E4": e4}


# ---------------------------------------------------------------- render
def main():
    md = open(os.path.join(HERE, "report.md"), encoding="utf-8").read()
    wc = body_word_count(md)
    md = md.replace("{WORDCOUNT}", f"{wc:,}")
    for block in [b.strip() for b in md.split("\n\n") if b.strip()]:
        block = " ".join(line.strip() for line in block.splitlines())
        if block in GENERATED:
            GENERATED[block]()
        elif block.startswith("#! "):
            para(block[3:], "h1", page_break=True)
        elif block.startswith("## "):
            para(block[3:], "h2")
        elif block.startswith("# "):
            para(block[2:], "h1")
        elif block == "@br":
            para("", "center")
        elif block.startswith("@c "):
            para(block[3:], "center")
        elif block.startswith("@n "):
            para(block[3:], "left")
        elif block.startswith("@h "):
            para(block[3:], "hanging")
        elif block.startswith("@g "):
            para(block[3:], "grey")
        elif block.startswith("@"):
            raise SystemExit(f"Unknown block: {block[:40]}")
        else:
            para(block)
    out = os.path.join(HERE, "report.docx")
    doc.save(out)
    print(f"wrote {out} (main body: {wc} words)")


if __name__ == "__main__":
    main()
