"""Render the two printable workbooks from STUDY-ROADMAP.md (requires ReportLab)."""
from __future__ import annotations

import re
from html import escape
from pathlib import Path
from urllib.parse import quote

import reportlab
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph

ROOT = Path(__file__).resolve().parents[1]
REPO = "https://github.com/Supsens/latmove-tgn"
BRANCH = "codex/tracepoint-journal"
W, H = A4
M = 46
INK, MUTED, LINE = "#182D38", "#425861", "#C7D4D8"
TEAL, PALE = "#00655D", "#EAF5F2"
WIDTH = W - 2 * M
LINK = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
DAYS = re.compile(r"(?ms)^### (\w+) · ([^\n]+?) · (\d+) minutes\n(.*?)(?=^## |\Z|^### )")
STEPS = re.compile(r"(?ms)^- \*\*(\d+) min(?: — (.+?)\.\*\*|\*\* —)\s*(.*?)(?=^- \*\*|\Z)")
PROMPTS = [
    "Read the first row aloud. What does one exact hit mean?",
    "Draw both possible arrivals at B. What extra evidence would pick the right one?",
    "What gets one score in the detector? What gets one score in the pair ranker?",
    "How can 27 correct reviews give both 45% precision and about 7% recall?",
    "Which result would you quote if someone asked whether the model transfers?",
    "What can you show about the selected transaction using its two event IDs?",
    "Give the shortest accurate version of your main result and its biggest limitation.",
    "Which pieces of a sign-in row may the scorer see at the moment it scores?",
    "Which number changes during learning? Which choice stays fixed during testing?",
    "When would moving one event change the count of intervening events?",
    "Which policy would you choose if your goal were to inspect more distinct routes?",
    "If the test failed, what would you compare before changing the code?",
    "Where does the saved case go when the application is closed?",
    "What would you need to know to check a claim about an actual human intruder?",
]
SUMMARY = [
    "Start with a sign-in record. By Sunday you can show a case, check a result and explain where the method struggled.",
    "Follow a saved sign-in through the code. By Sunday you can trace a test, explain a missed pair and defend the evidence.",
]
GLOSSARY = [
    ("Authentication / host / principal", "Checking an identity / a computer / the account or service whose identity is checked."),
    ("Log / timestamp", "A list of recorded events / the time associated with one event."),
    ("Node / directed edge", "A dot for a host / an arrow showing a sign-in from one host to another."),
    ("Model / feature / score", "A rule learned from examples / one measured input / the number used to order suggestions."),
    ("Event / candidate pair", "One recorded sign-in / two observations that could be related given direction and time."),
    ("Receipt / exact hit", "A separate record linking a controlled transaction’s two event IDs / a reviewed pair matching both IDs."),
    ("Review queue / budget", "An ordered list of suggestions / the maximum number a person can inspect."),
    ("Precision / recall", "The share of reviews that hit / the share of all known references found."),
    ("Training / inference", "Learning model settings from past examples / using saved settings on a new example."),
    ("Viva", "An oral project defense. A good answer gives a claim, shows evidence and describes its limits."),
]


def fonts():
    options = [
        (Path("C:/Windows/Fonts"), "segoeui.ttf", "segoeuib.ttf", "consola.ttf"),
        (Path("/usr/share/fonts/truetype/dejavu"), "DejaVuSans.ttf", "DejaVuSans-Bold.ttf", "DejaVuSansMono.ttf"),
        (Path(reportlab.__file__).parent / "fonts", "Vera.ttf", "VeraBd.ttf", None),
    ]
    for folder, regular, bold, mono in options:
        if (folder / regular).exists() and (folder / bold).exists():
            pdfmetrics.registerFont(TTFont("Study", str(folder / regular)))
            pdfmetrics.registerFont(TTFont("StudyBold", str(folder / bold)))
            pdfmetrics.registerFontFamily("Study", normal="Study", bold="StudyBold", italic="Study", boldItalic="StudyBold")
            if mono:
                pdfmetrics.registerFont(TTFont("StudyCode", str(folder / mono)))
            return "StudyCode" if mono else "Courier"
    raise RuntimeError("No supported TrueType family is available")


def url(target):
    if target.startswith("https://"):
        return target
    kind = "tree" if (ROOT / target).is_dir() else "blob"
    return f"{REPO}/{kind}/{BRANCH}/{quote(target)}"


def inline(source, mono):
    # Handle one inline token at a time so markup never changes a link target.
    pieces = re.split(r"(\[[^\]]+\]\([^)]+\)|\x60[^\x60]+\x60|\*\*.+?\*\*|\*[^*]+\*)", source)
    out = []
    for piece in pieces:
        link = LINK.fullmatch(piece)
        if link:
            label, target = link.groups()
            out.append(f'<link href="{escape(url(target), quote=True)}" color="{TEAL}"><u>{escape(label)}</u></link>')
        elif piece.startswith(chr(96)) and piece.endswith(chr(96)):
            out.append(f'<font name="{mono}" size="9.2">{escape(piece[1:-1])}</font>')
        elif piece.startswith("**") and piece.endswith("**"):
            out.append("<b>" + escape(piece[2:-2]) + "</b>")
        elif piece.startswith("*") and piece.endswith("*"):
            out.append(escape(piece[1:-1]))
        else:
            out.append(escape(piece))
    return "".join(out)


def paragraph(c, x, y, markup, width=WIDTH, size=11.3, leading=15.6, color=INK, face="Study"):
    style = ParagraphStyle("workbook", fontName=face, fontSize=size, leading=leading, textColor=colors.HexColor(color),
                           splitLongWords=True, alignment=TA_LEFT, spaceAfter=0, allowWidows=1, allowOrphans=1)
    p = Paragraph(markup, style)
    _, height = p.wrap(width, H)
    p.drawOn(c, x, y - height)
    return y - height


def text(c, x, y, value, size=10, color=INK, face="Study"):
    c.setFont(face, size)
    c.setFillColor(colors.HexColor(color))
    c.drawString(x, y, value)


def rule(c, y):
    c.setStrokeColor(colors.HexColor(LINE))
    c.setLineWidth(.6)
    c.line(M, y, W - M, y)


def chrome(c, number, page):
    text(c, M, H - 36, "TRACEPOINT", 11, TEAL, "StudyBold")
    c.setFont("Study", 10)
    c.setFillColor(colors.HexColor(MUTED))
    c.drawRightString(W - M, H - 36, f"Study workbook   /   Week {number}")
    rule(c, H - 47)
    rule(c, 43)
    text(c, M, 25, "Major project  /  Authentication logs and path review", 9, MUTED)
    c.setFillColor(colors.HexColor(MUTED))
    c.drawRightString(W - M, 25, f"{page} / 9")


def cover(c, n, days, mono):
    chrome(c, n, 1)
    c.bookmarkPage("start")
    c.addOutlineEntry(f"Week {n} schedule", "start")
    text(c, M, H - 91, "Week 1" if n == 1 else "Optional week 2", 17, TEAL, "StudyBold")
    text(c, M, H - 130, "Learn Tracepoint" if n == 1 else "Follow the code", 33, INK, "StudyBold")
    y = paragraph(c, M, H - 150, SUMMARY[n-1], size=14.2, leading=19.5)
    y = paragraph(c, M, y - 16, "9 hours total  /  1 hour each weekday  /  2 hours each weekend day", size=11.5, face="StudyBold") - 25
    text(c, M, y, "Your week", 17, INK, "StudyBold")
    y -= 18
    for i, (day, title, minutes, _) in enumerate(days):
        top = y
        rule(c, top)
        text(c, M, top - 22, day, 10.6, MUTED, "StudyBold")
        text(c, M + 78, top - 22, title, 11.6, TEAL)
        c.setFont("Study", 10)
        c.setFillColor(colors.HexColor(MUTED))
        c.drawRightString(W - M, top - 22, minutes + " min")
        c.linkRect("", f"day{i}", (M, top - 32, W - M, top), relative=0, thickness=0)
        y -= 35
    rule(c, y)
    y -= 28
    text(c, M, y, "How to use this workbook", 15, INK, "StudyBold")
    y = paragraph(c, M, y - 9, "Use the underlined YouTube links at the top of each day. The times beside them tell you where to start and stop. Pause or replay inside the time allowed, then do the exercise. A notebook and browser are enough for the reading and hand-tracing route.") - 14
    links = "[Journal paper](delivery/journal/Tracepoint-Journal-Paper.pdf)  ·  [Browser viewer](delivery/journal/Tracepoint-Paths.html)  ·  [Editable study plan](STUDY-ROADMAP.md)"
    y = paragraph(c, M, y, inline(links, mono)) - 6
    y = paragraph(c, M, y, "For the interactive viewer, choose Download raw file on GitHub, save the HTML and open it in your browser.", size=10.4, color=MUTED)
    assert y > 55
    c.showPage()


def body_html(s, mono):
    parts = re.split(r"\x60{3}\w*\n(.*?)\x60{3}", s.strip(), flags=re.S)
    content = []
    for i, part in enumerate(parts):
        if not part.strip():
            continue
        if i % 2:
            content.append(f'<br/><font name="{mono}" size="9.2">{escape(part.strip())}</font>')
        else:
            content.append(inline(" ".join(part.split()), mono))
    return "".join(content)


def daily(c, n, i, data, mono):
    day, title, minutes, body = data
    chrome(c, n, i + 2)
    c.bookmarkPage(f"day{i}")
    c.addOutlineEntry(f"{day} · {title}", f"day{i}")
    text(c, M, H - 80, f"{day}   /   {minutes} minutes", 13, TEAL, "StudyBold")
    y = paragraph(c, M, H - 90, escape(title), size=25, leading=31, face="StudyBold") - 16
    steps = STEPS.findall(body)
    assert steps and sum(int(s[0]) for s in steps) == int(minutes), (day, steps)
    for idx, (duration, label, words) in enumerate(steps):
        if idx:
            rule(c, y)
            y -= 7
        text(c, M, y - 13, duration + " min", 11, TEAL, "StudyBold")
        markup = (f"<b>{escape(label)}.</b> " if label else "") + body_html(words, mono)
        y = paragraph(c, M + 56, y, markup, width=WIDTH - 56, size=11, leading=15) - 10
    y -= 5
    if y < 100:
        raise ValueError(f"{day} finishes too low at {y}")
    prompt = PROMPTS[(n - 1)*7 + i]
    c.setFillColor(colors.HexColor(PALE))
    c.roundRect(M, y - 56, WIDTH, 56, 7, fill=1, stroke=0)
    text(c, M + 12, y - 18, "Explain it in your own words", 10.1, TEAL, "StudyBold")
    paragraph(c, M + 12, y - 24, escape(prompt), width=WIDTH - 24, size=10.7, leading=14)
    for yy in range(int(y - 80), 60, -25):
        rule(c, yy)
    c.showPage()


def appendix(c, n, md, mono):
    chrome(c, n, 9)
    name = "Words you will use" if n == 1 else "Find the code"
    c.bookmarkPage("reference")
    c.addOutlineEntry(name, "reference")
    text(c, M, H - 94, name, 28, INK, "StudyBold")
    y = H - 116
    if n == 1:
        rows = GLOSSARY
    else:
        section = md.split("## Where the rest of the implementation fits", 1)[1]
        rows = [line.strip("|").split("|", 1) for line in section.splitlines() if line.startswith("|")][2:]
    for title, desc in rows:
        y = paragraph(c, M, y, inline(title.strip(), mono), face="StudyBold", size=12, leading=16) - 3
        y = paragraph(c, M, y, inline(desc.strip(), mono), size=11.1, leading=15.5) - 9
        rule(c, y)
        y -= 9
    assert y > 50, y
    c.showPage()


def main():
    mono = fonts()
    md = (ROOT / "STUDY-ROADMAP.md").read_text(encoding="utf8")
    days = DAYS.findall(md)
    if len(days) != 14:
        raise ValueError("Expected seven lessons in each of two weeks")
    output = ROOT / "study-material"
    output.mkdir(exist_ok=True)
    for n, lessons in enumerate((days[:7], days[7:]), 1):
        path = output / f"Tracepoint-Week-{n}.pdf"
        c = Canvas(str(path), pagesize=A4, pageCompression=1, invariant=1)
        c.setTitle(f"Tracepoint · Week {n} · {'Learn the project' if n == 1 else 'Follow the code'}")
        c.setAuthor("Tracepoint project")
        cover(c, n, lessons, mono)
        for i, data in enumerate(lessons):
            daily(c, n, i, data, mono)
        appendix(c, n, md, mono)
        c.save()
        print(path)


if __name__ == "__main__":
    main()

