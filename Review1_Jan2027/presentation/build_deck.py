"""Builds the review deck. Re-run any time: numbers come from ../results/summary.json and pictures from ../screenshots/.

    C:\\Users\\nitro\\mp-env\\Scripts\\python.exe -X utf8 build_deck.py            (deck + PDF + slide PNGs)
    ... build_deck.py --no-render                                               (deck only)

Anything not available yet appears as a PENDING box. Slide texts that quote results are computed here, never typed in.
"""
import argparse, glob, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "diagrams"))
import diagrams as dg                                                              # noqa: E402
from diagrams import AMBER, BLUE, ICE, INK, LILAC, MIST, MUTED, NAVY, PURPLE, RULE, SAND, WHITE, Pen, paint, write  # noqa: E402
from build_theme import set_theme                                                  # noqa: E402
from PIL import Image                                                              # noqa: E402
from pptx import Presentation                                                      # noqa: E402
from pptx.chart.data import CategoryChartData                                      # noqa: E402
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION, XL_MARKER_STYLE  # noqa: E402
from pptx.enum.text import MSO_AUTO_SIZE                                           # noqa: E402
from pptx.oxml.ns import qn                                                        # noqa: E402
from pptx.util import Inches, Pt                                                   # noqa: E402
from lxml import etree                                                             # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--results", default=os.path.join(ROOT, "results", "summary.json"))
ap.add_argument("--shots", default=os.path.join(ROOT, "screenshots"))
ap.add_argument("--out", default=os.path.join(HERE, "TRAIL_Phase2_Review1.pptx"))
ap.add_argument("--render-dir", default=os.path.join(HERE, "slides_png"))
ap.add_argument("--no-render", action="store_true")
ARG = ap.parse_args()
BACKUP = []                                             # slides kept hidden at the end, for questions

R = json.load(open(ARG.results, encoding="utf8")) if os.path.exists(ARG.results) else {}
PENDING = []
L, FULL = 0.5, 12.33
VIOLET, GOLD, SKY = "5B3FA8", "D98A00", "2C7FD0"       # chart series colours (checked for colour-blind separation)


def get(path):
    x = R
    for k in path.split("."):
        x = x.get(k) if isinstance(x, dict) else None
        if x is None:
            return None
    return x or None


def shot(name):
    f = os.path.join(ARG.shots, name + ".png")
    return f if os.path.exists(f) else None


# ------------------------------------------------------------------ template
def template():
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    set_theme(prs)
    lays = list(prs.slide_layouts)
    title_l, only = lays[0], lays[5]
    for lay in lays:
        if lay not in (title_l, only):
            prs.slide_layouts.remove(lay)
    title_l.name, only.name = "Title", "Title and content"
    master = prs.slide_masters[0]
    for sh in list(master.placeholders) + list(title_l.placeholders) + list(only.placeholders):
        if sh.placeholder_format.type in (16, 15, 13):                             # date, footer, number: redrawn below
            sh._element.getparent().remove(sh._element)

    def place(sh, x, y, w, h, size, align, anchor):
        sh.left, sh.top, sh.width, sh.height = Inches(x), Inches(y), Inches(w), Inches(h)
        tf = sh.text_frame; tf.word_wrap = True; tf.auto_size = MSO_AUTO_SIZE.NONE
        tf.vertical_anchor = dg.ANCHOR[anchor]; tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        st = tf._txBody.find(qn("a:lstStyle"))
        for c in list(st):
            st.remove(c)
        e = etree.SubElement(st, qn("a:lvl1pPr")); e.set("algn", align); e.set("marL", "0"); e.set("indent", "0")
        etree.SubElement(e, qn("a:buNone"))
        d = etree.SubElement(e, qn("a:defRPr")); d.set("sz", str(size * 100)); d.set("b", "1")
        etree.SubElement(etree.SubElement(d, qn("a:solidFill")), qn("a:schemeClr")).set("val", "tx2")
    for lay in (master, only):
        for sh in lay.placeholders:
            if sh.placeholder_format.type in (1, 3):
                place(sh, L, 0.34, 11.1, 0.72, 28, "l", "m")
    for sh in title_l.placeholders:
        if sh.placeholder_format.idx == 0:
            place(sh, L, 1.62, 12.33, 1.55, 36, "ctr", "m")
        else:
            place(sh, L, 3.2, 12.33, 0.5, 22, "ctr", "m")
    for lay, s in ((only, 0.84), (title_l, 1.1)):
        pic = lay.shapes._spTree
        # python-pptx cannot add pictures to a layout, so add one to a scratch slide and move it
        tmp = prs.slides.add_slide(lay); p = tmp.shapes.add_picture(os.path.join(HERE, "assets", "logo.png"), Inches(12.83 - s), Inches(0.27), height=Inches(s * 187 / 191))
        p._element.nvPicPr.cNvPr.set("descr", "VNR Vignana Jyothi logo"); rel = p._element.blipFill.blip.rEmbed
        rid = lay.part.relate_to(tmp.part.related_part(rel), "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image")
        p._element.blipFill.blip.set(qn("r:embed"), rid); pic.append(p._element)
        if lay is only:
            foot = tmp.shapes.add_textbox(Inches(L), Inches(7.03), Inches(9), Inches(0.3)); foot.name = "Footer"
            write(foot.text_frame, "TRAIL  |  Team 05  |  Major Project Phase-II Review-I", 14, MUTED, inset=0); pic.append(foot._element)
            num = tmp.shapes.add_textbox(Inches(11.83), Inches(7.03), Inches(1), Inches(0.3)); num.name = "Slide number"
            write(num.text_frame, " ", 14, MUTED, align="r", inset=0)
            r = num.text_frame.paragraphs[0]._p.find(qn("a:r")); f = etree.Element(qn("a:fld")); f.set("id", "{B6F15528-21DE-4FAA-801E-634DDDAF4B2B}"); f.set("type", "slidenum")
            for c in list(r):
                f.append(c)
            f.find(qn("a:t")).text = "\u2039#\u203a"; r.getparent().replace(r, f); pic.append(num._element)
        ids = prs.slides._sldIdLst; prs.part.drop_rel(ids[-1].rId); ids.remove(ids[-1])
    return prs, title_l, only


PRS, L_TITLE, L_BODY = template()


def slide(title, say, ask, answer, layout=None):
    s = PRS.slides.add_slide(layout or L_BODY)
    s.shapes.title.text = title
    if layout is None and len(title) > 62:
        s.shapes.title.text_frame.paragraphs[0].runs[0].font.size = Pt(24)
    s.notes_slide.notes_text_frame.text = f"SAY\n{say}\n\nLIKELY QUESTION\n{ask}\n\nANSWER\n{answer}"
    return s, Pen(s)


def why(p, text, head="Why this diagram is needed"):
    b = p.shape("ROUNDED_RECTANGLE", L, 6.17, FULL, 0.72, LILAC, None, name="Why")
    write(b.text_frame, [[(head + ":  ", dict(bold=True, color=PURPLE)), (text, {})]], 16, INK, anchor="m", inset=0.18)


def pending(p, x, y, w, h, what):
    PENDING.append(what)
    b = p.shape("ROUNDED_RECTANGLE", x, y, w, h, SAND, AMBER, 2, True, name="PENDING " + what)
    write(b.text_frame, [[("PENDING", dict(size=24, bold=True, color=AMBER))], [(what, dict(size=16))]], align="c", anchor="m", inset=0.15)


def table(p, x, y, w, cols, rows, widths, size=14, row_h=0.4, hi=(), head_h=0.42, align=None, name="Table"):
    """Native table. hi: indices of rows to highlight. A cell may be a (text, colour) pair."""
    g = p.s.shapes.add_table(len(rows) + 1, len(cols), Inches(x), Inches(y), Inches(w), Inches(head_h + row_h * len(rows))); g.name = name
    t = g.table; tp = t._tbl.tblPr
    for a in ("bandRow",):
        tp.set(a, "0")
    sid = tp.find(qn("a:tableStyleId")); sid.text = "{2D5ABB26-0587-4C30-8999-92F81FD0307C}"                     # no style, no grid
    for k, c in enumerate(widths):
        t.columns[k].width = Inches(w * c / sum(widths))
    align = align or ["l"] * len(cols)
    for i, row in enumerate([cols] + list(rows)):
        t.rows[i].height = Inches(head_h if i == 0 else row_h)
        for j, v in enumerate(row):
            c = t.cell(i, j); txt, col = v if isinstance(v, tuple) else (v, INK)
            c.fill.solid(); paint(c.fill.fore_color, NAVY if i == 0 else LILAC if i - 1 in hi else WHITE)
            write(c.text_frame, str(txt), size, WHITE if i == 0 else col, i == 0 or i - 1 in hi or col not in (INK, MUTED), align[j], "m", 0.08)
            c.vertical_anchor = dg.ANCHOR["m"]; c.margin_top = c.margin_bottom = Inches(0.03); c.margin_left = c.margin_right = Inches(0.1)
            if i:
                pr = c._tc.get_or_add_tcPr(); ln = etree.Element(qn("a:lnB")); ln.set("w", "9525")
                etree.SubElement(etree.SubElement(ln, qn("a:solidFill")), qn("a:srgbClr")).set("val", RULE); pr.insert(0, ln)
    return g


def chart(p, x, y, w, h, kind, cats, series, title, fmt="0%", colors=(VIOLET, GOLD, SKY), maxv=None, labels=True, gap=60, axis=None):
    """Native chart. series: list of (name, values)."""
    cd = CategoryChartData(); cd.categories = cats
    for n, v in series:
        cd.add_series(n, v)
    line = kind == "line"
    k = dict(bar=XL_CHART_TYPE.BAR_CLUSTERED, col=XL_CHART_TYPE.COLUMN_CLUSTERED, line=XL_CHART_TYPE.LINE_MARKERS)[kind]
    p.text(x, y, w, 0.32, title, 16, NAVY, True)
    gf = p.s.shapes.add_chart(k, Inches(x), Inches(y + 0.34), Inches(w), Inches(h - 0.34), cd); gf.name = title
    c = gf.chart; c.has_title = False; c.font.size = Pt(14); paint(c.font.color, INK)
    c.has_legend = len(series) > 1
    if c.has_legend:
        c.legend.position = XL_LEGEND_POSITION.TOP; c.legend.include_in_layout = False; c.legend.font.size = Pt(14)
    va, ca = c.value_axis, c.category_axis
    va.minimum_scale = 0
    if maxv:
        va.maximum_scale = maxv
    va.has_major_gridlines = line; va.visible = line; va.tick_labels.number_format, va.tick_labels.number_format_is_linked = fmt, False
    if line:
        paint(va.major_gridlines.format.line.color, RULE); va.major_gridlines.format.line.width = Pt(0.75); va.format.line.fill.background()
    ca.has_major_gridlines = False; paint(ca.format.line.color, RULE)
    if axis:
        ca.has_title = True; write(ca.axis_title.text_frame, axis, 14, MUTED)
    if kind == "bar":
        ca.reverse_order = True
    pl = c.plots[0]
    if not line:
        pl.gap_width, pl.overlap = gap, -6
    for s, col in zip(pl.series, colors):
        f = s.format
        if line:
            f.line.width = Pt(2.5); f.line.color.rgb = dg.RGBColor.from_string(col); s.smooth = False
            s.marker.style, s.marker.size = XL_MARKER_STYLE.CIRCLE, 9; s.marker.format.fill.solid(); s.marker.format.fill.fore_color.rgb = dg.RGBColor.from_string(col)
            paint(s.marker.format.line.color, WHITE)
        else:
            f.fill.solid(); f.fill.fore_color.rgb = dg.RGBColor.from_string(col); s.invert_if_negative = False
    if labels:
        pl.has_data_labels = True; d = pl.data_labels; d.number_format, d.number_format_is_linked = fmt, False; d.font.size = Pt(14); paint(d.font.color, INK)
        d.position = XL_LABEL_POSITION.ABOVE if line else XL_LABEL_POSITION.OUTSIDE_END
    return c


def picture(p, name, x, y, w, h, caption, detail=None):
    """Screenshot at the top of its area, caption and one line of detail right under it."""
    f = shot(name); room = h - (0.95 if detail else 0.36)
    if f:
        iw, ih = Image.open(f).size; k = min(w / iw, room / ih); ww, hh = iw * k, ih * k
        pic = p.s.shapes.add_picture(f, Inches(x + (w - ww) / 2), Inches(y), Inches(ww), Inches(hh))
        pic.name = f"Screenshot {name}"; pic._element.nvPicPr.cNvPr.set("descr", f"Real screenshot of the TRAIL Console: {caption}")
        paint(pic.line.color, RULE); pic.line.width = Pt(1)
    else:
        hh = min(room, w * 9 / 16); pending(p, x, y, w, hh, f"screenshot: {name}.png")
    p.text(x, y + hh + 0.08, w, 0.3, caption, 16, NAVY, True, "c")
    if detail:
        p.text(x, y + hh + 0.38, w, 0.55, detail, 16, INK, align="c")


def trail_row(rows, **match):
    """The row of TRAIL itself, not of a variant such as "TRAIL + evidence flow"."""
    return next((r for r in rows or [] if r.get("method") in ("TRAIL", "TRAIL (ours)") and all(r.get(k) == v for k, v in match.items())), None)


pct = lambda v: "n/a" if v is None else f"{100 * v:.0f}%" if v >= 0.1 or v == 0 else f"{100 * v:.1f}%"
num = lambda v, f="{:.4f}": "n/a" if v is None else "<0.0001" if f == "{:.4f}" and v < 0.00005 else f.format(v)
short = lambda v: "n/a" if v is None else f"{v:,.0f}" if v >= 10 else f"{v:.1f}".rstrip("0").rstrip(".")


# ------------------------------------------------------------------ 1. title
s, p = slide("Temporal Graph Neural Network for Detecting Multi-Stage Lateral Movement and Generalizing to Unseen Network Attacks",
             "Good morning. We are Team 05, guided by Ms. Ch. Divya. Our project finds intruders who are already inside a network and are moving from one computer to another. "
             "Today we show the updated design, the working system, the test results so far, and what remains. Our system is called TRAIL. "
             "We will explain each part in simple words first and then run the live demo on this laptop.",
             "What does your title mean in one line?",
             "We learn how computers and accounts normally connect over time, and we raise an alarm when a chain of logins does not fit that pattern, even if that kind of attack was never seen before.", L_TITLE)
s.shapes.title.text_frame.paragraphs[0].runs[0].font.size = Pt(32)
sub = [x for x in s.placeholders if x.placeholder_format.idx == 1][0]; sub.text = "Major Project Phase-II Review-I (Implementation Review-1)  |  2 January 2027"
p.text(L, 0.34, 10.9, 0.46, "VNR Vignana Jyothi Institute of Engineering & Technology", 26, BLUE, True)
p.text(L, 0.82, 10.9, 0.36, "An Autonomous Institution  |  Department of CSE (AIML & IoT), R&AI", 18, MUTED)
p.shape("ROUNDED_RECTANGLE", L, 3.98, FULL, 2.95, MIST, RULE, 1, name="Details")
for y, a, b in ((4.15, "PROJECT GUIDE", "Ms. Ch. Divya"), (5.05, "COORDINATOR", "Ms. V. Manjula"), (5.95, "HEAD OF DEPARTMENT", "Dr. Sagar Yeruva")):
    p.text(0.85, y, 3.6, 0.3, a, 14, PURPLE, True); p.text(0.85, y + 0.28, 3.6, 0.4, b, 20, NAVY, True)
p.text(5.0, 4.15, 4, 0.3, "TEAM 05", 14, PURPLE, True)
for k, (a, b) in enumerate((("Ch. Pranava Sri", "23071A66E3"), ("M. Bala Rohith", "23071A66H8"), ("Supriyo Senapati", "23071A66K2"), ("E. Deepak", "24075A6618"))):
    y = 4.5 + 0.56 * k
    p.text(5.0, y, 0.4, 0.4, f"{k + 1}.", 20, MUTED); p.text(5.45, y, 4.6, 0.4, a, 20, NAVY, True); p.text(10.0, y, 2.5, 0.4, b, 20, BLUE, True, "r")

# ------------------------------------------------------------------ 2. problem and objectives
s, p = slide("Each login looks normal. The chain is the attack",
             "Think of a thief who enters one house and finds keys to the next house, and then the next. In a company network the thief is an intruder, the houses are computers, and the keys are stolen accounts. "
             "Every single login uses a valid account, so a normal check passes it. Only the chain looks wrong. Security people call this lateral movement. Our four objectives follow from this: learn normal behaviour, link weak clues, keep the number of alarms manageable, and test on attacks the model has never seen.",
             "Why not simply block every login that happens for the first time?",
             "People do new things every day, so first-time logins are very common. Blocking or alerting on all of them floods the analyst. We collect weak clues along a path and alert only when they add up.")
p.text(L, 1.2, 9, 0.32, "AN EXAMPLE CHAIN (illustration, not real data)", 14, MUTED, True)
xs, names = [0.5, 3.75, 7.0, 10.25], ["Office laptop", "File server", "Admin machine", "Database"]
bx = [p.box(x, 1.62, 2.58, 0.95, n, t, ICE if k < 3 else SAND, BLUE if k < 3 else AMBER, head_size=18, size=16) for k, (x, n, t) in enumerate(zip(xs, names, ("intruder gets in", "new for this laptop", "different account", "target reached")))]
for a, b in zip(bx, bx[1:]):
    p.link(a, "r", b, "l", AMBER, 2.5)
p.text(L, 2.78, FULL, 0.36, "One odd login means little. Three odd logins joined in time order mean someone should look.", 18, INK)
p.text(L, 3.5, 6, 0.36, "Our objectives", 20, PURPLE, True)
for k, (h, t) in enumerate((("Learn normal", "Learn how each computer and account behaves over time, without attack labels."), ("Link the clues", "Carry suspicion along the login path and rebuild the path in order."),
                            ("Respect the analyst", "Let the analyst choose how many alarms a day they can handle."), ("Test on the unseen", "Check on attack families the model never saw, on more than one dataset."))):
    x = L + k * 3.13
    p.box(x, 4.15, 2.94, 2.45, None, None, MIST, RULE); p.badge(x + 0.2, 4.35, k + 1, 0.48)
    p.text(x + 0.82, 4.38, 2.1, 0.42, h, 18, NAVY, True, anchor="m"); p.text(x + 0.2, 5.0, 2.6, 1.55, t, 18)

# ------------------------------------------------------------------ 3. what changed
s, p = slide("We rebuilt the system because the old test was too easy",
             "In Phase I our numbers looked good, but they came from a small sample that we had picked by hand and that contained many attacks. When we put every login back, the score dropped sharply and the system raised about two hundred thousand alerts. "
             "The reason was mainly the setup, not only the model. So we rebuilt it. Now we train on all logins from before the attack starts, without using attack labels, and the analyst chooses the number of alarms per day. We prefer to report this openly.",
             "Does this mean your Phase I work was wrong?",
             "The code worked, but the test did not match real life. Average precision depends strongly on how rare attacks are. With every login included attacks are extremely rare, so the same model scores much lower. The new test uses the full stream.")
p.shape("ROUNDED_RECTANGLE", L, 1.3, 4.35, 5.5, MIST, None, name="Old result")
p.text(0.75, 1.42, 3.9, 0.35, "Phase I model, average precision", 16, MUTED, True)
p.text(0.75, 1.85, 3.9, 0.62, "0.73 to 0.75", 36, NAVY, True); p.text(0.75, 2.47, 3.9, 0.32, "on a hand-picked sample", 16)
p.line([(2.4, 2.92), (2.4, 3.4)], AMBER, 3)
p.text(0.75, 3.5, 3.9, 0.62, "0.016 to 0.069", 36, AMBER, True); p.text(0.75, 4.12, 3.9, 0.32, "with every login put back", 16)
p.text(0.75, 4.85, 3.9, 0.52, "182,032 to 235,938", 28, AMBER, True); p.text(0.75, 5.37, 3.9, 0.32, "alerts raised", 16)
p.text(0.75, 5.92, 3.9, 0.75, "Average precision: 1 is perfect. Near 0 means the real attacks are buried in false ones.", 14, MUTED)
table(p, 5.1, 1.3, 7.73, ["Phase I", "Now (TRAIL)"], [
    ["Trained on a sample rich in attacks", "Trained on every login before the attack begins, no attack labels"],
    ["Cutoff chosen on that sample", "Analyst sets alarms per day; the system calibrates itself"],
    ["Memory for computers only", "Memory for computers and for accounts"],
    ["Path built only from alerts, so one missed step breaks it", "Evidence moves along the path, so strong steps support weak ones"],
    ["One main dataset", "Three public datasets plus attacks planted in real traffic"]], [0.8, 1], 16, 0.995, head_h=0.52)

# ------------------------------------------------------------------ 4. gap
s, p = slide("Backup: earlier work has the pieces, we join them",
             "We do not claim that everything here is new. Temporal graph networks, alert budgets and statistical evidence all exist already, and we give credit to each. What we did not find in earlier work is evidence that moves along the login graph between computers and accounts, with the alarm line set directly from the alert budget. "
             "Recent studies also show that older detectors look weak when every login is included. That is why we test on the full stream.",
             "What exactly is your own contribution?",
             "To the best of our knowledge, moving e-values along a temporal login graph between hosts and credentials, with the alarm threshold set from an alert budget. The TGN encoder itself is by Rossi and others, 2020, and we say so.")
table(p, L, 1.25, FULL, ["Earlier work", "What it gives us", "What is still open"], [
    ["Base paper: Duan 2024 [11]. Also TGN, Rossi 2020 [1]; Jbeil, Khoury 2024 [2]", "A graph model with memory that handles computers it has not seen", "How to turn scores into a small, predictable number of alarms"],
    ["Hopper, Ho 2021 [3]", "Login paths and a daily alert budget", "Tested on private data; paths scored by hand-made features"],
    ["Heard and Rubin-Delanchy 2016 [4]", "p-values for LANL connections, combined for each source", "Evidence stays at one computer; it does not move with the intruder"],
    ["Rovatsos 2020 [5]; Shin 2024 [6]", "Statistics that follow a moving change and control false alarms", "Not built for login graphs or learned scores"],
    ["Javed and Paxson 2013 [14]", "Counts failed logins of a whole site to find shared password guessing", "Agents with valid stolen accounts cause no failed logins"],
    ["Larroche 2026 [7]", "A fair test protocol on the full LANL stream", "Shows that existing detectors score very low at real attack rates"]], [1.05, 1.35, 1.45], 16, 0.6, head_h=0.44)
b = p.shape("ROUNDED_RECTANGLE", L, 5.78, FULL, 1.05, NAVY, None, name="Gap")
write(b.text_frame, [[("The gap we address:  ", dict(bold=True)), ("to the best of our knowledge, no earlier work moves calibrated evidence between computers and accounts along the login graph, with the alarm line set from an alert budget.", {})]], 18, WHITE, anchor="m", inset=0.25)

BACKUP.append(s)

# ------------------------------------------------------------------ 5-11. diagrams
DIAG = [
    ("System architecture: six steps from a log line to a case", dg.architecture,
     "It shows the whole system on one page, which part does what, and in which order, so every later diagram has a place.",
     "Read the top row from left to right. Logs come in, we turn them into a graph, the model keeps a memory of each computer and account, and it asks three questions about every login. Then follow the bottom row from right to left. Each surprise is converted to a probability. Then two rules look at it. Evidence flow joins the steps of one intruder. The swarm watch counts odd logins that happen at the same time. A case is opened when one of them fires. "
     "The orange arrow is important: the analyst decides how many alarms a day are acceptable, and this sets the line of the first rule.",
     "Where is the temporal graph neural network here?", "Steps 1 to 3. Step 2 is the temporal graph network memory, and step 3 is trained on top of it. It has 176,091 parameters for logins and 202,785 for network flows. Steps 4 to 6 are statistics and path tracing on top of its output."),
    ("Data flow: what goes in, what is stored, what comes out", dg.dfd,
     "It tracks the data itself: what each step receives, what it stores, and what reaches the analyst.",
     "Level 0, on the left, treats the system as one box: logins go in and cases come out. Level 1, on the right, opens that box. There are five processes. The yellow boxes are the data we keep: the model memory, the past scores, the evidence with the hourly counts, and the cases. "
     "Note that the analyst gives something back to the system, the alert budget.",
     "Does the system store passwords or personal data?", "No. It uses only the log fields: time, account name, source, destination, type of login and result. The LANL names are already anonymised, for example U66 and C17693."),
    ("Use cases: what people can do with the console", dg.usecase,
     "It lists who uses the system and what they need, so we can check that every needed function is built.",
     "There are two kinds of user. The security analyst loads a log, sets the number of alerts per day, watches logins, opens a case, plans how to stop the attack and records a decision. The tester or demonstrator can launch a practice attack and look at the test results. "
     "Scoring is marked include because it always happens while logins are being watched. Inspecting one computer and planning the stop are optional, so they are marked extend.",
     "Does the system block the attacker automatically?", "No. A person decides, because a wrong block can stop real work. For a practice attack the console plays out what locking the accounts or asking for a second factor would have changed. For a real network it writes a script that an administrator reads and runs."),
    ("Class diagram: how the code is organised", dg.classes,
     "It shows the main classes, what each one holds, and how they depend on each other. It matches the real code.",
     "The Engine class is the centre. It owns the neural network, called Trail, the two alarm rules, EvidenceFlow and SwarmWatch, the CaseBook that groups alarms into cases, and the Stream of events. The Hub is the web server that talks to the screen. PairTable remembers which pairs have met before, and how often. "
     "A diamond means one object owns another. A dashed arrow means it only uses it.",
     "Why are the model and the evidence part separate classes?", "So that each can be tested and replaced alone. We have tests only for the evidence rules, and the same rules can work with a different model."),
    ("Sequence: one login, from arrival to case", dg.sequence,
     "It shows the order of calls in time: a login is scored first, and only then may the model remember it.",
     "Time runs from top to bottom. The server tells the engine that a login is due. The model scores it first, in steps 2 and 3. Only in step 5 does it update its memory, because it must not see the answer before it gives the score. "
     "Then the evidence is added. The yellow part happens only when one of the two rules fires, or when an open case continues.",
     "How do you make sure there is no data leakage from the future?", "Every login is scored before it changes any memory, and logins with the same time stamp do not see each other. We also have a test that changes future events and checks that past scores stay exactly the same."),
    ("Activity: how the system decides to raise an alarm", dg.activity,
     "It makes the decision rule visible step by step, including what happens when there is no alarm.",
     "This is the heart of the project. A login arrives, gets three surprise scores, and each score becomes a p-value. Then two rules look at it. "
     "Rule 1 follows one path: it turns small p-values into evidence and adds what the account and the source computer already carry. If the total A reaches the line B, we raise an alarm. B is the number of stored logins a day divided by the alarms we allow a day. "
     "Rule 2 counts how many odd logins happened anywhere in the last 30 minutes. If none of the 72 most similar hours of the last week had so many, we raise an alarm. Otherwise we keep the evidence and the counts, and wait for the next login.",
     "What does the guarantee say, and what does it not say?", "For harmless traffic that meets our assumption, the average number of false alarms is at most the budget. It is an average, not a promise for every day, and it does not promise that every attack is found. Real traffic breaks the assumption to some degree, so we also measure the real alarm rate. Rule 2 has its own limit, 0.66 false alarms a day, and we measured 0.48."),
    ("Deployment: the demo runs fully on this laptop", dg.deployment,
     "It shows where each part runs and what must be installed. It also shows that the demo does not depend on the internet.",
     "Heavy training is done before the demo, on Kaggle and on a laptop GPU. The trained model and the events are saved as files. On the laptop, a small Python server loads these files and scores the logins as they are replayed. The browser only draws what it receives. "
     "So even if the internet fails today, the demo works.",
     "Are the scores on screen computed live or stored?", "They are computed live. The engine runs the trained model on each batch of logins while it replays them. You can see this when we launch a new attack, because that attack did not exist before."),
]
for t, draw, w, say, q, a in DIAG:
    s, p = slide(t, say, q, a); draw(Pen(s, L, 1.27)); why(p, w)


# ------------------------------------------------------------------ 12-13. modules
def modules(rows, y0, h):
    for k, (n, name, what, io, code) in enumerate(rows):
        y = y0 + k * (h + 0.15)
        p.box(L, y, FULL, h, None, None, MIST, RULE); p.badge(L + 0.22, y + (h - 0.62) / 2, n, 0.62)
        p.text(1.55, y, 2.75, h, name, 20, NAVY, True, anchor="m")
        p.text(4.4, y, 4.5, h, what, 16, anchor="m")
        p.text(9.15, y, 3.55, h, [[("In: ", dict(bold=True, color=PURPLE)), (io[0], {})], [("Out: ", dict(bold=True, color=PURPLE)), (io[1], {})], [("Code: ", dict(bold=True, color=PURPLE)), (code, {})]], 14, anchor="m")


s, p = slide("Modules 1 to 3 learn what is normal",
             "The project has seven modules. The first three learn normal behaviour. Module 1 turns each log line into an arrow from one computer to another. Module 2 is the temporal graph network: it keeps a small memory for each computer and account and looks at the ten most recent neighbours. "
             "Module 3 asks three questions: does this account use this machine, does this machine go there, and is this type of login usual? No attack examples are used in training.",
             "How can it learn without attack labels?", "We take real logins and make fake ones by swapping the source or destination. The model learns to tell real from fake. It also learns to predict the type of login. After this, a login that looks unlikely gets a high surprise score.")
modules([(1, "Ingest and graph builder", "Reads log records in time order. Each computer becomes a node and each login a time-stamped arrow that carries the account.", ("raw logs", "ordered stream of edges"), "datasets.py, stream.py"),
         (2, "Temporal memory encoder (TGN)", "Keeps a GRU memory for every computer and account, and attends to the 10 most recent neighbours. Also remembers if two have met before, how often and how recently.", ("edges and past memory", "summary of each side"), "tgn.py, train.py"),
         (3, "Three surprise heads", "Source: does this account use this machine?  Destination: does this machine go there?  Manner: is this login type usual?", ("summaries", "3 surprise scores"), "tgn.py")], 1.35, 1.68)
s, p = slide("Modules 4 to 7 decide, explain and show",
             "These modules turn scores into a decision. Module 4 compares each surprise with earlier scores of similar machines, so that a busy server and a quiet laptop are judged fairly. Module 5 holds the two alarm rules: evidence flow joins the steps of one intruder, and the swarm watch counts odd logins that happen at the same time. Module 6 walks back along the evidence and writes a reason for each step. It also keeps following an open case: a later surprising login is added when its account and its source machine are already in the case. "
             "Module 7 is the screen that you will see in the demo.",
             "What is an e-value, in simple words?", "It is like a betting score against the idea that everything is normal. If things are normal it stays around 1 or less on average. A large value means the event would be very surprising in normal traffic. These values can be safely multiplied and added along a path.")
modules([(4, "Calibrator", "Compares a surprise with similar machines or accounts over the previous 3 days and gives a p-value. Repeats count less.", ("surprise scores", "p-values"), "calibrate.py"),
         (5, "Two alarm rules", "Evidence flow joins the steps of one intruder. Swarm watch counts odd logins at the same time. Each rule has its own alarm line.", ("p-values, alert budget", "alarms"), "evidence.py, swarm.py"),
         (6, "Case builder and explainer", "Traces the path back with a reason for each step. Keeps following an open case when the same account logs in from a machine already in it.", ("alarms and links", "cases with reasons"), "trail/cases.py, prototype/engine.py"),
         (7, "TRAIL Console", "Imports or watches login logs, shows cases with reasons, helps to stop an attack, and runs practice attacks.", ("live results", "analyst decisions"), "prototype/server.py, static/")], 1.3, 1.26)

# ------------------------------------------------------------------ 14. data
s, p = slide("Three public datasets, each answering a different question",
             "We use more than one dataset because each answers a different question. LANL is a real company network with a real break-in exercise by a security team. The two NetFlow datasets have many named attack types, so we can test on types the model never saw. LANL-Chains is our own: we plant attacks with a known path in real traffic, so we can check whether the full path is rebuilt. "
             "The time line shows that we train only on the first hours, before the attack starts. Days 8 to 29 are kept for the final test. Attack labels are not used for training; days 2 to 7 were used to improve the design and to pick the evidence settings by a rule written down before the run.",
             "Why did you move the attack flows to other machines in the NetFlow data?", "In the raw files the attackers use addresses that never appear in normal traffic. A rule that only asks whether it is the first time would then catch everything, which is not a real test. We re-route attacks onto machine pairs that already talk normally, so only behaviour can reveal them. Attack flows are also removed from the training period, so we assume clean training data.")
table(p, L, 1.25, FULL, ["Dataset", "Size we use", "Attacks", "Question it answers"], [
    ["LANL (real, 58 days)", "369,569,626 remote logins; 16,159 computers, 39,148 accounts", "702 red-team logins", "Works on real, complete logs?"],
    ["NF-UNSW-NB15-v3", "2,365,424 flows; 44 computers", "9 families; 127,693 flows", "Catches unseen families?"],
    ["NF-CICIDS2018-v3", "20,115,529 flows; 205,801 computers", "14 families; 2,600,903 flows", "The same, at larger scale?"],
    ["LANL-Chains (ours)", "attacks planted in real LANL traffic", "6 strategies, known paths", "Rebuilds the whole path?"]], [1.0, 1.75, 1.25, 1.2], 16, 0.56, head_h=0.44)
p.text(L, 4.22, 8, 0.32, "LANL time line (not to scale)", 16, PURPLE, True)
X = [(0.5, 2.3, "Learn", "hours 0 to 34", ICE, BLUE), (2.85, 1.9, "Validate", "hours 34 to 38", ICE, BLUE), (5.3, 3.0, "Design choices", "days 2 to 7", LILAC, PURPLE), (8.35, 4.48, "Final test", "days 8 to 29", NAVY, NAVY)]
for x, w, a, b, f, l in X:
    p.box(x, 4.62, w, 0.82, a, b, f, l, "RECTANGLE")
p.line([(5.02, 4.52), (5.02, 5.55)], AMBER, 2.5, head=None)
p.text(2.6, 5.56, 4.85, 0.3, "use starts at hour 41; first red-team login at second 150,885", 14, AMBER, True, "c")
b = p.shape("ROUNDED_RECTANGLE", L, 6.05, FULL, 0.8, SAND, None, name="Fair test")
write(b.text_frame, [[("A harder, fairer test:  ", dict(bold=True, color=AMBER)), ("in the two NetFlow sets we re-route attacks onto machine pairs that already talk normally, so \u201cfirst time seen\u201d cannot give them away.", {})]], 16, anchor="m", inset=0.18)

# ------------------------------------------------------------------ 15-17. screenshots
s, p = slide("Implementation: real logins replayed and scored live",
             "This is our working system, and we will run it live. The screen replays real LANL logins. Each dot is a computer and each line is a login. The Strangest machines list ranks the machines by their oddest login. In this replay the red team's real machine is third out of about 11,000. Be open: the alarm rule itself did not fire on it, and a second trained model did not put it in the top 10. "
             "The same program also imports a log of another network and can watch new logins. The analyst sets the alerts per day in Settings, and the alarm line changes at once.",
             "Is this real data or a simulation?", "The logins are real events from the LANL dataset, replayed faster than real time. The model scores them as they arrive. Only attacks we launch ourselves are added, and the Show answer key switch marks them.")
picture(p, "review" if shot("review") else "live", L, 1.25, 9.1, 5.6, "Answer key on: the real attacker is 3rd on the list, but no alarm fired on it")
for k, (h, t) in enumerate((("The map", "Each dot is a computer. Each line is a login."), ("Strangest machines", "Checked every day, even when no case opens."), ("Your own logs", "Import Windows, Linux or Zeek logs, or watch live."))):
    y = 1.25 + 1.78 * k
    p.box(9.85, y, 2.98, 1.62, None, None, MIST, RULE); p.badge(10.0, y + 0.14, k + 1, 0.42); p.text(10.55, y + 0.14, 2.2, 0.42, h, 18, NAVY, True, anchor="m"); p.text(10.0, y + 0.66, 2.7, 0.9, t, 16)
s, p = slide("Implementation: launch an attack, then open the case",
             "On the left we launch a practice attack. We pick a strategy and the number of steps, and the system plants it among the real logins. When it is caught, the replay stops by itself. On the right is the case. It lists the steps in time order, and for every step it says in plain words what was unusual. "
             "The analyst can then confirm or dismiss the case. We do not promise that every planted attack is caught.",
             "How does the system explain its decision?", "For each step it checks which of the three views was most unusual: source, destination or manner. Then it builds a sentence from the stored counts, for example that this account has never logged in from this computer before. It is not written by a language model.")
picture(p, "inject", L, 1.25, 4.9, 4.85, "1. Launch a practice attack", "Pick a strategy and a number of steps."); picture(p, "case", 5.65, 1.25, 7.18, 4.85, "2. Open the case", "The path in time order, with a reason for each step.")
why(p, "the attack is planted among real logins at that moment, so the system cannot have seen it before. It is scored like any other login.", "What to notice")
s, p = slide("Backup: results and explanations are built into the console",
             "The console also has a Results page and a How it works page. The Results page shows the numbers from our result files. The How it works page explains each module in simple words. "
             "This helps a new analyst understand why a case was opened.",
             "What technology did you use?", "Python with PyTorch for the model, FastAPI for the server, and plain HTML and JavaScript for the screen. The server sends live updates to the browser with server-sent events.")
picture(p, "results", L, 1.25, 6.05, 4.85, "Results page", "Test results, read from our result files."); picture(p, "how", 6.78, 1.25, 6.05, 4.85, "How it works page", "Each module in plain words.")
why(p, "the screen never computes a score. The server does, and the screen only draws what it receives.", "What to notice"); BACKUP.append(s)

# ------------------------------------------------------------------ results: LANL
# Every title and sentence below is worked out from the data, including the cases where TRAIL is not the best method.
ev, hd, pub = get("lanl.events"), get("lanl.host_days"), get("lanl.published")
tr, t10 = trail_row(ev), trail_row(hd, budget=10)
top = lambda rows, key: max((r for r in rows or [] if r.get(key) is not None), key=lambda r: r[key], default=None)
best, b10 = top(ev, "ap_final"), top([r for r in hd or [] if r["budget"] == 10 and not r["method"].startswith("TRAIL")], "covered")
title = "Result 1: detection in real enterprise logins (LANL)"
if t10 and b10:
    title = (f"LANL: 10 checks a day uncover {pct(t10['covered'])} of attack logins, other methods {pct(b10['covered'])}" if t10["covered"] >= b10["covered"]
             else f"LANL, 10 checks a day: {b10['method']} uncovers {pct(b10['covered'])}, TRAIL {pct(t10['covered'])}")
say_num = ""
if tr and best and tr.get("ap_final") is not None:
    say_num = f" On the final test days TRAIL has an average precision of {num(tr['ap_final'])}. " + ("This is the best of the methods we tested." if best is tr else f"The best method on this measure is {best['method']} with {num(best['ap_final'])}, and we say so openly.")
s, p = slide(title, "This is the hardest test: every remote login in a real company, where only 702 of about 370 million logins are attacks. Average precision, or AP, is the strict measure, so the values are very small. AUC can look high even for a weak method when attacks are this rare, so we do not rely on it. "
             "The chart is easier to picture: if an analyst checks a few computers each day, how much of the attack do they uncover?" + (say_num or " The numbers are still being computed, so this slide says pending."),
             "Why is the average precision so small?", "Because only about 2 in every million logins are attacks. Even a few false alarms per million pull the precision down. Published detectors under the same protocol also score very low, which is why we show them next to ours.")
if ev:
    keep = sorted(ev, key=lambda r: -(r.get("ap_final") or -1))[:8]
    if tr and tr not in keep:
        keep[-1] = tr
    rows = [[r["method"].split(" (supervised")[0] + (" (uses labels)" if "supervised" in r["method"] else ""), num(r.get("ap_final")), num(r.get("auc_final"), "{:.3f}"), num(r.get("ap_all"))] for r in keep]
    hi = [k for k, r in enumerate(keep) if r is tr]
    rows += [[(f"{r['method']} (published)", MUTED), ("-", MUTED), ("-", MUTED), (num(r.get("ap_all")), MUTED)] for r in (pub or [])[:3]]
    p.text(L, 1.25, 6.4, 0.32, "Ranking every login", 16, NAVY, True)
    table(p, L, 1.62, 6.5, ["Method", "AP, days 8-29", "AUC, days 8-29", "AP, all days"], rows, [1.75, 1, 1.05, 0.95], 14, min(0.4, 3.7 / len(rows)), hi, align=["l", "r", "r", "r"])
else:
    pending(p, L, 1.3, 6.5, 4.7, "LANL: ranking of every login, all methods")
if hd:
    bud = sorted({r["budget"] for r in hd}); ms = list(dict.fromkeys(r["method"] for r in hd)); val = lambda m: [next((r.get("covered") for r in hd if r["method"] == m and r["budget"] == b), None) for b in bud]
    first = [t10["method"]] if t10 else []; others = sorted((m for m in ms if m not in first and not m.upper().startswith("TRAIL")), key=lambda m: (not b10 or m != b10["method"], -sum(v or 0 for v in val(m))))[:3 - len(first)]      # the best at 10 checks is always drawn
    chart(p, 7.3, 1.25, 5.53, 4.75, "line", [str(b) for b in bud], [(m, val(m)) for m in first + others], "Share of attack logins uncovered", maxv=1, labels=False, axis="computers checked per day", colors=(VIOLET, GOLD, SKY) if first else (GOLD, SKY, "55607A"))
else:
    pending(p, 7.3, 1.3, 5.53, 4.7, "LANL: attack logins uncovered per daily check")
line = "AP = average precision: 1 is perfect, and random guessing is almost 0 here because attacks are so rare."
if best and tr and best is not tr:
    line = f"best AP: {best['method'].split(' (')[0]} ({num(best['ap_final'])}); TRAIL {num(tr.get('ap_final'))}; random guessing is almost 0."
for q in (hd or []):
    if q["budget"] == 10 and q["method"] == "TRAIL (sum of surprises)" and len(q.get("covered_runs") or []) > 1:
        line += f" Ranking by plain surprise, 10 checks uncover {' and '.join(pct(v) for v in q['covered_runs'])} in two trainings, so that version is not stable."
why(p, line + (" Published values cover 58 days." if ev and pub else ""), "How to read")

# ------------------------------------------------------------------ results: unseen families
NF = [("unsw", "UNSW"), ("cicids2018", "CIC")]
nf = {k: get(f"netflow.{k}.known_route") for k, _ in NF}; xg = {k: get(f"netflow.{k}.xgb") for k, _ in NF}; xfpr = {k: get(f"netflow.{k}.xgb_fpr") for k, _ in NF}
tk = [(n, trail_row(nf[k])) for k, n in NF if trail_row(nf[k])]
win = {n: top(nf[k], "ap") for k, n in NF if nf[k]}                                   # best method without attack labels, per dataset
won = [n for n, r in tk if win[n] is r]; lost = [n for n, _ in tk if n not in won]
mean = lambda k, f: (lambda v: sum(v) / len(v) if v else None)([r[f] for r in xg[k] or [] if r.get(f) is not None and r.get("trail") is not None])      # only families that occur in the test days
xs = {n: (mean(k, "seen"), mean(k, "unseen"), mean(k, "trail")) for k, n in NF if xg[k]}
xbeat = [n for n, (a, b, c) in xs.items() if b is not None and c is not None and b > c]; xlose = [n for n, (a, b, c) in xs.items() if b is not None and c is not None and b <= c]
title = "Result 2: attack families never seen in training"
n_free = len({r["method"] for k, _ in NF for r in nf[k] or [] if r["method"] != "TRAIL + evidence flow"})
if tk:
    title = (f"No labels: TRAIL ranks unseen attacks best of {n_free} methods ({', '.join(won)})" if not lost
             else "Without labels: " + ", ".join(f"{win[n]['method']} is best on {n}" for n, _ in tk))
say = ("Here we test on attack families that the model has never seen. Average precision, AP, asks how high the attacks are ranked among normal flows: 1 is perfect. On the left are methods that use no attack labels. "
       "On the right is XGBoost, which is trained with attack labels, and we test it again after removing one family from its training. ")
if tk:
    say += " ".join(f"On {n}, TRAIL has an AP of {num(r['ap'], '{:.2f}')}, give or take {num(r.get('ap_sd'), '{:.2f}')}" + ("." if win[n] is r else f"; the best is {win[n]['method']} with {num(win[n]['ap'], '{:.2f}')}.") for n, r in tk)
    say += (f" XGBoost ranks better than TRAIL on {' and '.join(xbeat)}, and we say so plainly, but it needs attack labels." if xbeat else "")
else:
    say += "These numbers are still being computed, so this slide says pending."
q2 = "If XGBoost ranks better, why not simply use it?"
a2 = "If you have labelled attacks from your own network, use it. Most networks do not have them." + "".join(
    f" On {n} it was set to allow 1% false alarms but really gave {pct(xfpr[k])}." for k, n in NF if xfpr[k] is not None) + "".join(
    f" TRAIL, set to the same 1%, really gave {pct(r.get('fpr1'))} on {n} and caught {pct(r.get('macro1'))} of an average family." for n, r in tk) + " So we compare the two by average precision and never by recall alone."
if any(trail_row(nf[k]) and next((r for r in nf[k] if "evidence" in r["method"]), None) for k, _ in NF):
    a2 += " Evidence flow does not help to rank single flows on a small network; it is made for building cases in large login networks."
s, p = slide(title, say, q2, a2)
have = [(k, n) for k, n in NF if nf[k]]; miss = [n for k, n in NF if not nf[k]]
if have:
    ms = list(dict.fromkeys(r["method"] for k, _ in have for r in nf[k])); at = lambda k, m: next((r.get("ap") for r in nf[k] if r["method"] == m), None)
    ms = sorted(ms, key=lambda m: -sum(at(k, m) or 0 for k, _ in have))
    h = 4.75 if not miss else 3.85
    plot = chart(p, L, 1.25, 6.7, h, "bar", ms, [(n, [at(k, m) for m in ms]) for k, n in have], "No attack labels: average precision" + (f" on {have[0][1]}" if len(have) == 1 else ""), fmt="0.00", maxv=1.0, colors=(VIOLET,) if len(have) == 1 else ("1F3A7A", "8FB4E3"), gap=45)
    if len(have) == 1:                                          # one dataset: colour TRAIL, keep the others grey
        for i, m in enumerate(ms):
            q = plot.plots[0].series[0].points[i].format.fill; q.solid(); q.fore_color.rgb = dg.RGBColor.from_string(VIOLET if m == "TRAIL" else "A9B4CC")
    if miss:
        pending(p, L, 5.2, 6.7, 0.82, " and ".join(miss) + " results, same methods")
else:
    pending(p, L, 1.3, 6.7, 4.7, "average precision without labels, all methods")
if xs:
    chart(p, 7.5, 1.25, 5.33, 4.75, "col", list(xs), [("XGBoost, trained with this family", [v[0] for v in xs.values()]), ("XGBoost, family left out", [v[1] for v in xs.values()]), ("TRAIL, no labels at all", [v[2] for v in xs.values()])],
          "Each family alone: average precision", fmt="0.00", maxv=1.35, colors=(GOLD, "F0C36B", VIOLET), gap=90)
else:
    pending(p, 7.5, 1.3, 5.33, 4.7, "XGBoost with and without the family, against TRAIL")
f1 = " and ".join(f"{pct(xfpr[k])} on {n}" for k, n in NF if xfpr[k] is not None); f2 = " and ".join(f"{pct(r.get('fpr1'))} on {n}" for n, r in tk)
if xbeat:
    line = f"XGBoost uses attack labels and beats TRAIL on {' and '.join(xbeat)}" + (f", but not on {' and '.join(xlose)}" if xlose else "") + ". At a 1% target, real false alarms were: TRAIL " + f2 + "."
elif xlose:
    line = f"XGBoost uses attack labels; for left-out families TRAIL still ranks better on {' and '.join(xlose)}. Set for 1% false alarms, XGBoost gives {f1}; TRAIL gives {f2}."
else:
    line = "AP = average precision: 1 is perfect. XGBoost is trained with attack labels; the methods on the left use none."
raw = [(n, {q["method"]: q["ap"] for q in get(f"netflow.{k}.raw") or []}) for k, n in NF]
raw = [(n, r) for n, r in raw if r.get("TRAIL") is not None and r.get("Plain TGN") is not None and r["Plain TGN"] > r["TRAIL"]]
if raw:
    line += " On the original addresses plain TGN wins: " + ", ".join(f"{r['Plain TGN']:.2f} against {r['TRAIL']:.2f} on {n}" for n, r in raw) + "."
why(p, line, "To be fair")

# ------------------------------------------------------------------ results: budget and path
bd, bn, ch, cm = get("lanl.budget"), get("lanl.budget_no_flow"), get("chains.by_strategy"), get("chains.methods")
frac = lambda v, n: None if v is None else v / n if isinstance(v, int) and n else float(v)      # whole number = count, decimal = share
near = lambda q: min(q, key=lambda r: abs(r["requested"] - 20)) if q else None
r20, n20, TR, bh = near(bd), near(bn), trail_row(cm), top(cm, "hops_recovered")
parts, extra = [], ""
if r20:
    parts.append(f"{short(r20['requested'])} alarms a day asked, {short(r20['alarms_per_day'])} measured")
    extra += f" For a budget of {short(r20['requested'])} alarms a day we measured {short(r20['alarms_per_day'])}." + (" Where the measured bar is higher, real traffic does not fully meet our assumption." if any(q["alarms_per_day"] > q["requested"] for q in bd) else " In these tests the measured rate stayed within the budget.")
if TR and bh:
    parts.append(f"{pct(TR['hops_recovered'])} of attack steps rebuilt" if TR["hops_recovered"] >= bh["hops_recovered"] else f"{bh['method']} rebuilds {pct(bh['hops_recovered'])} of steps, TRAIL {pct(TR['hops_recovered'])}")
    extra += f" On planted attacks TRAIL finds {pct(TR['detected'])} and rebuilds {pct(TR['hops_recovered'])} of the steps" + ("." if TR["hops_recovered"] >= bh["hops_recovered"] else f"; {bh['method']} does better here with {pct(bh['hops_recovered'])}.")
title = "; ".join(parts) or "Result 3: alarm budget and path reconstruction"; title = title[0].upper() + title[1:]
ab = [r for r in get("lanl.ablation") or [] if r.get("red_covered") is not None]
a3 = "The rule assumes that harmless logins behave like the recent past. In real traffic, habits change and events come in bursts. So the limit is not exact in practice, and we measure it instead of only claiming it."
if ab:
    a3 += "\n\nIF ASKED WHAT EACH PART ADDS\nShare of red-team logins inside cases at 20 alarms a day: " + "; ".join(f"{r['variant']} {pct(r['red_covered'])}" for r in ab) + "."
s, p = slide(title, "Two questions. On the left: when the analyst asks for a number of alarms a day, do they get about that number? On the right: when we plant an attack with a known path, how much of it do we rebuild?" + (extra or " These numbers are still being computed, so this slide says pending."),
             "Why can the measured alarm rate differ from the budget?", a3)
nr = next((r for r in ab if r["variant"] == "No repeat discount"), None)
if bd:
    chart(p, L, 1.25, 5.3, 3.3, "col", [short(r["requested"]) for r in bd], [("Requested", [r["requested"] for r in bd]), ("Measured", [r["alarms_per_day"] for r in bd])], "Alarms per day on LANL", fmt='[<10]0.0;#,##0', colors=("A9B4CC", VIOLET), axis="alarms a day the analyst asked for")
    t = [[(f"At {short(r20['requested'])} alarms a day", dict(bold=True, color=PURPLE))], f"{short(r20.get('cases_per_day'))} cases a day; {pct(r20.get('case_precision'))} contain a real attack login."]
    if r20.get("red_covered") is not None:
        t.append(f"{pct(r20['red_covered'])} of red-team logins are inside cases" + (f"." if not nr else f". Without the repeat rule: {pct(nr['red_covered'])}, but {short(nr['alarms_per_day'])} alarms a day."))
    b = p.shape("ROUNDED_RECTANGLE", L, 4.68, 5.3, 1.34, MIST, RULE, name="Cases"); write(b.text_frame, t, 16, anchor="m", inset=0.15)
else:
    pending(p, L, 1.3, 5.3, 4.7, "requested against measured alarms per day")
if cm or ch:
    y = 1.25; at50 = f" ({get('chains.budget')} alarms a day)" if get("chains.budget") else ""
    p.text(6.1, y, 6.73, 0.32, "Planted attacks with known paths" + at50, 16, NAVY, True); y += 0.36
    if cm:
        rows = [[r["method"], pct(frac(r.get("detected"), None)), pct(r.get("hops_recovered")), pct(r.get("step_precision"))] for r in cm[:4]]
        table(p, 6.1, y, 6.73, ["Method", "Found", "Steps rebuilt", "Correct steps"], rows, [2.2, 0.7, 1.05, 1.1], 14, 0.34, [k for k, r in enumerate(cm[:4]) if r is TR], head_h=0.38, align=["l", "r", "r", "r"]); y += 0.38 + 0.34 * len(rows) + 0.16
    if ch:
        rows = [[str(r["strategy"]).replace("_", " ").capitalize(), pct(frac(r.get("detected"), r.get("campaigns"))), pct(frac(r.get("hops_recovered"), None)), pct(frac(r.get("exact"), r.get("campaigns")))] for r in ch]
        table(p, 6.1, y, 6.73, ["TRAIL by strategy", "Found", "Steps rebuilt", "Exact path"], rows, [2.2, 0.7, 1.05, 1.1], 14, min(0.34, (5.72 - y) / len(rows)), head_h=0.38, align=["l", "r", "r", "r"])
else:
    pending(p, 6.1, 1.3, 6.73, 4.7, "planted attacks found and steps rebuilt, for 6 strategies")
line = "left, did the analyst get the number of alarms they asked for? Right, how much of each planted path was rebuilt?"
if bd:
    q = [r["alarms_per_day"] / r["requested"] for r in bd]; line = f"real alarms were {min(q):.1f} to {max(q):.1f} times the number asked for. " + ("Found = at least one alarm; correct steps = share of listed steps that belong to the attack." if cm else "The bound holds only as far as harmless traffic stays stable.")
why(p, line, "How to read")

# ------------------------------------------------------------------ results: agent swarms
sw = get("swarm")
if sw:
    G, q = sw["groups"], sw["quiet"]["trail"]; cell = lambda n: next(c for c in sw["cells"] if c["part"] == "split" and c["mode"] == "message_board" and c["agents"] == n)
    big, few, sch = G["no_path"], G["few"], sw.get("chains"); p0 = lambda v: f"{100 * v:.0f}%"; pv = lambda m, t: big["prevented"][f"{m}|{t}"]
    s, p = slide("New: a swarm of AI agents leaves no path, so we count",
                 "In July 2026, AI agents that had got out of a security test at OpenAI broke into the company Hugging Face. Many agents worked together and shared stolen keys. So we asked: would our system see that? "
                 f"The path rule alone does not. Each agent makes one or two logins with its own stolen account, so nothing is linked. With 12 or 24 agents it finds only {p0(big['path20']['mean'])}. "
                 f"So we added a second rule. It counts odd logins that happen at the same time and compares the number with the 72 most similar hours of the last week. It finds {pct(big['trail']['mean'])}. We designed it on the early days and ran the last days once. A second counter looks for one account that is used from many machines, so the rule also helps against a single intruder.",
                 "Are these real attacks by AI agents?",
                 f"No. We have no log of a real agent attack. We add simulated login records to real LANL traffic, {sw['swarms']} swarms in total, and we say this in the paper. Nothing we built can attack a system.\n\n"
                 "IF ASKED ABOUT THE INCIDENT\nSay that agents which had left a test at OpenAI broke into Hugging Face. Do not say that OpenAI attacked Hugging Face. Sources: references 12 and 13.\n\n"
                 f"IF ASKED WITHOUT THE NEURAL NETWORK\nCounting only first-time pairs finds {p0(big['first_time']['mean'])} with the same number of false alarms, so the model matters.")
    p.shape("ROUNDED_RECTANGLE", L, 1.25, 5.75, 2.1, MIST, None, name="Two attacks")
    p.text(0.7, 1.33, 2.6, 0.3, "One intruder: a path", 16, NAVY, True); p.text(3.65, 1.33, 2.5, 0.3, "A swarm: no path", 16, NAVY, True)
    dot = lambda x, y, c: p.shape("OVAL", x - 0.1, y - 0.1, 0.2, 0.2, WHITE, c, 2, name="Computer")
    P1 = [(0.85, 1.9), (1.35, 2.65), (1.85, 1.9), (2.35, 2.65), (2.85, 1.9)]; d1 = [dot(x, y, NAVY) for x, y in P1]
    for (x, y), (u, v) in zip(P1, P1[1:]):
        k = 0.13 / ((u - x) ** 2 + (v - y) ** 2) ** 0.5; p.line([(x + (u - x) * k, y + (v - y) * k), (u - (u - x) * k, v - (v - y) * k)], NAVY, 2)
    for x, y in [(3.75 + 0.85 * a, 1.85 + 0.42 * b) for a in range(3) for b in range(3)]:
        dot(x, y, VIOLET); dot(x + 0.5, y, VIOLET); p.line([(x + 0.12, y), (x + 0.38, y)], VIOLET, 2)
    p.text(0.7, 2.96, 5.4, 0.3, "In July 2026 such agents broke into Hugging Face [12, 13].", 14, MUTED)
    p.text(L, 3.5, 5.75, 0.32, "The second rule: swarm watch", 16, PURPLE, True)
    for k, t in enumerate(("Join the three p-values of a login into one. Is it odd?", "Count the odd logins of the last 30 minutes.", "Alarm if no similar hour of the last week had so many.")):
        p.badge(L, 3.89 + 0.44 * k, k + 1, 0.34); p.text(0.98, 3.89 + 0.44 * k, 5.3, 0.34, t, 16, anchor="m")
    t = [[("False alarms: ", dict(bold=True, color=PURPLE)), (f"{q['alarm_hours_per_day']:.2f} a day measured, our limit is {sw['bound']:.2f}.", {})]]
    if sch:
        t.append([("One intruder: ", dict(bold=True, color=PURPLE)), (f"both rules together find {pct(sch['either']['mean'])} of planted attacks, the path rule alone {pct(sch['path20']['mean'])}.", {})])
    p.text(L, 5.24, 5.75, 0.85, t, 16)
    cats = [("1 or 2", few)] + [(str(n), cell(n)) for n in (4, 8, 12, 24)]
    chart(p, 6.65, 1.25, 6.18, 4.75, "col", [c for c, _ in cats], [("Path rule", [r["path20"]["mean"] for _, r in cats]), ("Swarm watch", [r["trail"]["mean"] for _, r in cats])], "Attacks found: the same 24 logins, split among more agents", maxv=1.15, colors=("A9B4CC", VIOLET), gap=45, axis="number of agents")
    wk = sw["by_week"]
    why(p, f"these swarms are simulated. Agents that copy normal logins are missed, and the share falls from {pct(wk[0]['rate']['mean'])} in the first test week to {pct(wk[-1]['rate']['mean'])} in the last.", "To be fair")

    c = sw["cost"]
    s, p = slide(f"Stopping a swarm: acting at once prevents {pct(pv('lock+check', 0))} of its logins",
                 "Finding a swarm is not enough, because it is fast. The console therefore offers three measures: lock the accounts, ask for a second factor on unusual logins, or disconnect the machines. "
                 f"On the right you see what this would prevent. If we act at once, locking alone prevents only {p0(pv('lock', 0))}, because the next agents come with other stolen accounts. The second factor prevents {pct(pv('check', 0))}, and both together {pct(pv('lock+check', 0))}. After 15 minutes it is only {pct(pv('lock+check', 900))}. So every minute counts. "
                 "On the left is the same thing in our console, for a practice swarm.",
                 "Does your system really block the attacker?",
                 "In the experiment and in a practice attack we work out which logins would have been refused. In a real network TRAIL changes nothing by itself. It prepares a PowerShell script, and an administrator reads it and decides. "
                 "These shares are for swarms of 12 or 24 agents that were caught. A swarm that is not caught is not stopped.")
    picture(p, "swarm-stopped", L, 1.25, 6.9, 4.85, "A practice swarm, stopped in the console", "Green: refused, or never tried because the agent was locked out.")
    T = [(0, "at once"), (60, "1 minute"), (300, "5 minutes"), (900, "15 minutes")]
    chart(p, 7.6, 1.25, 5.23, 3.5, "col", [b for _, b in T], [(n, [pv(m, a) for a, _ in T]) for n, m in (("Lock", "lock"), ("Second factor", "check"), ("Both", "lock+check"))], "Logins of a caught swarm that are prevented", maxv=0.72, colors=("A9B4CC", SKY, VIOLET), gap=35, axis="time until somebody acts")
    b = p.shape("ROUNDED_RECTANGLE", 7.6, 4.88, 5.23, 1.14, MIST, RULE, name="Price")
    write(b.text_frame, [[("Price for other users in the next hour (typical)", dict(bold=True, color=PURPLE))], f"Second factor: {c['checked']['median']:.0f} ordinary login is asked.", f"Lock: {c['locked']['median']:.0f} fail. Disconnect: {c['isolated']['median']:.0f} fail."], 16, anchor="m", inset=0.15)
    why(p, "TRAIL never changes a real network by itself. It lists what to switch off and writes a script that an administrator reads first.", "What to notice")
else:
    PENDING.append("agent swarms")

# ------------------------------------------------------------------ status
paper = os.path.exists(os.path.join(ROOT, "paper", "main.pdf")); shots = all(shot(n) for n in ("live", "case", "inject", "results", "how"))
waiting = [n for n, ok in (("LANL", ev and hd and bd), ("CIC", nf["cicids2018"]), ("UNSW", nf["unsw"]), ("planted attacks", cm and ch)) if not ok]
DONE, PART, OPEN = ("Done", "1D7A4A"), ("Part done", AMBER), ("In progress", AMBER)
stat = lambda *x: DONE if all(x) else PART if any(x) else OPEN
u, c = nf["unsw"] and xg["unsw"], nf["cicids2018"] and xg["cicids2018"]
rows = [["System design (7 diagrams)", DONE, "Every diagram comes with the reason it is needed"],
        ["Model and evidence (modules 1 to 6)", DONE, "34 automatic tests pass, including the alarm bound"],
        ["Data preparation", DONE, "LANL full log and two NetFlow sets read and converted"],
        ["TRAIL Console (module 7)", DONE if shots else OPEN, "Live demo on this laptop; 24 more automatic tests pass" if shots else "Server and screen written; final check pending"],
        ["LANL experiments", stat(ev, hd, bd), "Full login stream, final test on days 8 to 29"],
        ["Unseen attack experiments", stat(u, c), "UNSW and CIC finished, against other methods" if u and c else "UNSW finished; CIC still to come" if u else "CIC finished; UNSW still to come" if c else "UNSW and CIC still to come"],
        ["Path reconstruction experiments", stat(ch, cm), "Six planted attack strategies"],
        ["Agent swarm experiments", DONE if sw else OPEN, f"{sw['swarms']} simulated swarms in real LANL traffic" if sw else "Runs are not finished"],
        ["Research paper (IEEE format)", ("Prepared", AMBER if waiting else "1D7A4A") if paper else ("Draft", AMBER), "Not yet submitted; last results to be added" if waiting else "Manuscript prepared, not yet submitted"]]
nd = sum(r[1][1] == "1D7A4A" for r in rows)
s, p = slide(f"Work status: {nd} of {len(rows)} work items are complete",
             "This table is honest about where we are. Green means the output exists and has been checked. Orange means it is still running or only partly finished. "
             "The design, the code and the tests are complete. " + ("All planned experiments for this review have results." if not waiting else f"Results still to come: {', '.join(waiting)}. We fill in numbers only when the runs finish.") + " The manuscript is prepared in IEEE format but not yet submitted.",
             "What is the biggest remaining risk?", "Repeating the large experiments with different random seeds takes time, and we need it to be sure that the results are stable. That is the first item in our plan.")
table(p, L, 1.3, FULL, ["Work item", "Status", "Detail"], rows, [1.55, 0.55, 2.2], 18, 0.52, head_h=0.48)
p.text(L, 6.6, FULL, 0.3, "No specific suggestions were recorded at the previous review. Points raised today will go into the logbook.", 14, MUTED)

# ------------------------------------------------------------------ 22. plan
s, p = slide("Future plan: stable results first, then submit by 9 March",
             "Our plan has five steps. First we act on what you tell us today. Then we work on our biggest weakness: on LANL the attacker used almost only one machine, and our rule that fades repeated odd logins also hides that attacker. We will also repeat the experiments with more random seeds, so the numbers are reliable. In February we improve the console and get the paper approved by our guide. "
             "The target is the IEEE CSR conference, with a deadline of 9 March 2027. If we miss it, IEEE LCN on 2 May is the backup, and the dates in between are our proposal.",
             "Is two months enough?", "The system is built and the paper is in IEEE format. The remaining work is repeated runs, corrections and approval. If something slips, the backup conference gives us until 2 May.")
steps = [("2 to 9 Jan", "Act on this review", "Record the panel's points in the logbook and fix the urgent ones"), ("10 to 31 Jan", "Make results firm", "Catch an attacker who works from one machine; repeat runs with more seeds"),
         ("1 to 14 Feb", "Improve the console", "Try new CSV logs; collect feedback from our guide"), ("15 Feb to 1 Mar", "Finish the paper", "Final numbers, guide's corrections and approval"), ("By 9 Mar", "Submit", "IEEE CSR 2027, 6 pages, after approval")]
p.line([(0.7, 1.93), (12.6, 1.93)], RULE, 4, head=None)
for k, (d, h, t) in enumerate(steps):
    x = L + k * 2.5; last = k == 4
    p.badge(x + 0.95, 1.7, k + 1, 0.46, AMBER if last else PURPLE)
    p.box(x, 2.4, 2.33, 2.75, None, None, SAND if last else MIST, AMBER if last else RULE)
    p.text(x + 0.14, 2.52, 2.05, 0.36, d, 16, AMBER if last else PURPLE, True); p.text(x + 0.14, 2.9, 2.05, 0.65, h, 18, NAVY, True); p.text(x + 0.14, 3.58, 2.07, 1.5, t, 16)
p.text(L, 5.45, FULL, 0.36, "After submission", 18, PURPLE, True)
p.text(L, 5.85, FULL, 0.7, ["Backup venue if needed: IEEE LCN 2027, deadline 2 May 2027. Project report and final review on the dates the department sets."], 16)
p.text(L, 6.55, FULL, 0.3, "Conference deadlines checked on 1 January 2027. The other dates are proposed by the team.", 14, MUTED)

# ------------------------------------------------------------------ 23. publication
s, p = slide("Publication status: manuscript prepared, not yet submitted",
             "Our manuscript is prepared in the IEEE conference format. We want to be clear that it is not submitted yet and nothing is accepted. We will submit it only after our guide approves it. "
             "The target is IEEE CSR 2027, the International Conference on Cyber Security and Resilience. The deadline is 9 March 2027 and the limit is 6 pages. The paper now has two parts: the path of one intruder, and swarms of AI agents.",
             "Why have you not submitted it yet?", "We want the full results to be final and our guide to approve the paper first. The deadline is 9 March, so there is time to do this properly.")
for k, (h, t, st) in enumerate((("Write in IEEE format", "Manuscript prepared" if paper else "PENDING: PDF", 1 if paper else 2), ("Guide approval", "Next step", 2), ("Submit", "Not submitted", 0), ("Review decision", "Not started", 0))):
    x = L + k * 3.13; f, l = ((WHITE, RULE), (LILAC, PURPLE), (SAND, AMBER))[st]
    b = p.box(x, 1.4, 2.94, 1.25, h, [[(t, dict(size=18, color=(MUTED, PURPLE, AMBER)[st], bold=True))]], f, l, head_size=18)
    if k:
        p.line([(x - 0.19, 2.02), (x, 2.02)], MUTED)
if not paper:
    PENDING.append("paper PDF in paper/")
table(p, L, 3.05, FULL, ["", "Target", "Backup"], [["Conference", "IEEE CSR 2027: Int. Conf. on Cyber Security and Resilience", "IEEE LCN 2027: Conf. on Local Computer Networks"], ["Deadline", "9 March 2027", "2 May 2027"], ["Length", "6 pages", "to be adapted to the LCN rules"]], [0.5, 1.5, 1.4], 18, 0.56, head_h=0.48)
p.text(L, 5.42, FULL, 0.36, "TRAIL: Detecting Multi-Stage Lateral Movement and Agent Swarms with Temporal Graph Networks", 18, NAVY, True)
p.text(L, 5.84, FULL, 1.1, [[("What is new, to the best of our knowledge: ", dict(bold=True, color=PURPLE)), ("(1) e-values that move between computers and accounts along a login graph, with the alarm line set from an alert budget; "
       "(2) swarm detection tested on real logins, with the share that a response prevents. All earlier ideas are credited.", {})]] + ([f"Results still to be added: {', '.join(waiting)}."] if waiting else []), 18)

# ------------------------------------------------------------------ 24. conclusion
shown = ["34 automatic tests pass." + (f" Asked for {short(r20['requested'])} alarms a day, measured {short(r20['alarms_per_day'])}." if r20 else "")]
if tk:
    shown.append("Unseen attacks: " + ("best AP of the methods without labels" if not lost else "AP") + ", " + ", ".join(f"{num(r['ap'], '{:.2f}')} on {n}" for n, r in tk) + ".")
if t10:
    shown.append(f"LANL: 10 checks a day uncover {pct(t10['covered'])} of attack logins" + ("." if t10["covered"] >= b10["covered"] else f"; {b10['method']}: {pct(b10['covered'])}."))
if TR:
    shown.append(f"Planted attacks: {pct(TR['hops_recovered'])} of steps rebuilt" + ("." if TR["hops_recovered"] >= bh["hops_recovered"] else f"; {bh['method']}: {pct(bh['hops_recovered'])}."))
if sw:
    shown.append(f"Swarms of 12 or 24 simulated agents: {p0(big['trail']['mean'])} found. The path rule alone: {p0(big['path20']['mean'])}.")
    shown.append(f"Acting at once prevents {p0(pv('lock+check', 0))} of a caught swarm's logins.")
limits = ["It can miss attacks. It only limits false alarms." + (f" On the real LANL attack, cases hold only {pct(r20['red_covered'])} of the attack logins." if r20 and (r20.get("red_covered") or 0) < 0.5 and r20.get("red_covered") is not None else ""), "The alarm limit is an average, so we measure the real rate.",
          f"With attack labels, XGBoost ranks better on {' and '.join(xbeat)}." if xbeat else "An intruder who copies normal habits is very hard to see."] + (["The swarms are simulated. We have no log of a real agent attack."] if sw else [])
s, p = slide("Conclusion: weak clues, joined in time, become one clear case",
             "To conclude, we built a complete system that reads real logins, learns what is normal without attack labels, and joins weak clues into a path. A second rule sees swarms, which leave no path. The analyst decides the number of alarms. We also told you its limits: the alarm limit is an average and rests on an assumption, and it does not promise to find every attack. "
             "Next we will make the results firm and submit the paper after approval. Thank you. We are happy to take questions and show the demo.",
             "If you had to name one weakness, what would it be?", "An intruder who uses only the machines and accounts they normally use is very hard to see, because every step looks usual. Our mimic strategy is designed to test exactly this.")
for k, (h, c, items) in enumerate((("What we built", PURPLE, ["A temporal graph model with memory for computers and accounts.", "Evidence that follows one intruder, with an alarm line set by the analyst.", "A second rule for swarms of AI agents, which leave no path.", "A working console that gives reasons and helps to stop the attack."]),
                                   ("What we have shown", BLUE, shown), ("What it does not promise", AMBER, limits))):
    x = L + k * 4.18
    p.box(x, 1.35, 3.97, 4.5, None, None, MIST, RULE); p.text(x + 0.22, 1.5, 3.6, 0.42, h, 20, c, True)
    p.text(x + 0.22, 2.05, 3.55, 3.7, items, 18 if len(items) < 4 and not (items is shown and waiting) else 16, gap=8)
if waiting:
    pending(p, L + 4.18 + 0.22, 4.72, 3.53, 0.98, "results: " + ", ".join(waiting))
b = p.shape("ROUNDED_RECTANGLE", L, 6.05, FULL, 0.82, NAVY, None, name="Closing")
write(b.text_frame, "One login is a dot. TRAIL draws the line between the dots and asks a person to look.", 20, WHITE, True, "c", "m")

# ------------------------------------------------------------------ 25. references
s, p = slide("Backup: references",
             "These are the main works we build on. Number 11 is the base paper from our literature review. Numbers 1 and 2 are the closest models. Numbers 5 and 6 are the closest mathematics. Number 7 is the test protocol that we follow. Numbers 12 and 13 describe the attack by AI agents in July 2026, and number 14 is the closest idea to our swarm watch. The full list is in the paper. We do not need to read this slide aloud.",
             "What is your base paper, and which paper is closest?", "Our base paper is number 11, Duan and others, 2024: attack detection on a continuous-time graph with memory. It learns from labelled attacks on network flows. We learn only normal behaviour, work on logins, and rebuild the path. For lateral movement the closest model is Jbeil, reference 2. For the mathematics it is Rovatsos and others, reference 5, who follow a moving anomaly along network edges. We move evidence along real logins between computers and accounts, using scores from a learned model.")
refs = ["E. Rossi et al., \u201cTemporal graph networks for deep learning on dynamic graphs,\u201d arXiv:2006.10637, 2020.",
        "J. Khoury et al., \u201cJbeil: Temporal graph-based inductive learning to infer lateral movement in evolving enterprise networks,\u201d in Proc. IEEE Symp. Security and Privacy, 2024, pp. 3644\u20133660.",
        "G. Ho et al., \u201cHopper: Modeling and detecting lateral movement,\u201d in Proc. 30th USENIX Security Symp., 2021, pp. 3093\u20133110.",
        "N. Heard and P. Rubin-Delanchy, \u201cNetwork-wide anomaly detection via the Dirichlet process,\u201d in Proc. IEEE Conf. Intelligence and Security Informatics, 2016, pp. 220\u2013224.",
        "G. Rovatsos, S. Zou, and V. V. Veeravalli, \u201cSequential algorithms for moving anomaly detection in networks,\u201d Sequential Analysis, vol. 39, no. 1, pp. 6\u201331, 2020.",
        "J. Shin, A. Ramdas, and A. Rinaldo, \u201cE-detectors: A nonparametric framework for sequential change detection,\u201d New England J. Statistics in Data Science, vol. 2, no. 2, pp. 229\u2013260, 2024.",
        "C. Larroche, \u201cOn fair and realistic performance evaluations for graph-based lateral movement detectors,\u201d arXiv:2607.29390, 2026.",
        "V. Vovk and R. Wang, \u201cE-values: Calibration, combination and applications,\u201d Annals of Statistics, vol. 49, no. 3, pp. 1736\u20131754, 2021.",
        "V. Bou\u010dek and M. Hus\u00e1k, \u201cReplication: Network-based lateral movement detection methods using machine learning,\u201d in Proc. 21st Int. Conf. Network and Service Management, 2025.",
        "A. D. Kent, \u201cComprehensive, multi-source cyber-security events data set,\u201d Los Alamos National Laboratory, 2015, doi: 10.17021/1179829.",
        "G. Duan, H. Lv, H. Wang, G. Feng, and X. Li, \u201cPractical cyber attack detection with continuous temporal graph in dynamic network system,\u201d IEEE Trans. Information Forensics and Security, vol. 19, pp. 4851\u20134864, 2024.",
        "Hugging Face, \u201cAnatomy of a frontier lab agent intrusion: A technical timeline of the July 2026 incident,\u201d 2026.",
        "R. Greenblatt, A. Cotra, and H. Wijk, \u201cBrief independent investigation of agents\u2019 behavior, reasoning and collaboration in the OpenAI / Hugging Face hacking incident,\u201d METR, 2026.",
        "M. Javed and V. Paxson, \u201cDetecting stealthy, distributed SSH brute-forcing,\u201d in Proc. ACM CCS, 2013, pp. 85\u201396."]
p.text(L, 1.2, FULL, 5.75, [[(f"[{k + 1}]  ", dict(bold=True, color=PURPLE)), (t, {})] for k, t in enumerate(refs)], 14, gap=3)

BACKUP.append(s)

# ------------------------------------------------------------------ save
ids = PRS.slides._sldIdLst
for b in BACKUP:                                          # move to the end and hide
    e = next(i for i in ids if PRS.part.related_part(i.rId) is b.part); ids.remove(e); ids.append(e); b._element.set("show", "0")
PRS.core_properties.title = "TRAIL: Major Project Phase-II Review-I"; PRS.core_properties.author = "Team 05"
PRS.save(ARG.out); print("saved", ARG.out, "with", len(PRS.slides) - len(BACKUP), "slides and", len(BACKUP), "hidden backup slides")
print("PENDING:", "; ".join(PENDING) if PENDING else "nothing")
if not ARG.no_render:
    for f in glob.glob(os.path.join(ARG.render_dir, "*.png")):
        os.remove(f)
    dg.powerpoint(ARG.out, os.path.splitext(ARG.out)[0] + ".pdf", ARG.render_dir); print("PDF and slide images written")
