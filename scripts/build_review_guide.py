"""Build the Phase-I review presenter guide PDF.

The guide is deliberately written for a student who has one hour to learn the
project.  It follows the 11 slides in submission/STAR_TGN_External_Review.pptx.
All numbers are labelled with their source so preliminary, regenerated, and
simulated values are never mixed.
"""

from __future__ import annotations

import re
from pathlib import Path

from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate, CondPageBreak, Frame, Image, KeepTogether, NextPageTemplate,
    PageBreak, PageTemplate, Paragraph, Preformatted, Spacer, Table, TableStyle,
)

ROOT = Path(__file__).resolve().parents[1]
FONT_DIR = Path(__import__("matplotlib").get_data_path()) / "fonts" / "ttf"
OUT = ROOT / "study-material" / "MajorProject_Review_Guide.pdf"

# --------------------------------------------------------------------------- fonts
pdfmetrics.registerFont(TTFont("DejaVuSans", str(FONT_DIR / "DejaVuSans.ttf")))
pdfmetrics.registerFont(TTFont("DejaVuSans-Bold", str(FONT_DIR / "DejaVuSans-Bold.ttf")))
pdfmetrics.registerFont(TTFont("DejaVuSans-Oblique", str(FONT_DIR / "DejaVuSans-Oblique.ttf")))
pdfmetrics.registerFont(TTFont("DejaVuSans-BoldOblique", str(FONT_DIR / "DejaVuSans-BoldOblique.ttf")))
pdfmetrics.registerFont(TTFont("DejaVuSansMono", str(FONT_DIR / "DejaVuSansMono.ttf")))
pdfmetrics.registerFont(TTFont("DejaVuSansMono-Bold", str(FONT_DIR / "DejaVuSansMono-Bold.ttf")))

NAVY = colors.HexColor("#0f2744")
NAVY_DARK = colors.HexColor("#0b1524")
TEAL = colors.HexColor("#0e7490")
CYAN = colors.HexColor("#22d3ee")
AMBER = colors.HexColor("#d97706")
RED = colors.HexColor("#dc2626")
GREEN = colors.HexColor("#047857")
SLATE = colors.HexColor("#475569")
MUTED = colors.HexColor("#64748b")
INK = colors.HexColor("#1e293b")
LIGHT = colors.HexColor("#f8fafc")
RULE = colors.HexColor("#cbd5e1")

PAGE_W, PAGE_H = A4
MARGIN = 42
CONTENT_W = PAGE_W - 2 * MARGIN

# --------------------------------------------------------------------------- styles
def st(name, **kw):
    base = dict(fontName="DejaVuSans", fontSize=9.4, leading=13.4, textColor=INK,
                spaceBefore=0, spaceAfter=0, alignment=TA_JUSTIFY)
    base.update(kw)
    return ParagraphStyle(name, **base)


S = {
    "body": st("body"),
    "body_left": st("body_left", alignment=TA_LEFT),
    "body_small": st("body_small", fontSize=8.4, leading=11.8),
    "body_tiny": st("body_tiny", fontSize=7.6, leading=10.2),
    "h1": st("h1", fontName="DejaVuSans-Bold", fontSize=21, leading=25, textColor=NAVY,
             spaceBefore=2, spaceAfter=8, alignment=TA_LEFT),
    "h2": st("h2", fontName="DejaVuSans-Bold", fontSize=13.8, leading=17, textColor=TEAL,
             spaceBefore=12, spaceAfter=5, alignment=TA_LEFT),
    "h3": st("h3", fontName="DejaVuSans-Bold", fontSize=10.8, leading=13.5, textColor=NAVY,
             spaceBefore=8, spaceAfter=3, alignment=TA_LEFT),
    "kicker": st("kicker", fontName="DejaVuSans-Bold", fontSize=8.0, leading=10,
                 textColor=TEAL, alignment=TA_LEFT),
    "bullet": st("bullet", leftIndent=13, bulletIndent=2, spaceAfter=2.2, alignment=TA_LEFT),
    "num": st("num", leftIndent=16, bulletIndent=2, spaceAfter=2.2, alignment=TA_LEFT),
    "caption": st("caption", fontName="DejaVuSans-Oblique", fontSize=7.7, leading=10,
                  textColor=SLATE, alignment=TA_CENTER, spaceBefore=2, spaceAfter=4),
    "caption_left": st("caption_left", fontName="DejaVuSans-Oblique", fontSize=7.7, leading=10,
                       textColor=SLATE, alignment=TA_LEFT, spaceBefore=2, spaceAfter=4),
    "callout_title": st("callout_title", fontName="DejaVuSans-Bold", fontSize=8.6, leading=11,
                        alignment=TA_LEFT, spaceAfter=2),
    "callout": st("callout", fontSize=8.9, leading=12.5, alignment=TA_LEFT),
    "q": st("q", fontName="DejaVuSans-Bold", fontSize=9.2, leading=12.2, textColor=NAVY,
            alignment=TA_LEFT, spaceBefore=5, spaceAfter=1),
    "a": st("a", fontSize=8.9, leading=12.2, alignment=TA_JUSTIFY, spaceAfter=4),
    "table": st("table", fontSize=7.5, leading=9.7, alignment=TA_LEFT),
    "table_c": st("table_c", fontSize=7.5, leading=9.7, alignment=TA_CENTER),
    "table_h": st("table_h", fontName="DejaVuSans-Bold", fontSize=7.4, leading=9.4,
                  textColor=colors.white, alignment=TA_LEFT),
    "table_hc": st("table_hc", fontName="DejaVuSans-Bold", fontSize=7.4, leading=9.4,
                   textColor=colors.white, alignment=TA_CENTER),
    "code": st("code", fontName="DejaVuSansMono", fontSize=7.1, leading=9.0,
               textColor=colors.HexColor("#0f172a"), alignment=TA_LEFT),
    "banner_title": st("banner_title", fontName="DejaVuSans-Bold", fontSize=17, leading=21,
                       textColor=colors.white, alignment=TA_LEFT),
    "banner_sub": st("banner_sub", fontSize=8.5, leading=11, textColor=colors.HexColor("#bae6fd"),
                     alignment=TA_LEFT),
    "slide_tag": st("slide_tag", fontName="DejaVuSans-Bold", fontSize=7.4, leading=9,
                    textColor=CYAN, alignment=TA_LEFT),
    "slide_title": st("slide_title", fontName="DejaVuSans-Bold", fontSize=15.5, leading=19,
                      textColor=NAVY, alignment=TA_LEFT),
}


# --------------------------------------------------------------------------- helpers
def esc(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def md(text: str) -> str:
    """Tiny markup: **bold**, `mono`, newline -> <br/>."""
    text = esc(text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(
        r"`(.+?)`",
        r'<font name="DejaVuSansMono" size="8.0" color="#0f766e">\1</font>',
        text,
    )
    return text.replace("\n", "<br/>")


def P(text: str, style: str | ParagraphStyle = "body"):
    style_obj = S[style] if isinstance(style, str) else style
    return Paragraph(md(text), style_obj)


def H1(text: str):
    return P(text, "h1")


def H2(text: str):
    return P(text, "h2")


def H3(text: str):
    return P(text, "h3")


def space(h: float = 6):
    return Spacer(1, h)


def bullets(items, style="bullet"):
    return [Paragraph(md(x), S[style], bulletText="•") for x in items]


def numbered(items):
    return [Paragraph(md(x), S["num"], bulletText=f"{i}.") for i, x in enumerate(items, 1)]


def add(story, *flowables):
    for f in flowables:
        if isinstance(f, (list, tuple)):
            story.extend(f)
        else:
            story.append(f)


def callout(title: str, text: str, *, bg="#ecfeff", border="#0891b2",
            title_color=None, icon="◆"):
    title_color = title_color or border
    inner = [
        Paragraph(f'<font color="{title_color}"><b>{icon} {esc(title)}</b></font>',
                  S["callout_title"]),
        Paragraph(md(text), S["callout"]),
    ]
    t = Table([[inner]], colWidths=[CONTENT_W])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(bg)),
        ("LINEBEFORE", (0, 0), (0, -1), 3.0, colors.HexColor(border)),
        ("BOX", (0, 0), (-1, -1), 0.35, colors.HexColor(border)),
        ("LEFTPADDING", (0, 0), (-1, -1), 9),
        ("RIGHTPADDING", (0, 0), (-1, -1), 9),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    t.hAlign = "LEFT"
    return t


def say_box(text: str, title: str = "Say this"):
    return callout(title, text, bg="#ecfeff", border="#0891b2", icon="▶")


def key_box(text: str, title: str = "Key idea"):
    return callout(title, text, bg="#eff6ff", border="#2563eb", icon="★")


def warn_box(text: str, title: str = "Do not say this"):
    return callout(title, text, bg="#fef2f2", border="#dc2626", icon="!")


def do_box(text: str, title: str = "Do this"):
    return callout(title, text, bg="#f0fdf4", border="#059669", icon="▸")


def ask_box(question: str, answer: str):
    inner = [
        Paragraph(f'<font color="#b45309"><b>? JURY ASK</b></font>  '
                  f'<font color="#0f2744"><b>{esc(question)}</b></font>', S["callout_title"]),
        Paragraph(md(answer), S["callout"]),
    ]
    t = Table([[inner]], colWidths=[CONTENT_W])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#fffbeb")),
        ("LINEBEFORE", (0, 0), (0, -1), 3.0, colors.HexColor("#d97706")),
        ("BOX", (0, 0), (-1, -1), 0.35, colors.HexColor("#f59e0b")),
        ("LEFTPADDING", (0, 0), (-1, -1), 9),
        ("RIGHTPADDING", (0, 0), (-1, -1), 9),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    t.hAlign = "LEFT"
    return t


def code_box(code: str, caption: str | None = None, size: float = 7.1):
    pre = Preformatted(code.strip("\n"), ParagraphStyle(
        "codebox", fontName="DejaVuSansMono", fontSize=size, leading=size * 1.28,
        textColor=colors.HexColor("#0f172a"),
    ))
    t = Table([[pre]], colWidths=[CONTENT_W])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f4f6f9")),
        ("LINEBEFORE", (0, 0), (0, -1), 2.5, colors.HexColor("#0e7490")),
        ("BOX", (0, 0), (-1, -1), 0.3, colors.HexColor("#dbe3ec")),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    out = [t]
    if caption:
        out.append(P(caption, "caption_left"))
    return out


def img(path: Path | str, caption: str = "", *, max_w: float = CONTENT_W,
        max_h: float = 560, border: bool = False):
    path = Path(path)
    if not path.exists():
        return [P(f"[missing image: {path.name}]", "body_small")]
    with PILImage.open(path) as im:
        w, h = im.size
    scale = min(max_w / w, max_h / h)
    iw, ih = w * scale, h * scale
    im_flow = Image(str(path), width=iw, height=ih)
    im_flow.hAlign = "CENTER"
    out = [space(2), im_flow]
    if caption:
        out.append(P(caption, "caption"))
    if border:
        # A thin frame around the image is easier to read in print.
        frame = Table([[im_flow]], colWidths=[iw + 4])
        frame.setStyle(TableStyle([
            ("BOX", (0, 0), (-1, -1), 0.4, RULE),
            ("LEFTPADDING", (0, 0), (-1, -1), 2),
            ("RIGHTPADDING", (0, 0), (-1, -1), 2),
            ("TOPPADDING", (0, 0), (-1, -1), 2),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ]))
        frame.hAlign = "CENTER"
        out = [space(2), frame]
        if caption:
            out.append(P(caption, "caption"))
    return out


def data_table(headers, rows, widths, *, header_align="left", body_align="left",
               size=7.5, header_size=7.4, zebra=True):
    hs = S["table_h"] if header_align == "left" else S["table_hc"]
    bs = S["table"] if body_align == "left" else S["table_c"]
    data = [[Paragraph(md(str(h)), hs) for h in headers]]
    for row in rows:
        data.append([Paragraph(md(str(c)), bs) for c in row])
    t = Table(data, colWidths=widths, repeatRows=1)
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("GRID", (0, 0), (-1, -1), 0.35, RULE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]
    if zebra:
        style.append(("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]))
    t.setStyle(TableStyle(style))
    t.hAlign = "LEFT"
    return t


def section_banner(number: str, title: str, subtitle: str):
    left = Paragraph(f'<font color="#22d3ee"><b>{number}</b></font>', ParagraphStyle(
        "banner_num", fontName="DejaVuSans-Bold", fontSize=25, leading=28, alignment=TA_CENTER))
    right = [Paragraph(esc(title), S["banner_title"]), Spacer(1, 3), Paragraph(esc(subtitle), S["banner_sub"])]
    t = Table([[left, right]], colWidths=[62, CONTENT_W - 62])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), NAVY),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 12),
        ("RIGHTPADDING", (0, 0), (-1, -1), 12),
        ("TOPPADDING", (0, 0), (-1, -1), 12),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 12),
    ]))
    t.hAlign = "LEFT"
    return t


def slide_header(n: int, title: str, subtitle: str):
    tag = Paragraph(f"SLIDE {n} / 11", S["slide_tag"])
    title_p = Paragraph(esc(title), S["slide_title"])
    sub = Paragraph(esc(subtitle), ParagraphStyle(
        "slidesub", fontName="DejaVuSans-Oblique", fontSize=8.2, leading=10.5,
        textColor=SLATE, alignment=TA_LEFT))
    t = Table([[tag, [title_p, Spacer(1, 2), sub]]], colWidths=[62, CONTENT_W - 62])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f1f5f9")),
        ("LINEBEFORE", (0, 0), (0, -1), 3, TEAL),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    return t


def qa_block(q: str, a: str):
    return [Paragraph(md(q), S["q"]), Paragraph(md(a), S["a"])]


# --------------------------------------------------------------------------- page furniture
def main_page(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(RULE)
    canvas.setLineWidth(0.5)
    canvas.line(MARGIN, PAGE_H - 34, PAGE_W - MARGIN, PAGE_H - 34)
    canvas.line(MARGIN, 36, PAGE_W - MARGIN, 36)
    canvas.setFont("DejaVuSans", 7.2)
    canvas.setFillColor(MUTED)
    canvas.drawString(MARGIN, PAGE_H - 28, "STAR-TGN Hybrid · Phase-I external review guide")
    canvas.drawRightString(PAGE_W - MARGIN, PAGE_H - 28, "Team 05 · VNRVJIET · November 2026")
    canvas.drawString(MARGIN, 24, "★★★ = must know   ·   ★★ = useful   ·   ★ = background")
    canvas.drawRightString(PAGE_W - MARGIN, 24, f"Page {doc.page}")
    canvas.restoreState()


def cover_page(canvas, doc):
    canvas.saveState()
    canvas.setFillColor(NAVY_DARK)
    canvas.rect(0, 0, PAGE_W, PAGE_H, fill=1, stroke=0)

    # subtle grid
    canvas.setStrokeColor(colors.HexColor("#13233a"))
    canvas.setLineWidth(0.4)
    for x in range(0, int(PAGE_W) + 1, 38):
        canvas.line(x, 0, x, PAGE_H)
    for y in range(0, int(PAGE_H) + 1, 38):
        canvas.line(0, y, PAGE_W, y)

    # glow bands
    canvas.setFillColor(colors.HexColor("#0e7490"))
    canvas.setFillAlpha(0.16)
    canvas.circle(PAGE_W - 80, PAGE_H - 110, 150, fill=1, stroke=0)
    canvas.setFillColor(colors.HexColor("#7c3aed"))
    canvas.setFillAlpha(0.10)
    canvas.circle(40, 170, 130, fill=1, stroke=0)
    canvas.setFillAlpha(1)

    # top label
    canvas.setFillColor(CYAN)
    canvas.setFont("DejaVuSans-Bold", 9)
    canvas.drawString(MARGIN, PAGE_H - 58, "VNR VJIET  ·  DEPARTMENT OF CSE (AIML & IoT), R&AI")
    canvas.setFillColor(colors.HexColor("#94a3b8"))
    canvas.setFont("DejaVuSans", 8)
    canvas.drawRightString(PAGE_W - MARGIN, PAGE_H - 58, "MAJOR PROJECT PHASE-I  ·  EXTERNAL REVIEW")

    # main title
    canvas.setFillColor(colors.HexColor("#e2e8f0"))
    canvas.setFont("DejaVuSans-Bold", 20)
    canvas.drawString(MARGIN, PAGE_H - 128, "Complete Review Guide")
    canvas.setFillColor(colors.white)
    canvas.setFont("DejaVuSans-Bold", 26)
    canvas.drawString(MARGIN, PAGE_H - 165, "Temporal Graph Neural Network")
    canvas.setFont("DejaVuSans-Bold", 20)
    canvas.drawString(MARGIN, PAGE_H - 197, "for Multi-Stage Lateral Movement")

    # rule
    canvas.setStrokeColor(CYAN)
    canvas.setLineWidth(2.2)
    canvas.line(MARGIN, PAGE_H - 218, MARGIN + 140, PAGE_H - 218)

    # subtitle
    canvas.setFillColor(colors.HexColor("#cbd5e1"))
    canvas.setFont("DejaVuSans", 10.5)
    canvas.drawString(MARGIN, PAGE_H - 245,
                      "Slide-by-slide script  ·  results  ·  code  ·  jury questions  ·  Phase-II plan  ·  demo dashboard")
    canvas.setFillColor(colors.HexColor("#94a3b8"))
    canvas.setFont("DejaVuSans", 9)
    canvas.drawString(MARGIN, PAGE_H - 264,
                      "Written for one hour of preparation. Read the starred sections first.")

    # tags
    tags = [("STAR-TGN HYBRID", CYAN), ("TEAM 05", AMBER), ("PHASE I → PHASE II", GREEN)]
    x = MARGIN
    for label, color in tags:
        w = pdfmetrics.stringWidth(label, "DejaVuSans-Bold", 7.6) + 22
        canvas.setFillColor(color)
        canvas.setFillAlpha(0.13)
        canvas.roundRect(x, PAGE_H - 310, w, 20, 7, fill=1, stroke=0)
        canvas.setFillAlpha(1)
        canvas.setStrokeColor(color)
        canvas.setLineWidth(0.7)
        canvas.roundRect(x, PAGE_H - 310, w, 20, 7, fill=0, stroke=1)
        canvas.setFillColor(color)
        canvas.setFont("DejaVuSans-Bold", 7.6)
        canvas.drawString(x + 10, PAGE_H - 303, label)
        x += w + 8

    # what is inside box
    box_y = 310
    canvas.setFillColor(colors.HexColor("#0f1f33"))
    canvas.roundRect(MARGIN, box_y, PAGE_W - 2 * MARGIN, 180, 10, fill=1, stroke=0)
    canvas.setStrokeColor(colors.HexColor("#1e3a5f"))
    canvas.setLineWidth(0.8)
    canvas.roundRect(MARGIN, box_y, PAGE_W - 2 * MARGIN, 180, 10, fill=0, stroke=1)
    canvas.setFillColor(CYAN)
    canvas.setFont("DejaVuSans-Bold", 8.2)
    canvas.drawString(MARGIN + 18, box_y + 156, "WHAT IS INSIDE")
    items = [
        ("01", "The project in plain English", "graphs, TGN, GRU, causal scoring, AP"),
        ("02", "All 11 slides, one by one", "what to say + what the jury may ask"),
        ("03", "Results, code, and Phase-II plan", "the numbers and the exact mechanism"),
        ("04", "40+ jury questions with answers", "including innovation and real-time"),
        ("05", "Demo dashboard + last-minute sheet", "what to show and what not to say"),
    ]
    yy = box_y + 132
    for num, title, sub in items:
        canvas.setFillColor(CYAN)
        canvas.setFont("DejaVuSans-Bold", 8.2)
        canvas.drawString(MARGIN + 18, yy, num)
        canvas.setFillColor(colors.white)
        canvas.setFont("DejaVuSans-Bold", 8.8)
        canvas.drawString(MARGIN + 46, yy, title)
        canvas.setFillColor(colors.HexColor("#94a3b8"))
        canvas.setFont("DejaVuSans", 7.8)
        canvas.drawString(MARGIN + 235, yy, sub)
        yy -= 24

    # bottom
    canvas.setFillColor(colors.HexColor("#94a3b8"))
    canvas.setFont("DejaVuSans", 8.2)
    canvas.drawString(MARGIN, 118, "Guide: Ms. Ch. Divya      ·      Team: Ch. Pranava Sri, M. Bala Rohith, Supriyo Senapati, E. Deepak")
    canvas.setFillColor(colors.HexColor("#64748b"))
    canvas.setFont("DejaVuSans", 7.4)
    canvas.drawString(MARGIN, 98,
                      "Numbers are labelled by source: report table, saved 5-seed matrix, latest regenerated package, or simulated demo.")
    canvas.drawString(MARGIN, 84,
                      "The report is the authority for the review. Do not blend synthetic, LANL, and demo values into one leaderboard.")
    canvas.setStrokeColor(colors.HexColor("#1e3a5f"))
    canvas.line(MARGIN, 66, PAGE_W - MARGIN, 66)
    canvas.setFont("DejaVuSans", 7.2)
    canvas.drawString(MARGIN, 48, "Prepared 9 November 2026  ·  For internal presentation preparation")
    canvas.drawRightString(PAGE_W - MARGIN, 48, f"Page {doc.page}")
    canvas.restoreState()


# --------------------------------------------------------------------------- document
doc = BaseDocTemplate(
    str(OUT), pagesize=A4,
    leftMargin=MARGIN, rightMargin=MARGIN, topMargin=46, bottomMargin=46,
    title="STAR-TGN Hybrid — Complete Phase-I Review Guide",
    author="Team 05, VNRVJIET",
    subject="Phase-I external review preparation",
)
cover_frame = Frame(0, 0, PAGE_W, PAGE_H, id="cover", showBoundary=0)
main_frame = Frame(MARGIN, 46, CONTENT_W, PAGE_H - 92, id="main", showBoundary=0)
doc.addPageTemplates([
    PageTemplate(id="cover", frames=[cover_frame], onPage=cover_page),
    PageTemplate(id="main", frames=[main_frame], onPage=main_page),
])

story = [NextPageTemplate("main"), PageBreak()]

# ===========================================================================
# HOW TO USE / 60-MINUTE PLAN
# ===========================================================================
story.append(H1("Read this in 60 minutes"))
story.append(P(
    "You do not need to memorise the report. You need to be able to explain four things: "
    "**the problem**, **the method**, **the evidence**, and **the Phase-II plan**. This guide "
    "follows the 11 slides you will show. The boxes tell you what to say, what the jury may ask, "
    "and what not to claim."
))
story.append(H2("The 60-minute plan"))
story.append(data_table(
    ["Time", "What to read", "Why"],
    [
        ["0–10 min", "Part 1: the project in plain English", "So you can explain it without jargon."],
        ["10–28 min", "Part 2: all 11 slides + the exact scripts", "This is the presentation itself."],
        ["28–38 min", "Part 3: results, figures, and claim boundaries", "So you can defend the numbers."],
        ["38–45 min", "Parts 4–5: code + Phase-II plan", "So you can defend the invariant and the plan."],
        ["45–55 min", "Part 6: jury question bank (top 10 first)", "The questions that actually decide the grade."],
        ["55–60 min", "Parts 7–8: demo + last-minute sheet", "Rehearse the demo and the closing lines."],
    ],
    [58, 240, CONTENT_W - 298],
))
story.append(space(8))
story.append(callout(
    "The three-sentence version (memorise this)",
    "Lateral movement is an attacker moving host to host through logins that look ordinary one at a time, "
    "so we model authentications as a directed temporal graph. Phase I built a reproducible pipeline and compared "
    "TGN with GRU, GraphSAGE, Isolation Forest, and pair rarity; the evidence shows that complexity alone does not "
    "win, and our legacy risk mechanism hurt. Phase II tests a narrower claim: a frozen graph expert plus a frozen "
    "GRU expert, combined by a risk-aware learned gate, must beat the same experts with plain averaging.",
    bg="#eff6ff", border="#2563eb", icon="★",
))
story.append(space(8))
story.append(say_box(
    "If you only remember one paragraph, say this: “Lateral movement is a sequence problem, not a single-login "
    "problem. We represent hosts as nodes and authentications as time-stamped edges. Phase I built the pipeline "
    "and the baselines; the proposed STAR-TGN Hybrid is the Phase-II test. The key control is plain averaging of "
    "the same two frozen experts, so any gain can be traced to the fusion and risk mechanism.”"
))
story.append(H2("How the boxes work"))
story.append(data_table(
    ["Box", "Meaning"],
    [
        ["▶ Say this", "A spoken script. You can read it almost word for word."],
        ["★ Key idea", "The one concept the jury should remember from that page."],
        ["? Jury ask", "A likely question with a short, defensible answer."],
        ["! Do not say", "A phrase that creates a claim you cannot support."],
        ["▸ Do this", "A demo action or a physical thing to point at."],
    ],
    [90, CONTENT_W - 90],
))
story.append(space(8))
story.append(warn_box(
    "About the numbers: the report is the authority. The guide separately labels the preliminary 5-seed matrix, "
    "the latest regenerated 3-seed package, and the simulated dashboard. Never blend them into one leaderboard. "
    "If the jury asks why a number differs, the correct answer is: “Different subset, protocol, and seed count; "
    "the comparison is only valid within one source.”",
    title="Three sources of numbers — keep them separate",
))

# ===========================================================================
# THE WHOLE PROJECT ON ONE PAGE
# ===========================================================================
story.append(PageBreak())
story.append(H1("The whole project on one page"))
story.append(P(
    "If you blank before the review, this page is the recovery plan. It contains the problem, the method, "
    "the Phase-I evidence, the Phase-II test, and the claim boundary."
))
story.append(space(4))
story.append(data_table(
    ["", "The project in one line"],
    [
        ["Problem", "Detect suspicious authentication events in a changing host network, connect them into time-respecting multi-stage paths, and test whether the detector generalises to attack techniques absent from training."],
        ["Why it is hard", "Single log entries look ordinary; behaviour changes; positives are extremely rare; labels are incomplete; future information must never leak into a score."],
        ["Representation", "Hosts are nodes. Authentications are directed edges. The timestamp says when an edge becomes visible. A model reads only state strictly earlier than the current timestamp."],
        ["What we compare", "Pair rarity, Isolation Forest, GRU, GraphSAGE, TGN, and three TGN ablations (no time, no memory, no edge features), under one chronological protocol."],
        ["What Phase I built", "LANL parsing + label reconciliation, chronological splits, causal features, five models + ablations, immutable run artifacts, regenerable results, path builder, FastAPI, Next.js replay dashboard, and tests."],
        ["What Phase I found", "TGN is not automatically better: base TGN lost to GRU on LANL mean AP. Removing edge features improved AP in the latest package, suggesting the current edge encoding is harmful. The legacy STAR risk mechanism underperformed, which motivated a redesign."],
        ["What Phase II proposes", "STAR-TGN Hybrid: a frozen temporal graph expert + a frozen per-source GRU expert + a learned convex gate + selective, agreement-gated risk. The control is the same experts with a fixed 0.5 average."],
        ["How we evaluate", "Average precision (primary), precision/recall/F1 at 10/100/1,000 validation alerts per million, false alerts per million, detection delay, runtime/memory, five seeds, paired uncertainty, and ablations."],
        ["Claim boundary", "Offline research prototype on an enriched LANL subset. LANL has no complete multi-hop path truth. AuthChain is synthetic. The hybrid is not yet measured. No real-time or zero-day claim."],
    ],
    [88, CONTENT_W - 88],
))
story.append(H2("Five things to remember"))
for i, item in enumerate([
    "The signal is the **ordered sequence across hosts and time**, not a single login.",
    "The representation is a **directed temporal graph**: hosts = nodes, authentications = edges.",
    "Phase I built the **pipeline and the baselines**; the proposed hybrid is **Phase II**.",
    "The key control is **plain averaging of the same two frozen experts**.",
    "Be honest: **TGN did not automatically win**, the legacy risk mechanism hurt, and there is **no real-time claim yet**.",
], 1):
    story.append(P(item, "num") if False else Paragraph(md(item), S["num"], bulletText=f"{i}."))
story.append(H2("Ten numbers to know"))
story.append(data_table(
    ["Number", "What it is"],
    [
        ["155,700", "Selected LANL events in the paper-scale run: 5,000 train + 100,000 validation + 50,700 test."],
        ["700", "Matched labelled events in the selected LANL benchmark (out of 749 raw label rows → 715 unique → 700 matched)."],
        ["5 + 3", "Five primary comparison methods + three TGN ablations (no time, no memory, no edge features)."],
        ["10 / 100 / 1000", "Validation alert budgets per million events; threshold-dependent metrics are always reported with the budget."],
        ["0.3635 / 0.3625", "AuthChain 5-seed mean AP for TGN / GRU (preliminary synthetic evidence)."],
        ["0.3934", "Exploratory AuthChain raw mean fusion of TGN + GRU; motivates the hypothesis, not a result for the proposed hybrid."],
        ["0.1458 / 0.1009", "LANL 5-seed mean AP for GRU / TGN (saved preliminary matrix)."],
        ["0.0543", "LANL 5-seed mean AP for legacy STAR-TGN; the redesign was motivated by this underperformance."],
        ["0.1986", "Best AP in the latest regenerated 3-seed LANL package: TGN without edge features. Different subset/protocol; do not mix with the 5-seed table."],
        ["1,800 s / 95% / 0.8", "Risk decay time constant / agreement percentile threshold / source-to-destination propagation factor."],
    ],
    [88, CONTENT_W - 88],
))
story.append(space(5))
story.append(key_box(
    "The one-sentence defence of the project: “We are not claiming that temporal graph networks are new. "
    "We are testing whether a specific, bounded fusion-and-risk mechanism beats a matched plain-fusion control "
    "under a leakage-free protocol, and we report the result either way.”",
    title="If the jury challenges the contribution",
))

# ===========================================================================
# PART 1 — CONCEPTS
# ===========================================================================
story.append(PageBreak())
story.append(section_banner("01", "The project in plain English",
                            "Build the mental model first: sequence, graph, memory, gate, risk, and causal scoring."))
story.append(space(10))
story.append(H1("1.1  The story: one attacker, many ordinary logins"))
story.append(P(
    "Imagine an intruder inside an office building. They steal a keycard, open a door, find another keycard, "
    "open the next door, and repeat. Each door opening is a normal event. The **pattern** — the order, the timing, "
    "and the direction — is what reveals the intrusion. Lateral movement in a computer network is the same idea: "
    "an attacker uses stolen credentials to move from one host to another. The project detects the pattern, not "
    "just the individual login."
))
story.extend(img(ROOT / "demo" / "guide_attack_chain.png",
                 "Figure 1. A candidate multi-stage path. The scores are illustrative. The real system scores every "
                 "event before updating state; the path is reconstructed from observed alert edges."))
story.append(P(
    "The important vocabulary: a **node** is a host; an **edge** is an authentication from a source host to a "
    "destination host; the **timestamp** says when that edge becomes visible. The graph is **directed** because "
    "A → B is not the same as B → A. It is **temporal** because the same pair of hosts at 09:00 and 17:00 are "
    "different events, and because the model must not use 17:00 information when scoring 09:00."
))
story.append(H2("1.2  Why a graph, and why time?"))
story.append(P(
    "A table of logins loses the relationships. A graph keeps them: who talks to whom, through which host, and "
    "in what order. A **static** graph says “A and B are connected.” A **temporal** graph says “A authenticated "
    "to B at time t, after B had already received connections from C and D.” That extra context is exactly what "
    "separates a normal first-time login from a suspicious pivot."
))
story.append(key_box(
    "The causal rule in one line: **read past state → score all events at time t → commit updates together → "
    "advance to t+1.** No event at time t may see another event at time t, and no event may see the future.",
    title="The invariant that makes the evaluation believable",
))
story.append(H2("1.3  The models, with analogies"))
story.append(data_table(
    ["Model", "What it sees", "Analogy", "Role in the project"],
    [
        ["Pair rarity", "How often this exact source→destination pair occurred before.", "“This door has never been opened by this key.”", "Transparent frequency baseline."],
        ["Isolation Forest", "A flat table of causal event features.", "“This event is unusual compared with the crowd.”", "Traditional anomaly baseline."],
        ["GRU", "The recent sequence of events from the same source host.", "Reading a host's diary from left to right.", "Sequence expert and standalone baseline."],
        ["GraphSAGE", "The graph neighbourhood, without per-event memory.", "Looking at a host's friends, but not at the order of events.", "Static graph baseline."],
        ["TGN / TGNN", "Per-host memory + time encoding + graph messages + neighbourhood context.", "Each host keeps a memory of what happened to it, and the model asks how long ago it happened.", "Temporal graph expert and main comparison."],
        ["STAR-TGN Hybrid", "Frozen TGN expert + frozen GRU expert + learned gate + selective risk.", "Two analysts — one watches the network, one reads the diary — and a supervisor decides whom to trust per event.", "Proposed Phase-II method."],
    ],
    [74, 142, 146, CONTENT_W - 362],
))
story.append(space(4))
story.extend(img(ROOT / "docs" / "architecture_figs" / "fig06_tgn.png",
                 "Figure 2. Base TGN scorer: edge encoding, source/destination memory, time encoding, and recent-neighbour context are concatenated and mapped to an anomaly score. The anomaly score is 1 − P(normal).",
                 max_h=300))
story.append(H2("1.4  The proposed hybrid: why two experts and a gate"))
story.append(P(
    "The graph expert is good at relationships and temporal neighbourhoods. The GRU expert is good at the recent "
    "sequence of one source host. Their mistakes can be different, so a combination can be better than either one. "
    "But a combination is only interesting if it beats a **fair** combination. That is why the experts are frozen "
    "before the gate is trained: the control can average the exact same checkpoints, and any gain cannot come from "
    "secretly giving the proposed method stronger experts."
))
story.extend(img(ROOT / "demo" / "guide_hybrid.png",
                 "Figure 3. STAR-TGN Hybrid. The gate is learned per event; the final score is a convex combination. "
                 "Risk is bounded, decays over time, and is committed only after the whole timestamp is scored.",
                 max_h=330))
story.append(H2("1.5  The metric that matters: average precision"))
story.append(P(
    "The benchmark is extremely imbalanced: roughly 700 labelled events among 155,700 selected events. A model "
    "that predicts “normal” for everything is about 99.55% accurate and completely useless. **Average precision "
    "(AP)** summarises the precision–recall curve across all thresholds; it rewards ranking true positives above "
    "negatives even when positives are rare. **Precision** is: of the events we alerted, how many were malicious? "
    "**Recall** is: of the malicious events, how many did we alert? **F1** is their harmonic mean. At a strict "
    "alert budget, F1 can be zero even when AP is informative, because the threshold is deliberately high."
))
story.extend(img(ROOT / "demo" / "guide_imbalance.png",
                 "Figure 4. Why accuracy is misleading and why AP / PR analysis is the primary metric.",
                 max_h=190))
story.append(H2("1.6  What is (and is not) the innovation"))
story.append(P(
    "The innovation is **not** “TGN applied to security.” Temporal graph methods for lateral movement already exist "
    "(Bowman et al., Jbeil, UGEA-LMD). The contribution is narrower and falsifiable:"
))
for item in [
    "**Selective risk seeding.** Risk is created only when a frozen graph expert and a frozen sequence expert both exceed their 95th-percentile training references. One over-confident model cannot manufacture risk.",
    "**A learned convex gate with a matched control.** The gate chooses how much to trust each expert using scores, roles, past paths, and risk. The control is the same experts with a fixed 0.5 average.",
    "**A leakage-free causal protocol.** Equal-timestamp atomic scoring, past-only features, validation-only thresholds, frozen weights during test replay, and a fingerprint check.",
    "**Reproducible evidence.** Immutable, hash-validated run directories and a results package regenerated only from saved predictions.",
    "**A separated generalisation claim.** LANL event ranking is reported separately from synthetic AuthChain path and held-out-technique tests.",
]:
    story.append(Paragraph(md(item), S["bullet"], bulletText="•"))
story.append(space(4))
story.append(warn_box(
    "“We invented a new TGN” or “we detect zero-day attacks.” The first is false; the second is not supported by "
    "held-out synthetic techniques. Say: “We test a specific selective-fusion mechanism, and we separate real "
    "event ranking from controlled generalisation tests.”",
    title="Two sentences that will get you into trouble",
))

# ===========================================================================
# PART 2 — SLIDE BY SLIDE
# ===========================================================================
story.append(PageBreak())
story.append(section_banner("02", "All 11 slides, one by one",
                            "For each slide: what it says, what to say, what the jury may ask, and the transition."))
story.append(space(10))
story.append(P(
    "The deck is already written. Your job in the review is not to read it; it is to explain why each slide exists "
    "and to move cleanly to the next one. Each page below gives you a short script, the points not to miss, and the "
    "questions that slide tends to attract. The scripts are deliberately spoken-language, not report-language."
))
story.append(callout(
    "The rhythm of every slide",
    "**1. State the point** in one sentence.  **2. Give the reason** in one sentence.  **3. Point at the evidence** "
    "on the slide.  **4. Stop talking** and let the jury look. Do not read bullet text aloud. The deck is the visual; "
    "you are the explanation.",
    bg="#f0fdf4", border="#059669", icon="▸",
))

# ---------------------------------------------------------------------------
# SLIDE 1
# ---------------------------------------------------------------------------
story.append(CondPageBreak(240))
story.append(slide_header(1, "Title, team, and scope",
                          "Who you are, what the approved title means, and which half is Phase I."))
story.append(H3("What this slide says"))
story.append(P(
    "The approved project title, the department, the guide, the batch number, and the four team members. The "
    "subtitle names the proposed method: **STAR-TGN Hybrid**. The slide is an identity slide, not a technical slide, "
    "so keep it short. The important framing is that the title covers two different claims: **detecting multi-stage "
    "lateral movement** and **generalising to unseen attack techniques**."
))
story.append(say_box(
    "“Good morning. We are Team 05 from CSE (AIML and IoT), guided by Ms. Ch. Divya. Our project is a temporal "
    "graph neural network for detecting multi-stage lateral movement and generalising to unseen network attacks. "
    "Phase I, which we are presenting today, establishes the problem, the literature gap, the reproducible "
    "pipeline, and the preliminary evidence. The proposed STAR-TGN Hybrid belongs to the Phase-II test, and it has "
    "a matched control, so the comparison will be fair.”"
))
story.append(H3("Points not to miss"))
for item in [
    "The title is **approved**; you are not presenting a new title today.",
    "**Phase I is the foundation**, not a failed attempt at the final method.",
    "The deck is 11 slides; the report is the authority for every number.",
    "The team is four members; the work is divided across data, models, evaluation, and the application.",
]:
    story.append(Paragraph(md(item), S["bullet"], bulletText="•"))
story.append(H3("Likely jury questions"))
story.append(ask_box(
    "What does STAR stand for?",
    "STAR is the internal name of our fusion-and-risk head. We do not claim it as a standard acronym. Functionally "
    "it means **selective temporal agreement and risk**: the gate learns a temporal weighting between two experts, "
    "and risk is seeded only when the experts agree above training percentiles. If the jury wants the exact long "
    "form, give that phrase and add: “the report defines the mechanism, not a new standard.”"
))
story.append(ask_box(
    "Is this the same project you presented before?",
    "The approved title and scope are unchanged. What changed is the **evidence**: we now have a reproducible "
    "pipeline and preliminary results, and the design has been refined into a testable hybrid with a matched "
    "plain-fusion control. Do not describe an old review date as today's review."
))
story.append(do_box(
    "Point at the bottom of the slide and say: “The next slide explains the problem this title is addressing.” "
    "Then move on. Do not spend more than 40 seconds on the title slide."
))

# ---------------------------------------------------------------------------
# SLIDE 2
# ---------------------------------------------------------------------------
story.append(CondPageBreak(240))
story.append(slide_header(2, "Problem Statement",
                          "Three limitations explain why single-login detection is not enough."))
story.append(H3("What this slide says"))
story.append(P(
    "Suspicious activity can emerge **across hosts and over time**. The objective is to detect suspicious "
    "authentication events, connect them into **time-respecting multi-hop paths**, and evaluate **generalisation to "
    "held-out attack techniques**. The three limitations are: **fragmented evidence**, **changing behaviour**, and "
    "**too many alerts**. These are not three separate projects; they are three reasons the same representation must "
    "be temporal, relational, and evidence-oriented."
))
story.append(say_box(
    "“A single login can look completely ordinary. What reveals lateral movement is the ordered sequence: host A "
    "authenticates to B, B to C, and C to D, with each step plausible on its own. Static signatures miss that "
    "because the graph changes, and alert-only systems drown the analyst. So we need a model that reads the past "
    "state of the network, ranks the events that look wrong in context, and then shows the analyst the connected "
    "evidence behind the alert.”"
))
story.append(data_table(
    ["Limitation", "What it means in practice", "Design response"],
    [
        ["Fragmented evidence", "Each log row looks normal; the path is the signal.", "Temporal graph + path reconstruction."],
        ["Changing behaviour", "New hosts, new roles, new access patterns.", "Memory and time-aware features, not fixed rules."],
        ["Too many alerts", "Rare attacks need ranking and controlled volume.", "AP-first evaluation + alert budgets."],
    ],
    [92, 235, CONTENT_W - 327],
))
story.append(key_box(
    "The problem is not “classify one login.” The problem is **rank events in context, preserve time order, and "
    "produce evidence a human can inspect** — then test whether that ranking survives attack techniques the model "
    "has not seen.",
    title="The one-sentence problem"
))
story.append(H3("Likely jury questions"))
story.append(ask_box(
    "Why can't a SIEM rule or a threshold solve this?",
    "Rules can encode known patterns, but they do not naturally represent **who connected to whom, in what order, "
    "and how recently**. A rule also produces a fixed alert volume. We are testing a ranking model that can use "
    "structural and temporal context, and we evaluate it at controlled alert budgets so the comparison is about "
    "useful ranking, not about how many alerts a system is allowed to fire."
))
story.append(ask_box(
    "Is a suspicious login proof that a host is compromised?",
    "No. A low-probability authentication is **evidence for investigation**, not proof. That is why the output is a "
    "ranked event plus supporting evidence and a candidate path, not an automatic block. The report is explicit "
    "about this distinction."
))
story.append(ask_box(
    "What is a time-respecting path?",
    "A sequence of observed edges where each step happens **after** the previous one and within an allowed time "
    "gap, and the destination of one step becomes the source of the next. It is a hypothesis about how an attacker "
    "could have moved, reconstructed from alerts; it is not a claim that every edge in the path is confirmed "
    "malicious."
))
story.append(warn_box(
    "“Our system detects attacks with 99% accuracy.” The benchmark is extremely imbalanced; accuracy is meaningless. "
    "Say **average precision**, **recall at a fixed alert budget**, and **false alerts per million**."
))

# ---------------------------------------------------------------------------
# SLIDE 3
# ---------------------------------------------------------------------------
story.append(CondPageBreak(240))
story.append(slide_header(3, "Abstract and Objectives",
                          "Graph context, sequential behaviour, and selective risk — with the claim boundary visible."))
story.append(H3("What this slide says"))
story.append(P(
    "The project summary has five parts: represent hosts as nodes and authentications as directed time-stamped "
    "edges; combine a temporal graph expert with a separate GRU sequence expert through a learned STAR fusion head; "
    "propagate decaying risk only when both experts provide strong evidence; score an entire timestamp before "
    "updating state; and reconstruct suspected multi-stage paths with supporting evidence. The last line is the most "
    "important: **the hybrid is proposed work; its performance remains to be measured.**"
))
story.append(say_box(
    "“There are four objectives. First, rank authentication events by anomaly score. Second, reconstruct "
    "time-respecting multi-hop paths from the alerts. Third, expose the events and scores behind each alert so an "
    "analyst can inspect them. Fourth, evaluate generalisation to held-out attack techniques, separately from "
    "real-network event ranking. The hybrid that combines the graph and sequence experts is the proposed Phase-II "
    "method. Phase I gives us the pipeline and the baselines needed to test it honestly.”"
))
story.append(data_table(
    ["Objective", "What success looks like", "Where it is evidenced"],
    [
        ["1. Event ranking", "High AP and useful recall at a fixed alert budget.", "LANL event-level comparison."],
        ["2. Multi-hop reconstruction", "Directed, time-respecting alert paths.", "Path builder + dashboard; synthetic path truth."],
        ["3. Understandable evidence", "Every alert exposes its supporting events and scores.", "Evidence view / replay API."],
        ["4. Held-out-technique generalisation", "Ranking survives techniques absent from training.", "AuthChain synthetic held-out matrix."],
    ],
    [108, 246, CONTENT_W - 354],
))
story.append(space(4))
story.append(key_box(
    "The claim boundary is part of the design. **LANL** gives real event-level evidence but no complete path truth. "
    "**AuthChain** gives controlled path and technique truth but is synthetic. The report never merges the two.",
    title="Why the wording is careful"
))
story.append(H3("Likely jury questions"))
story.append(ask_box(
    "Is the hybrid implemented, or is it only a proposal?",
    "The report presents it as **proposed Phase-II work** because the full measured comparison is not complete. A "
    "prototype exists in the repository and can be inspected, but we do not claim a performance win. The first small "
    "synthetic background was inconclusive, which is exactly why the report keeps the claim open."
))
story.append(ask_box(
    "Which objective is the most important?",
    "Event ranking, because it is the primary quantitative claim. Path reconstruction and evidence are the "
    "operational value; held-out-technique evaluation is the generalisation claim. The project is designed so that "
    "a weak result in one does not silently inflate another."
))
story.append(warn_box(
    "“Phase I proves the hybrid works.” It does not. The correct sentence is: “Phase I builds the testbed and the "
    "baselines; Phase II measures the hybrid against a matched control.”"
))

# ---------------------------------------------------------------------------
# SLIDE 4
# ---------------------------------------------------------------------------
story.append(CondPageBreak(240))
story.append(slide_header(4, "Literature Findings and Research Gap",
                          "What is already known, what is missing, and how each gap maps to a design choice."))
story.append(H3("What this slide says"))
story.append(P(
    "The literature review is organised as **five gaps**, each with a response. Static graph structure and event "
    "order capture different information (GraphSAGE, TGAT, TGN). A strong sequence model can complement graph "
    "memory (preliminary AuthChain evidence). Novel activity is not automatically malicious (security graph work "
    "requires careful false-alert evaluation). Unseen hosts and unseen techniques are different tests (Jbeil, CAW, "
    "UGEA-LMD). Evaluation choices can change rankings (TGB, DyGLib). The gap is not “nobody used a graph.” The gap "
    "is a **controlled test of selective, agreement-gated fusion under a common causal protocol**."
))
story.append(say_box(
    "“The literature gives us strong components but not the combination we need to test. Temporal graph networks "
    "give us memory and time; GraphSAGE gives us structural context; sequence models give us per-host behaviour; "
    "and the security papers tell us that novel activity is not automatically malicious. What is missing is a fair "
    "comparison of these representations under one chronological protocol, and a test of whether selective risk "
    "adds anything over simply averaging the same experts. That is the gap we are addressing.”"
))
story.append(data_table(
    ["Gap in the literature", "Our response"],
    [
        ["Static structure and event order carry different information.", "Compare static, sequential, and temporal models under one protocol."],
        ["A sequence model may complement graph memory.", "Same frozen graph + GRU experts for plain fusion and the STAR head."],
        ["Novelty is not the same as maliciousness.", "Seed risk only from expert agreement; evaluate false alerts."],
        ["Unseen hosts and unseen techniques are different tests.", "Separate LANL event ranking from held-out synthetic techniques."],
        ["Evaluation choices can change model rankings.", "Freeze splits, tune on validation only, five seeds, paired uncertainty."],
    ],
    [235, CONTENT_W - 235],
))
story.append(space(4))
story.append(key_box(
    "The literature motivates the hypothesis; it does **not** establish that this exact hybrid will win. That is why "
    "the project has a matched control and pre-specified ablations. A negative result is still a result.",
    title="The honest reading of the literature"
))
story.append(H3("Likely jury questions"))
story.append(ask_box(
    "How is this different from existing graph-based lateral-movement work?",
    "Those papers establish that graph structure and temporal context matter. We do not claim to invent graph-based "
    "lateral-movement detection. Our contribution is the **specific selective-fusion mechanism**, the **matched "
    "plain-fusion control**, the **causal scoring protocol**, and the **separation of real event ranking from "
    "synthetic path/technique generalisation**."
))
story.append(ask_box(
    "Why cite TGB and DyGLib?",
    "They show that temporal-graph evaluation is sensitive to protocol choices such as splits, negative sampling, "
    "and tuning. We use them to justify freezing the protocol and reporting uncertainty instead of comparing "
    "numbers from different setups."
))
story.append(ask_box(
    "What is the single biggest research gap?",
    "There is no controlled evidence that a risk-aware learned gate beats **plain averaging of the same frozen "
    "experts** on this task. Without that control, a gain could simply come from the experts or from extra "
    "tuning. That is the gap the Phase-II experiment closes."
))
story.append(P("Transition: “That gap leads directly to the five-step approach on the next slide.”", "body_small"))

# ---------------------------------------------------------------------------
# SLIDE 5
# ---------------------------------------------------------------------------
story.append(CondPageBreak(240))
story.append(slide_header(5, "Proposed Approach",
                          "Five steps, one causal rule, and one formula that the jury will remember."))
story.append(H3("What this slide says"))
story.append(P(
    "The proposed pipeline has five steps: **prepare events**, **train experts**, **estimate risk**, **learn "
    "fusion**, and **evaluate and explain**. The causal processing rule is the spine: read past state, score all "
    "events at timestamp t, commit updates together, advance to t+1. The proposed score is a convex combination: "
    "**gate × graph score + (1 − gate) × sequence score**. Risk influences the gate; it does **not** automatically "
    "raise an event score."
))
story.append(say_box(
    "“The approach is deliberately sequenced. First we build past-only features. Then we train the two experts on "
    "a self-supervised link objective and freeze them. Then we estimate risk from agreement between those frozen "
    "experts. Then we learn the gate that decides how much to trust each expert for each event. Finally we evaluate "
    "ranking, alert behaviour, and the reconstructed paths. The formula on the slide is a convex combination, so the "
    "final score is always between the two expert scores. The gate can shift trust; it cannot invent evidence.”"
))
story.extend(code_box(
    "gate   = sigmoid( MLP([pG, pS, role, path, risk]) )\n"
    "score  = gate * pG + (1 - gate) * pS\n"
    "\n"
    "risk is an input to the gate, not an additive bonus to score",
    "The proposed fusion in three lines. pG = graph expert anomaly score, pS = sequence expert anomaly score."
))
story.append(key_box(
    "The experts are frozen **before** the gate is trained. This is what makes the control exact: the control can "
    "average the identical checkpoints. Any difference is attributable to the fusion and risk mechanism, not to a "
    "stronger expert.",
    title="The fair-comparison guarantee"
))
story.extend(img(ROOT / "docs" / "architecture_figs" / "fig05_invariant.png",
                 "Figure 5. The causal invariant. Every event at timestamp t is scored against the same past state; "
                 "memory and risk updates are committed only after the whole batch is scored.",
                 max_h=215))
story.append(H3("Likely jury questions"))
story.append(ask_box(
    "Why freeze the experts? Why not train everything end-to-end?",
    "End-to-end training would make the comparison uninterpretable: the proposed model could win because its "
    "experts became stronger, not because of the gate. Freezing gives us a **matched control** with identical "
    "expert weights. It also prevents the gate from increasing its own future risk input by increasing its current "
    "output."
))
story.append(ask_box(
    "Does risk directly increase the anomaly score?",
    "No. Risk is an **input to the gate**, and the gate output is a convex weight. That is a deliberate design "
    "choice: risk can change which expert is trusted, but it cannot manufacture a high score on its own. The report "
    "states this explicitly."
))
story.append(ask_box(
    "How is risk seeded?",
    "Only when **both** frozen experts exceed their 95th-percentile training references. The joint excess is mapped "
    "linearly into a bounded seed in [0, 1]. It decays with a 1,800-second time constant and propagates along "
    "observed edges with a 0.8 factor. No labels are used to seed risk."
))
story.append(warn_box(
    "“The risk score tells us the host is compromised.” It does not. Risk is a bounded, decaying **investigation "
    "priority** derived from agreement; it is not a compromise verdict."
))

# ---------------------------------------------------------------------------
# SLIDE 6
# ---------------------------------------------------------------------------
story.append(CondPageBreak(240))
story.append(slide_header(6, "System Architecture",
                          "Nine stages from event stream to evidence view, with state updates last."))
story.append(H3("What this slide says"))
story.append(P(
    "The architecture is a left-to-right pipeline: event stream → parse and audit → causal features → frozen experts "
    "→ STAR fusion → alert selection → path builder → evidence view → state update. The bottom line is the invariant: "
    "**at every timestamp, read history, score events, then update state.** Completed network flows are a Phase-II "
    "input; they are not in the Phase-I results."
))
story.append(say_box(
    "“The pipeline is intentionally boring and auditable. We parse and validate the logs first, because identity and "
    "label errors poison everything downstream. Features are past-only. The two experts read the same event stream "
    "but keep different state. The fusion head produces one score. The threshold is the one chosen on validation "
    "scores. The path builder joins observed alerts under an explicit time gap, and the evidence view replays the "
    "scores and the path. State updates happen last, so no event can see another event at the same timestamp.”"
))
story.extend(img(ROOT / "docs" / "architecture_figs" / "fig01_pipeline.png",
                 "Figure 6. End-to-end architecture. The same consumed event stream feeds both experts and the "
                 "evidence application; the alert threshold is selected on validation data only.",
                 max_h=270))
story.append(data_table(
    ["Stage", "Input", "Output", "Failure it prevents"],
    [
        ["Parse / audit", "Raw authentication logs", "Validated events, identities, labels", "Schema and identity corruption."],
        ["Causal features", "Validated events", "Past-only counts, recency, roles", "Future leakage."],
        ["Frozen experts", "Features + event stream", "pG and pS per event", "Unfair expert tuning."],
        ["STAR fusion", "pG, pS, roles, paths, prior risk", "Final anomaly score", "Blind averaging."],
        ["Alert selection", "Validation-chosen threshold", "Alert / no alert", "Test-set threshold tuning."],
        ["Path builder", "Observed directed alerts", "Candidate multi-stage paths", "Disconnected alert lists."],
        ["Evidence view", "Scores, events, paths", "Replay for the analyst", "Uninspectable alerts."],
        ["State update", "Scored timestamp", "Committed memory + risk", "Same-timestamp leakage."],
    ],
    [78, 130, 128, CONTENT_W - 336],
    size=7.2,
))
story.append(H3("Likely jury questions"))
story.append(ask_box(
    "Where do completed flows enter, and are they already used?",
    "Completed flows are a **Phase-II addition**. They must end strictly before the authentication timestamp to be "
    "causal. Phase I does not claim flow-context results; the report separates that planned experiment from the "
    "current evidence."
))
story.append(ask_box(
    "How do you prove there is no future leakage?",
    "Three mechanisms: the feature calculator transforms a batch and only then observes it; every model implements "
    "**score_before_observe** and **observe** as separate operations; and the evaluator verifies a checkpoint "
    "fingerprint and replays the test set chronologically. Equal timestamps are scored atomically, so no event at "
    "time t sees another event at time t."
))
story.append(ask_box(
    "What does the system actually output?",
    "A ranked list of events with scores, a thresholded alert set, and reconstructed directed paths whose edges are "
    "observed alerts within the allowed gap. The dashboard shows the event, the score, the expert contributions, and "
    "the path evidence."
))
story.append(warn_box(
    "“The flow features improve detection.” Not in Phase I. Say: “Completed-flow context is a Phase-II experiment, "
    "with a no-flow control.”"
))

# ---------------------------------------------------------------------------
# SLIDE 7
# ---------------------------------------------------------------------------
story.append(CondPageBreak(240))
story.append(slide_header(7, "STAR-TGN Hybrid Architecture",
                          "Two experts, one gate, one bounded risk state, and a matched averaging control."))
story.append(H3("What this slide says"))
story.append(P(
    "The graph expert (temporal memory and attention) produces **pG**. The sequence expert (per-source GRU state) "
    "produces **pS**. The STAR head sees both scores plus host roles, past paths, and risk **before time t**, and "
    "learns the graph weight **a**. The final anomaly score is **a × pG + (1 − a) × pS**. After scoring time t, both "
    "frozen scores are used to seed risk only if they jointly exceed training percentiles; risk decays and "
    "selectively propagates; all updates commit together. The control averages the same frozen experts."
))
story.append(say_box(
    "“The graph expert sees relationships and temporal neighbourhoods. The GRU expert sees the recent sequence from "
    "one source host. Their errors can be different, which is the reason to combine them. But the combination is only "
    "credible if it beats a fair combination, so the control is a fixed 0.5 average of the exact same checkpoints. "
    "The gate is a small learned function of the two scores and the past context. Risk is computed after the "
    "timestamp is scored, so it can only affect later timestamps.”"
))
story.append(data_table(
    ["Component", "Input at time t", "Output", "Updated when?"],
    [
        ["Graph expert", "Event plus temporal neighbourhood and node memory", "pG (graph anomaly score)", "After the whole timestamp is scored."],
        ["Sequence expert", "Recent events from the same source host", "pS (sequence anomaly score)", "After the whole timestamp is scored."],
        ["STAR gate", "pG, pS, host roles, past paths, risk before t", "a in (0,1)", "Learned offline; frozen during test replay."],
        ["Risk state", "Frozen pG and pS, observed edges, time gaps", "Bounded risk carried to later events", "After the whole timestamp is scored."],
        ["Path builder", "Observed alert edges", "Directed candidate paths", "Offline / replay, not a score input."],
    ],
    [88, 208, 140, CONTENT_W - 436],
))
story.append(space(4))
story.append(key_box(
    "Why a separate GRU if TGN already has memory? TGN memory is a **per-node message memory** updated through graph "
    "interactions. The GRU is a **per-source sequence encoder** over that host's event history. They are different "
    "inductive biases, not duplicate copies of the same model.",
    title="The question that separates understanding from memorisation"
))
story.append(H3("Likely jury questions"))
story.append(ask_box(
    "How is the gate trained if the experts are frozen?",
    "The frozen experts produce scores and fusion inputs once; the gate is trained on that cached representation with "
    "a self-supervised link-corruption objective. Validation labels select the best epoch only. The gate never "
    "updates the experts, and risk is not seeded from labels."
))
story.append(ask_box(
    "What exactly is the matched control?",
    "The same two expert checkpoints, the same features, the same threshold protocol, and the same test stream, with "
    "the learned gate replaced by a fixed 0.5 average. That isolates the contribution of the gate and risk."
))
story.append(ask_box(
    "Could the gate just learn to ignore risk?",
    "Yes, and that is a valid outcome. If the gate ignores risk, the ablation will show no gain, and we report that. "
    "The experiment is designed to detect a null result, not to force a positive one."
))
story.append(warn_box(
    "“The hybrid combines the best of both models.” Do not say “best.” Say: “It tests whether a learned, "
    "risk-conditioned combination beats a fixed average of the same experts.”"
))

# ---------------------------------------------------------------------------
# SLIDE 8
# ---------------------------------------------------------------------------
story.append(CondPageBreak(240))
story.append(slide_header(8, "Modules and Phase-I Progress",
                          "What is built, what is measured, and what is deliberately left for Phase II."))
story.append(H3("What this slide says"))
story.append(P(
    "The project already has substantial engineering: authentication parsing, label reconciliation, chronological "
    "splits, causal features, and dataset manifests; GRU, GraphSAGE, TGN, attention TGN, legacy STAR variants, and "
    "anomaly baselines; saved predictions, checkpoints, validation thresholds, seed summaries, and regenerable "
    "tables; and a prototype path builder, FastAPI endpoints, and a Next.js replay interface. The preliminary "
    "AuthChain numbers are **TGN 0.3635, GRU 0.3625, plain fusion 0.3934**. The proposed hybrid is the Phase-II "
    "addition."
))
story.append(say_box(
    "“Phase I is not a slideware prototype. The data pipeline, the causal features, the five model families, the "
    "three TGN ablations, the saved run artifacts, and the replay application all exist and are tested. The numbers "
    "on this slide are preliminary synthetic AuthChain results: TGN and GRU are close, and raw mean fusion is a "
    "little higher. That is a hypothesis-generating signal, not proof that the proposed gate will win. The hybrid, "
    "selective risk, completed-flow features, and the full mechanism ablations are the Phase-II additions.”"
))
story.append(data_table(
    ["Module", "Phase-I status", "What is still missing"],
    [
        ["Data and causality", "Implemented: parsing, label reconciliation, chronological splits, causal features, manifests.", "Completed-flow context and missing-data handling."],
        ["Comparison models", "Implemented: GRU, GraphSAGE, TGN, attention TGN, legacy STAR variants, anomaly baselines.", "The proposed STAR hybrid as a fully measured comparison."],
        ["Experiment artifacts", "Implemented: predictions, checkpoints, validation thresholds, seed summaries, regenerable tables.", "The final five-seed Phase-II matrix."],
        ["Paths and dashboard", "Implemented prototype: directed alert paths, FastAPI, Next.js replay.", "Flow-aware evidence and the final demo hardening."],
        ["Preliminary evidence", "AuthChain 5-seed: TGN 0.3635, GRU 0.3625, raw fusion 0.3934.", "Measured hybrid vs matched plain fusion."],
    ],
    [92, 258, CONTENT_W - 350],
))
story.append(space(4))
story.extend(img(ROOT / "docs" / "architecture_figs" / "fig11_authchain.png",
                 "Figure 7. AuthChain provides controlled multi-hop scenarios and technique labels. It is synthetic; "
                 "its numbers are reported separately from LANL.",
                 max_h=190))
story.append(H3("Likely jury questions"))
story.append(ask_box(
    "The fusion is higher than TGN. Doesn't that already prove the idea?",
    "No. That is **raw mean fusion** in a preliminary synthetic comparison, not the proposed selective gate, and it "
    "is not the matched Phase-II experiment. It motivates the hypothesis; it does not test it. The report says this "
    "explicitly."
))
story.append(ask_box(
    "Is the hybrid code actually present?",
    "A prototype exists in the repository, including the frozen-expert trainer and the fusion/risk state. The report "
    "still treats the hybrid as proposed because the complete measured comparison is Phase II. If asked for evidence, "
    "show the code and the dashboard, but do not present a preliminary number as the final result."
))
story.append(ask_box(
    "Why are the legacy STAR numbers lower?",
    "The legacy STAR-TGN risk mechanism underperformed: AuthChain mean AP 0.2789 for STAR-TGN and 0.2878 for STAR "
    "v2, against 0.3635 for TGN. That negative result is useful: it motivated the redesign to agreement-gated risk "
    "and a frozen-expert control. We report it rather than hide it."
))
story.append(warn_box(
    "“The system is finished.” It is a working Phase-I prototype with a Phase-II experiment plan. Say what is built, "
    "what is measured, and what is proposed — in that order."
))

# ---------------------------------------------------------------------------
# SLIDE 9
# ---------------------------------------------------------------------------
story.append(CondPageBreak(240))
story.append(slide_header(9, "Datasets, Tools, and Evaluation",
                          "Real event-level evidence and controlled path-level evidence are reported separately."))
story.append(H3("What this slide says"))
story.append(P(
    "There are two evidence streams. **LANL** provides real authentication events plus red-team labels; completed "
    "flows are a Phase-II input. **AuthChain** is a synthetic multi-hop benchmark with four held-out techniques and "
    "complete path truth. The protocol is chronological train/validation/test; **average precision is primary**; "
    "recall and F1 are reported at a fixed alert target; false alerts and detection delay are secondary; five seeds "
    "and paired uncertainty are used; ablations compare against matched plain fusion. The tools are Python, PyTorch, "
    "PyTorch Geometric, Polars/Parquet, FastAPI, and Next.js, with cloud GPU sessions and a **USD 100 total credit "
    "limit**."
))
story.append(say_box(
    "“We keep the two datasets separate on purpose. LANL tells us whether the event ranking works on real "
    "authentication data, but it does not give us complete multi-hop path truth. AuthChain gives us controlled paths "
    "and held-out techniques, but it is synthetic. So we report LANL event metrics and AuthChain path/technique "
    "metrics separately, and we never turn a synthetic gain into a real-network claim. The primary metric is average "
    "precision; alert-budget metrics are always reported with the budget attached.”"
))
story.append(data_table(
    ["Dataset", "What it gives", "What it cannot give", "How it is used"],
    [
        ["LANL", "Real authentication events, red-team labels, host identities, timestamps.", "No complete multi-hop path truth; incomplete labels.", "Event-level ranking, ablations, alert budgets."],
        ["LANL flows (Phase II)", "Protocol, packets, bytes, duration for completed flows.", "Must be strictly past at the authentication time.", "Planned causal flow-context experiment with a no-flow control."],
        ["AuthChain", "Synthetic multi-hop scenarios, four held-out techniques, path truth.", "Synthetic; not a deployment result.", "Controlled technique and path generalisation."],
    ],
    [78, 170, 160, CONTENT_W - 408],
))
story.append(space(4))
story.extend(img(ROOT / "docs" / "architecture_figs" / "fig08_protocol.png",
                 "Figure 8. The evaluation protocol: fit on train, choose the threshold on validation, replay test "
                 "chronologically, and keep the checkpoint fingerprint with the run.",
                 max_h=225))
story.append(key_box(
    "The benchmark is not just “which model has the highest AP.” It is **whether the ranking is useful at a "
    "controlled alert volume, whether it survives seeds, and whether the gain survives ablation**. A model that wins "
    "AP but cannot be reproduced is not a result.",
    title="What the evaluation is really testing"
))
story.append(H3("Likely jury questions"))
story.append(ask_box(
    "Why is average precision the primary metric?",
    "Because positives are extremely rare and the task is ranking. Accuracy is dominated by the majority class, and "
    "a single fixed threshold hides the precision–recall trade-off. AP summarises the whole ranking. We still report "
    "precision, recall, F1, and false alerts at fixed budgets because an analyst needs an operating point."
))
story.append(ask_box(
    "Why only 700 labelled events? Is that enough?",
    "It is the matched label set in the selected LANL benchmark, and it is small. That is exactly why we report "
    "confidence intervals, five seeds, and paired comparisons rather than a single point estimate. It is also why "
    "we do not over-claim small differences. The synthetic benchmark provides a larger controlled complement, but it "
    "is reported separately."
))
story.append(ask_box(
    "What is the detection delay, and do you have a real-time number?",
    "Detection delay measures the gap between an attack event and the first alert that covers it, in the dataset's "
    "relative time. Many current runs have **zero observed labelled attack events** in the alert set at strict "
    "budgets, so the delay is not estimable for those runs. We do not claim a validated real-time latency. Phase II "
    "will report streaming p50/p95 scoring latency and end-to-end alert latency."
))
story.append(warn_box(
    "“We process events in real time.” The current evidence is **offline replay**; runtime is measured for the whole "
    "test replay, not per-event streaming latency. Say: “Phase I is offline and reproducible; Phase II adds "
    "streaming latency measurement.”"
))

# ---------------------------------------------------------------------------
# SLIDE 10
# ---------------------------------------------------------------------------
story.append(CondPageBreak(240))
story.append(slide_header(10, "Phase-II Implementation Milestones",
                          "Six ordered milestones, with the AWS budget and the stop conditions visible."))
story.append(H3("What this slide says"))
story.append(P(
    "Phase I completed literature/problem definition and the prototype/baseline analysis. Phase II has six "
    "milestones: **audit and cloud setup**, **STAR hybrid**, **flow integration**, **comparisons and ablations**, "
    "**evidence and verification**, and **paper and final demo**. The milestones are ordered so that a failure early "
    "does not waste the whole budget. The AWS plan is USD 70 for compute, USD 10 for storage/transfer, and USD 20 "
    "reserve; no laptop model training; every job must be checkpointed and resumable."
))
story.append(say_box(
    "“Phase II is sequenced by risk. First we freeze the protocol and verify labels and quotas, because a data "
    "mistake invalidates every later result. Then we train and freeze the experts and implement selective risk and "
    "the gate. Then we add flow context with a no-flow control. Only then do we run the five-seed comparisons and "
    "ablations. The last two milestones are verification and writing. The budget is small, so jobs are checkpointed "
    "and terminate at the runtime or cost allowance rather than running until they fail.”"
))
story.extend(img(ROOT / "demo" / "guide_phase_plan.png",
                 "Figure 9. The Phase-II sequence. The ordering is deliberate: protocol and cloud first, then the "
                 "hybrid, then flow context, then the full comparison, then evidence and writing.",
                 max_h=250))
story.append(data_table(
    ["Milestone", "Deliverable", "Exit condition"],
    [
        ["1. Audit and cloud setup", "Frozen protocol, verified labels/quotas, resumable jobs.", "A dry run reproduces the saved manifest."],
        ["2. STAR hybrid", "Frozen graph + GRU experts, selective risk, learned gate.", "Unit tests + a small end-to-end run."],
        ["3. Flow integration", "Causal flow windows, missing-data handling, no-flow control.", "Flow features are strictly past-only."],
        ["4. Comparisons and ablations", "Five-seed matrix, matched plain fusion, mechanism ablations.", "All seeds complete or the stop condition is recorded."],
        ["5. Evidence and verification", "Regenerated metrics, failure cases, dashboard replay tests.", "Numbers reproduce from saved predictions."],
        ["6. Paper and final demo", "Measured findings, reproducibility files, rehearsed demo.", "Claims match the measured evidence."],
    ],
    [104, 246, CONTENT_W - 350],
))
story.append(space(3))
story.append(callout(
    "Budget rule",
    "**USD 70 compute + USD 10 storage/transfer + USD 20 reserve = USD 100.** No laptop model training. A job that "
    "reaches the runtime or cost limit must save a checkpoint and stop cleanly. A partial matrix is reported as "
    "partial, not silently completed.",
    bg="#fffbeb", border="#d97706", icon="!",
))
story.append(H3("Likely jury questions"))
story.append(ask_box(
    "What if Phase II does not finish the full matrix?",
    "Then we report the runs that completed, with the stop reason and the missing cells stated explicitly. The "
    "project is designed so that a partial result is still honest: saved predictions, thresholds, seeds, and "
    "checkpoints are immutable artifacts. We do not fill gaps with estimates."
))
story.append(ask_box(
    "Why AWS and not the college GPU?",
    "The available local hardware is not sufficient for the full five-seed matrix, and cloud jobs can be "
    "checkpointed and resumed. The USD 100 limit is a hard constraint, so the experiment is scoped to the paper-scale "
    "subset and stops at the allowance."
))
story.append(ask_box(
    "What is the go/no-go criterion for the hybrid?",
    "The primary test is whether the learned gate improves AP over the **matched plain-fusion control** with paired "
    "uncertainty, and whether the mechanism ablations move in the expected direction. If it does not, the paper "
    "reports a negative result. The legacy STAR result already shows we are willing to report one."
))

# ---------------------------------------------------------------------------
# SLIDE 11
# ---------------------------------------------------------------------------
story.append(CondPageBreak(240))
story.append(slide_header(11, "Conclusion",
                          "Close on the hypothesis, the evidence boundary, and the fair comparison."))
story.append(H3("What this slide says"))
story.append(P(
    "The project investigates whether selective risk propagation can help a temporal graph and a sequence model "
    "work better together. STAR-TGN Hybrid will be evaluated against the same experts with ordinary averaging, so "
    "any gain can be traced to the proposed mechanism. The four boxes are: **problem**, **proposed method**, "
    "**evidence**, and **Phase II**. The final line is “Thank you.”"
))
story.append(say_box(
    "“To conclude: the problem is multi-stage lateral movement, where the signal is the ordered path rather than a "
    "single login. The proposed method is a frozen graph expert plus a frozen sequence expert, combined by a "
    "risk-aware gate, with causal state updates. The evidence so far is preliminary: synthetic results and LANL "
    "results stay separate, and the legacy risk mechanism underperformed. Phase II implements flow context, runs the "
    "complete controlled comparison, and reports the measured outcome, including a negative one if that is what the "
    "data show. Thank you.”"
))
story.append(data_table(
    ["", "Closing message"],
    [
        ["Problem", "Detect event anomalies and connect evidence into chronological, multi-stage paths."],
        ["Proposed method", "Graph + GRU experts, a risk-aware STAR fusion head, and causal state updates."],
        ["Evidence", "Legacy experiments motivate the design; synthetic and LANL results remain separate."],
        ["Phase II", "Flow context, complete controlled comparisons, and the measured outcome."],
    ],
    [90, CONTENT_W - 90],
))
story.append(space(4))
story.append(key_box(
    "The strongest closing sentence: “We are not claiming that temporal graph networks are new. We are testing "
    "whether a specific, bounded fusion-and-risk mechanism beats a matched plain-fusion control under a leakage-free "
    "protocol — and we will report the result either way.”",
    title="Leave the jury with the testable claim"
))
story.append(H3("Likely jury questions"))
story.append(ask_box(
    "What is the main contribution if the hybrid loses?",
    "The contribution is the **controlled evidence**: a reproducible pipeline, a leakage-free protocol, a matched "
    "plain-fusion comparison, and a mechanism ablation that tells the field whether selective risk helps. A "
    "well-controlled negative result is more useful than an uncontrolled positive one."
))
story.append(ask_box(
    "What is the one thing you want the jury to remember?",
    "The project is a **fair test**, not a sales pitch. The same frozen experts are used for the proposed gate and "
    "the plain-average control. That is the design choice that makes the claim credible."
))
story.append(P("Then stop. Do not add a new result in the conclusion; the deck is already complete.", "body_small"))
story.append(space(4))
story.append(H2("Rehearsal timing for a 10-minute slot"))
story.append(P(
    "These timings sum to 10:00 and assume no interruptions. If your slot is shorter, compress slides 3 and 4; "
    "never cut the causal invariant, the matched control, or the claim boundary."
))
story.append(data_table(
    ["Slide", "Time", "What must land"],
    [
        ["1", "0:20", "Phase I is the foundation; the hybrid is the Phase-II test."],
        ["2", "1:00", "The signal is the ordered path, not a single login."],
        ["3", "0:50", "Four objectives; the hybrid is proposed, not measured."],
        ["4", "1:00", "The gap is a controlled test of selective fusion, not another graph model."],
        ["5", "1:00", "Freeze the experts, then learn the gate."],
        ["6", "1:20", "Read history, score the batch, then update state."],
        ["7", "1:10", "Same experts, matched average, learned gate."],
        ["8", "1:00", "The pipeline is built; the final comparison is Phase II."],
        ["9", "1:10", "Two datasets, two evidence claims."],
        ["10", "0:40", "Protocol first, then hybrid, then matrix."],
        ["11", "0:30", "A fair test, reported either way."],
        ["Total", "10:00", "Finish on the testable claim and stop."],
    ],
    [40, 48, CONTENT_W - 88],
    size=7.2,
))
story.append(space(4))
story.append(do_box(
    "If you are running long: cut slides 3 and 4 to one sentence each. Never cut the invariant, the matched "
    "control, or the claim boundary — those are the three things that make the project defensible.",
    title="If the chair gives you the five-minute warning"
))

# ===========================================================================
# PART 3 — RESULTS
# ===========================================================================
story.append(PageBreak())
story.append(section_banner("03", "Results, without spin",
                            "What was measured, on which data, at which budget, and what the numbers do and do not mean."))
story.append(space(10))
story.append(H1("3.1  How to read the results"))
story.append(P(
    "There are three result packages in this repository, and they must never be merged into one leaderboard. "
    "**The report's saved 5-seed matrix** is the authority for the review. **The latest regenerated 3-seed package** "
    "is a reproducibility check on a different subset and protocol. **The AuthChain synthetic matrix** is a "
    "controlled technique-generalisation benchmark, not a real-network result. The numbers below are labelled by "
    "package on every table."
))
story.append(warn_box(
    "If the jury notices that two tables disagree, the correct answer is: “Different subset, protocol, and seed "
    "count. The comparison is only valid within one source. The report table is the authority.” Do not try to "
    "reconcile them into one number.",
    title="The most likely numbers challenge"
))
story.append(data_table(
    ["Package", "What it contains", "Role in the review"],
    [
        ["Report / saved 5-seed matrix", "LANL five-seed means and CIs; AuthChain five-seed, four-technique matrix.", "Authoritative for the presentation."],
        ["Latest regenerated 3-seed package", "A fresh end-to-end run on the selected subset, dataset hash e947b9bf…", "Reproducibility check; not directly comparable."],
        ["AuthChain synthetic", "Controlled multi-hop paths and four held-out techniques.", "Separate generalisation evidence."],
        ["Dashboard demo", "Simulated events and scores for the product concept.", "Illustration only; not a measured result."],
    ],
    [118, 250, CONTENT_W - 368],
))

# ---------------------------------------------------------------------------
story.append(CondPageBreak(280))
story.append(H1("3.2  AuthChain: the synthetic, held-out-technique matrix"))
story.append(P(
    "AuthChain is the controlled benchmark: multi-hop scenarios with four held-out techniques and complete path "
    "truth. The table reports **mean average precision over five seeds and 20 runs** (five seeds × four techniques). "
    "The confidence intervals are bootstrap intervals. This is the result that motivated the hybrid, and it is also "
    "the result that shows why a fair control is needed."
))
story.append(data_table(
    ["Model", "Mean AP", "95% CI", "Mean recall", "Mean F1"],
    [
        ["TGN", "0.3635", "[0.3314, 0.3943]", "0.0333", "0.1400"],
        ["GRU", "0.3625", "[0.3496, 0.3752]", "0.0483", "0.1900"],
        ["XGBoost (scenario)", "0.3023", "[0.2429, 0.3611]", "0.0500", "0.1411"],
        ["STAR-TGN v2, no risk gate", "0.2933", "[0.2835, 0.3033]", "0.0367", "0.1096"],
        ["STAR-TGN v2", "0.2878", "[0.2770, 0.2989]", "0.0233", "0.0891"],
        ["STAR-TGN v2, no GRL", "0.2845", "[0.2739, 0.2950]", "0.0233", "0.1122"],
        ["STAR-TGN (legacy)", "0.2789", "[0.2703, 0.2880]", "0.0250", "0.1013"],
        ["Pair rarity", "0.2044", "[0.2034, 0.2054]", "0.0000", "0.0000"],
        ["Isolation Forest", "0.1516", "[0.1449, 0.1583]", "0.0100", "0.0669"],
        ["GraphSAGE", "0.1473", "[0.1429, 0.1523]", "0.0517", "0.0419"],
    ],
    [132, 68, 108, 66, CONTENT_W - 374],
    body_align="center",
))
story.append(P("Source: results_final_matrix/scenario/scenario_table_5seed.csv. n = 20 runs per model. Preliminary "
               "synthetic evidence; not a real-network deployment result.", "caption_left"))
story.append(space(4))
story.extend(img(ROOT / "demo" / "guide_authchain_results.png",
                 "Figure 10. AuthChain five-seed mean AP. TGN and GRU are close; the legacy STAR variants are lower. "
                 "The dashed line is the exploratory raw mean fusion, not the proposed gate. Synthetic evidence only.",
                 max_h=255))
story.append(key_box(
    "What this table actually says: TGN and GRU are **statistically close** on AuthChain. Raw mean fusion of the two "
    "is higher (0.3934), but that is an exploratory combination, not the proposed gate. The legacy STAR risk "
    "mechanism is **worse** than base TGN. This is why the project does not claim that “more graph complexity wins” "
    "and why Phase II uses a matched control.",
    title="The honest reading"
))
story.append(H3("Likely jury questions"))
story.append(ask_box(
    "If TGN and GRU are basically tied, why combine them?",
    "Because they make **different errors**. The exploratory raw fusion is higher than either one, which is a "
    "hypothesis that the two representations are complementary. But a raw average is not a controlled test of the "
    "gate, so Phase II compares the learned gate against that exact average."
))
story.append(ask_box(
    "Why are the legacy STAR numbers lower than TGN?",
    "That is the negative result that motivated the redesign. The legacy risk propagation and technique masking did "
    "not improve ranking on this matrix. We report it instead of hiding it, and the proposed hybrid replaces the "
    "mechanism with agreement-gated, bounded risk and a frozen-expert control."
))
story.append(ask_box(
    "Does 0.39 mean the system is good?",
    "It means the ranking is better than the alternatives on this synthetic matrix, not that it is deployment-ready. "
    "The absolute AP is modest, the data are synthetic, and the alerts still need analyst review. Never translate AP "
    "into an operational accuracy claim."
))

# ---------------------------------------------------------------------------
story.append(PageBreak())
story.append(H1("3.3  LANL: the real event-level matrix (5 seeds)"))
story.append(P(
    "LANL is the real authentication data. The report's saved five-seed matrix is the authoritative comparison. "
    "**GRU is the strongest primary baseline** at mean AP 0.1458; TGN is 0.1009 with a very wide interval. GraphSAGE, "
    "Isolation Forest, and Pair Rarity are lower. The legacy STAR-TGN is 0.0543, below both primary models. The "
    "proposed hybrid is not in this table because it is the Phase-II measurement."
))
story.append(data_table(
    ["Model", "Mean AP", "95% CI", "Recall @ 1,000", "F1 @ 1,000"],
    [
        ["GRU", "0.1458", "[0.1197, 0.1723]", "0.0140", "0.0264"],
        ["TGN", "0.1009", "[0.0211, 0.2354]", "0.0506", "0.0789"],
        ["Legacy STAR-TGN", "0.0543", "n = 5; not reported", "—", "—"],
        ["GraphSAGE", "0.0362", "[0.0319, 0.0406]", "0.0171", "0.0295"],
        ["Isolation Forest", "0.0288", "[0.0269, 0.0310]", "0.0000", "0.0000"],
        ["Pair Rarity", "0.0179", "[0.0179, 0.0179]", "0.0000", "0.0000"],
    ],
    [120, 66, 112, 76, CONTENT_W - 374],
    body_align="center",
))
story.append(P("Source: results_final_matrix/lanl/lanl_final_summary.csv; legacy STAR AP from "
               "gate_verdict_5seed_final.json (G4). Alert metrics at 1,000 validation alerts per million. "
               "The TGN interval is wide because one seed behaved very differently; report it, do not hide it.",
               "caption_left"))
story.append(space(4))
story.append(key_box(
    "The headline is uncomfortable and therefore credible: **the temporal graph model did not automatically beat the "
    "sequence model on real data.** The report says this directly. The project's contribution is not “TGN wins”; it "
    "is a controlled test of whether a selective combination can do better than either, with the evidence reported "
    "either way.",
    title="The result the jury will respect"
))
story.append(H3("Likely jury questions"))
story.append(ask_box(
    "Why is TGN worse than GRU? Isn't TGN supposed to be stronger?",
    "TGN is stronger only when its inductive bias matches the data and the training signal. Here the LANL subset is "
    "small and extremely imbalanced, the edge encoding appears harmful in ablation, and one TGN seed is an outlier. "
    "“More complex” is not “better.” That is one of the project's findings."
))
story.append(ask_box(
    "Why is the TGN confidence interval so wide?",
    "Because the five seeds disagree: the AP standard deviation is about 0.149, much larger than GRU's 0.035. The "
    "interval is telling the truth about instability. A single-seed TGN number would look much better or much worse "
    "depending on the seed, which is exactly why five seeds and paired comparisons are required."
))
story.append(ask_box(
    "Does the legacy STAR result mean the whole STAR idea is dead?",
    "No. It means the **legacy mechanism** did not work. The proposed redesign changes the risk seed, the gate, and "
    "the training control. Phase II tests whether those changes help. The legacy result is the motivation, not the "
    "verdict."
))
story.append(warn_box(
    "“TGN achieves 0.10 AP, so it detects 10% of attacks.” AP is not recall. AP summarises ranking across thresholds; "
    "the operating-point recall is reported separately and is much lower at strict budgets."
))

# ---------------------------------------------------------------------------
story.append(PageBreak())
story.append(H1("3.4  The latest regenerated 3-seed package"))
story.append(P(
    "This package is a **fresh end-to-end reproducibility run** on the selected LANL subset (dataset hash "
    "e947b9bf…). It uses three seeds and a different configured subset from the saved five-seed matrix, so its "
    "absolute numbers are not directly comparable. Its value is that the pipeline reproduces, the artifacts verify, "
    "and the qualitative pattern is visible."
))
story.append(data_table(
    ["Model", "Mean AP", "Std", "Reading"],
    [
        ["GRU", "0.1065", "0.0224", "Strongest primary baseline in this package."],
        ["TGN", "0.0912", "0.0533", "Still below GRU; still unstable."],
        ["GraphSAGE", "0.0812", "0.0075", "Stable but lower."],
        ["Isolation Forest", "0.0308", "0.0090", "Weak ranking."],
        ["Pair Rarity", "0.0304", "0.0000", "Almost flat; no useful ranking."],
        ["TGN no edge features", "0.1986", "—", "Best AP in this package; suggests the edge encoding is harmful."],
        ["TGN no time", "0.0569 F1", "—", "Best mean F1, not best AP; different operating point."],
    ],
    [124, 68, 56, CONTENT_W - 248],
))
story.append(P("Source: results/summary.md, results/tables/paper_comparison.md. This package must not be mixed with "
               "the five-seed table above.", "caption_left"))
story.append(space(4))
story.append(callout(
    "What “best AP = TGN without edge features” means",
    "The current edge-feature encoding is not helping on this subset; removing it improves ranking. That is a "
    "**diagnostic**, not a green light to remove features arbitrarily. Phase II will test the edge encoder as a "
    "controlled ablation and report it. It is also a useful answer to “why is your TGN not winning?” — the input "
    "encoding, not just the architecture, matters.",
    bg="#eff6ff", border="#2563eb", icon="★",
))
story.append(H3("Likely jury questions"))
story.append(ask_box(
    "Why does this table differ from the report table?",
    "Different subset, protocol, and seed count. The regenerated package is a reproducibility check; the report's "
    "five-seed matrix is the authority for the review. We label every table with its source so the comparison is "
    "never silently mixed."
))
story.append(ask_box(
    "If removing edge features is better, why keep them?",
    "Because “better on one subset with three seeds” is not enough to redesign the model. It is a hypothesis for a "
    "controlled ablation. The current result tells us the encoder is suspect; Phase II tests it properly."
))
story.append(ask_box(
    "What does “best F1 = TGN no time” mean?",
    "It means the best operating point under the chosen alert budget happens to be a no-time ablation. F1 at a "
    "strict budget is noisy and threshold-dependent; AP is the primary metric. Reporting both prevents cherry-picking "
    "a single flattering number."
))

# ---------------------------------------------------------------------------
story.append(PageBreak())
story.append(H1("3.5  Ablations: what each component contributes"))
story.append(P(
    "The ablation matrix removes one component at a time: time encoding, memory, and edge features. The purpose is "
    "to show whether the temporal-graph machinery is actually doing work, not to produce a flattering bar chart. The "
    "saved five-seed LANL results are below. The pattern is clear: **time matters, edge features hurt on this "
    "subset, and memory helps relative to no memory but not enough to beat GRU.**"
))
story.append(data_table(
    ["Variant", "Mean AP (5 seeds)", "What it tests", "Interpretation"],
    [
        ["TGN (full)", "0.1009", "All components on.", "Reference temporal-graph model."],
        ["TGN no edge features", "0.1039", "Remove the edge encoder.", "Slightly better AP; the encoder is suspect."],
        ["TGN no memory", "0.0420", "Remove per-node memory.", "Memory contributes on this subset."],
        ["TGN no time", "0.0236", "Remove time encoding.", "Time is essential; removing it collapses ranking."],
    ],
    [116, 88, 140, CONTENT_W - 344],
))
story.append(P("Source: results_final_matrix/lanl/lanl_final_summary.csv (five seeds). The no-edge difference is "
               "small in absolute AP; do not overstate it. The no-time collapse is the robust signal.",
               "caption_left"))
story.append(space(4))
story.extend(img(ROOT / "demo" / "guide_ablation_ap.png",
                 "Figure 11. TGN ablation on the saved five-seed LANL matrix, plotted as mean AP. Removing time "
                 "collapses ranking; removing the edge encoder slightly improves it. This is sensitivity evidence, "
                 "not proof of necessity.", max_h=245))
story.append(key_box(
    "The ablation story in one sentence: **the temporal part matters, but the current edge encoding is not earning "
    "its place.** That is a concrete, testable finding — and a better answer than “the model is complex.”",
    title="Why ablations make the project stronger"
))
story.append(H3("Likely jury questions"))
story.append(ask_box(
    "Why does removing time hurt so much?",
    "Because the task is about **order and recency**. Without time encoding, the model cannot distinguish a normal "
    "first-time login from a pivot that follows a sequence of recent connections. The collapse from 0.1009 to 0.0236 "
    "is the clearest evidence that the temporal signal is real."
))
story.append(ask_box(
    "Why does removing edge features help?",
    "The current encoder may be adding noise or overfitting the small label set. The result is a diagnostic, not a "
    "final design decision. Phase II tests a revised encoder and a no-edge control under the matched protocol."
))
story.append(ask_box(
    "Are these ablations enough to prove each component is necessary?",
    "No. They show sensitivity on this subset. Proof would require the full Phase-II matrix, multiple seeds, paired "
    "uncertainty, and the flow-context control. We describe them as **evidence of sensitivity**, not proof of "
    "necessity."
))

# ---------------------------------------------------------------------------
story.append(PageBreak())
story.append(H1("3.6  Figures: ranking, precision–recall, and cost"))
story.append(P(
    "The figures are not decoration. The precision–recall curve shows the operating trade-off; the runtime/memory "
    "chart shows that the best-ranking model is not automatically the cheapest; the model-comparison chart shows "
    "uncertainty. Learn one sentence for each figure so you can point at it and explain it."
))
story.extend(img(ROOT / "results" / "figures" / "precision_recall.png",
                 "Figure 12. Precision–recall curves from the latest regenerated 3-seed package. A curve that stays "
                 "higher for longer is better; read it within this package, not against the five-seed table.",
                 max_h=245))
story.extend(img(ROOT / "results" / "figures" / "runtime_memory.png",
                 "Figure 13. Runtime and memory from the latest regenerated 3-seed package. TGN is expensive; "
                 "Isolation Forest is slow in this implementation; Pair Rarity is cheap but ranks poorly.",
                 max_h=225))
story.append(space(2))
story.append(data_table(
    ["Model", "Runtime (s, 3-seed package)", "What to say"],
    [
        ["Pair Rarity", "31.40 ± 0.50", "Cheapest, but almost no ranking signal."],
        ["GraphSAGE", "87.08 ± 3.12", "Fast graph baseline; lower AP."],
        ["GRU", "157.09 ± 1.82", "Best AP in the regenerated package; moderate cost."],
        ["TGN", "474.93 ± 198.16", "Most expensive and unstable; the cost/benefit is not automatic."],
        ["Isolation Forest", "675.29 ± 11.13", "Slow in this implementation; weak ranking."],
    ],
    [98, 140, CONTENT_W - 238],
))
story.append(P("Source: results/tables/paper_comparison.md (latest regenerated package). Runtime is whole-test "
               "replay time, not per-event streaming latency.", "caption_left"))
story.append(H3("Likely jury questions"))
story.append(ask_box(
    "Is TGN worth the runtime if GRU is better?",
    "On this subset, the cost/benefit is not there yet. That is an honest finding. The Phase-II hypothesis is that "
    "the **combination** may capture complementary signal, not that TGN alone must win. If the hybrid cannot beat "
    "the matched average, the answer is no."
))
story.append(ask_box(
    "Why is Isolation Forest so slow?",
    "The implementation extracts causal features per event and scores a large test stream; the cost is in the "
    "feature path and the model overhead, not in the theoretical complexity of a tree ensemble. It is a baseline, not "
    "the proposed production path."
))
story.append(ask_box(
    "Can these runtimes support real-time scoring?",
    "The measured number is **offline replay of the whole test stream**, which includes feature construction and "
    "state updates. It is not a per-event latency. Phase II will measure streaming p50/p95 and end-to-end alert "
    "latency before making any real-time claim."
))

# ---------------------------------------------------------------------------
story.append(PageBreak())
story.append(H1("3.7  What the results mean — and what they do not"))
story.append(data_table(
    ["Claim", "Supported?", "Why"],
    [
        ["The pipeline is reproducible and causal.", "Yes", "Chronological replay, frozen test weights, fingerprint check, regenerated artifacts."],
        ["TGN beats simpler baselines on LANL.", "No", "GRU has higher mean AP; TGN is unstable."],
        ["The legacy STAR risk mechanism helps.", "No", "Legacy STAR AP is below base TGN on AuthChain and LANL."],
        ["The proposed hybrid beats plain fusion.", "Not yet measured", "This is the Phase-II experiment; the report says so."],
        ["The model generalises to unseen techniques.", "Preliminary synthetic only", "AuthChain held-out matrix; not a real-network claim."],
        ["The system is real-time / zero-day ready.", "No", "Offline replay; no validated latency; held-out synthetic is not zero-day proof."],
    ],
    [172, 92, CONTENT_W - 264],
))
story.append(space(4))
story.append(warn_box(
    "The three forbidden translations: **AP → accuracy**, **synthetic held-out → zero-day**, **offline replay → "
    "real-time**. If a sentence contains one of those translations, stop and rephrase it.",
    title="The claim boundary in one box"
))
story.append(H2("Detection delay: the honest answer"))
story.append(P(
    "The metric is defined as the first alerted malicious timestamp minus the first malicious timestamp, in the "
    "dataset's relative seconds. It is only defined when at least one malicious event is alerted. In the current "
    "runs, many configurations have **zero observed alerted malicious events** at strict budgets, so the delay is "
    "**not estimable** and the saved field is empty. That is not a bug; it is a consequence of a hard alert budget "
    "and a very small positive set."
))
story.append(data_table(
    ["Question", "Answer"],
    [
        ["How fast is a host flagged as compromised?", "The system does not declare a host compromised. It ranks events and raises alerts; an analyst decides. At strict budgets, the first malicious alert may not occur at all."],
        ["What is the detection delay?", "Defined in relative seconds, but not estimable in many current runs because no malicious event was alerted. We do not report a fabricated number."],
        ["What is the real-time latency?", "Not measured yet. Phase I is offline replay. Phase II adds streaming p50/p95 scoring and alert latency."],
        ["What can we say today?", "The pipeline can replay events chronologically and produce evidence; runtime for the whole test stream is reported; no per-event SLA is claimed."],
    ],
    [142, CONTENT_W - 142],
))
story.append(space(3))
story.append(say_box(
    "If the jury pushes for a number, say: “I can give you the measured replay runtime and the definition of "
    "detection delay, but I will not invent a per-event latency. The current package does not support that claim. "
    "Phase II measures it.” That answer is stronger than a guess."
))
story.append(H3("Final result Q&A"))
story.append(ask_box(
    "What is the single most important result?",
    "The reproducible, leakage-free comparison itself: on LANL, the temporal graph model did **not** automatically "
    "beat a GRU, and the legacy risk mechanism hurt. That negative evidence is what justifies the narrower Phase-II "
    "hybrid test instead of a vague “TGN is better” claim."
))
story.append(ask_box(
    "Why should we trust these numbers?",
    "Because they come from immutable run artifacts: saved predictions, checkpoints, validation-chosen thresholds, "
    "seed summaries, and a fingerprint check. The results package is regenerated from predictions, not hand-edited. "
    "Where the evidence is weak — small label set, wide intervals, missing delay — the report says so."
))
story.append(ask_box(
    "What would make you abandon the hybrid?",
    "If the learned gate does not beat the matched plain-fusion control with paired uncertainty, or if the mechanism "
    "ablations show no effect, we report that. The legacy STAR negative result already demonstrates we will."
))

# ===========================================================================
# PART 4 — CODE
# ===========================================================================
story.append(PageBreak())
story.append(section_banner("04", "The code, in the order it runs",
                            "Five short snippets that explain the invariant, the score, the risk, the gate, and the protocol."))
story.append(space(10))
story.append(H1("4.1  Where everything lives"))
story.append(data_table(
    ["Path", "What it does", "Why the jury may care"],
    [
        ["src/latmove_tgn/features/causal_features.py", "Past-only features; transform then observe.", "The anti-leakage rule."],
        ["src/latmove_tgn/models/tgn.py", "TGN scorer with time, memory, edge features, neighbours.", "The temporal graph expert."],
        ["src/latmove_tgn/models/gru.py", "Per-source sequence scorer.", "The sequence expert."],
        ["src/latmove_tgn/models/star_tgn_hybrid.py", "Frozen experts + convex gate + risk state.", "The proposed method."],
        ["src/latmove_tgn/models/hybrid_state.py", "Risk percentiles, decay, propagation, history.", "The selective-risk mechanism."],
        ["src/latmove_tgn/training/hybrid_trainer.py", "Train experts, freeze, train fusion head.", "The fair-comparison training."],
        ["src/latmove_tgn/evaluation/thresholds.py", "Validation-only alert threshold.", "No test leakage."],
        ["src/latmove_tgn/evaluation/evaluator.py", "Fit, tune, replay test, fingerprint, artifacts.", "The protocol."],
        ["src/latmove_tgn/evaluation/event_metrics.py", "AP, precision, recall, F1, false alerts, delay.", "The metrics."],
        ["src/latmove_tgn/api/ + dashboard/", "FastAPI + Next.js replay and evidence view.", "The product concept."],
    ],
    [188, 190, CONTENT_W - 378],
    size=7.2,
))
story.append(space(4))
story.append(callout(
    "The one design rule to repeat",
    "Every scorer implements the same two methods: **score_before_observe(batch)** and **observe(batch)**. The "
    "evaluator calls them in that order for every atomic timestamp batch. If a model ever called observe first, it "
    "would see the event it is scoring. The rule is enforced by the interface and tested.",
    bg="#eff6ff", border="#2563eb", icon="★",
))

# ---------------------------------------------------------------------------
story.append(CondPageBreak(300))
story.append(H1("4.2  The causal invariant, in nine lines"))
story.append(P(
    "This is the most important snippet in the project. `calculate_features` groups events into **atomic batches by "
    "timestamp**, transforms the whole batch using only the current state, and then observes the batch. Every event "
    "at time t is therefore scored against the same past, and no event sees another event at time t."
))
for f in code_box(
    "def calculate_features(events, vocabulary):\n"
    "    state = CausalFeatureState(vocabulary)\n"
    "    chunks = []\n"
    "    for batch in group_atomic_batches(events):\n"
    "        chunks.append(state.transform(batch))   # read past\n"
    "        state.observe(batch)                   # commit after scoring\n"
    "    return np.concatenate(chunks, axis=0)",
    "src/latmove_tgn/features/causal_features.py:172-185",
):
    story.append(f)
story.append(P(
    "The same pattern appears in every model. For TGN, `score_before_observe` runs under `torch.no_grad()` and "
    "returns the anomaly score; `observe` then updates memory. The anomaly score is **1 minus the normal "
    "probability**, which is why the code is easier to read if you remember that `_normal_logits` is a normality "
    "score, not an anomaly score."
))
for f in code_box(
    "def score_before_observe(self, batch):\n"
    "    self._require_network().eval()\n"
    "    with torch.no_grad():\n"
    "        p_normal = torch.sigmoid(self._normal_logits(batch))\n"
    "    return (1.0 - p_normal).cpu().numpy()\n"
    "\n"
    "def observe(self, batch):\n"
    "    self._update_temporal_state(batch, track_gradients=False)",
    "src/latmove_tgn/models/tgn.py:380-391 and 479-480",
):
    story.append(f)
story.append(key_box(
    "If the jury asks “how do you know there is no leakage?”, show these two snippets. The batch is grouped by "
    "timestamp, the transform happens before the observe, and the model interface separates scoring from state "
    "updates. That is a stronger answer than “we were careful.”",
    title="The answer to the leakage question"
))
story.append(H3("Code Q&A"))
story.append(ask_box(
    "Why group by timestamp instead of scoring row by row?",
    "Because two events at the same timestamp must not see each other. If you score row by row, the first row would "
    "update state and the second row at the same timestamp would see it. Grouping makes the batch atomic."
))
story.append(ask_box(
    "What is the difference between TGN memory and the GRU state?",
    "TGN memory is a per-node vector updated by graph messages and time; the GRU state is a per-source sequence "
    "hidden state updated by that host's events. They are different state spaces, which is the reason to combine "
    "them rather than treat them as duplicates."
))
story.append(ask_box(
    "Where does the label enter training?",
    "For the experts, the training objective is self-supervised: observed links are positives and temporally "
    "corrupted destinations are negatives. Labels are not read in the training loss. Validation labels select the "
    "checkpoint only. The evaluator strips labels before replay."
))

# ---------------------------------------------------------------------------
story.append(PageBreak())
story.append(H1("4.3  Selective risk: the honest, bounded version"))
story.append(P(
    "Risk is the part most likely to be misrepresented. The code makes three things clear. First, the reference "
    "distribution is the **training score distribution**, frozen before test. Second, risk is seeded only when the "
    "**minimum** of the two expert percentiles exceeds 0.95. Third, the seed is bounded to [0, 1], decays "
    "exponentially, and propagates only along observed edges with a maximum rule."
))
for f in code_box(
    "def evidence(self, graph, sequence):\n"
    "    joint = np.minimum(\n"
    "        self.graph_reference.percentiles(graph),\n"
    "        self.sequence_reference.percentiles(sequence),\n"
    "    )\n"
    "    return np.clip((joint - 0.95) / 0.05, 0.0, 1.0)\n"
    "\n"
    "def value(self, host, timestamp):\n"
    "    value, previous = self.hosts.get(host, (0.0, timestamp))\n"
    "    return value * exp(-(timestamp - previous) / self.decay_seconds)\n"
    "\n"
    "def commit(self, timestamp, edges, evidence):\n"
    "    # monotone timestamps only; one evidence value per edge\n"
    "    # candidate = propagation * value(source) * min(1, seed / 0.25)\n"
    "    # pending[destination] = max(pending[destination], candidate)\n"
    "    # update all hosts, then advance last_timestamp",
    "src/latmove_tgn/models/hybrid_state.py:48-76 (condensed; comments added for the guide)",
):
    story.append(f)
story.append(data_table(
    ["Parameter", "Value", "Meaning"],
    [
        ["Agreement percentile", "0.95", "Both experts must be in the top 5% of their training score distributions."],
        ["Decay time constant", "1,800 s", "Risk halves roughly every 1,247 seconds if nothing new happens."],
        ["Propagation factor", "0.8", "A destination inherits at most 80% of its source's current risk."],
        ["Seed scaling", "seed / 0.25", "A seed reaches full propagation strength at 0.25 and above."],
    ],
    [120, 72, CONTENT_W - 192],
))
story.append(space(3))
story.append(warn_box(
    "Risk is **not** a probability of compromise, **not** a label, and **not** an additive score bonus. It is a "
    "bounded, decaying investigation priority used as a gate input. Any other description will be marked wrong by a "
    "careful examiner.",
    title="The definition you must not blur"
))
story.append(H3("Code Q&A"))
story.append(ask_box(
    "Why use the minimum of the two percentiles instead of the average?",
    "Because agreement is the point. The minimum requires **both** experts to be extreme. An average would let one "
    "very confident expert drag a weak expert into a risk seed, which is exactly the failure mode the design avoids."
))
story.append(ask_box(
    "Why midrank percentiles?",
    "Ties are common in anomaly scores. A midrank treats tied scores as their average rank instead of pushing all "
    "ties to the extreme, so identical scores do not automatically become “top 5%.”"
))
story.append(ask_box(
    "Why commit risk after the timestamp?",
    "Because otherwise an event at time t could change the risk that another event at time t reads. The commit order "
    "is monotone and the code raises an error if a timestamp is reused or read before its update."
))
story.append(ask_box(
    "Can risk be seeded from labels?",
    "No. The references are built from frozen expert scores on training data, and the evidence function takes only "
    "the two scores. Labels never enter the risk path."
))

# ---------------------------------------------------------------------------
story.append(PageBreak())
story.append(H1("4.4  The gate: start at the mean, earn every departure"))
story.append(P(
    "The gate is a small MLP over eleven inputs: two expert scores, six history/role features, two risk values, and "
    "a flow-coverage slot. The final layer is **zero-initialised**, so the sigmoid starts at 0.5. That means the "
    "untrained hybrid is exactly the plain-average control. Training must earn any departure from the mean. This is "
    "an unusually strong fairness detail, and it is worth pointing at."
))
for f in code_box(
    "self.head = nn.Sequential(\n"
    "    nn.Linear(11, hidden_dim), nn.Tanh(), nn.Linear(hidden_dim, 1)\n"
    ")\n"
    "nn.init.zeros_(self.head[-1].weight)\n"
    "nn.init.zeros_(self.head[-1].bias)   # gate starts at 0.5 = mean control\n"
    "\n"
    "def fuse_tensor(self, inputs):\n"
    "    if self.fusion == 'average':\n"
    "        gate = torch.full((len(inputs),), 0.5)\n"
    "    else:\n"
    "        gate = torch.sigmoid(self.head(inputs).squeeze(1))\n"
    "    return gate * inputs[:, 0] + (1 - gate) * inputs[:, 1], gate",
    "src/latmove_tgn/models/star_tgn_hybrid.py:46-49 and 96-104 (condensed)",
):
    story.append(f)
story.append(P(
    "The control is not a separate model with different weights. It is the **same class** with `fusion='average'`; "
    "the gate is forced to 0.5. That is what “matched control” means in code: same experts, same features, same "
    "threshold protocol, only the fusion rule changes."
))
story.append(key_box(
    "The fairness chain: experts frozen → risk references frozen → final gate layer zero-initialised → control uses "
    "the same checkpoints → test-time fingerprint verified. A gain cannot come from a stronger expert or a leaked "
    "threshold. It can only come from the learned fusion and risk context.",
    title="Why this is a real experiment, not a demo"
))
story.append(H3("Code Q&A"))
story.append(ask_box(
    "What are the eleven gate inputs?",
    "Two expert scores (pG, pS), six historical/role features (including path context), two risk values (source and "
    "destination), and one flow-coverage slot. The flow slot is zero in Phase I; it is reserved for the Phase-II "
    "completed-flow experiment."
))
story.append(ask_box(
    "Why tanh in the gate?",
    "It is a small, bounded non-linearity that trains reliably on standardised inputs. The gate itself is a sigmoid, "
    "so the output is always a valid convex weight."
))
story.append(ask_box(
    "Does the gate see the labels?",
    "No. The gate is trained with a self-supervised link-corruption objective: observed links are one class, "
    "corrupted destinations are the other. Validation labels choose the checkpoint, but the loss never reads them."
))
story.append(ask_box(
    "What if the gate learns 0.5 everywhere?",
    "Then the hybrid collapses to the control, and the measured difference is zero. That is a valid and reportable "
    "outcome; it would mean the risk-aware gate did not add value on this task."
))

# ---------------------------------------------------------------------------
story.append(PageBreak())
story.append(H1("4.5  Training the fusion head without touching the experts"))
story.append(P(
    "The experts are trained first, then frozen. Their scores and fusion inputs are cached once. The fusion head is "
    "trained on that cache with binary cross-entropy; the validation AP selects the best epoch. The code below is "
    "condensed from `hybrid_trainer.py`; the comments are ours for the guide."
))
for f in code_box(
    "# 1. Train the graph expert and the sequence expert.\n"
    "train_temporal_expert(graph, train, validation, work/'graph', patience)\n"
    "train_temporal_expert(sequence, train, validation, work/'sequence', patience)\n"
    "\n"
    "# 2. Freeze both experts and build score references on training data only.\n"
    "gs, ss = collect_expert_scores(graph, sequence, train)\n"
    "model.bind_experts(graph, sequence, gs, ss)   # requires_grad_(False)\n"
    "\n"
    "# 3. Train only the fusion head on cached inputs.\n"
    "x, y, v = fusion_cache(model, train, validation)\n"
    "loss = BCE( model.fuse_tensor(x)[0].clamp(1e-6, 1-1e-6), y )\n"
    "\n"
    "# 4. Validation AP selects the checkpoint; test labels never enter training.\n"
    "metric = average_precision_score(val_labels, model.fuse_tensor(v)[0])",
    "src/latmove_tgn/training/hybrid_trainer.py:194-280 (condensed)",
):
    story.append(f)
story.append(P(
    "The expert training objective is also label-free. For each observed event, the true destination is a positive "
    "and a temporally sampled corrupted destination is a negative. The model is trained to assign higher normality "
    "to the observed link. At inference, the anomaly score is one minus the normality probability."
))
story.append(data_table(
    ["Step", "Reads labels?", "What it decides"],
    [
        ["Expert training", "No", "Link weights and memory encoder."],
        ["Expert checkpoint selection", "Validation labels only", "Best expert epoch."],
        ["Risk reference fitting", "No", "Training score percentiles."],
        ["Fusion head training", "No (self-supervised cache)", "Gate weights."],
        ["Fusion checkpoint selection", "Validation labels only", "Best gate epoch."],
        ["Test replay", "No (labels stripped)", "Scores and alerts."],
        ["Final metrics", "Test labels, after replay", "AP, precision, recall, F1, delay."],
    ],
    [130, 126, CONTENT_W - 256],
))
story.append(H3("Code Q&A"))
story.append(ask_box(
    "Why cache the fusion inputs instead of training end-to-end?",
    "Because the experts are frozen. Caching makes the gate training fast and, more importantly, guarantees that the "
    "gate cannot change the expert representations. It also makes the control exact."
))
story.append(ask_box(
    "What is the negative sampling distribution for the experts?",
    "A temporally valid destination sampled from hosts visible at that time, excluding the true destination and "
    "already-seen edges. The implementation has a fast rejection sampler and a hard-negative variant for the legacy "
    "experiments. The corruption never sees the current timestamp's edges."
))
story.append(ask_box(
    "How do you avoid validation overfitting?",
    "Validation is used only for checkpoint selection and threshold selection; the test set is replayed once with "
    "frozen weights. We also report five seeds and paired uncertainty rather than selecting the best-looking run."
))

# ---------------------------------------------------------------------------
story.append(PageBreak())
story.append(H1("4.6  The protocol: validation chooses the threshold, test only obeys it"))
story.append(P(
    "This is the second anti-leakage pillar. The threshold is chosen **only** from validation scores, using the "
    "configured alert budget. The test scores are then compared with that fixed rule. The code handles ties by "
    "choosing inclusive or strict semantics so the achieved validation alert count never exceeds the target."
))
for f in code_box(
    "target_count = min(\n"
    "    scores.size,\n"
    "    scores.size * budget_per_million // 1_000_000,\n"
    ")\n"
    "descending = np.sort(scores)[::-1]\n"
    "threshold = float(descending[target_count - 1])\n"
    "inclusive_count = int(np.count_nonzero(scores >= threshold))\n"
    "semantics = 'inclusive' if inclusive_count <= target_count else 'strict'",
    "src/latmove_tgn/evaluation/thresholds.py:32-71 (condensed)",
):
    story.append(f)
for f in code_box(
    "scorer.fit(fit_batches)                       # train only\n"
    "for batch in clean_train: scorer.observe(batch)\n"
    "validation_scores = replay_batches(scorer, clean_validation)\n"
    "threshold_rule = select_threshold_for_alert_budget(\n"
    "    validation_scores, alert_budget_per_million)\n"
    "fingerprint_before = scorer.parameter_fingerprint()\n"
    "test_scores = replay_batches(scorer, clean_test)\n"
    "assert scorer.parameter_fingerprint() == fingerprint_before\n"
    "# metrics computed only after the replay",
    "src/latmove_tgn/evaluation/evaluator.py:124-174 (condensed)",
):
    story.append(f)
story.append(key_box(
    "Why the fingerprint check matters: it proves the model did not keep learning during the test replay. If the "
    "weights changed, the evaluator raises an error. That is a mechanical guarantee, not a promise.",
    title="The line that makes the result believable"
))
story.append(H3("Code Q&A"))
story.append(ask_box(
    "Why are alert budgets per million and not a fixed count?",
    "Because validation and test sets can differ in size. A per-million budget defines an operating point that "
    "transfers across splits, and the achieved count is reported with the budget so the reader can see the actual "
    "alert volume."
))
story.append(ask_box(
    "Why not choose the best threshold on test?",
    "That would be test-set tuning and would inflate the result. The threshold is part of the model selection, so it "
    "must be chosen on validation only. Test is a one-shot replay."
))
story.append(ask_box(
    "What happens when the target count is zero?",
    "The rule returns threshold 1.0 with strict semantics and an achieved count of zero. That is why some strict "
    "budgets show no alerts and no detection delay: the validation set did not justify a lower threshold."
))

# ---------------------------------------------------------------------------
story.append(PageBreak())
story.append(H1("4.7  Artifacts and reproducibility: the part that protects you"))
story.append(P(
    "Every run writes an immutable directory with a manifest, checkpoint, validation scores, test scores, alerts, "
    "paths, metrics, and an artifact hash list. The `results/` package is regenerated from those predictions, not "
    "edited by hand. When the jury asks “how do you know this number is real?”, the answer is a directory, not a "
    "claim."
))
story.append(data_table(
    ["Artifact", "What it proves"],
    [
        ["manifest.json", "Dataset hash, model, seed, threshold rule, git revision, event/alert/path counts."],
        ["checkpoint/", "The exact weights used for the replay."],
        ["validation_scores.parquet", "The scores used to choose the threshold."],
        ["scores.parquet", "Every test event with its score and alert decision."],
        ["alerts.parquet", "The thresholded alert set only."],
        ["paths.json", "The reconstructed directed paths from observed alert edges."],
        ["metrics.json", "AP, precision, recall, F1, false alerts, delay, runtime, memory."],
        ["validation.json", "Artifact hashes and the passed flag."],
    ],
    [150, CONTENT_W - 150],
))
story.append(space(4))
story.append(callout(
    "The reproducibility sentence",
    "“The numbers are not typed into a table. They are recomputed from saved predictions, and the run directory is "
    "hash-verified. If a number changes, the artifact changed — and we can show which one.”",
    bg="#f0fdf4", border="#059669", icon="▸",
))
story.append(H3("Code Q&A"))
story.append(ask_box(
    "What exactly is hashed?",
    "The artifact files listed in `validation.json`, plus the dataset manifest and checkpoint fingerprint. The "
    "validation step re-hashes them and fails the run if anything changed."
))
story.append(ask_box(
    "Can you regenerate the tables without retraining?",
    "Yes. The results package is built from saved predictions and metrics. That is how the guide's numbers can be "
    "checked. Retraining is a separate, much more expensive step."
))
story.append(ask_box(
    "What if a run directory is corrupted?",
    "Validation fails and the run is not published. The evaluator stages the run in a temporary directory and "
    "atomically publishes it only after validation passes."
))

# ===========================================================================
# PART 5 — PHASE II
# ===========================================================================
story.append(PageBreak())
story.append(section_banner("05", "Phase II: the measured test",
                            "Four research questions, one controlled experiment, six milestones, and a hard budget."))
story.append(space(10))
story.append(H1("5.1  What Phase II is actually testing"))
story.append(P(
    "Phase II is not “add more components.” It is a set of **falsifiable questions**. Each question has a required "
    "comparison and a result that would count as evidence against the hypothesis. If the jury asks what happens if "
    "the hybrid loses, the answer is on this page: the experiment is designed to detect that."
))
story.append(data_table(
    ["Question", "Required comparison", "Evidence against the hypothesis"],
    [
        ["RQ1: Does STAR fusion help?", "Hybrid versus identical experts with fixed averaging.", "No supported paired AP improvement."],
        ["RQ2: Does selective risk help?", "Full hybrid versus the no-risk ablation.", "Risk removal preserves or improves performance."],
        ["RQ3: Does flow context help?", "Matched with-flow and no-flow experiments.", "Flow adds cost without a reliable gain."],
        ["RQ4: Does behaviour generalise?", "Held-out synthetic techniques and a changed benign background.", "Performance collapses outside the development setting."],
    ],
    [142, 198, CONTENT_W - 340],
))
story.append(space(4))
story.append(key_box(
    "The primary test is RQ1: **the learned gate versus the same frozen experts with a fixed 0.5 average**. RQ2–RQ4 "
    "are mechanism and generalisation tests. A positive RQ1 with no RQ2 effect would mean the gate helps but risk "
    "does not; that is a useful, reportable result.",
    title="The one comparison that decides the project"
))
story.append(H2("The verification tests that protect the result"))
for item in [
    "**Equal-time permutation:** permuting events at the same timestamp must not change their scores or the committed risk state.",
    "**Flow completion:** moving a flow's completion beyond an authentication must remove its influence on that event.",
    "**Label invariance:** changing evaluation labels must not change inference scores.",
    "**Checkpoint restore:** reset and restore must reproduce the same replay exactly.",
    "**Edge cases:** constant score references, unseen hosts, missing flows, bounded risk, and interrupted cloud jobs.",
]:
    story.append(Paragraph(md(item), S["bullet"], bulletText="•"))
story.append(space(3))
story.extend(img(ROOT / "docs" / "architecture_figs" / "fig12_deploy.png",
                 "Figure 14. The planned evidence application: the API serves saved artifacts; the dashboard replays "
                 "scores, alerts, and paths. It does not retrain during a demo.",
                 max_h=210))
story.append(H3("Likely jury questions"))
story.append(ask_box(
    "What if RQ1 is negative?",
    "Then the paper reports that the learned gate did not beat plain averaging under this protocol, and the mechanism "
    "ablations explain what did or did not move. That is a legitimate contribution because the control is matched "
    "and the protocol is reproducible."
))
story.append(ask_box(
    "Why test flow context if it is not the main hypothesis?",
    "Because it is a realistic operational input and a potential confound. If flow context helps both the hybrid and "
    "the control, it does not explain a fusion gain. RQ3 isolates that."
))
story.append(ask_box(
    "What does “changed benign background” mean?",
    "A synthetic background shift in AuthChain, not a new real network. It tests whether the ranking survives a "
    "different benign distribution. It is a controlled robustness test, not a deployment guarantee."
))

# ---------------------------------------------------------------------------
story.append(PageBreak())
story.append(H1("5.2  The experiment matrix"))
story.append(P(
    "The matrix is deliberately broad enough to be fair and narrow enough to finish. It includes the legacy STAR "
    "versions as historical comparisons, the five main families, the official TGN implementation, and the matched "
    "plain fusion. The hybrid ablations remove one mechanism at a time."
))
story.append(data_table(
    ["Group", "Models / conditions", "Purpose"],
    [
        ["Main comparison", "Pair rarity, Isolation Forest, GRU, GraphSAGE, TGN, attention TGN.", "Same protocol, same budgets."],
        ["Historical", "Legacy STAR-TGN and v2 variants.", "Show what changed and why."],
        ["External reference", "Official TGN implementation.", "Check the in-house TGN is not a straw man."],
        ["Matched control", "Same frozen experts with fixed 0.5 averaging.", "The RQ1 comparator."],
        ["Hybrid ablations", "No sequential input, no risk propagation, no learned fusion, no STAR path context, no flow features.", "Isolate each mechanism."],
        ["Supervised separation", "Models with label access reported separately.", "Do not compare supervised and self-supervised as if identical."],
    ],
    [108, 250, CONTENT_W - 358],
))
story.append(space(4))
story.append(callout(
    "Why the official TGN matters",
    "A common jury challenge is: “Is your TGN actually TGN, or a simplified version?” Including the official "
    "implementation answers that with evidence. If the in-house TGN is weaker, the report says so; if it is "
    "comparable, the comparison is stronger.",
    bg="#eff6ff", border="#2563eb", icon="★",
))
story.append(H2("What is already built vs what is new"))
story.append(data_table(
    ["Already built (Phase I)", "New in Phase II"],
    [
        ["Chronological splits, causal features, dataset manifests.", "Completed-flow windows and missing-data state."],
        ["GRU, GraphSAGE, TGN, attention TGN, legacy STAR, anomaly baselines.", "The proposed hybrid as a fully measured condition."],
        ["Saved predictions, checkpoints, thresholds, seed summaries.", "Five-seed hybrid matrix and mechanism ablations."],
        ["Path builder, FastAPI, Next.js replay prototype.", "Flow-aware evidence, failure cases, hardened demo."],
        ["Regenerable result tables.", "Paired uncertainty, measured latency, final paper."],
    ],
    [CONTENT_W / 2, CONTENT_W / 2],
))
story.append(H3("Likely jury questions"))
story.append(ask_box(
    "Why include so many baselines?",
    "Because a single weak baseline makes any model look good. The matrix includes trivial, classical, sequential, "
    "static-graph, temporal-graph, historical, and external-reference conditions. The claim has to survive all of "
    "them, not just the weakest one."
))
story.append(ask_box(
    "Why separate supervised methods?",
    "Because a supervised model may use labels that the self-supervised models never see. Mixing them in one "
    "leaderboard would confound architecture with label access. The report states the label access explicitly."
))
story.append(ask_box(
    "How many seeds?",
    "Five seeds for the main comparison, with paired uncertainty. The Phase-I regenerated package uses three seeds "
    "as a reproducibility check; that is not the final matrix."
))

# ---------------------------------------------------------------------------
story.append(PageBreak())
story.append(H1("5.3  Milestones, budget, and stop conditions"))
story.append(P(
    "The plan is sequenced by risk: protocol first, then the hybrid, then flow context, then the full comparison, "
    "then evidence and writing. The budget is a hard constraint, not an aspiration. A job that reaches the runtime "
    "or cost limit saves a checkpoint and stops; the partial matrix is reported as partial."
))
story.extend(img(ROOT / "demo" / "guide_phase_plan.png",
                 "Figure 15. The Phase-II milestone sequence. The order prevents a late data or protocol mistake from "
                 "wasting the compute budget.", max_h=225))
story.append(data_table(
    ["Milestone", "Key work", "Evidence of completion"],
    [
        ["1. Audit and cloud setup", "Freeze protocol, verify labels/quotas, prepare resumable jobs.", "Dry run reproduces the manifest."],
        ["2. STAR hybrid", "Freeze experts, implement selective risk and gate.", "Unit tests + small end-to-end run."],
        ["3. Flow integration", "Causal flow windows, missing-data state, no-flow control.", "Flow features strictly past-only."],
        ["4. Comparisons and ablations", "Five seeds, matched control, mechanism ablations.", "All seeds complete or stop reason recorded."],
        ["5. Evidence and verification", "Regenerate metrics, inspect failures, test replay.", "Numbers reproduce from artifacts."],
        ["6. Paper and final demo", "Write measured findings, reproducibility files, rehearse demo.", "Claims match measured evidence."],
    ],
    [108, 244, CONTENT_W - 352],
))
story.append(space(3))
story.append(data_table(
    ["Budget line", "Amount", "Rule"],
    [
        ["Compute", "USD 70", "Checkpoint every job; stop at the allowance."],
        ["Storage / transfer", "USD 10", "Keep artifacts, not raw data duplication."],
        ["Reserve", "USD 20", "Only for a failed run that must be repeated."],
        ["Local training", "USD 0", "No laptop model training."],
    ],
    [120, 70, CONTENT_W - 190],
))
story.append(H3("Likely jury questions"))
story.append(ask_box(
    "What is the stop condition?",
    "A hard runtime or cost allowance per job, recorded in the manifest. The job raises a checkpoint and stops "
    "cleanly. We do not silently drop failed runs or fill missing cells with estimates."
))
story.append(ask_box(
    "What if the cloud credits run out before the matrix is complete?",
    "We report the completed cells, the missing cells, and the reason. The results package already distinguishes "
    "partial from complete. The paper's claims are limited to the measured evidence."
))
story.append(ask_box(
    "Why is the reserve only USD 20?",
    "Because the main risk is a failed run, not an open-ended experiment. The protocol and dry run are designed to "
    "catch errors before the expensive matrix starts."
))

# ---------------------------------------------------------------------------
story.append(PageBreak())
story.append(H1("5.4  Risks and mitigations"))
story.append(data_table(
    ["Risk", "Why it matters", "Mitigation"],
    [
        ["Label noise / incomplete LANL labels", "Metrics can be biased in either direction.", "Matched label reconciliation; report unmatched and ambiguous counts; use synthetic path truth separately."],
        ["Small positive set", "Wide intervals; unstable AP.", "Five seeds, paired uncertainty, AP-first reporting, no single-seed claims."],
        ["Flow alignment errors", "A flow that ends after the login leaks future information.", "Strict completion-before-event rule; explicit missing-flow state; no-flow control."],
        ["Compute limit", "Matrix may not finish.", "Checkpointed jobs; stop conditions; partial results reported honestly."],
        ["Negative result", "The hybrid may not beat the control.", "Pre-specified falsification tests; negative result is a contribution."],
        ["Demo overclaim", "A polished dashboard can imply deployment.", "Dashboard is labelled simulated; demo uses saved artifacts; no live training."],
    ],
    [128, 164, CONTENT_W - 292],
))
story.append(space(4))
story.append(key_box(
    "The risk register is not bureaucracy; it is the answer to “what could go wrong?” The project already has a "
    "history of reporting an uncomfortable result — the legacy STAR underperformance. That makes the Phase-II "
    "commitment credible.",
    title="Why the jury should trust the plan"
))
story.append(H3("Likely jury questions"))
story.append(ask_box(
    "What is the biggest threat to validity?",
    "The small, incomplete positive set in LANL. It limits statistical power and makes path-level claims impossible "
    "on real data. We mitigate with five seeds, paired comparisons, synthetic path truth, and explicit limitations. "
    "We do not pretend the limitation does not exist."
))
story.append(ask_box(
    "How will you know the flow features are causal?",
    "The flow completion timestamp must be strictly before the authentication timestamp; the code enforces it and "
    "the verification test moves a completion past an event and checks that its influence disappears. The no-flow "
    "control shows the incremental effect."
))
story.append(ask_box(
    "What if the dashboard and the metrics disagree?",
    "The dashboard reads the same saved artifacts as the metrics. If they disagree, it is a bug, not a modelling "
    "result. The replay tests compare the two."))

# ---------------------------------------------------------------------------
story.append(PageBreak())
story.append(H1("5.5  What Phase II delivers"))
for item in [
    "**A measured comparison:** hybrid versus the matched plain-fusion control, with paired uncertainty and five seeds.",
    "**Mechanism evidence:** ablations for sequential input, risk propagation, learned fusion, path context, and flow features.",
    "**A flow-context result:** with-flow versus no-flow, with an explicit missing-data state.",
    "**A reproducibility package:** configs, manifests, checkpoints, predictions, and regenerated tables.",
    "**A working evidence demo:** API + dashboard replay of saved scores, alerts, and paths.",
    "**A paper draft:** problem, related work, exact method, protocol, measured results, ablations, limitations.",
]:
    story.append(Paragraph(md(item), S["bullet"], bulletText="•"))
story.append(space(4))
story.append(callout(
    "The definition of done",
    "Every claim in the final report must be traceable to a saved artifact, and every artifact must be regenerable "
    "from a recorded configuration. If a sentence cannot be traced, it does not go in the paper.",
    bg="#f0fdf4", border="#059669", icon="▸",
))
story.append(H3("Closing Phase-II questions"))
story.append(ask_box(
    "What is the expected outcome?",
    "A reproducible answer to whether selective, risk-conditioned fusion beats a matched average. The outcome may be "
    "positive, negative, or mixed across RQs. The project is designed to report whichever it is."
))
story.append(ask_box(
    "What is the novelty if the answer is negative?",
    "The controlled evidence itself: a leakage-free protocol, a matched fusion control, and a mechanism ablation on "
    "a hard, imbalanced security task. Negative evidence is scarce and useful."
))
story.append(ask_box(
    "What is the long-term deployment path?",
    "Streaming ingestion, per-event latency measurement, analyst feedback, and drift monitoring. None of that is "
    "claimed in Phase I. The current system is an offline research prototype and an evidence demo."
))

# ===========================================================================
# PART 6 — JURY QUESTION BANK
# ===========================================================================
story.append(PageBreak())
story.append(section_banner("06", "The jury question bank",
                            "The questions that decide the grade, answered in the language you can actually say."))
story.append(space(10))
story.append(P(
    "Do not memorise every answer. Learn the **shape** of each answer: acknowledge the question, give the bounded "
    "claim, give the evidence, and state the limitation. The ten questions below are the ones most likely to decide "
    "the review. The rest are organised by theme so you can find them under pressure."
))

story.append(H1("The ten questions that decide the grade"))
story.append(ask_box(
    "You are just using a TGNN and applying it to a dataset. What is the innovation?",
    "“We are not claiming that temporal graph networks are new, and we are not claiming to invent graph-based "
    "lateral-movement detection. The innovation is the **specific selective-fusion mechanism and the way we test "
    "it**: risk is seeded only when two frozen experts agree above training percentiles; the gate is a convex "
    "combination that starts at the plain average; the control uses the **same checkpoints** with fixed 0.5 "
    "averaging; and the protocol prevents same-timestamp and future leakage. The contribution is the controlled "
    "evidence, not the architecture alone.”"
))
story.append(ask_box(
    "In how much time is a computer evaluated to be a compromised node?",
    "“The system does not declare a host compromised. It scores authentication events and raises alerts; an analyst "
    "decides. The detection-delay metric is defined as the first alerted malicious timestamp minus the first "
    "malicious timestamp, in the dataset's relative seconds. In many current runs the alert budget is strict enough "
    "that no malicious event is alerted, so the delay is **not estimable** and the field is empty. We do not invent "
    "a number. Phase II measures streaming scoring latency and end-to-end alert latency.”"
))
story.append(ask_box(
    "Can this run in real time and integrate with our SIEM?",
    "“The current evidence is **offline chronological replay**, not a live deployment. The model interface is "
    "streaming-compatible — score the timestamp, then commit state — but Phase II still has to measure per-event "
    "p50/p95 latency, handle late and out-of-order events, and build the SIEM/SOAR connector. We will not claim "
    "real-time operation until those measurements exist.”"
))
story.append(ask_box(
    "Is the hybrid actually implemented, or is it only a proposal?",
    "“The report presents it as proposed Phase-II work because the full measured comparison is not complete. A "
    "prototype exists in the repository, including the frozen-expert trainer and the risk-aware gate. A first small "
    "synthetic background was inconclusive — the hybrid did not separate from plain fusion — so we keep the claim "
    "open. That is the honest status.”"
))
story.append(ask_box(
    "Your GRU beats TGN on LANL. Why should we believe the graph model helps?",
    "“On this subset, the graph model does **not** automatically help; that is one of our findings. TGN mean AP is "
    "0.1009 versus GRU 0.1458, and the TGN interval is very wide. The hypothesis is that the two models make "
    "different errors and a selective combination may help. Phase II tests that against the matched average. If it "
    "does not help, we report a negative result.”"
))
story.append(ask_box(
    "What is the difference between your work and Bowman et al. or Jbeil?",
    "“Those works establish graph-based and temporal-graph-based lateral-movement detection. We do not claim to "
    "invent that. Our difference is the **risk-aware convex fusion of a frozen graph expert and a frozen sequence "
    "expert**, the **agreement-gated risk seed**, the **matched plain-fusion control**, and the **causal protocol** "
    "that separates real event ranking from synthetic path/technique generalisation.”"
))
story.append(ask_box(
    "What exactly is your risk score? Is it a probability?",
    "“No. Risk is a **bounded investigation priority in [0, 1]**, not a probability of compromise and not a label. It "
    "is seeded only when both experts exceed their 95th-percentile training references, it decays with a 1,800-second "
    "time constant, and it propagates along observed edges with a 0.8 factor. It is an input to the gate, not an "
    "additive bonus to the event score.”"
))
story.append(ask_box(
    "How do you prove there is no future leakage?",
    "“Three mechanical checks. First, features are computed with **transform then observe**, so the batch sees only "
    "past state. Second, every scorer separates **score_before_observe** from **observe**, and equal timestamps are "
    "scored atomically. Third, the evaluator saves a **parameter fingerprint** before test replay and fails if the "
    "weights change. The threshold is chosen on validation only.”"
))
story.append(ask_box(
    "Why is average precision the main metric? Why not accuracy?",
    "“Because positives are roughly 700 out of 155,700 selected events. A model that predicts normal for everything "
    "is about 99.55% accurate and useless. AP summarises the precision–recall ranking across thresholds. We also "
    "report precision, recall, F1, false alerts per million, and detection delay at fixed alert budgets, because an "
    "analyst needs an operating point.”"
))
story.append(ask_box(
    "What happens if the hybrid does not beat plain fusion?",
    "“We report it. The experiment has a pre-specified falsification test: no supported paired AP improvement means "
    "the gate did not help. The legacy STAR negative result already shows we will report an uncomfortable outcome. "
    "A well-controlled negative result is still a contribution.”"
))

# ---------------------------------------------------------------------------
story.append(CondPageBreak(260))
story.append(H1("Fundamentals"))
for q, a in [
    ("What is lateral movement?",
     "An attacker using stolen credentials to move from host to host inside a network. Each login can look ordinary; the sequence and direction reveal the intrusion. MITRE ATT&CK TA0008 is the standard reference."),
    ("What is a node and what is an edge here?",
     "A node is a host. A directed edge is an authentication from a source host to a destination host at a timestamp. The graph is temporal because the same pair at different times is a different event."),
    ("Why does the graph need to be directed?",
     "Because A→B and B→A are different movements. A workstation authenticating to a server is not the same as the server authenticating back. Direction is part of the evidence."),
    ("What is a temporal graph network?",
     "A model that keeps per-node state and updates it as time-stamped events arrive, using time encoding and neighbour messages. TGN is the specific family used here."),
    ("What is the difference between TGN, GRU, and GraphSAGE in this project?",
     "TGN uses temporal memory, time encoding, edge features, and recent neighbours. GRU reads the recent event sequence from one source host. GraphSAGE uses graph neighbourhood structure without the same per-event temporal memory. They are different inductive biases."),
    ("What is an anomaly score?",
     "A ranking score where higher means more suspicious. In TGN it is 1 minus the predicted probability that the observed link is normal. It is not a calibrated probability of attack."),
    ("Why is it 1 minus sigmoid?",
     "The network is trained to assign high normality to observed links and low normality to corrupted links. The anomaly score is the complement of that normality probability."),
    ("What is a time-respecting path?",
     "A sequence of observed directed edges where each step occurs after the previous one, within an allowed gap, and the destination of one step is the source of the next. It is a candidate path hypothesis, not confirmed ground truth."),
    ("What is a multi-stage attack?",
     "A progression through several hosts or stages rather than a single event: initial access, credential use, pivoting, and further movement. The project focuses on the authentication evidence of that progression."),
    ("What is the difference between event-level and path-level evaluation?",
     "Event-level asks whether malicious authentication events are ranked above benign ones. Path-level asks whether the reconstructed sequence matches the true attack path. LANL supports the first; AuthChain supports the second."),
]:
    add(story, qa_block(q, a))

story.append(PageBreak())
story.append(H1("Data and labels"))
for q, a in [
    ("What dataset do you use?",
     "LANL Comprehensive Multi-Source Cyber-Security Events for real authentication events and red-team labels, and AuthChain, a synthetic multi-hop benchmark, for controlled path and held-out-technique truth."),
    ("How many events are in the paper-scale run?",
     "155,700 selected events: 5,000 train, 100,000 validation, and 50,700 test. These are selected subsets, not the full LANL corpus."),
    ("How many labelled malicious events?",
     "700 matched labelled events out of 749 raw label rows: 715 unique after de-duplication, 700 matched, 14 unmatched, and 1 ambiguous. The report states these counts explicitly."),
    ("Why so few positives?",
     "The selected benchmark is intentionally enriched but still extremely imbalanced. The small positive set is the main reason for five seeds, confidence intervals, and AP-first reporting."),
    ("Is 700 enough to train a deep model?",
     "The experts are trained with self-supervised link prediction, so they do not require 700 labelled positives. The labels are used for validation selection and final evaluation. The small labelled set limits statistical power, not the training signal."),
    ("What are the unmatched and ambiguous labels?",
     "Raw label rows that could not be matched to a unique authentication event, or that were ambiguous between events. They are reported, not silently discarded. This is part of the audit trail."),
    ("What is AuthChain?",
     "A synthetic multi-hop scenario generator with four held-out attack techniques and complete path truth. It is used for controlled generalisation tests, not as evidence of real-network performance."),
    ("Why not use only real data?",
     "Real LANL data lacks complete multi-hop path truth and technique-family labels. Without a controlled benchmark, path recovery and unseen-technique claims cannot be evaluated. The project keeps the two evidence streams separate."),
    ("How do you handle class imbalance?",
     "Average precision is primary; alert budgets control the operating point; negative sampling is temporally valid; and false alerts are reported per million. Accuracy is never used as a headline."),
    ("What does “label-0” mean in the false-alert denominator?",
     "It means events without a positive label in the selected benchmark, not confirmed benign events. The report says this because LANL labels are incomplete. The denominator is stated explicitly."),
    ("Does the model see labels during training?",
     "No for the self-supervised experts and the fusion head. Validation labels select checkpoints only. Test labels are used after replay to compute metrics. Supervised baselines are reported separately."),
    ("How do you sample negative edges?",
     "Temporally valid destinations sampled from hosts visible at that time, excluding the true destination and already-seen edges. A hard-negative variant exists for the legacy experiments. The sampler never sees the current timestamp's edges."),
]:
    add(story, qa_block(q, a))

story.append(PageBreak())
story.append(H1("Method and leakage"))
for q, a in [
    ("What is the gate formula?",
     "gate = sigmoid(MLP([pG, pS, role, path, risk])); score = gate × pG + (1 − gate) × pS. The score is a convex combination, so it stays between the two expert scores."),
    ("Why freeze the experts?",
     "To make the comparison fair and interpretable. The control uses the identical checkpoints with fixed 0.5 averaging, so a gain cannot come from a stronger expert. It also prevents the gate from influencing its own future risk input."),
    ("What is the matched control?",
     "The same two frozen experts, the same features, the same threshold protocol, and the same test stream, with the gate fixed at 0.5. It is the same class with `fusion='average'`, not a different model."),
    ("Why does the gate start at 0.5?",
     "The final layer is zero-initialised, so the untrained gate is exactly the mean control. Training must earn any departure from the average. This is a deliberate fairness detail."),
    ("What does the gate see?",
     "Two expert scores, six history/role features, two risk values (source and destination), and a flow-coverage slot. The flow slot is zero in Phase I and reserved for Phase II."),
    ("How is risk seeded?",
     "Only when the minimum of the two expert percentiles exceeds 0.95. The joint excess is clipped to [0,1]. One over-confident expert cannot seed risk alone."),
    ("Why the minimum, not the average?",
     "Because agreement is the point. The minimum requires both experts to be extreme; an average would let one expert drag the other into a seed."),
    ("What do the 1,800 seconds and 0.8 mean?",
     "Risk decays exponentially with a 1,800-second time constant and a destination inherits at most 80% of its source's current risk. These are design parameters, not learned probabilities."),
    ("Does risk directly increase the score?",
     "No. Risk is an input to the gate. The gate output is a convex weight, so risk can shift trust but cannot manufacture a high score."),
    ("How do you handle equal timestamps?",
     "All events at the same timestamp are scored in one atomic batch against the same past state; updates are committed together afterwards. The code raises an error if a timestamp is reused or read before its update."),
    ("How do you choose the alert threshold?",
     "Only from validation scores, using the configured alerts-per-million budget. The test set is replayed once with that fixed rule. Ties are handled with inclusive or strict semantics so the achieved validation count does not exceed the target."),
    ("What is the checkpoint fingerprint check?",
     "Before and after test replay, the evaluator hashes the model parameters. If they differ, it raises an error. This proves the model did not keep learning during the test replay."),
    ("Why not train end-to-end?",
     "End-to-end training would confound the fusion gain with stronger experts and would let the gate influence its own risk input. The frozen-expert design is the controlled experiment."),
    ("How is the gate trained?",
     "On cached frozen-expert inputs with a self-supervised link-corruption objective. Validation AP selects the best epoch. The loss never reads labels."),
]:
    add(story, qa_block(q, a))

story.append(PageBreak())
story.append(H1("Results and metrics"))
for q, a in [
    ("What is the headline LANL result?",
     "GRU mean AP 0.1458 versus TGN 0.1009 on the saved five-seed matrix. TGN did not automatically beat the sequence model. The legacy STAR-TGN is 0.0543. The proposed hybrid is the Phase-II measurement."),
    ("Why is the TGN result unstable?",
     "The five-seed AP standard deviation is about 0.149, versus 0.035 for GRU. One seed behaves very differently. The wide interval is the honest representation; a single-seed number would mislead."),
    ("What is the AuthChain result?",
     "Five-seed, four-technique means: TGN 0.3635, GRU 0.3625, raw mean fusion 0.3934. Legacy STAR-TGN 0.2789 and STAR v2 0.2878. These are preliminary synthetic results, not a real-network claim."),
    ("Doesn't raw fusion at 0.3934 prove the combination works?",
     "No. It is an exploratory mean fusion, not the proposed selective gate, and it is not the matched Phase-II experiment. It motivates the hypothesis; it does not test it."),
    ("What is the ablation result?",
     "TGN no-time collapses to 0.0236 AP, so time matters. TGN no-memory is 0.0420, so memory contributes. TGN no-edge-features is 0.1039, slightly above full TGN, suggesting the current edge encoding is harmful on this subset."),
    ("What is the best AP in the regenerated package?",
     "0.1986 for TGN without edge features. That is a diagnostic on a different subset and protocol, not directly comparable to the five-seed table. Do not mix the sources."),
    ("What is the best F1 in the regenerated package?",
     "0.0569 for TGN without time encoding. That is an operating-point result, not a ranking result. AP remains primary."),
    ("Why can F1 be zero at a strict budget?",
     "Because the threshold is deliberately high so the alert volume is controlled. If no positive event clears the threshold, recall and F1 are zero even when AP is informative. This is expected in extreme imbalance."),
    ("What is false alerts per million?",
     "The number of alerted events without a positive label, per million label-0 events. Label-0 means unlabelled, not confirmed benign. It is an operational volume metric, not a precision estimate."),
    ("What is detection delay?",
     "The first alerted malicious timestamp minus the first malicious timestamp, in relative seconds. It is only defined when at least one malicious event is alerted; many current runs have zero observed, so the delay is not estimable."),
    ("What is the runtime?",
     "In the regenerated package: Pair Rarity 31.4 s, GraphSAGE 87.1 s, GRU 157.1 s, TGN 474.9 s, Isolation Forest 675.3 s. These are whole-test replay times, not per-event streaming latency."),
    ("Why is TGN so expensive?",
     "It maintains per-node memory and neighbour context and performs message passing per batch. The cost is part of the engineering trade-off; it is not automatically justified if the ranking is worse."),
    ("Can these numbers be reproduced?",
     "Yes, from saved predictions and artifacts. The results package is regenerated from the run directories, and the run validation checks artifact hashes. The exact cloud matrix is the Phase-II deliverable."),
    ("What should I quote if the jury asks for one number?",
     "Quote the result with its source and budget: “On the saved five-seed LANL matrix, GRU mean AP is 0.1458 and TGN is 0.1009; the proposed hybrid is not yet measured.” Never quote a number without its source."),
]:
    add(story, qa_block(q, a))

story.append(PageBreak())
story.append(H1("Engineering, demo, and deployment"))
for q, a in [
    ("What is actually running in the demo?",
     "A self-contained dashboard that replays a simulated event stream with the same visual language as the planned product: KPIs, a live graph, a risk leaderboard, model comparison bars, alerts, and an evidence panel. It is labelled simulated; it is not connected to a trained model."),
    ("Does the demo use real model predictions?",
     "The HTML demo is simulated for presentation reliability. The repository also has an API and Next.js replay interface that read saved run artifacts. If asked, distinguish the simulated concept demo from the artifact-backed replay."),
    ("What are the API endpoints?",
     "The prototype exposes run summaries, event scores, alerts, paths, and evidence data. The exact routes are in the FastAPI app; the dashboard consumes them. The API reads saved artifacts and does not train."),
    ("How do you run the application?",
     "From the project root: `.\\start_app.ps1` launches the API and dashboard; `.\\start_hybrid.ps1` launches the hybrid evidence view. The README has the exact ports and verification commands."),
    ("What if the live demo fails?",
     "Use the screenshots in this guide and the saved artifacts. The demo is an illustration, not the evidence. Never debug a live system in front of the jury; switch to the saved result and explain it."),
    ("What are the system requirements?",
     "Python 3.11 environment with PyTorch and the project dependencies; Node.js for the dashboard; a browser. Training is intended for cloud GPU, not a laptop. The API and dashboard can run locally."),
    ("How is the dashboard secured?",
     "It is a local research prototype, not an internet-facing service. Phase II would need authentication, authorization, audit logging, and network isolation before any deployment. Do not claim production security."),
    ("What about privacy and ethics?",
     "The data are network authentication metadata, not content. A real deployment would require access controls, retention policy, analyst oversight, and false-alert handling. The project's output is decision support, not autonomous blocking."),
    ("What happens on unseen hosts?",
     "The graph model can handle unseen nodes through its feature and neighbour representation, but the risk references are training-based. Phase II tests unseen-host behaviour explicitly. We do not claim zero-shot perfection."),
    ("What happens with missing flows?",
     "Phase II adds an explicit missing-flow state and a no-flow control. In Phase I, flow features are not used at all, so there is no silent imputation."),
    ("How does this integrate with a SIEM?",
     "The planned path is: ingest authentication and flow events, score in timestamp order, write alerts and evidence to a queue or API, and let the SIEM display or route them. That connector is Phase-II engineering, not a current claim."),
    ("Can it run on streaming data?",
     "The interface is compatible with streaming in principle: score the batch, then commit. But the current evaluation is offline replay. Phase II must measure per-event latency, handle late events, and test backpressure before the word “streaming” is used."),
]:
    add(story, qa_block(q, a))

story.append(PageBreak())
story.append(H1("Phase II, criticism, and soft questions"))
for q, a in [
    ("What are the Phase-II research questions?",
     "RQ1: does the learned gate beat plain averaging? RQ2: does selective risk add beyond novelty and history? RQ3: does flow context add when all models have matched access? RQ4: does behaviour generalise to held-out techniques and a changed benign background?"),
    ("What is the timeline?",
     "Six ordered milestones: audit/cloud, hybrid, flow integration, comparisons/ablations, evidence/verification, paper/demo. The schedule follows the department calendar; the deck deliberately does not invent dates."),
    ("What is the budget?",
     "USD 100 total: USD 70 compute, USD 10 storage/transfer, USD 20 reserve. No laptop model training. Jobs are checkpointed and stop at the allowance."),
    ("What if the results are negative?",
     "We report them. The experiment has pre-specified falsification tests, and the legacy STAR result already shows we will report an uncomfortable outcome. A controlled negative result is a contribution."),
    ("What is the publication plan?",
     "An IEEE-style manuscript with the problem, related work, exact method, protocol, measured comparisons, ablations, resource measurements, and limitations. Venue selection is a later team decision; the first draft does not depend on a positive result."),
    ("Why not use a transformer or an LLM?",
     "The task is structured event ranking under strict causality and a small compute budget, not text generation. A transformer is a possible sequence encoder, but it would not answer the fusion-and-risk question by itself. The project deliberately compares simpler, interpretable experts first."),
    ("Why not use a supervised model?",
     "Labels are extremely sparse and incomplete. The experts are trained self-supervised so they can learn from the event stream; supervised baselines are reported separately with their label access stated."),
    ("What is the biggest limitation?",
     "The real dataset lacks complete path truth and has a small positive set. The synthetic benchmark is not a deployment. The hybrid is not yet measured at paper scale. These are stated, not hidden."),
    ("What would you do with more time and compute?",
     "Complete the five-seed hybrid matrix, add flow context and a no-flow control, measure streaming latency, and test a revised edge encoder. The protocol is already designed; the constraint is compute."),
    ("What is the one thing you learned?",
     "That complexity is not evidence. TGN did not automatically beat a GRU, and the legacy risk mechanism hurt. The project became stronger when it moved from “build a complex model” to “test a narrow claim against a fair control.”"),
    ("How would you explain this to a non-technical person?",
     "“We watch who logs in to which computer and in what order. A single login can look normal, but a chain of them can reveal an intruder. We score the chain, show the evidence, and test whether combining two kinds of analyst improves the warning.”"),
    ("What are you most proud of?",
     "The reproducibility and the honesty: the pipeline, the causal checks, the immutable artifacts, and the willingness to report that the legacy model underperformed."),
    ("What would make you stop the project?",
     "If the controlled experiment showed the gate cannot improve on the matched average and the ablations showed no mechanism effect, the research question would be answered negatively. We would still publish the evidence, but we would not keep adding components to chase a positive result."),
    ("Any final sentence for the jury?",
     "“We are not asking you to believe that temporal graph networks are new. We are asking you to check a fair test: the same frozen experts, a matched average, a leakage-free protocol, and a result we will report either way.”"),
]:
    add(story, qa_block(q, a))

# ===========================================================================
# PART 7 — DEMO DASHBOARD
# ===========================================================================
story.append(PageBreak())
story.append(section_banner("07", "The demo dashboard",
                            "What the final product looks like, what each panel means, and the two-minute demo script."))
story.append(space(10))
story.append(P(
    "The dashboard is a **concept demo of the evidence experience**, not a live model. It uses a simulated event "
    "stream so the presentation cannot be derailed by a training job, a network call, or a missing artifact. The "
    "visual language is the same one the planned product uses: a chronological event feed, a live host graph, a "
    "risk leaderboard, model comparison, alert selection, and an evidence panel. The file is "
    "`demo/demo_dashboard.html`; the screenshot below is embedded in this guide so you can present even if the "
    "browser fails."
))
story.extend(img(ROOT / "demo" / "demo_dashboard.png",
                 "Figure 16. The demo dashboard in snapshot mode. The layout is deliberately SOC-like: the analyst "
                 "sees the stream, the graph, the ranking, the model comparison, and the evidence in one screen.",
                 max_h=470, border=True))

# ---------------------------------------------------------------------------
story.append(PageBreak())
story.append(H1("7.1  Panel-by-panel walkthrough"))
story.append(data_table(
    ["Panel", "What it shows", "What to say"],
    [
        ["Top KPI strip", "Events processed, alerts raised, high-risk hosts, current threshold, replay status.", "“This is the operational summary: volume, alert load, and the current sensitivity.”"],
        ["Live event stream", "Source → destination, timestamp, event type, score, alert flag.", "“Each row is an authentication event, scored before its state is committed.”"],
        ["Host graph", "Directed host-to-host edges; alert edges highlighted; risk halos.", "“The graph shows the path hypothesis, not just isolated alerts.”"],
        ["Risk leaderboard", "Hosts ranked by current bounded risk and last evidence.", "“Risk is a decaying investigation priority, not a compromise verdict.”"],
        ["Model comparison", "AP bars for the compared models, with the source label.", "“This is the measured comparison; the demo does not invent a new model number.”"],
        ["Alert / evidence panel", "Selected alert, expert scores, gate weight, risk inputs, supporting events.", "“This is the audit trail an analyst needs to trust or reject the alert.”"],
        ["Replay controls", "Play, pause, step, speed, reset, snapshot.", "“The demo is deterministic and replayable; snapshot mode is for presentation.”"],
        ["Threshold slider", "Changes the alert budget / sensitivity.", "“The threshold is an operating choice; the model ranking stays the same.”"],
    ],
    [98, 228, CONTENT_W - 326],
    size=7.2,
))
story.append(space(4))
story.append(key_box(
    "The dashboard's job is to answer three analyst questions in one screen: **what happened, why is it suspicious, "
    "and what should I look at next?** If a panel does not answer one of those, it is decoration.",
    title="The design principle"
))
story.append(H3("Likely jury questions"))
story.append(ask_box(
    "Is this dashboard connected to the model?",
    "This HTML demo is **simulated** for presentation reliability. The repository also has an artifact-backed API "
    "and Next.js replay view that read saved predictions. The concept and the evidence path are separate; I will not "
    "claim the demo is a live detector."
))
story.append(ask_box(
    "Why show a simulated demo instead of a real run?",
    "Because the review is about the method and the evidence, and a live training job is not reproducible in a "
    "demo. The simulation shows the intended analyst experience; the measured results are in the report and the "
    "saved artifacts."
))
story.append(ask_box(
    "What would it take to make this production?",
    "Streaming ingestion, authentication and authorization, audit logging, latency measurement, drift monitoring, "
    "analyst feedback, and a SIEM/SOAR connector. Phase II builds the evidence path and measures latency; production "
    "hardening is beyond the project scope."
))

# ---------------------------------------------------------------------------
story.append(PageBreak())
story.append(H1("7.2  The two-minute demo script"))
story.append(P(
    "Open `demo/demo_dashboard.html?snapshot` (or the screenshot in this guide). Do not narrate every panel. Tell a "
    "single story: an attacker moves from a workstation to a server to a domain controller, and the dashboard shows "
    "the evidence."
))
for i, step in enumerate([
    "**Start at the top:** “This is a replay of authentication events. The KPI strip shows volume, alerts, and the current threshold. The threshold is an operating choice, not a model change.”",
    "**Point at the stream:** “Each row is scored before the state update. The score is the anomaly score from the frozen experts plus the gate.”",
    "**Point at the graph:** “The highlighted edges are alerts. The path builder joins them only when the direction and time gap are valid. This is a hypothesis, not confirmed ground truth.”",
    "**Point at the evidence panel:** “Here are the two expert scores, the gate weight, the risk inputs, and the events that support the alert. An analyst can accept or reject it.”",
    "**Point at the model bars:** “This is the measured comparison, labelled by source. The demo does not invent a new result.”",
    "**Close:** “The point of the dashboard is not the animation. It is that every alert is traceable to events, scores, and a path. That is what makes the system auditable.”",
], 1):
    story.append(Paragraph(md(step), S["num"], bulletText=f"{i}."))
story.append(space(4))
story.append(say_box(
    "If you have only 30 seconds: “This is the evidence experience. The model ranks events, the path builder connects "
    "alerts under time constraints, and the analyst sees the scores and the supporting events. The demo is "
    "simulated; the measured results are separate.”"
))
story.append(H3("Demo do and do not"))
story.append(do_box(
    "Say “simulated demo” once, early. Say “saved artifacts” when you mean the measured results. Point at the source "
    "label on every number. Keep the demo under two minutes."
))
story.append(warn_box(
    "Do not say “this is live,” “this is the model running,” or “this is real attack data.” The demo is a concept "
    "with a simulated stream. One overclaim here can undo the credibility of the entire results section."
))

# ---------------------------------------------------------------------------
story.append(PageBreak())
story.append(H1("7.3  If the demo fails"))
story.append(data_table(
    ["Failure", "Recovery"],
    [
        ["Browser will not open the file", "Use the screenshot on the previous page. It contains the same panels."],
        ["Animation is too fast / slow", "Use snapshot mode (`?snapshot`) or the screenshot; the story does not depend on motion."],
        ["The jury asks for a different threshold", "Explain that the ranking is fixed and the threshold is an operating choice; show the slider in the HTML if it works, otherwise describe it."],
        ["The jury asks for a real event", "Point at the evidence panel and the saved artifacts; do not improvise a data story."],
        ["The projector crops the screen", "Use the screenshot at full width; the key panels are the graph and the evidence panel."],
    ],
    [160, CONTENT_W - 160],
))
story.append(space(4))
story.append(callout(
    "The fallback sentence",
    "“The live demo is not cooperating, so I will use the saved screenshot. The panels are the same: event stream, "
    "graph, risk ranking, evidence. The measured results are in the report and do not depend on the demo.”",
    bg="#f0fdf4", border="#059669", icon="▸",
))

# ===========================================================================
# PART 8 — CHEAT SHEET
# ===========================================================================
story.append(PageBreak())
story.append(section_banner("08", "The last-minute sheet",
                            "If you read nothing else before walking in, read this."))
story.append(space(10))
story.append(H1("8.1  The project in six lines"))
for i, item in enumerate([
    "**Problem:** lateral movement is a sequence across hosts and time; single logins look ordinary.",
    "**Representation:** hosts are nodes; authentications are directed time-stamped edges; past-only state.",
    "**Models:** Pair Rarity, Isolation Forest, GRU, GraphSAGE, TGN, three TGN ablations.",
    "**Phase-I finding:** TGN did not automatically beat GRU on LANL; the legacy STAR risk mechanism hurt.",
    "**Phase-II proposal:** frozen TGN + frozen GRU + learned convex gate + agreement-gated risk vs matched plain averaging.",
    "**Claim boundary:** offline research prototype; synthetic and LANL evidence separate; no real-time or zero-day claim.",
], 1):
    story.append(Paragraph(md(item), S["num"], bulletText=f"{i}."))
story.append(space(4))
story.append(H1("8.2  Twenty numbers, with their source"))
story.append(data_table(
    ["Number", "Meaning", "Source"],
    [
        ["155,700", "Selected LANL events (5,000 / 100,000 / 50,700).", "Report dataset statistics."],
        ["700", "Matched labelled events; 749 raw → 715 unique → 700 matched.", "Report dataset statistics."],
        ["0.3635 / 0.3625", "AuthChain 5-seed mean AP: TGN / GRU.", "Saved 5-seed matrix."],
        ["0.3934", "AuthChain exploratory raw mean fusion (not the proposed gate).", "fusion_summary.csv."],
        ["0.2789 / 0.2878", "AuthChain legacy STAR-TGN / STAR v2 mean AP.", "Saved 5-seed matrix."],
        ["0.1458 / 0.1009", "LANL 5-seed mean AP: GRU / TGN.", "lanl_final_summary.csv."],
        ["0.0543", "LANL 5-seed legacy STAR-TGN mean AP.", "gate_verdict_5seed_final.json (G4)."],
        ["0.1065 / 0.0912", "Regenerated 3-seed LANL mean AP: GRU / TGN.", "results/summary.md."],
        ["0.1986", "Regenerated 3-seed best AP: TGN no edge features.", "results/summary.md."],
        ["0.0569", "Regenerated 3-seed best F1: TGN no time.", "results/summary.md."],
        ["10 / 100 / 1,000", "Validation alert budgets per million events.", "configs/paper.yaml."],
        ["0.95", "Risk agreement percentile.", "hybrid_state.py."],
        ["1,800 s", "Risk decay time constant.", "hybrid_state.py."],
        ["0.8", "Risk propagation factor.", "hybrid_state.py."],
        ["0.25", "Risk seed scaling threshold for full propagation.", "hybrid_state.py."],
        ["11", "Gate input dimension.", "star_tgn_hybrid.py."],
        ["31.4 / 87.1 / 157.1 / 474.9 / 675.3 s", "Runtime: rarity / GraphSAGE / GRU / TGN / Isolation Forest.", "Regenerated 3-seed package."],
        ["5 + 3", "Five main models + three TGN ablations.", "configs/paper.yaml."],
        ["USD 100", "Phase-II total cloud budget (70 / 10 / 20).", "PPT slide 10 / report."],
        ["4", "Research questions (fusion, risk, flow, generalisation).", "Report §3."],
    ],
    [108, 250, CONTENT_W - 358],
    size=7.1,
))
story.append(CondPageBreak(300))
story.append(H1("8.3  Slide-to-script map"))
story.append(data_table(
    ["Slide", "One-line purpose", "The sentence to land"],
    [
        ["1", "Title and team", "“Phase I is the foundation; the hybrid is the Phase-II test.”"],
        ["2", "Problem", "“The signal is the ordered path, not a single login.”"],
        ["3", "Abstract and objectives", "“Four objectives; the hybrid is proposed, not yet measured.”"],
        ["4", "Literature and gap", "“The gap is a controlled test of selective fusion, not another graph model.”"],
        ["5", "Approach", "“Freeze the experts, then learn the gate.”"],
        ["6", "Architecture", "“Read history, score the batch, then update state.”"],
        ["7", "Hybrid", "“Same experts, matched average, learned gate.”"],
        ["8", "Progress", "“The pipeline is built; the final comparison is Phase II.”"],
        ["9", "Data and evaluation", "“LANL event ranking and AuthChain path truth are separate.”"],
        ["10", "Milestones", "“Protocol first, then the hybrid, then the matrix.”"],
        ["11", "Conclusion", "“A fair test, reported either way.”"],
    ],
    [42, 150, CONTENT_W - 192],
))
story.append(space(4))
story.append(H1("8.4  Lines to use and lines to avoid"))
story.append(data_table(
    ["Use this", "Not this"],
    [
        ["“The system ranks events and raises alerts.”", "“The system detects compromised hosts.”"],
        ["“Average precision is the primary ranking metric.”", "“The model is 99% accurate.”"],
        ["“The hybrid is proposed for Phase II.”", "“The hybrid is proven.”"],
        ["“Synthetic held-out techniques.”", "“Zero-day detection.”"],
        ["“Offline chronological replay.”", "“Real-time detection.”"],
        ["“Risk is a bounded investigation priority.”", "“Risk is the probability of compromise.”"],
        ["“The matched control averages the same experts.”", "“We compare with a weaker baseline.”"],
        ["“The legacy mechanism underperformed.”", "“The old model was bad.”"],
    ],
    [CONTENT_W / 2, CONTENT_W / 2],
))
story.append(CondPageBreak(300))
story.append(H1("8.5  The 60-second recovery plan"))
story.append(P(
    "If you blank, do not apologise and do not invent. Walk through these five sentences in order. They cover the "
    "problem, the method, the evidence, the boundary, and the plan."
))
story.append(say_box(
    "“Lateral movement is a sequence problem: individual logins look ordinary, but the order across hosts reveals "
    "the intrusion. We represent hosts as nodes and authentications as directed time-stamped edges, and we score "
    "each event against past state only. Phase I built the pipeline and compared TGN with GRU, GraphSAGE, Isolation "
    "Forest, and pair rarity; the evidence shows that complexity alone did not win and the legacy risk mechanism "
    "hurt. The proposed STAR-TGN Hybrid combines a frozen graph expert and a frozen GRU expert with a learned gate "
    "and agreement-gated risk, and it is tested against a matched plain average. Phase II measures it and reports "
    "the outcome, positive or negative.”"
))
story.append(CondPageBreak(300))
story.append(H1("8.6  Final checklist"))
for item in [
    "Deck opens; the 11 slides are the version in `submission/`.",
    "Report PDF is available as a backup; do not read from it.",
    "Dashboard screenshot is embedded in this guide; the HTML opens in a browser.",
    "You can state the three-sentence version without notes.",
    "You can state one LANL number and one AuthChain number with their sources.",
    "You can answer the innovation question in 30 seconds.",
    "You can answer the detection-time question without inventing a latency.",
    "You can explain the matched control in one sentence.",
    "You can name the claim boundary: offline, synthetic separate, no real-time, no zero-day.",
    "You stop talking after the conclusion and let the jury ask.",
]:
    story.append(Paragraph(md(item), S["bullet"], bulletText="☐"))
story.append(space(4))
story.append(H2("8.7  Five hardest questions, one-line answers"))
story.append(P(
    "If you remember nothing else, these five lines keep the story consistent and honest."
))
story.append(data_table(
    ["Question", "The one-line answer"],
    [
        ["What is the innovation?",
         "Not TGN alone: a frozen two-expert design with a learned gate, a matched plain-average control, agreement-gated risk, and a leakage-free protocol."],
        ["How fast do you flag a compromised node?",
         "We rank events, not declare hosts compromised; delay is measured in LANL-relative seconds, and no real-time latency has been validated."],
        ["How do you know there is no leakage?",
         "Transform then observe, score before observe, validation-only thresholds, and a pre-test parameter fingerprint."],
        ["Why did TGN not win?",
         "With roughly 700 positives in 155,700 events, temporal complexity can overfit; GRU was competitive and the 5-seed intervals overlap."],
        ["What if the hybrid fails?",
         "We report the pre-specified falsification result; the legacy negative result already shows we report inconvenient outcomes."],
    ],
    [150, CONTENT_W - 150],
))
story.append(space(6))
story.append(callout(
    "The last thing to remember",
    "The jury is not testing whether you memorised the report. They are testing whether you understand what you "
    "measured, what you did not measure, and why the comparison is fair. Honesty plus a clear invariant is a "
    "stronger performance than a perfect-sounding claim.",
    bg="#eff6ff", border="#2563eb", icon="★",
))
story.append(space(8))
story.append(P("End of guide. Good luck.", "caption"))

# ---------------------------------------------------------------------------
# BUILD
# ---------------------------------------------------------------------------
doc.build(story)
print(f"Wrote {OUT}")

