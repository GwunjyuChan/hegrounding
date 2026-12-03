"""Build slides_2026-12_supervisor.pptx: a NEW deck for the December supervisor meeting.
Starts from a copy of slides_10_28.pptx only to reuse the UZH layouts and title slide;
the original file is never written. All old slides except the title slide are dropped.
Numbers: docs/design/eval_final260_lenient_results_20261128.md, qwen_nonone_ablation_20261128.md,
历史事件定位数据集设计方案.md (2026-11-25), design_evidence_20261115.md.
2026-12-03: + model-size slide (qwen_size_scaling_results_20261130.md), December plan updated,
Qwen language diff -0.026 (language_ablation_results_20261130.md), Qwen3.5 row in run settings,
removed old slides are dropped from the package (no separate clean.py).
2026-12-03 (later): feedback slide and 311->260 slide dropped (Lukaka); no drop-out details elsewhere.
2026-12-03 (later): timeline slide dropped; data-source note moved to the main-results notes.
2026-12-03 restructure (Lukaka): structure follows the 26 Aug / 28 Oct decks (outline, task, benchmark, results,
summary, next steps); content shows results only. Takeaways and limitations slides removed; findings one per slide.
"""
import copy, sys
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION, XL_MARKER_STYLE
from pptx.oxml.ns import qn
from lxml import etree

FIG = sys.argv[1] if len(sys.argv) > 1 else "fig/"
OUT = sys.argv[2] if len(sys.argv) > 2 else "slides_2026-12_supervisor.pptx"
DATE = "Dec 2026"

BLUE = RGBColor(0x00, 0x28, 0xA5)
GREY = RGBColor(0x59, 0x59, 0x59)
LIGHT = RGBColor(0xF2, 0xF2, 0xF2)
TINT = RGBColor(0xE6, 0xEA, 0xF6)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
BLACK = RGBColor(0, 0, 0)
GOLD = RGBColor(0x1E, 0x8C, 0x3C)
MC = {  # one colour per model, same in every chart and figure
    "Gemini": RGBColor(0x00, 0x28, 0xA5),
    "Sol": RGBColor(0x8C, 0x28, 0xA0),
    "Claude": RGBColor(0xC8, 0x5A, 0x14),
    "Qwen": RGBColor(0xDC, 0x00, 0x3C),
    "Gemma": RGBColor(0x5A, 0x5A, 0x5A),
}
MODELS = ["Gemini", "Sol", "Claude", "Qwen", "Gemma"]
FULL = {"Gemini": "Gemini 4 Neon", "Sol": "gpt-6.2-sol", "Claude": "Claude Opus 5.5",
        "Qwen": "Qwen3.8-27B (4-bit)", "Gemma": "Gemma 4 26B-A4B (q4)"}
TABLE_STYLE = "{5940675A-B579-460E-94D1-54222C63F5DA}"  # No Style, Table Grid

prs = Presentation("old.pptx")
L = {l.name: l for l in prs.slide_layouts}
footer_xml = [copy.deepcopy(sh._element) for sh in prs.slides[12].shapes
              if sh.is_placeholder and sh.placeholder_format.idx in (10, 12)]


def set_text_keep(el, mapping):
    for t in el.iter(qn("a:t")):
        if t.text in mapping:
            t.text = mapping[t.text]


# ---------- title slide: keep slide 1 layout, replace its text ----------
title = prs.slides[0]
for sh in title.shapes:
    if sh.is_placeholder and sh.placeholder_format.idx == 15:
        txb = sh._element.txBody
        ps = txb.findall(qn("a:p"))
        r0 = ps[0].findall(qn("a:r"))
        r0[0].find(qn("a:t")).text = "Grounding Historical Events on Historical Maps"
        for r in r0[1:]:
            ps[0].remove(r)
        ps[1].find(qn("a:r")).find(qn("a:t")).text = "A 260-question benchmark and five vision\u2013language models"
        fld = ps[2].find(qn("a:fld"))
        run = etree.SubElement(ps[2], qn("a:r"))
        rpr = etree.SubElement(run, qn("a:rPr")); rpr.set("lang", "en-GB")
        t = etree.SubElement(run, qn("a:t")); t.text = "Progress report, August – December 2026"
        fld.addnext(run); ps[2].remove(fld)

N_OLD = len(prs.slides)


# ---------- helpers ----------
def new_slide(ttl, notes=None, layout="Nur Titel"):
    s = prs.slides.add_slide(L[layout])
    for el in footer_xml:
        e = copy.deepcopy(el)
        s.shapes._spTree.append(e)
    for sh in s.placeholders:
        if sh.placeholder_format.idx == 10:
            set_text_keep(sh._element, {"28/10/2026": DATE})
        if sh.placeholder_format.idx == 0:
            sh.text_frame.text = ttl
    if notes:
        s.notes_slide.notes_text_frame.text = notes
    return s


def tb(s, x, y, w, h, items, size=16, color=BLACK, bold=False, align=None, anchor=None, space=6, font=None):
    """items: list of str or list of (text, bold[, color]) runs."""
    box = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(0)
    if anchor:
        tf.vertical_anchor = anchor
    for i, it in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        if isinstance(it, str):
            it = [(it, bold)]
        for run in it:
            r = p.add_run()
            r.text = run[0]
            r.font.size = Pt(size)
            r.font.bold = run[1]
            r.font.color.rgb = run[2] if len(run) > 2 else color
            if font:
                r.font.name = font
        if align:
            p.alignment = align
        p.space_after = Pt(space)
    return box


def bullets(s, x, y, w, h, items, size=16, color=BLACK, space=8):
    box = tb(s, x, y, w, h, items, size=size, color=color, space=space)
    for p in box.text_frame.paragraphs:
        pPr = p._p.get_or_add_pPr()
        pPr.set("marL", str(Inches(0.28)))
        pPr.set("indent", str(-Inches(0.28)))
        for tag in ("a:buNone", "a:buChar"):
            for e in pPr.findall(qn(tag)):
                pPr.remove(e)
        bu = etree.SubElement(pPr, qn("a:buChar"))
        bu.set("char", "•")
    return box


def rect(s, x, y, w, h, fill=LIGHT, shape=MSO_SHAPE.RECTANGLE, line=None):
    shp = s.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill
    if line is None:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = line
        shp.line.width = Pt(1.25)
    shp.shadow.inherit = False
    if shp.has_text_frame:
        shp.text_frame.text = ""
    return shp


def circle_num(s, x, y, d, text, fill=BLUE, size=16):
    c = rect(s, x, y, d, d, fill=fill, shape=MSO_SHAPE.OVAL)
    tf = c.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run(); r.text = text; r.font.size = Pt(size); r.font.bold = True; r.font.color.rgb = WHITE
    return c


def table(s, x, y, w, rows, col_w, size=14, row_h=0.4, header_fill=BLUE, zebra=True, align_right_from=None):
    nr, nc = len(rows), len(rows[0])
    gf = s.shapes.add_table(nr, nc, Inches(x), Inches(y), Inches(w), Inches(row_h * nr))
    t = gf.table
    tblPr = t._tbl.tblPr
    sid = tblPr.find(qn("a:tableStyleId"))
    if sid is None:
        sid = etree.SubElement(tblPr, qn("a:tableStyleId"))
    sid.text = TABLE_STYLE
    tblPr.set("firstRow", "1"); tblPr.set("bandRow", "0")
    for i, cw in enumerate(col_w):
        t.columns[i].width = Inches(cw)
    for r in range(nr):
        t.rows[r].height = Inches(row_h)
        for c in range(nc):
            cell = t.cell(r, c)
            val = rows[r][c]
            bold = r == 0
            color = WHITE if r == 0 else BLACK
            if isinstance(val, tuple):
                val, color, bold = val[0], val[1], True
            cell.text = str(val)
            cell.fill.solid()
            cell.fill.fore_color.rgb = header_fill if r == 0 else (LIGHT if (zebra and r % 2 == 0) else WHITE)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.margin_top = cell.margin_bottom = Inches(0.03)
            cell.margin_left = cell.margin_right = Inches(0.08)
            for p in cell.text_frame.paragraphs:
                if align_right_from is not None and c >= align_right_from:
                    p.alignment = PP_ALIGN.RIGHT
                for run in p.runs:
                    run.font.size = Pt(size); run.font.bold = bold; run.font.color.rgb = color
    return t


def picture_fit(s, path, x, y, w, h, border=None):
    from PIL import Image
    iw, ih = Image.open(path).size
    sc = min(w / iw, h / ih)
    pw, ph = iw * sc, ih * sc
    pic = s.shapes.add_picture(path, Inches(x + (w - pw) / 2), Inches(y + (h - ph) / 2), Inches(pw), Inches(ph))
    if border:
        pic.line.color.rgb = border; pic.line.width = Pt(0.75)
    return pic, (x + (w - pw) / 2, y + (h - ph) / 2, pw, ph)


def style_chart(ch, size=12):
    ch.font.size = Pt(size)
    ch.font.color.rgb = GREY


def legend_row(s, x, y, items, size=12):
    cx = x
    for name, col in items:
        rect(s, cx, y + 0.05, 0.22, 0.16, fill=col)
        tb(s, cx + 0.3, y, 2.4, 0.3, [name], size=size, color=GREY)
        cx += 0.3 + 0.11 * len(name) + 0.45


# =====================================================================
# 2  Outline (2026-12-03, same role as the 26 Aug / 28 Oct outline slides)
s = new_slide("Today’s Outline", notes=(
    "Four parts, in this order: why the task matters and what is new; the benchmark; the results as four findings; the plan "
    "for December."))
parts = [("Motivation & Task", "Why ground historical events on historical maps, and what is new"),
         ("Benchmark", "260 questions on 81 historical maps, difficulty levels, evaluation"),
         ("Results", "Five vision–language models, four findings"),
         ("Next Steps", "December plan and thesis writing")]
for i, (h, b) in enumerate(parts):
    y = 1.5 + i * 1.2
    circle_num(s, 0.6, y, 0.65, str(i + 1), size=20)
    tb(s, 1.6, y - 0.02, 10.5, 0.45, [h], size=22, color=BLUE, bold=True)
    tb(s, 1.6, y + 0.45, 10.5, 0.4, [b], size=16, color=GREY)

# =====================================================================
# 5  Motivation
s = new_slide("Why Ground Events on Historical Maps", notes=(
    "Motivation. Historical sources describe where things happened in words: 'the 31st Infantry were concealed in Brasenose "
    "Street'. Many of those places were renamed or no longer exist, so a modern geocoder cannot resolve them; the map drawn at "
    "the time is the only reference. Linking text to maps is manual work for historians. Vision-language models are claimed to "
    "ground language in images, but mostly evaluated on modern photos, documents and maps. Related map benchmarks "
    "(OmniMapBench, FRIEDA) do not pair a period narrative with the period map it refers to; this benchmark tests exactly that. "
    "[Check the exact wording of the related-work claim against the papers before the meeting.]"))
bullets(s, 0.3, 1.4, 6.0, 4.8, [
    [("Sources describe places in words", True), (" — streets, villages, positions that were renamed or no longer exist", False)],
    [("The period map is the only reference", True), (" — modern geocoders cannot resolve them", False)],
    [("VLMs claim visual grounding", True), (", but are tested on modern images and maps", False)],
    [("Question:", True), (" can a model read a historical passage and mark where the event happened on the map of its time?", False)],
], size=18, space=16)
pic, (px, py, pw, ph) = picture_fit(s, FIG + "NC2-SP-009_gold_crop.jpg", 6.7, 1.3, 6.3, 4.6, border=GREY)
tb(s, 6.7, 6.05, 6.3, 0.7, [[("Peterloo, Manchester 1819: ", True), ("“nearly the whole of the 31st Infantry were concealed in "
   "Brasenose Street”. Green = gold line.", False)]], size=12, color=GREY)

# =====================================================================
# 3b Positioning (2026-12-03; source docs/design/dataset_assessment_20261124.md section 5)
s = new_slide("A New Task: From Historical Text to a Region on the Historical Map", notes=(
    "Positioning against recent map benchmarks (details in docs/design/dataset_assessment_20261124.md). FRIEDA (ICLR 2026): "
    "500 questions on real maps from modern reports, multi-step cartographic reasoning, free-text answers scored by accuracy. "
    "OmniMapBench (2026): 2,096 visual reasoning questions on 1,603 modern maps, accuracy. MapRef (ICLR 2026 workshop): "
    "referring expressions on mostly generated maps, box / mask output. None pairs a period narrative with the map of its "
    "time, and none asks for a geometry scored by overlap. To our knowledge this benchmark is the first to do both. "
    "[Check the wording against the papers before the meeting.]"))
rows = [["", ("This benchmark", WHITE), "FRIEDA", "OmniMapBench", "MapRef"],
        ["Maps", ("Historical scans, 1799–1919", BLUE), "Real maps in modern reports", "Modern maps", "Mostly generated maps"],
        ["Input text", ("Historical narrative paragraph (verbatim; EN / FR / DE)", BLUE), "Question", "Question", "Referring expression"],
        ["Output", ("Region or line on the map", BLUE), "Text answer", "Text answer", "Box / mask"],
        ["Scoring", ("IoU, scale-aware line buffer", BLUE), "Accuracy", "Accuracy", "Overlap"]]
table(s, 0.3, 1.35, 12.7, rows, [1.7, 3.5, 2.6, 2.3, 2.6], size=15, row_h=0.62)
rect(s, 0.3, 4.95, 12.7, 1.25, fill=TINT)
tb(s, 0.6, 5.05, 12.1, 1.05, [[("To our knowledge, the first benchmark ", True),
   ("that asks a model to read a historical narrative and draw where the event happened on the map of its time.", False)]],
   size=18, anchor=MSO_ANCHOR.MIDDLE)

# =====================================================================
# 6  Task
s = new_slide("Task: Map + Passage + Question → Region or Line", notes=(
    "Formal task: given a historical map M, a historical narrative paragraph e (verbatim) and a question q about one event detail, output one region or line g on M. Compared with August (place name -> one point), the input is now a full narrative passage and the output a region or a line. One example end to end. Input: the scanned map, the full paragraph from Acland's 1856 memoir on cholera in Oxford, and a "
    "question. The question cannot be answered from the map alone: the text ranks the parishes (gaol first, St Thomas's second, "
    "New Hincksey third). Output: one JSON object, a box or a line, coordinates 0-1000 relative to the image. The gold region "
    "is shown in green. Every model gets one call per question, image first, then the passage, then the question, no examples, "
    "same prompt for all five models (checked by sha256)."))
tb(s, 0.3, 1.3, 5.6, 0.4, ["Input"], size=18, color=BLUE, bold=True)
tb(s, 0.3, 1.8, 5.6, 3.0, [
    [("Map: ", True), ("Map of Oxford, Acland 1856 (cholera 1854)", False)],
    [("Passage (verbatim, full paragraph): ", True), ("“… The next greatest number of Cases per 1000 occurred in St. Thomas's, "
     "viz. 21.81: the next in New Hincksey, 14.04 …”", False)],
    [("Question: ", True), ("Where was the third greatest number of cases per 1000, following the gaol and the parish ranked next to it?", False)],
], size=15, space=10)
tb(s, 0.3, 4.75, 5.6, 0.4, ["Output (one JSON object)"], size=18, color=BLUE, bold=True)
tb(s, 0.3, 5.25, 5.6, 1.3, [
    '{"type": "box", "bbox": [x1, y1, x2, y2]}',
    '{"type": "line", "points": [[x, y], …]}',
], size=15, font="Courier New")
pic, (px, py, pw, ph) = picture_fit(s, FIG + "NC2-PH-013_gold_full.jpg", 6.3, 1.3, 6.75, 4.85, border=GREY)
tb(s, 6.3, 6.25, 6.75, 0.4, ["Green = gold region (NC2-PH-013, level 1: the name is printed on the map)."], size=12, color=GREY)

# =====================================================================
# 7a Benchmark at a glance (2026-12-03, 28 Oct "at a glance" style)
s = new_slide("Benchmark at a Glance: 260 Questions on 81 Historical Maps", notes=(
    "Four event categories with the same inclusion rule: the source names a concrete place, the place can be found on the map "
    "from printed names or symbols, and the map was made for that event. Armed conflict 98 (Napoleonic battles, WWI US "
    "divisions), socio-political 56 (uprisings, parades, treaty borders), disasters 57 (fires, earthquakes, explosions), "
    "public health 49 (cholera case maps). 1799-1919, Europe and North America. Answers: 154 boxes, 31 polygons, 75 lines. "
    "Passages verbatim, full paragraph, original language: 237 English, 16 French, 7 German. Per-category table in the backup."))
big = [("260", "questions", "one event detail each"), ("81", "historical maps", "1799–1919"),
       ("4", "event categories", "same inclusion rule"), ("3", "languages", "EN 237 · FR 16 · DE 7"),
       ("154 / 31 / 75", "boxes / polygons / lines", "answer types"), ("183", "verbatim passages", "median 229 words")]
for i, (b, l1, l2) in enumerate(big):
    col, row = i % 2, i // 2
    x = 0.3 + col * 3.55; y = 1.35 + row * 1.75
    rect(s, x, y, 3.35, 1.55, fill=LIGHT)
    tb(s, x + 0.25, y + 0.12, 3.0, 0.75, [b], size=30 if len(b) < 6 else 24, color=BLUE, bold=True)
    tb(s, x + 0.25, y + 0.82, 3.0, 0.35, [l1], size=15, bold=True)
    tb(s, x + 0.25, y + 1.15, 3.0, 0.35, [l2], size=13, color=GREY)
cd = CategoryChartData()
cd.categories = ["Armed conflict", "Socio-political", "Disaster", "Public health"]
cd.add_series("Questions", [98, 56, 57, 49])
gf = s.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(7.6), Inches(1.35), Inches(5.4), Inches(5.0), cd)
ch = gf.chart; style_chart(ch, 14)
ch.has_legend = False
ch.has_title = True
ch.chart_title.text_frame.text = "Questions per category"
ch.chart_title.text_frame.paragraphs[0].runs[0].font.size = Pt(16)
ch.chart_title.text_frame.paragraphs[0].runs[0].font.bold = True
pl = ch.plots[0]; pl.gap_width = 60; pl.has_data_labels = True
pl.data_labels.position = XL_LABEL_POSITION.OUTSIDE_END; pl.data_labels.font.size = Pt(14)
pl.series[0].format.fill.solid(); pl.series[0].format.fill.fore_color.rgb = BLUE
ca = ch.category_axis; ca.reverse_order = True; ca.tick_labels.font.size = Pt(14); ca.format.line.color.rgb = GREY
va = ch.value_axis; va.maximum_scale = 120; va.minimum_scale = 0; va.has_major_gridlines = False; va.visible = False

# =====================================================================
# 7b Building the benchmark (2026-12-03, 28 Oct pipeline style)
s = new_slide("Building the Benchmark: Text First, Every Item Checked by Hand", notes=(
    "Construction is text first. (1) A verbatim public-domain passage, full paragraph, in its original language, with "
    "provenance. (2) One question per event detail; the question never describes the map. (3) An AI assistant drafts a box "
    "or line as a starting point. (4) Every question and every geometry is reviewed by hand on the review site; 150 of the "
    "260 final geometries were corrected. Figures in this deck are rendered directly from the gold and prediction files."))
steps = [("Source passage", "Verbatim public-domain paragraph, original language, with provenance"),
         ("Event question", "One detail per question; never describes the map"),
         ("Draft geometry", "AI assistant drafts a box or line as a starting point"),
         ("Human review", "Every question and geometry checked by hand; 150 / 260 geometries corrected")]
for i, (h, b) in enumerate(steps):
    x = 0.3 + i * 3.25
    rect(s, x, 1.4, 2.85, 3.6, fill=LIGHT if i < 3 else TINT)
    circle_num(s, x + 0.25, 1.65, 0.6, str(i + 1), size=20)
    tb(s, x + 0.25, 2.45, 2.4, 0.5, [h], size=18, color=BLUE, bold=True)
    tb(s, x + 0.25, 3.05, 2.4, 1.9, [b], size=15)
    if i < 3:
        ar = rect(s, x + 2.92, 3.0, 0.28, 0.4, fill=BLUE, shape=MSO_SHAPE.RIGHT_ARROW)
rect(s, 0.3, 5.35, 12.7, 1.0, fill=TINT)
tb(s, 0.6, 5.45, 12.1, 0.8, [[("Inclusion rule (all categories): ", True),
   ("the place is named in the source, can be found on the map, and the map was made for that event.", False)]],
   size=16, anchor=MSO_ANCHOR.MIDDLE)

# =====================================================================
# 9  Difficulty
s = new_slide("Difficulty: How the Answer Is Found on the Map", notes=(
    "One feature, three levels, ordered by how the answer is found on the map. Decision order an annotator or agent can apply: "
    "first, does locating the answer need a relation (direction, distance, between, part of, near)? If yes, level 3. Otherwise, "
    "is the name printed as in the text (ignoring diacritics, case, standard abbreviations)? If yes, level 1, else level 2. "
    "Two separate features (name visibility, relational reasoning) overlapped heavily, so they were merged. Labels: Lukaka, "
    "final review 24-25 Nov; agreement with Claude's pre-labels 92.7% (kappa 0.88), but the review was not blind, so this is not "
    "reported as inter-annotator agreement. Independent second annotator (Jiakun): 60 items, tool online since 27 Nov."))
lv = [
    ("1", "Name printed", "The target's name is printed on the map as in the text.", "“New Hincksey” (Oxford cholera map)", "133"),
    ("2", "Name must be converted", "Different spelling, language or old name, or only a legend letter / number.", "Text “Kloster Fahr” → different form on the map (Z0002)", "51"),
    ("3", "Relation needed", "Direction, distance, “between”, a part of, or “near” is needed to fix the answer.", "“pushed down the hill to the isthmus” (MF0138)", "76"),
]
for i, (n, h, d, ex, cnt) in enumerate(lv):
    x = 0.3 + i * 4.3
    rect(s, x, 1.3, 4.05, 4.2, fill=LIGHT)
    circle_num(s, x + 0.3, 1.55, 0.6, n, size=20)
    tb(s, x + 1.1, 1.6, 2.2, 0.5, [h], size=18, bold=True, anchor=MSO_ANCHOR.MIDDLE)
    tb(s, x + 3.0, 1.5, 0.85, 0.7, [cnt], size=28, color=BLUE, bold=True, align=PP_ALIGN.RIGHT)
    tb(s, x + 0.3, 2.45, 3.5, 1.5, [d], size=15)
    tb(s, x + 0.3, 3.75, 3.5, 1.3, [[("e.g. ", True), (ex, False)]], size=14, color=GREY)
rect(s, 0.3, 5.75, 12.7, 0.95, fill=TINT)
tb(s, 0.55, 5.85, 12.2, 0.8, [
    [("Decision order (usable by an annotator or an agent): ", True),
     ("relation needed? → 3; else name printed as in the text? → 1; otherwise 2.", False)]], size=15, anchor=MSO_ANCHOR.MIDDLE)

# =====================================================================
# 10 Evaluation protocol
s = new_slide("Evaluation: Same Prompt, Pixel IoU, Scale-Aware Lines", notes=(
    "Protocol. One call per question; same prompt for all five models. Final prompt has no 'none' option (every answer is on the map): the closed models ran with the old prompt but answered 'none' 0/260, so they count as equivalent; Qwen's 75 'none' items were rerun with the final prompt; Gemma's 21 'none' items were not rerun and score 0. Temperature 0 where "
    "the API allows it. Parsing: one rule for all models - if shape and coordinates can be read, the answer is scored; this "
    "changed nothing for the three closed models, rescued 2 Qwen and 58 Gemma answers. Metrics: mean IoU (main), hit@0.5, "
    "centre inside gold, Boundary IoU for polygons. Lines are buffered before IoU. Buffer half-width r = 1.5 x the 90th "
    "percentile of human tracing deviation in that scale tier, so a correctly placed line with normal tracing error still "
    "gets IoU above 0.5 (two parallel lines d apart: IoU = (2r-d)/(2r+d)). Caveat: deviation measured on 9 lines only; a blind "
    "redraw (10 lines) is part of the second-annotator package. Rankings are unchanged for half-widths up to 200 m."))
tb(s, 0.3, 1.3, 5.9, 0.4, ["Metrics"], size=18, color=BLUE, bold=True)
bullets(s, 0.3, 1.8, 5.9, 3.0, [
    [("Mean IoU", True), (" between predicted and gold region (main)", False)],
    [("hit@0.5", True), (": share of answers with IoU ≥ 0.5", False)],
    [("Centre inside", True), (": centre of the answer falls in the gold region", False)],
    [("Same prompt", True), (" for all models, no “none” option; one parsing rule for all", False)],
], size=16, space=10)
tb(s, 6.7, 1.3, 6.3, 0.4, ["Line answers: buffer by map scale"], size=18, color=BLUE, bold=True)
rows = [["Map scale", "Half-width", "Lines"],
        ["Battlefield (≥ 2 m/px)", "100 m", "21"],
        ["City (< 2 m/px)", "30 m", "37"],
        ["Regional / national", "1% of diagonal", "17"]]
table(s, 6.7, 1.85, 6.3, rows, [3.1, 2.0, 1.2], size=15, row_h=0.48, align_right_from=2)
rect(s, 6.7, 4.05, 6.3, 1.55, fill=TINT)
tb(s, 6.95, 4.15, 5.9, 1.4, [
    [("Why: ", True), ("r = 1.5 × P90 of human tracing deviation (≈ 66 m → 100 m; ≈ 21 m → 30 m), "
                       "so a correctly placed line keeps IoU > 0.5.", False)]], size=15, anchor=MSO_ANCHOR.MIDDLE)

# =====================================================================
# 11 Main results
s = new_slide("Results: Closed Models 0.40–0.48, Open Models Far Behind", notes=(
    "Main table, 260 questions (29 Nov). Gemini 0.480, Sol 0.449, Claude 0.396, Qwen 0.200, Gemma 0.051 mean IoU. "
    "Paired tests on the same questions: Gemini - Sol +0.030 (p = 0.032), Sol - Claude +0.053 (p < 0.001), Claude - Qwen "
    "+0.196 (p < 0.001), Qwen - Gemma +0.150 (p < 0.001). The best model still gets less than half of the answers above "
    "IoU 0.5. Bootstrap 95% CIs (10,000 resamples) in the backup table. Data sources: main results from the final 260-question "
    "main table (29 Nov); ablations (model size, language) from 30 Nov - 2 Dec."))
cd = CategoryChartData()
cd.categories = [FULL[m] for m in MODELS]
iou = [0.480, 0.449, 0.396, 0.200, 0.051]
cd.add_series("Mean IoU", iou)
gf = s.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(0.3), Inches(1.3), Inches(7.0), Inches(5.0), cd)
ch = gf.chart; style_chart(ch, 14)
ch.has_legend = False
ch.has_title = True
ch.chart_title.text_frame.text = "Mean IoU, 260 questions"
ch.chart_title.text_frame.paragraphs[0].runs[0].font.size = Pt(16)
ch.chart_title.text_frame.paragraphs[0].runs[0].font.bold = True
pl = ch.plots[0]; pl.gap_width = 60; pl.has_data_labels = True
pl.data_labels.number_format = "0.000"; pl.data_labels.number_format_is_linked = False
pl.data_labels.position = XL_LABEL_POSITION.OUTSIDE_END; pl.data_labels.font.size = Pt(14)
for i, m in enumerate(MODELS):
    pt = pl.series[0].points[i]
    pt.format.fill.solid(); pt.format.fill.fore_color.rgb = MC[m]
ca = ch.category_axis; ca.reverse_order = True; ca.tick_labels.font.size = Pt(14); ca.format.line.color.rgb = GREY
va = ch.value_axis; va.maximum_scale = 0.6; va.minimum_scale = 0; va.has_major_gridlines = False; va.visible = False
rows = [["Model", "hit@0.5", "Centre in"],
        ["Gemini", "47.7%", "71.5%"],
        ["Sol", "45.4%", "71.2%"],
        ["Claude", "37.3%", "62.3%"],
        ["Qwen", "15.4%", "36.5%"],
        ["Gemma", "1.5%", "10.8%"]]
table(s, 7.7, 1.45, 5.3, rows, [1.9, 1.7, 1.7], size=15, row_h=0.5, align_right_from=1)
tb(s, 7.7, 4.75, 5.3, 1.5, [
    [("Paired tests (same 260 questions): ", True),
     ("every neighbouring pair differs; Gemini > Sol +0.030 (p = 0.032), all others p < 0.001.", False)]], size=14, color=GREY)

# =====================================================================
# 12 Find but imprecise
s = new_slide("Finding 1: Closed Models Find the Place; the Exact Extent Is the Challenge", notes=(
    "The gap between 'centre inside' and 'hit@0.5' is the main finding for the closed models. Gemini puts the centre of its "
    "answer inside the gold region in 71.5% of questions, but only 47.7% overlap with IoU >= 0.5. Median centre distance is "
    "0.64% of the image diagonal (86 m on the ground) for Gemini, 0.69% (75 m) for Sol. So the model usually knows where; it "
    "draws the box too large or around the label instead of the feature. For Qwen both numbers are low: it often does not find "
    "the place at all. Example on the right: Peterloo, \"the 31st Infantry were concealed in Brasenose Street\" (level 2): Gemini, Sol and Claude trace the right street (IoU 0.83 / 0.89 / 0.82); Qwen boxes the block (0.30). "
    "A second example (Belfort, the label is boxed instead of the fortress) is in the backup."))
cd = CategoryChartData()
cd.categories = MODELS
cd.add_series("Centre inside gold", [0.715, 0.712, 0.623, 0.365, 0.108])
cd.add_series("IoU ≥ 0.5", [0.477, 0.454, 0.373, 0.154, 0.015])
gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.3), Inches(1.3), Inches(6.9), Inches(5.1), cd)
ch = gf.chart; style_chart(ch, 14)
ch.has_legend = True; ch.legend.position = XL_LEGEND_POSITION.TOP; ch.legend.include_in_layout = False; ch.legend.font.size = Pt(14)
pl = ch.plots[0]; pl.gap_width = 70; pl.overlap = 0; pl.has_data_labels = True
pl.data_labels.number_format = "0.0%"; pl.data_labels.number_format_is_linked = False
pl.data_labels.position = XL_LABEL_POSITION.OUTSIDE_END; pl.data_labels.font.size = Pt(12)
pl.series[0].format.fill.solid(); pl.series[0].format.fill.fore_color.rgb = RGBColor(0x9D, 0xAE, 0xDE)
pl.series[1].format.fill.solid(); pl.series[1].format.fill.fore_color.rgb = BLUE
va = ch.value_axis; va.maximum_scale = 0.85; va.minimum_scale = 0; va.has_major_gridlines = False; va.visible = False
ch.category_axis.tick_labels.font.size = Pt(14); ch.category_axis.format.line.color.rgb = GREY
for j, (nm, col) in enumerate([("Gold", GOLD), ("Gemini", MC["Gemini"]), ("Sol", MC["Sol"]), ("Claude", MC["Claude"]), ("Qwen", MC["Qwen"]), ("Gemma", MC["Gemma"])]):
    rect(s, 7.5 + j * 0.92, 1.35, 0.18, 0.14, fill=col)
    tb(s, 7.5 + j * 0.92 + 0.23, 1.29, 0.7, 0.3, [nm], size=11, color=GREY)
pic, (px, py, pw, ph) = picture_fit(s, FIG + "NC2-SP-009_Gemini-Sol-Claude-Qwen-Gemma_crop.jpg", 7.5, 1.7, 5.5, 3.9, border=GREY)
tb(s, 7.5, 5.75, 5.5, 0.9, [[("Peterloo 1819: ", True), ("“31st Infantry concealed in Brasenose Street”. "
   "Closed models trace the street (IoU 0.82–0.89).", False)]], size=13)

# =====================================================================
# 14 Difficulty results
s = new_slide("Finding 2: The Difficulty Levels Separate the Open Model", notes=(
    "Mean IoU by localisation-cue level. Qwen: 0.254 / 0.172 / 0.125, Kruskal-Wallis and Jonckheere-Terpstra "
    "(monotone decline) both p < 0.001; polygons only 0.270 / 0.179 / 0.080. Gemma flat (p = 0.80). Closed models: no significant difference (KW p 0.50-0.85). Why is Sol's level 3 above "
    "level 2? Level 3 contains the most line questions (25 of 76) and lines are easier for the closed models in this set. "
    "On polygon questions only, Sol (0.449 / 0.367 / 0.374, JT p = 0.039) and Gemini (0.496 / 0.391 / 0.437, JT p = 0.044) "
    "show a weak decline. Margin per level is +/-0.05 to 0.07, so small gaps are not interpreted."))
cd = CategoryChartData()
cd.categories = ["Level 1 (133)", "Level 2 (51)", "Level 3 (76)"]
lvl = {"Gemini": [0.496, 0.457, 0.466], "Sol": [0.461, 0.422, 0.448], "Claude": [0.405, 0.387, 0.388],
       "Qwen": [0.254, 0.172, 0.125], "Gemma": [0.052, 0.042, 0.054]}
for m in MODELS:
    cd.add_series(m, lvl[m])
gf = s.shapes.add_chart(XL_CHART_TYPE.LINE_MARKERS, Inches(0.3), Inches(1.3), Inches(7.6), Inches(5.2), cd)
ch = gf.chart; style_chart(ch, 14)
ch.has_legend = True; ch.legend.position = XL_LEGEND_POSITION.RIGHT; ch.legend.include_in_layout = False; ch.legend.font.size = Pt(14)
for i, m in enumerate(MODELS):
    se = ch.plots[0].series[i]
    se.format.line.color.rgb = MC[m]; se.format.line.width = Pt(3 if m == "Qwen" else 2)
    se.marker.style = XL_MARKER_STYLE.CIRCLE; se.marker.size = 8
    se.marker.format.fill.solid(); se.marker.format.fill.fore_color.rgb = MC[m]
    se.marker.format.line.color.rgb = MC[m]
    se.smooth = False
va = ch.value_axis; va.maximum_scale = 0.6; va.minimum_scale = 0; va.has_major_gridlines = True
va.major_gridlines.format.line.color.rgb = RGBColor(0xD9, 0xD9, 0xD9); va.tick_labels.font.size = Pt(13)
va.tick_labels.number_format = "0.0"; va.tick_labels.number_format_is_linked = False
ch.category_axis.tick_labels.font.size = Pt(14)
ch.has_title = True; ch.chart_title.text_frame.text = "Mean IoU by level"
ch.chart_title.text_frame.paragraphs[0].runs[0].font.size = Pt(16); ch.chart_title.text_frame.paragraphs[0].runs[0].font.bold = True
rect(s, 8.3, 1.45, 4.7, 2.15, fill=LIGHT)
tb(s, 8.55, 1.6, 4.2, 1.9, [[("Qwen: ", True), ("0.25 → 0.17 → 0.13", False)],
                            [("monotone decline, p < 0.001", False)],
                            [("Closed models: ", True), ("no significant difference (p ≥ 0.50)", False)]], size=15, space=6)
rect(s, 8.3, 3.85, 4.7, 2.65, fill=TINT)
tb(s, 8.55, 4.0, 4.2, 2.4, [[("Area questions only: ", True)],
                            [("Qwen 0.27 → 0.18 → 0.08, also p < 0.001.", False)]], size=15, space=6)

# =====================================================================
# 15a Finding 3: open models and model size (2026-12-03; merges the open-model and model-size slides)
s = new_slide("Finding 3: Open-Model Performance Grows with Model Size", notes=(
    "Open models on the same 260 questions, prompt and scoring as the main table. Qwen3.8-27B answers every question with "
    "the final prompt: mean IoU 0.200, centre inside 36.5%. Smaller Qwen: Qwen3.5-9B 0.054 and Qwen3.5-2B 0.025 (Qwen3.8 has "
    "no 9B or 2B, so these are Qwen3.5); paired tests 27B - 9B +0.147 [0.118, 0.176], p < 0.001, and 9B - 2B +0.029 "
    "[0.011, 0.046], p = 0.001. hit@0.5 15.4% / 1.2% / 1.2%; centre inside 36.5% / 10.0% / 5.0%. 9B answered 99 questions in "
    "Qwen's native bbox_2d / point_2d format (0-1000 coordinates); converted, it reaches 0.086, so the size effect holds. "
    "Gemma 4 26B: 0.051 after a uniform x/y swap (0.032 without). Source: docs/design/qwen_size_scaling_results_20261130.md. "
    "Next: Qwen3.5-27B as a same-generation check."))
QC = {"Qwen3.8-27B": MC["Qwen"], "Qwen3.5-9B": RGBColor(0xE8, 0x5C, 0x7E), "Qwen3.5-2B": RGBColor(0xF2, 0xA7, 0xB9)}
cd = CategoryChartData()
cd.categories = list(QC)
cd.add_series("Mean IoU", [0.200, 0.054, 0.025])
gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.3), Inches(1.3), Inches(6.6), Inches(4.7), cd)
ch = gf.chart; style_chart(ch, 14)
ch.has_legend = False
ch.has_title = True
ch.chart_title.text_frame.text = "Mean IoU, 260 questions"
ch.chart_title.text_frame.paragraphs[0].runs[0].font.size = Pt(16)
ch.chart_title.text_frame.paragraphs[0].runs[0].font.bold = True
pl = ch.plots[0]; pl.gap_width = 70; pl.has_data_labels = True
pl.data_labels.number_format = "0.000"; pl.data_labels.number_format_is_linked = False
pl.data_labels.position = XL_LABEL_POSITION.OUTSIDE_END; pl.data_labels.font.size = Pt(16)
for i, m in enumerate(QC):
    pt = pl.series[0].points[i]
    pt.format.fill.solid(); pt.format.fill.fore_color.rgb = QC[m]
ca = ch.category_axis; ca.tick_labels.font.size = Pt(14); ca.format.line.color.rgb = GREY
va = ch.value_axis; va.maximum_scale = 0.25; va.minimum_scale = 0; va.has_major_gridlines = False; va.visible = False
for i, (big, l1, l2) in enumerate([
    ("0.200", "Qwen3.8-27B answers every question", "centre inside the gold region 36.5%"),
    ("0.054 → 0.025", "Qwen3.5-9B → 2B", "both steps significant, paired p ≤ 0.001"),
]):
    y = 1.45 + i * 2.3
    rect(s, 7.3, y, 5.7, 2.05, fill=LIGHT)
    tb(s, 7.6, y + 0.15, 5.2, 0.8, [big], size=36, color=BLUE, bold=True)
    tb(s, 7.6, y + 1.0, 5.2, 0.4, [l1], size=16, bold=True)
    tb(s, 7.6, y + 1.45, 5.2, 0.4, [l2], size=14, color=GREY)
tb(s, 0.3, 6.15, 12.7, 0.5, ["Qwen3.8 has no 9B / 2B, so the smaller models are Qwen3.5. Gemma 4 26B: 0.051."], size=12, color=GREY)

# =====================================================================
# 15b Language ablation
s = new_slide("Finding 4: Robust to the Language of the Source Text", notes=(
    "You asked for the multilingual analysis on 28 October. The 23 non-English questions in the 260 (16 French, 7 German) were "
    "run with the original text and with an English machine translation; only the historical passage changes language; question, instructions and map are identical. Mean IoU, original vs "
    "English, Wilcoxon signed-rank: Gemini 0.384 vs 0.443 (diff -0.059, 95% CI [-0.131, +0.009], p = 0.13), Sol 0.398 vs 0.391 (p = 0.90), Claude 0.307 vs 0.301 "
    "(p = 0.97), Qwen 0.144 vs 0.169 (p = 0.84). hit@0.5 and centre-inside: no significant difference for any model (McNemar). "
    "Gemini's original-text condition was rerun strictly paired with the same prompt as the English run. The first analysis had "
    "reused the main-table answers and showed -0.078 (p = 0.028); that gap was a run-to-run artefact. All CIs include 0. Caveats: English is a Claude/AI "
    "machine translation, not checked by a human; 23 items is a small sample. "
    "Conclusion: no significant language effect at this sample size; reported as a short negative result."))
rows = [["Model", "Original", "English", "Difference", "p"],
        ["Gemini*", "0.384", "0.443", "−0.059", "0.13"],
        ["Sol", "0.398", "0.391", "+0.007", "0.90"],
        ["Claude", "0.307", "0.301", "+0.006", "0.97"],
        ["Qwen", "0.144", "0.169", "−0.026", "0.84"]]
tb(s, 0.3, 1.3, 7.4, 0.4, ["Mean IoU on the 23 French / German questions"], size=18, color=BLUE, bold=True)
table(s, 0.3, 1.85, 7.4, rows, [2.0, 1.35, 1.35, 1.5, 1.2], size=15, row_h=0.55, align_right_from=1)
tb(s, 0.3, 4.75, 7.4, 1.3, ["Wilcoxon signed-rank, paired. hit@0.5 and centre inside: no significant difference for any model. "
   "Every 95% CI includes 0. Only the passage changes language; question, instructions and map are identical."], size=13, color=GREY)
rect(s, 8.1, 1.3, 4.9, 4.6, fill=TINT)
tb(s, 8.4, 1.55, 4.3, 1.0, ["0 / 4"], size=54, color=BLUE, bold=True)
tb(s, 8.4, 2.75, 4.3, 0.8, ["models with a significant difference between original and English text"], size=17, bold=True)
tb(s, 8.4, 3.9, 4.3, 1.8, ["The difficulty lies in reading the map, not the text. *Gemini: both conditions rerun with the same prompt."], size=14, color=GREY)

# =====================================================================
# 16a Summary (2026-12-03)
s = new_slide("Summary: Three Questions, Three Answers", notes=(
    "Contribution: a new benchmark, 260 questions on 81 historical maps in four categories, with a difficulty scheme and "
    "scale-aware evaluation, and results for five vision-language models. RQ1: closed models reach 0.40-0.48 mean IoU, open "
    "models 0.05-0.20. RQ2: the closed models find the place (about 70% centre inside) but fewer than half reach IoU 0.5, so "
    "the extent is the challenge. RQ3: for open models difficulty level and model size matter (Qwen 0.25 -> 0.13 by level; "
    "27B 0.200 -> 2B 0.025); the source language makes no significant difference."))
qa = [("Can vision–language models ground historical events on historical maps?",
       "Partly: best mean IoU 0.48 (Gemini); closed models 0.40–0.48, open models up to 0.20."),
      ("Where is the difficulty?",
       "Drawing the exact extent: closed models put the centre in the gold region ≈ 70% of the time, but < 50% reach IoU ≥ 0.5."),
      ("What affects performance?",
       "Difficulty level and model size for open models (0.25 → 0.13; 27B 0.200 → 2B 0.025); the source language does not.")]
for i, (q, a_) in enumerate(qa):
    y = 1.35 + i * 1.6
    rect(s, 0.3, y, 4.6, 1.4, fill=BLUE)
    tb(s, 0.55, y + 0.1, 4.1, 1.2, [[("RQ%d  " % (i + 1), True, WHITE), (q, False, WHITE)]], size=15, anchor=MSO_ANCHOR.MIDDLE)
    rect(s, 5.05, y, 7.95, 1.4, fill=LIGHT)
    tb(s, 5.3, y + 0.1, 7.45, 1.2, [a_], size=16, anchor=MSO_ANCHOR.MIDDLE)
tb(s, 0.3, 6.25, 12.7, 0.45, [[("Contribution: ", True), ("a 260-question benchmark on 81 historical maps, with difficulty levels, "
   "scale-aware evaluation and results for five models.", False)]], size=14, color=GREY)

# =====================================================================
# 17 Next steps
s = new_slide("Next Steps: December Plan", notes=(
    "Experiments run locally on open models (no API cost) unless marked. Week 1: failure analysis by type (name not read, "
    "wrong anchor, right place but box size, relation error, abstention, format); Qwen thinking on vs off; "
    "Qwen3.5-27B as the same-generation check for the size result. Done since the deck was drafted: model size "
    "(Qwen3.8-27B 0.200, Qwen3.5-9B 0.054, Qwen3.5-2B 0.025, previous slide). Week 2: full map + patches on Qwen, plus an oracle with only the gold patch; Gemma rerun of its 21 'none' items; format sensitivity (per-model coordinate order, constrained JSON) reported separately from the main "
    "table. IAA scoring when Jiakun is done. Thesis writing starts 8 December; submission 1 February 2027. Decisions needed "
    "today: see the box."))
plan = [
    ("Week 1", ["Failure analysis by error type", "Qwen3.5-27B (same generation); thinking on vs off"]),
    ("Week 2", ["Full map + zoomed patches (Qwen), oracle patch", "Format sensitivity (coordinate order, JSON)"]),
    ("From 8 Dec", ["Inter-annotator agreement (second annotator)", "Write dataset and experiment chapters"]),
]
for i, (h, its) in enumerate(plan):
    x = 0.3 + i * 4.3
    rect(s, x, 1.3, 4.05, 2.55, fill=LIGHT)
    tb(s, x + 0.3, 1.5, 3.5, 0.45, [h], size=20, color=BLUE, bold=True)
    bullets(s, x + 0.3, 2.1, 3.5, 2.0, its, size=15, space=8)
rect(s, 0.3, 4.2, 12.7, 1.85, fill=TINT)
tb(s, 0.6, 4.35, 12.1, 0.45, ["Decisions we would like from you"], size=18, color=BLUE, bold=True)
bullets(s, 0.6, 4.85, 12.1, 1.2, [
    "Main table keeps one identical prompt; per-model format tuning goes into a separate section — OK?",
    "Language robustness (23 items): a short section, or extend with a checked translation?",
], size=15, space=8)

# =====================================================================
# Backup divider
s = new_slide("Backup", layout="Leer")
tb(s, 0.8, 2.9, 11, 1.2, ["Backup"], size=54, color=BLUE, bold=True)

# B0 dataset table (main slide until 2026-12-03)
s = new_slide("Backup: Dataset by Category", notes=(
    "Inclusion rule for every category: the source names a concrete place that can be found from printed names, symbols or "
    "legend on the map, and a contemporary map drawn for that event exists. No target size: 260 is what passed review. "
    "Public health is smallest because cholera reports rarely describe places that land on the map. Margin of error: "
    "1.96 x SD / sqrt(n) with SD = 0.27 (Gemini IoU on Napoleonic items) gives +/-0.053 to +/-0.076 per category, so only "
    "differences above ~0.1 are interpreted. Answers: 154 boxes, 31 polygons, 75 lines. Language: original language as model "
    "input (237 EN, 16 FR, 7 DE)."))
rows = [
    ["Category", "Examples", "Years", "Region", "Maps", "Questions", "±CI"],
    ["Armed conflict", "Napoleonic battles, WWI (US divisions)", "1799–1918", "Europe", "37", "98", "0.05"],
    ["Socio-political", "Uprisings, parades, treaty borders", "1815–1919", "Europe, N. America", "19", "56", "0.07"],
    ["Disaster", "Fires, earthquakes, explosions", "1871–1917", "N. America", "12", "57", "0.07"],
    ["Public health", "Cholera case maps", "1832–1892", "Europe", "13", "49", "0.08"],
    [("Total", BLACK), "", "", "", ("81", BLACK), ("260", BLACK), ""],
]
table(s, 0.3, 1.3, 12.7, rows, [2.1, 4.0, 1.45, 2.05, 0.85, 1.35, 0.9], size=15, row_h=0.55, align_right_from=4)
facts = [
    ("Inclusion", "Place named in the source and findable on the map; map made for that event"),
    ("Answers", "154 boxes · 31 polygons · 75 lines (≥ 15% lines per category)"),
    ("Text", "183 verbatim public-domain paragraphs, median 229 words, never cropped"),
]
for i, (h, b) in enumerate(facts):
    x = 0.3 + i * 4.3
    rect(s, x, 4.95, 4.05, 1.65, fill=TINT)
    tb(s, x + 0.25, 5.1, 3.6, 0.4, [h], size=16, color=BLUE, bold=True)
    tb(s, x + 0.25, 5.55, 3.6, 1.0, [b], size=14)

# B1 full table
s = new_slide("Backup: Full Results (Main Table, 29 Nov)", notes=(
    "Source: docs/design/eval_final260_main_results_20261129.md. 95% CI: percentile bootstrap, 10,000 resamples, seed 0."))
rows = [["Model", "Mean IoU [95% CI]", "hit@0.5", "hit@0.75", "Centre in", "Boundary IoU", "Centre dist.", "“none”"],
        ["Gemini 4 Neon (thinking LOW)", "0.480 [0.450, 0.510]", "47.7%", "19.2%", "71.5%", "0.414", "0.64%", "0"],
        ["gpt-6.2-sol", "0.449 [0.417, 0.482]", "45.4%", "18.5%", "71.2%", "0.369", "0.69%", "0"],
        ["Claude Opus 5.5", "0.396 [0.366, 0.427]", "37.3%", "9.2%", "62.3%", "0.333", "1.27%", "0"],
        ["Qwen3.8-27B 4-bit", "0.200 [0.172, 0.229]", "15.4%", "3.1%", "36.5%", "0.173", "3.86%", "0"],
        ["Gemma 4 26B-A4B q4", "0.051 [0.036, 0.066]", "1.5%", "0.0%", "10.8%", "0.043", "12.24%", "21"]]
table(s, 0.3, 1.35, 12.7, rows, [3.2, 2.5, 1.1, 1.1, 1.2, 1.4, 1.3, 0.9], size=14, row_h=0.55, align_right_from=1)
tb(s, 0.3, 4.9, 12.7, 1.5, [
    "Centre dist. = median distance between answer centre and gold centre, % of image diagonal (answered questions only).",
    "Boundary IoU on the 185 area questions. “none” = answers under the old prompt, scored 0 (Gemma, not rerun).",
    "Old-prompt numbers for reference: Qwen 0.162 (75 “none”); Gemma without x/y swap 0.032.",
    "Parsing: answers scored if shape and coordinates are readable; changed nothing for closed models, rescued Qwen 2 and Gemma 58.",
], size=13, color=GREY)

# B1b non-VLM baseline (2026-12-03; docs/design/ocr_baseline_results_20261203.md)
s = new_slide("Backup: Non-VLM Baseline — OCR + Name Matching", notes=(
    "OCR baseline without any vision-language model: Apple Vision OCR (local, accurate, en/fr/de) reads the printed text on "
    "the map; place names from the question (first) and the passage are matched to the OCR text with fixed rules "
    "(normalised, threshold 0.80); the matched text box is the answer. 210 of 260 questions get a match, but almost never the "
    "answer itself, because the question does not name the answer and the passage names are mostly reference points. Mean "
    "IoU 0.013, hit@0.5 0.8%, centre inside 4.6%; by level 0.022 / 0.006 / 0.003. Diagnostic upper bound (uses the gold): "
    "picking the best-overlapping OCR box for every question gives 0.102, centre inside 46.5%: text is usually printed near "
    "the answer, but a label box is not the event's region. Report: docs/design/ocr_baseline_results_20261203.md."))
cd = CategoryChartData()
cd.categories = ["OCR baseline (no VLM)", "Gemma 4 26B", "Qwen3.8-27B", "Gemini 4 Neon"]
cd.add_series("Mean IoU", [0.013, 0.051, 0.200, 0.480])
gf = s.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(0.3), Inches(1.3), Inches(7.4), Inches(4.6), cd)
ch = gf.chart; style_chart(ch, 14)
ch.has_legend = False
ch.has_title = True
ch.chart_title.text_frame.text = "Mean IoU, 260 questions"
ch.chart_title.text_frame.paragraphs[0].runs[0].font.size = Pt(16)
ch.chart_title.text_frame.paragraphs[0].runs[0].font.bold = True
pl = ch.plots[0]; pl.gap_width = 60; pl.has_data_labels = True
pl.data_labels.number_format = "0.000"; pl.data_labels.number_format_is_linked = False
pl.data_labels.position = XL_LABEL_POSITION.OUTSIDE_END; pl.data_labels.font.size = Pt(14)
for i, col in enumerate([RGBColor(0x11, 0x18, 0x27), MC["Gemma"], MC["Qwen"], MC["Gemini"]]):
    pt = pl.series[0].points[i]
    pt.format.fill.solid(); pt.format.fill.fore_color.rgb = col
ca = ch.category_axis; ca.reverse_order = True; ca.tick_labels.font.size = Pt(14); ca.format.line.color.rgb = GREY
va = ch.value_axis; va.maximum_scale = 0.6; va.minimum_scale = 0; va.has_major_gridlines = False; va.visible = False
rect(s, 8.1, 1.4, 4.9, 2.3, fill=LIGHT)
tb(s, 8.4, 1.55, 4.3, 0.8, ["0.013"], size=40, color=BLUE, bold=True)
tb(s, 8.4, 2.45, 4.3, 1.2, ["OCR reads the map text and matches place names from the question and passage"], size=15)
rect(s, 8.1, 3.95, 4.9, 1.95, fill=TINT)
tb(s, 8.4, 4.1, 4.3, 1.7, [[("Even the best OCR box per question: ", True), ("0.102 (uses the gold). ", False)],
                           [("The task cannot be solved by reading printed names.", True)]], size=15, space=6)

# B2 categories
s = new_slide("Backup: Mean IoU by Event Category", notes=(
    "Differences between categories are within the +/-0.05-0.08 margin for each model, except Gemini socio-political (0.552) "
    "vs armed conflict (0.427)."))
cd = CategoryChartData()
cd.categories = ["Armed conflict (98)", "Socio-political (56)", "Disaster (57)", "Public health (49)"]
cat = {"Gemini": [0.427, 0.552, 0.464, 0.520], "Sol": [0.429, 0.510, 0.434, 0.437], "Claude": [0.379, 0.393, 0.390, 0.442],
       "Qwen": [0.160, 0.245, 0.145, 0.295], "Gemma": [0.068, 0.030, 0.046, 0.045]}
for m in MODELS:
    cd.add_series(m, cat[m])
gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.3), Inches(1.3), Inches(12.7), Inches(5.3), cd)
ch = gf.chart; style_chart(ch, 13)
ch.has_legend = True; ch.legend.position = XL_LEGEND_POSITION.TOP; ch.legend.include_in_layout = False; ch.legend.font.size = Pt(14)
pl = ch.plots[0]; pl.gap_width = 60; pl.overlap = 0; pl.has_data_labels = True
pl.data_labels.number_format = "0.00"; pl.data_labels.number_format_is_linked = False
pl.data_labels.position = XL_LABEL_POSITION.OUTSIDE_END; pl.data_labels.font.size = Pt(11)
for i, m in enumerate(MODELS):
    pl.series[i].format.fill.solid(); pl.series[i].format.fill.fore_color.rgb = MC[m]
va = ch.value_axis; va.maximum_scale = 0.65; va.minimum_scale = 0; va.has_major_gridlines = False; va.visible = False
ch.category_axis.tick_labels.font.size = Pt(14)

# B3 scale thresholds
s = new_slide("Backup: Map Scale Strata and Why 20 / 200 km", notes=(
    "Ground width of each map from its scale bar. 200 km sits in the largest gap between neighbouring maps on a log scale "
    "(110 km to 240 km); any threshold between 111 and 239 km gives the same split. 20 km is not clean: six maps lie between "
    "18 and 22 km, so a 30 km threshold is reported as a robustness check. Scale comparisons only inside socio-political, "
    "disaster and public health, because armed conflict is 96 of 98 local."))
rows = [["Stratum", "Map width", "Questions (maps)", "Typical maps"],
        ["Local", "< 20 km", "214 (60)", "Cholera case maps, city disasters, battle plans"],
        ["Regional", "20–200 km", "19 (10)", "Army-level WWI maps, 1906 earthquake, border sections"],
        ["National", "> 200 km", "27 (11)", "Treaty borders, national cholera spread"]]
table(s, 0.3, 1.35, 12.7, rows, [1.8, 1.8, 2.4, 6.7], size=15, row_h=0.55)
for i, (h, b) in enumerate([
    ("200 km: a natural gap", "Largest gap between neighbouring maps (110 → 240 km); any threshold in 111–239 km gives the same split."),
    ("20 km: not clean", "Six maps lie at 18–22 km; a 30 km threshold is reported as robustness check."),
]):
    x = 0.3 + i * 6.45
    rect(s, x, 4.0, 6.25, 1.8, fill=TINT)
    tb(s, x + 0.3, 4.2, 5.7, 0.45, [h], size=17, color=BLUE, bold=True)
    tb(s, x + 0.3, 4.8, 5.7, 1.6, [b], size=15)

# B4 run settings
s = new_slide("Backup: Model Run Settings", notes=(
    "Full record: docs/design/model_run_settings_20261119.md. Prompt grounding-v2-20261119, identical bytes for all models."))
rows = [["Model", "Access", "Settings"],
        ["Gemini 4 Neon", "Google API", "thinking_level LOW (thinking cannot be disabled), default resolution"],
        ["gpt-6.2-sol", "OpenAI API", "defaults; image detail high"],
        ["Claude Opus 5.5", "Anthropic API", "max_tokens 16000, adaptive thinking, default effort (medium)"],
        ["Qwen3.8-27B 4-bit", "local, mlx-vlm", "temperature 0, no thinking, original resolution; 75 items rerun with final prompt"],
        ["Gemma 4 26B-A4B q4_0", "local, llama.cpp", "temperature 0, thinking off, max_tokens 2048; x/y swapped post hoc"],
        ["Qwen3.5-9B / 2B 4-bit", "local, mlx-vlm", "size ablation only; same settings as Qwen3.8-27B, final prompt"]]
table(s, 0.3, 1.35, 12.7, rows, [3.0, 2.4, 7.3], size=15, row_h=0.6)

# B5 second example (2026-12-03)
s = new_slide("Backup: A Near-Miss Example", notes=(
    "1871 Franco-German treaty: 'which town and fortifications shall France retain' - Belfort (level 1). All three closed "
    "models box the printed word BELFORT; the gold is the fortress symbol next to it, so IoU is only 0.12-0.15 although the "
    "place is right."))
legend_row(s, 0.3, 1.2, [("Gold", GOLD), ("Gemini", MC["Gemini"]), ("Sol", MC["Sol"]), ("Claude", MC["Claude"])], size=13)
pic, (px, py, pw, ph) = picture_fit(s, FIG + "NC2-SP-057_Gemini-Sol-Claude_crop.jpg", 0.3, 1.65, 12.7, 4.3, border=GREY)
tb(s, 0.3, 6.1, 12.7, 0.6, [[("Franco-German treaty 1871: ", True), ("“Which town and fortifications shall France retain?” "
   "Models box the label BELFORT, not the fortress: IoU 0.12–0.15.", False)]], size=14)

# ---------- drop old slides 2..N_OLD (keep the title slide) ----------
sldIdLst = prs.slides._sldIdLst
ids = list(sldIdLst)
for sid in ids[1:N_OLD]:
    prs.part.drop_rel(sid.rId)
    sldIdLst.remove(sid)
prs.save(OUT)
print("saved", OUT, len(prs.slides))
