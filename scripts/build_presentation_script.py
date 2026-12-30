"""Build the podium script for the presenter's assigned slides.

Scope: opening (slide 1), STAR-TGN architecture (slides 6-7), and preliminary
results (slide 8, with slide 9 as backup). The script is written to be spoken,
not read silently. All numbers keep the source label used in the main guide.
"""

from __future__ import annotations

import re
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate, CondPageBreak, Frame, KeepTogether, PageBreak, PageTemplate,
    Paragraph, Spacer, Table, TableStyle,
)

ROOT = Path(__file__).resolve().parents[1]
FONT_DIR = Path(__import__("matplotlib").get_data_path()) / "fonts" / "ttf"
OUT = ROOT / "study-material" / "Presentation_Script_Intro_Architecture_Results.pdf"

pdfmetrics.registerFont(TTFont("DejaVuSans", str(FONT_DIR / "DejaVuSans.ttf")))
pdfmetrics.registerFont(TTFont("DejaVuSans-Bold", str(FONT_DIR / "DejaVuSans-Bold.ttf")))
pdfmetrics.registerFont(TTFont("DejaVuSans-Oblique", str(FONT_DIR / "DejaVuSans-Oblique.ttf")))
pdfmetrics.registerFont(TTFont("DejaVuSansMono", str(FONT_DIR / "DejaVuSansMono.ttf")))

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


def st(name, **kw):
    base = dict(fontName="DejaVuSans", fontSize=9.5, leading=13.5, textColor=INK,
                spaceBefore=0, spaceAfter=0, alignment=TA_JUSTIFY)
    base.update(kw)
    return ParagraphStyle(name, **base)


S = {
    "body": st("body"),
    "body_left": st("body_left", alignment=TA_LEFT),
    "small": st("small", fontSize=8.4, leading=11.7, alignment=TA_LEFT),
    "tiny": st("tiny", fontSize=7.4, leading=9.8, alignment=TA_LEFT),
    "h1": st("h1", fontName="DejaVuSans-Bold", fontSize=20, leading=24, textColor=NAVY,
             spaceBefore=0, spaceAfter=7, alignment=TA_LEFT),
    "h2": st("h2", fontName="DejaVuSans-Bold", fontSize=14.5, leading=18, textColor=TEAL,
             spaceBefore=10, spaceAfter=4, alignment=TA_LEFT),
    "h3": st("h3", fontName="DejaVuSans-Bold", fontSize=10.8, leading=13.5, textColor=NAVY,
             spaceBefore=7, spaceAfter=3, alignment=TA_LEFT),
    "kicker": st("kicker", fontName="DejaVuSans-Bold", fontSize=8, leading=10,
                 textColor=TEAL, alignment=TA_LEFT),
    "script": st("script", fontSize=10.9, leading=15.8, alignment=TA_LEFT),
    "script_small": st("script_small", fontSize=10.2, leading=14.6, alignment=TA_LEFT),
    "callout_title": st("callout_title", fontName="DejaVuSans-Bold", fontSize=8.7, leading=11,
                        alignment=TA_LEFT, spaceAfter=2),
    "callout": st("callout", fontSize=9.2, leading=13.1, alignment=TA_LEFT),
    "stage": st("stage", fontName="DejaVuSans-Oblique", fontSize=8.7, leading=12,
                textColor=SLATE, alignment=TA_LEFT),
    "bullet": st("bullet", leftIndent=14, bulletIndent=2, spaceAfter=2.5,
                 fontSize=9.4, leading=12.9, alignment=TA_LEFT),
    "num": st("num", leftIndent=17, bulletIndent=3, spaceAfter=2.5,
              fontSize=9.2, leading=12.7, alignment=TA_LEFT),
    "table": st("table", fontSize=7.7, leading=9.9, alignment=TA_LEFT),
    "table_c": st("table_c", fontSize=7.7, leading=9.9, alignment=TA_CENTER),
    "table_h": st("table_h", fontName="DejaVuSans-Bold", fontSize=7.5, leading=9.3,
                  textColor=colors.white, alignment=TA_LEFT),
    "caption": st("caption", fontName="DejaVuSans-Oblique", fontSize=7.6, leading=9.9,
                  textColor=SLATE, alignment=TA_LEFT),
    "cover_tag": st("cover_tag", fontName="DejaVuSans-Bold", fontSize=8.5, leading=11,
                    textColor=CYAN, alignment=TA_LEFT),
    "cover_title": st("cover_title", fontName="DejaVuSans-Bold", fontSize=27, leading=33,
                      textColor=colors.white, alignment=TA_LEFT),
    "cover_sub": st("cover_sub", fontSize=11.4, leading=15.5,
                    textColor=colors.HexColor("#bae6fd"), alignment=TA_LEFT),
    "cover_small": st("cover_small", fontSize=8.4, leading=11.5,
                      textColor=colors.HexColor("#cbd5e1"), alignment=TA_LEFT),
    "end": st("end", fontName="DejaVuSans-Oblique", fontSize=8.4, leading=11,
              textColor=SLATE, alignment=TA_CENTER),
}


def esc(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def md(text: str) -> str:
    text = esc(text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(
        r"`(.+?)`",
        r'<font name="DejaVuSansMono" size="8.2" color="#0f766e">\1</font>',
        text,
    )
    return text.replace("\n", "<br/>")


def P(text, style="body"):
    return Paragraph(md(text), S[style] if isinstance(style, str) else style)


def H1(text):
    return P(text, "h1")


def H2(text):
    return P(text, "h2")


def H3(text):
    return P(text, "h3")


def space(h=6):
    return Spacer(1, h)


def callout(title, text, *, bg="#ecfeff", border="#0891b2", icon="◆", title_color=None,
            style="callout"):
    title_color = title_color or border
    inner = [
        Paragraph(f'<font color="{title_color}"><b>{icon} {esc(title)}</b></font>',
                  S["callout_title"]),
        Paragraph(md(text), S[style]),
    ]
    t = Table([[inner]], colWidths=[CONTENT_W])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(bg)),
        ("LINEBEFORE", (0, 0), (0, -1), 3.2, colors.HexColor(border)),
        ("BOX", (0, 0), (-1, -1), 0.35, colors.HexColor(border)),
        ("LEFTPADDING", (0, 0), (-1, -1), 9),
        ("RIGHTPADDING", (0, 0), (-1, -1), 9),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    t.hAlign = "LEFT"
    return t


def say(text, title="SAY THIS", style="script"):
    return callout(title, text, bg="#f0f9ff", border="#0e7490", icon="▶", style=style)


def stage(text):
    return callout("Stage direction", text, bg="#f8fafc", border="#94a3b8",
                   icon="▸", title_color="#475569", style="stage")


def warn(text, title="DO NOT SAY"):
    return callout(title, text, bg="#fef2f2", border="#dc2626", icon="!", style="stage")


def table(headers, rows, widths, *, size=7.4, header_size=7.3):
    data = [[Paragraph(md(str(h)), ParagraphStyle(
        "th", parent=S["table_h"], fontSize=header_size, leading=header_size * 1.25))
        for h in headers]]
    for row in rows:
        data.append([Paragraph(md(str(c)), ParagraphStyle(
            "td", parent=S["table"], fontSize=size, leading=size * 1.3))
            for c in row])
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("GRID", (0, 0), (-1, -1), 0.35, RULE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 2.2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.2),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
    ]))
    t.hAlign = "LEFT"
    return t


def section_banner(number, title, timing, subtitle):
    left = Paragraph(f'<font color="#22d3ee"><b>{number}</b></font>', ParagraphStyle(
        "banner_num", fontName="DejaVuSans-Bold", fontSize=24, leading=27,
        alignment=TA_CENTER))
    right = [
        Paragraph(esc(title), ParagraphStyle(
            "banner_title", fontName="DejaVuSans-Bold", fontSize=15.5, leading=19,
            textColor=colors.white, alignment=TA_LEFT)),
        Spacer(1, 2),
        Paragraph(esc(subtitle), ParagraphStyle(
            "banner_sub", fontSize=8.1, leading=10.6,
            textColor=colors.HexColor("#bae6fd"), alignment=TA_LEFT)),
    ]
    t = Table([[left, right]], colWidths=[58, CONTENT_W - 58])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), NAVY),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 11),
        ("RIGHTPADDING", (0, 0), (-1, -1), 11),
        ("TOPPADDING", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
    ]))
    t.hAlign = "LEFT"
    out = [t, space(3)]
    out.append(Paragraph(
        f'<font color="#0e7490"><b>TARGET {esc(timing)}</b></font>',
        ParagraphStyle("banner_time", fontName="DejaVuSans-Bold", fontSize=7.6,
                       leading=10, alignment=TA_LEFT)))
    return out


def bullets(items):
    return [Paragraph(md(x), S["bullet"], bulletText="•") for x in items]


def numbered(items):
    return [Paragraph(md(x), S["num"], bulletText=f"{i}.")
            for i, x in enumerate(items, 1)]


def footer(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(colors.HexColor("#e2e8f0"))
    canvas.setLineWidth(0.5)
    canvas.line(MARGIN, 30, PAGE_W - MARGIN, 30)
    canvas.setFont("DejaVuSans", 7.2)
    canvas.setFillColor(MUTED)
    canvas.drawString(MARGIN, 19, "Presentation script · Team 05 · Intro, architecture, preliminary results")
    canvas.drawRightString(PAGE_W - MARGIN, 19, f"Page {doc.page}")
    canvas.restoreState()


doc = BaseDocTemplate(
    str(OUT), pagesize=A4,
    leftMargin=MARGIN, rightMargin=MARGIN, topMargin=42, bottomMargin=42,
    title="Presentation Script — Intro, STAR-TGN Architecture, Preliminary Results",
    author="Team 05, VNRVJIET",
    subject="Podium script for the Phase-I external review",
)
frame = Frame(MARGIN, 42, CONTENT_W, PAGE_H - 84, id="body")
doc.addPageTemplates([PageTemplate(id="main", frames=[frame], onPage=footer)])

story = []

# ---------------------------------------------------------------------------
# COVER
# ---------------------------------------------------------------------------
cover = Table(
    [[Paragraph(
        '<font color="#22d3ee"><b>PHASE-I EXTERNAL REVIEW · PODIUM SCRIPT</b></font>',
        S["cover_tag"])],
     [Paragraph("Intro · STAR-TGN architecture · Preliminary results", S["cover_title"])],
     [Paragraph(
         "The exact words for your assigned slides, with timing, stage directions, "
         "transitions, and the questions you are most likely to get.", S["cover_sub"])],
     [Spacer(1, 14)],
     [Paragraph(
         "Team 05 · Department of CSE (AIML &amp; IoT), R&amp;AI · VNRVJIET<br/>"
         "Project guide: Ms. Ch. Divya · November 2026", S["cover_small"])]],
    colWidths=[CONTENT_W],
)
cover.setStyle(TableStyle([
    ("BACKGROUND", (0, 0), (-1, -1), NAVY_DARK),
    ("LEFTPADDING", (0, 0), (-1, -1), 24),
    ("RIGHTPADDING", (0, 0), (-1, -1), 24),
    ("TOPPADDING", (0, 0), (-1, -1), 12),
    ("BOTTOMPADDING", (0, 0), (-1, -1), 12),
    ("TOPPADDING", (0, 0), (0, 0), 28),
    ("BOTTOMPADDING", (0, -1), (-1, -1), 24),
]))
story.append(space(28))
story.append(cover)
story.append(space(12))
story.append(P(
    "**Use this at the podium.** The full 57-page review guide is the backup. "
    "This document contains only the sections you are presenting, in the order you will speak them.",
    "small",
))
story.append(space(7))
story.append(table(
    ["Your segment", "Slide", "Target time", "What must land"],
    [
        ["Opening", "1", "0:55", "Who you are, the problem, and the route through the deck."],
        ["STAR-TGN architecture", "6–7", "2:30", "Two frozen experts, one learned gate, a causal update order."],
        ["Preliminary results", "8 (+9 backup)", "1:45", "What is measured, on which package, and what it does not prove."],
        ["Handoff / close", "—", "0:10", "Stop cleanly and invite the next section or questions."],
    ],
    [105, 50, 62, CONTENT_W - 217],
))
story.append(space(6))
story.append(callout(
    "Assumption stated once",
    "This script assumes you open the deck on slide 1, present the architecture on slides 6–7, and return "
    "for the preliminary results on slide 8. If your allocation is different, each section still works as a "
    "standalone chunk; use the handoff lines to enter and leave cleanly.",
    bg="#fffbeb", border="#d97706", icon="i", title_color="#b45309", style="stage",
))
story.append(space(6))
story.append(P(
    "**The spine of the whole talk:** lateral movement is a sequence problem; we combine a temporal graph "
    "expert and a sequence expert with a learned gate; Phase I built the pipeline and measured the baselines, "
    "while the hybrid remains the Phase-II test.",
    "small",
))
story.append(PageBreak())

# ---------------------------------------------------------------------------
# RUN SHEET
# ---------------------------------------------------------------------------
story.append(P("RUN SHEET", "kicker"))
story.append(H1("Your five minutes, without panic"))
story.append(P(
    "Your sections are deliberately shaped as **claim → mechanism → evidence → boundary**. Do not read the "
    "slides. Use the slide as the place your hand points, not as a script."
))
story.append(space(3))
story.append(table(
    ["Segment", "Target", "First sentence", "Last sentence"],
    [
        ["Opening", "0:55", "“Good morning, respected members of the jury.”",
         "“I will return for the preliminary results.”"],
        ["Architecture", "2:30", "“The order of operations is the point.”",
         "“Same experts, one learned gate, a matched control.”"],
        ["Preliminary results", "1:45", "“Slide 8 separates what is built from what is measured.”",
         "“Phase II is the controlled test.”"],
    ],
    [78, 44, CONTENT_W * 0.40, CONTENT_W - 78 - 44 - CONTENT_W * 0.40],
))
story.append(space(5))
story.append(H2("Three rules for the podium"))
story.extend(numbered([
    "**Never read the slide.** The jury can read. Your job is to explain why the boxes are in that order.",
    "**Every number gets a source.** Say “on AuthChain” or “on the saved five-seed LANL matrix” before the number. "
    "If you cannot name the source, do not quote the number.",
    "**End each section with a handoff.** A clean handoff sounds more prepared than an extra sentence.",
]))
story.append(space(3))
story.append(callout(
    "If you blank, use this order",
    "**Problem → two experts → gate → evidence boundary → Phase II.** Say one sentence for each. "
    "That is the whole project in five breaths.",
    bg="#eff6ff", border="#2563eb", icon="★",
))
story.append(space(4))
story.append(H2("What you are not responsible for"))
story.append(P(
    "You are not defending every number in the report, the full literature review, the cloud budget, or the "
    "demo implementation. If a question goes there, answer the part you know and hand it over: "
    "“That is covered in the next section; I can take the architecture or the evidence boundary.”"
))
story.append(space(3))
story.append(callout(
    "If you also own slide 2 (Problem) — 35 seconds",
    "“Individual authentication events often look ordinary. What makes lateral movement visible is the ordered "
    "path: a workstation authenticates to a server, that server authenticates onward, and the sequence crosses "
    "host boundaries. Static signatures see one event at a time; a changing network also breaks fixed rules. "
    "So we need a model that keeps temporal state, ranks rare events under a controlled alert budget, and shows "
    "the evidence behind an alert.”",
    bg="#f0fdf4", border="#059669", icon="▸", title_color="#047857", style="script_small",
))
story.append(PageBreak())

# ---------------------------------------------------------------------------
# OPENING
# ---------------------------------------------------------------------------
story.extend(section_banner(
    "01", "Opening", "0:55",
    "Slide 1. Establish the team, the problem, and the route through the deck.",
))
story.append(space(4))
story.append(H2("What is on screen"))
story.append(P(
    "Slide 1 is the title, team, guide, department, and project title. There is nothing to explain on the slide "
    "itself. Your job is to make the first thirty seconds calm and specific."
))
story.append(stage(
    "Wait until the jury is settled. Stand still, feet planted. Do not read the title word by word. "
    "Look at the jury, not at the screen, for the first two sentences."
))
story.append(say(
    "Good morning, respected members of the jury. We are Team 05 from the Department of CSE, AIML and IoT, "
    "guided by Ms. Ch. Divya. Our project is **Temporal Graph Neural Network for Detecting "
    "Multi-Stage Lateral Movement and Generalizing to Unseen Network Attacks**.\n\n"
    "In Phase I we built a causal temporal pipeline, compared a temporal graph network with sequence and "
    "static-graph baselines, and separated real authentication evidence from a controlled synthetic benchmark. "
    "The proposed STAR-TGN Hybrid is the Phase-II test: can a graph expert and a sequence expert be combined "
    "selectively, better than simply averaging the same two experts?\n\n"
    "I will open the problem and the architecture. [Name] will cover the literature and approach, and I will "
    "return for the preliminary results."
))
story.append(space(3))
story.append(P(
    "**Pause.** Let “better than simply averaging the same two experts” sit for one second. That sentence is "
    "the question the whole review will judge."
))
story.append(H2("Optional: the team line"))
story.append(P(
    "If the jury expects each member to be introduced, add this after the first sentence. Do not list all four "
    "names if the slide is already visible and the chair is moving you along."
))
story.append(say(
    "Our team is Ch. Pranava Sri, M. Bala Rohith, Supriyo Senapati, and E. Deepak. I am [your name], and I will "
    "present the opening, the architecture, and the preliminary results.",
    "OPTIONAL SAY",
    "script_small",
))
story.append(H2("Handoff to the next speaker"))
story.append(say(
    "To set up the gap and the approach, I will hand over to [Name].",
    "HANDOFF",
    "script_small",
))
story.append(space(3))
story.append(do_not := warn(
    "Do not say “I will explain the whole project” or “this slide is just the title.” The first sentence should "
    "establish the problem and the evidence boundary, not apologise for the slide."
))
story.append(PageBreak())

# ---------------------------------------------------------------------------
# ARCHITECTURE
# ---------------------------------------------------------------------------
story.extend(section_banner(
    "02", "STAR-TGN architecture", "2:30",
    "Slides 6–7. The pipeline, the two experts, the gate, and the causal update order.",
))
story.append(space(3))
story.append(P(
    "**Do not start with the word “architecture.”** Start with the invariant: read history, score the whole "
    "timestamp, update state, move on. The boxes only make sense after that sentence."
))
story.append(H2("Slide 6 — the end-to-end path (about 55 seconds)"))
story.append(stage(
    "Trace the flow once with your hand, left to right. Point at the event stream, then the two experts, then "
    "the fusion head, then the state-update box at the end. Do not read the nine numbered boxes."
))
story.append(say(
    "The order of operations is the point. At each timestamp we first read the past state. Authentication events "
    "enter from the left; Phase II adds completed-flow context. We parse and validate them, build only past-looking "
    "features, and send the same event to two frozen experts: a temporal graph network with memory and attention, "
    "and a per-source GRU.\n\n"
    "Their scores go to the STAR fusion head, which decides how much to trust the graph expert versus the sequence "
    "expert. The alert threshold was chosen on validation data only. After the whole timestamp is scored, we build "
    "candidate paths, show the supporting evidence, and only then commit the memory and risk updates together. "
    "Nothing from time t is used to score time t."
))
story.append(space(2))
story.append(P(
    "**The sentence to land:** “Read history, score the batch, then update state.” Repeat it once. It is the "
    "causal invariant the jury will remember."
))
story.append(H2("Slide 7 — the hybrid in detail (about 1 minute 20 seconds)"))
story.append(stage(
    "Point to the graph expert when you say pG, the sequence expert when you say pS, the gate when you say alpha, "
    "and the risk block when you say decay. Slow down for the equation."
))
story.append(say(
    "Slide 7 zooms into the proposed model. The graph expert produces a graph score, pG. The sequence expert "
    "produces a sequence score, pS. The fusion head sees host roles, past path evidence, and the risk state before "
    "time t, and learns a gate alpha. The event score is alpha times pG, plus one minus alpha times pS.\n\n"
    "Risk is not added as a free bonus. It is a bounded investigation priority. It is seeded only when both experts "
    "agree above training percentiles, it decays with time, and it propagates only along observed edges. The exact "
    "constants are in the backup: decay is exp of minus delta t over 1,800 seconds, and propagation is 0.8.\n\n"
    "The experts are frozen before the fusion head is trained. That is deliberate. The proposed gate and the "
    "matched plain-average control use exactly the same pG and pS. Only the gate changes. That is how we isolate "
    "the contribution of selective fusion instead of confusing it with a better expert.\n\n"
    "After scoring time t, memory and risk are committed together. Then we move to the next timestamp."
))
story.append(space(2))
story.append(callout(
    "The one sentence that makes the design defensible",
    "“Same frozen experts, one learned gate, one matched plain-average control, and a causal update order.”",
    bg="#eff6ff", border="#2563eb", icon="★",
))
story.append(space(3))
story.append(H2("If you are cut to 40 seconds"))
story.append(say(
    "We freeze two experts: a temporal graph network and a per-source GRU. A small learned gate decides how much "
    "to trust each one, using host roles, past paths, and decayed risk. The same frozen experts are averaged in the "
    "control, so any gain is attributable to the gate. We score a whole timestamp before updating memory or risk. "
    "That is the entire architecture.",
    "SHORT VERSION",
    "script_small",
))
story.append(H2("Handoff to the next section"))
story.append(say(
    "That is the design. The next question is what the preliminary evidence actually supports; I will return to "
    "that after [Name] covers the data and evaluation protocol.",
    "HANDOFF",
    "script_small",
))
story.append(space(3))
story.append(warn(
    "Do not call the two experts “a graph model and a normal model.” Both are anomaly scorers. Do not say the gate "
    "is trained end-to-end with the experts: the experts are frozen. Do not say risk directly raises the score."
))
story.append(space(4))
story.append(H2("If the jury interrupts on architecture"))
story.append(table(
    ["Question", "Short answer"],
    [
        ["Why two experts?", "TGN keeps network-wide temporal memory; GRU keeps the recent per-source sequence. They fail differently, so the gate has something to choose between."],
        ["What does alpha mean?", "It is the learned trust in the graph expert for this event. Alpha near 1 means graph-heavy; near 0 means sequence-heavy."],
        ["What exactly is frozen?", "Both expert networks. Only the STAR fusion head trains. The control averages the same pG and pS, so the gate is the only difference."],
    ],
    [110, CONTENT_W - 110],
))
story.append(PageBreak())

# ---------------------------------------------------------------------------
# RESULTS
# ---------------------------------------------------------------------------
story.extend(section_banner(
    "03", "Preliminary results", "1:45",
    "Slide 8. Separate what is implemented, what is measured, and what remains proposed.",
))
story.append(space(3))
story.append(P(
    "**Start with the boundary, not the biggest number.** “These are preliminary results from two separate "
    "evidence packages; they are not one leaderboard.” That single sentence prevents the most common challenge."
))
story.append(H2("The script"))
story.append(stage(
    "Point to the two numbers only when you say them. Do not read the module boxes. Slow down on “preliminary” "
    "and “different protocol.” Keep your hands still for the last two sentences."
))
story.append(say(
    "Slide 8 separates what is built from what is measured. The pipeline, the comparison models, the experiment "
    "artifacts, and the dashboard prototype are implemented. The measured evidence is preliminary, and it comes "
    "from two separate sources that we never merge.\n\n"
    "On the controlled AuthChain synthetic benchmark, mean average precision is 0.3635 for TGN, 0.3625 for GRU, "
    "and 0.3934 for a raw mean fusion of TGN and GRU. Those are close. The raw fusion is exploratory; it is not "
    "the proposed learned gate.\n\n"
    "On the saved five-seed LANL matrix, GRU reaches 0.1458 AP and TGN reaches 0.1009. TGN has a much wider "
    "interval, so its ranking is unstable. The legacy STAR risk variant reaches 0.0543, which tells us the old "
    "risk mechanism did not help.\n\n"
    "The latest three-seed package is a different protocol. Its best AP is 0.1986 for TGN without edge features, "
    "not full TGN, so we do not mix it with the saved matrix. The honest conclusion is that Phase I gives us a "
    "reproducible pipeline and a clear baseline, not a proven hybrid.\n\n"
    "Phase II is the controlled test: five seeds, frozen experts, the learned gate against the matched plain "
    "average, validation-only thresholds, and paired uncertainty. We will report the outcome either way."
))
story.append(space(2))
story.append(P(
    "**The sentence to land:** “Phase I built the pipeline and the baseline; the hybrid is the Phase-II test.”"
))
story.append(H2("The numbers you may quote — with their source"))
story.append(table(
    ["Source", "Model / result", "AP", "What it means"],
    [
        ["AuthChain synthetic · 5 seeds", "TGN", "0.3635", "Synthetic, controlled, held-out techniques."],
        ["AuthChain synthetic · 5 seeds", "GRU", "0.3625", "Sequence baseline is essentially tied."],
        ["AuthChain synthetic · 5 seeds", "Raw mean fusion", "0.3934", "Exploratory; not the proposed gate."],
        ["LANL · saved 5-seed matrix", "GRU", "0.1458", "Real authentication baseline."],
        ["LANL · saved 5-seed matrix", "TGN", "0.1009", "Wide interval; unstable across seeds."],
        ["LANL · saved 5-seed matrix", "Legacy STAR", "0.0543", "Old risk mechanism underperformed."],
        ["LANL · latest 3-seed package", "TGN no-edge", "0.1986", "Different protocol; do not mix."],
    ],
    [124, 83, 42, CONTENT_W - 249],
))
story.append(space(2))
story.append(P(
    "Source for the first three rows: `results_final_matrix/scenario/scenario_table_5seed.csv` and "
    "`fusion_summary.csv`. LANL rows: `results_final_matrix/lanl/lanl_final_summary.csv` and "
    "`scenario/lanl_star_ap.json`. Latest package: `results/summary.json`. The raw fusion is a mean of the same "
    "TGN and GRU scores; it is not the learned STAR gate.",
    "caption",
))
story.append(PageBreak())

# ---------------------------------------------------------------------------
# BACKUP NUMBERS / PROTOTYPE
# ---------------------------------------------------------------------------
story.append(P("BACKUP", "kicker"))
story.append(H1("If the jury asks the hard result questions"))
story.append(P(
    "These are short answers, not a second presentation. Give one answer, then stop. If you do not know, say "
    "“that is in the Phase-II matrix” instead of inventing a number."
))
story.append(H2("“Did the hybrid actually work?”"))
story.append(say(
    "Not yet at the scale of the report. A small synthetic prototype run was inconclusive: the hybrid averaged "
    "0.2393 AP, plain fusion 0.2365, and TGN 0.2623, and the paired intervals included zero. That is exactly why "
    "the report treats the hybrid as proposed work, not as a proven result. Phase II is designed to test it "
    "properly with five seeds and a matched control.",
    "ANSWER",
    "script_small",
))
story.append(H2("“Why is plain fusion higher than TGN if the gate is the contribution?”"))
story.append(say(
    "The 0.3934 number is a raw mean of TGN and GRU on a controlled synthetic benchmark. It is useful because it "
    "shows the two experts carry complementary signal, but it is not the proposed gate. The scientific question is "
    "whether a learned, context-dependent gate beats that matched mean under the same frozen experts and the same "
    "protocol. That comparison is Phase II.",
    "ANSWER",
    "script_small",
))
story.append(H2("“Why did TGN lose to GRU on LANL?”"))
story.append(say(
    "At roughly 700 positives in 155,700 selected events, the temporal graph model is data-hungry. Its five-seed "
    "AP interval is very wide, from about 0.02 to 0.24, while GRU is tighter. We report that honestly. It is one "
    "reason the architecture freezes both experts instead of assuming the graph model is always better.",
    "ANSWER",
    "script_small",
))
story.append(H2("“What is the one result you trust most?”"))
story.append(say(
    "The negative result: adding the legacy STAR risk mechanism reduced AP below the plain TGN baseline. That is "
    "a reproducible, uncomfortable finding, and it is why the new design gates risk instead of adding it directly.",
    "ANSWER",
    "script_small",
))
story.append(space(3))
story.append(callout(
    "The three packages, in one breath",
    "**Report matrix** = authoritative for the review. **Latest regenerated package** = reproducibility check on a "
    "different subset and protocol. **AuthChain synthetic** = controlled technique-generalisation evidence, not a "
    "real-network result. Never add them into one leaderboard.",
    bg="#eff6ff", border="#2563eb", icon="★",
))
story.append(PageBreak())

# ---------------------------------------------------------------------------
# Q&A BANK
# ---------------------------------------------------------------------------
story.append(P("Q&A BANK", "kicker"))
story.append(H1("Questions for your sections"))
story.append(P(
    "Answer in two or three sentences. The full guide has longer answers; this page is for the podium."
))
qa = [
    ("What is the innovation? TGN is not new.",
     "The innovation is not “TGN for security.” It is the controlled combination: two frozen experts, a learned "
     "gate, agreement-gated risk, a matched plain-average control, and a leakage-free protocol. The novelty is the "
     "test of selective fusion, not the existence of a graph model."),
    ("Explain the architecture in one sentence.",
     "A temporal graph expert and a per-source GRU score the same event; a small learned gate combines their "
     "scores using host context and decayed risk, while the experts stay frozen so the gate can be compared with a "
     "plain average."),
    ("Why freeze the experts?",
     "To isolate the contribution of the gate. If we trained everything end-to-end, a gain could come from better "
     "experts or from the gate. Freezing makes the proposed method and the control use exactly the same inputs."),
    ("Why does risk influence the gate rather than the score?",
     "If risk were added directly, we could not tell whether an improvement came from risk or from fusion. Risk is "
     "a bounded investigation priority; it changes how much we trust the experts, not the event score by itself."),
    ("How do you know there is no future leakage?",
     "Features are computed transform-then-observe; each scorer separates score-before-observe from observe; all "
     "events at a timestamp are scored before state is committed; the threshold is chosen on validation only; and "
     "the test replay checks a parameter fingerprint."),
    ("How fast do you detect a compromised node?",
     "We rank events and raise alerts; we do not declare a host compromised. Detection delay is measured in "
     "LANL-relative seconds, and no real-time latency has been validated. Phase II adds streaming p50 and p95 "
     "latency; do not invent a production number."),
    ("What if the hybrid does not beat plain fusion?",
     "We report it. The experiment has a pre-specified falsification test. The legacy STAR negative result already "
     "shows we will report an uncomfortable outcome; a well-controlled negative result is still evidence."),
    ("Why are there two different LANL result sets?",
     "They are different subsets, protocols, and seed counts. The saved five-seed matrix is authoritative for the "
     "review; the latest three-seed package is a reproducibility check. The comparison is only valid within one "
     "source."),
]
for q, a in qa:
    story.append(Paragraph(f'<font color="#b45309"><b>? JURY ASK</b></font>  '
                           f'<font color="#0f2744"><b>{esc(q)}</b></font>',
                           S["callout_title"]))
    story.append(Paragraph(md(a), S["callout"]))
    story.append(space(4))
story.append(space(2))
story.append(warn(
    "“The hybrid is proven.” “TGN is better.” “These are real-time results.” “This detects zero-day attacks.” "
    "“The model identifies compromised hosts.” Each one is a trap; use the controlled, offline phrasing instead.",
    "THE FOUR TRAPS",
))
story.append(PageBreak())

# ---------------------------------------------------------------------------
# CUE CARD
# ---------------------------------------------------------------------------
story.append(P("CUE CARD", "kicker"))
story.append(H1("One page to hold in your hand"))
story.append(space(3))
story.append(callout(
    "Open",
    "“Good morning. We are Team 05, guided by Ms. Ch. Divya. Our project asks whether a temporal graph expert and "
    "a sequence expert can be combined selectively, better than simply averaging the same two experts.”",
    bg="#f0f9ff", border="#0e7490", icon="▶", style="script_small",
))
story.append(space(4))
story.append(callout(
    "Architecture bridge",
    "“The order of operations is the point: read history, score the whole timestamp, then update state. Same "
    "frozen experts, one learned gate, one matched plain-average control.”",
    bg="#f0f9ff", border="#0e7490", icon="▶", style="script_small",
))
story.append(space(4))
story.append(callout(
    "Results bridge",
    "“Slide 8 separates what is built from what is measured. These are preliminary results from two separate "
    "packages, not one leaderboard. Phase I gives us the pipeline and the baseline; the hybrid is the Phase-II test.”",
    bg="#f0f9ff", border="#0e7490", icon="▶", style="script_small",
))
story.append(space(4))
story.append(callout(
    "Close / handoff",
    "“That is the design and the evidence boundary. We are happy to take questions on the architecture or the "
    "results.”",
    bg="#f0f9ff", border="#0e7490", icon="▶", style="script_small",
))
story.append(space(5))
story.append(H2("Five numbers, five labels"))
story.append(table(
    ["Number", "Label you must say with it"],
    [
        ["0.3635 / 0.3625", "AuthChain synthetic, TGN / GRU, 5 seeds."],
        ["0.3934", "AuthChain raw mean fusion — exploratory, not the learned gate."],
        ["0.1458 / 0.1009", "Saved LANL 5-seed, GRU / TGN, mean AP."],
        ["0.0543", "Saved LANL 5-seed, legacy STAR-TGN — the negative result."],
        ["0.1986", "Latest 3-seed LANL, TGN no-edge — different protocol, do not mix."],
    ],
    [92, CONTENT_W - 92],
))
story.append(space(5))
story.append(H2("If you lose your place"))
story.append(P(
    "Say these five sentences in order. They are short enough to survive a blank."
))
story.extend(numbered([
    "“Lateral movement is a sequence across hosts and time.”",
    "“We freeze a temporal graph expert and a sequence expert.”",
    "“A learned gate combines them; the control averages the same experts.”",
    "“Phase I built the pipeline and measured the baselines.”",
    "“Phase II tests the hybrid and reports the outcome either way.”",
]))
story.append(space(4))
story.append(callout(
    "The last thing to remember",
    "The jury is not testing whether you memorised the report. They are testing whether you understand what was "
    "measured, what was not measured, and why the comparison is fair.",
    bg="#eff6ff", border="#2563eb", icon="★",
))
story.append(space(8))
story.append(P("End of podium script. Good luck.", "end"))

doc.build(story)
print(f"Wrote {OUT}")
