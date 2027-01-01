"""System design diagrams drawn as native, editable PowerPoint shapes.

Each function draws inside a 12.33 x 4.75 inch area. build_deck.py calls them for the slides, and
`python diagrams.py` writes the same drawings as PNG, SVG and PDF files in this folder.
Names of classes and functions follow code/trail/*.py and prototype/engine.py, server.py.
"""
import os
from lxml import etree
from pptx.dml.color import RGBColor
from pptx.enum.dml import MSO_LINE, MSO_THEME_COLOR
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

NAVY, BLUE, PURPLE, AMBER, INK, MUTED, WHITE = "12285A", "1B4B91", "5B3FA8", "B86E00", "1F2A44", "55607A", "FFFFFF"
ICE, MIST, LILAC, SAND, RULE = "E6EDF8", "F4F6FC", "F0EBFB", "FFF3DC", "C9D2E6"
THEME = {NAVY: MSO_THEME_COLOR.TEXT_2, PURPLE: MSO_THEME_COLOR.ACCENT_1, BLUE: MSO_THEME_COLOR.ACCENT_2,
         AMBER: MSO_THEME_COLOR.ACCENT_3, INK: MSO_THEME_COLOR.TEXT_1, WHITE: MSO_THEME_COLOR.BACKGROUND_1}
SIZE = (12.33, 4.75)
ALIGN = dict(l=PP_ALIGN.LEFT, c=PP_ALIGN.CENTER, r=PP_ALIGN.RIGHT)
ANCHOR = dict(t=MSO_ANCHOR.TOP, m=MSO_ANCHOR.MIDDLE, b=MSO_ANCHOR.BOTTOM)


def paint(color, hexa):
    if hexa in THEME:
        color.theme_color = THEME[hexa]
    else:
        color.rgb = RGBColor.from_string(hexa)


def write(tf, text, size=14, color=INK, bold=False, align="l", anchor="t", inset=0.06, gap=0, italic=False):
    """text: a string, or a list of paragraphs; a paragraph is a string or a list of (text, {size,bold,color,italic})."""
    tf.word_wrap = True
    tf.vertical_anchor = ANCHOR[anchor]
    tf.margin_left = tf.margin_right = Inches(inset)
    tf.margin_top = tf.margin_bottom = Inches(min(inset, 0.05))
    paras = text if isinstance(text, list) else [text]
    for k, para in enumerate(paras):
        p = tf.paragraphs[0] if k == 0 else tf.add_paragraph()
        p.alignment = ALIGN[align]
        if gap and k:
            p.space_before = Pt(gap)
        for run in ([(para, {})] if isinstance(para, str) else para):
            t, o = run
            r = p.add_run(); r.text = t
            f = r.font
            f.size, f.bold, f.italic = Pt(o.get("size", size)), o.get("bold", bold), o.get("italic", italic)
            paint(f.color, o.get("color", color))


class Pen:
    def __init__(self, slide, ox=0.0, oy=0.0):
        self.s, self.ox, self.oy = slide, ox, oy

    def _xywh(self, x, y, w, h):
        return Inches(x + self.ox), Inches(y + self.oy), Inches(w), Inches(h)

    def shape(self, kind, x, y, w, h, fill=WHITE, line=BLUE, lw=1.25, dash=False, name=None):
        sh = self.s.shapes.add_shape(getattr(MSO_SHAPE, kind), *self._xywh(x, y, w, h))
        sh.shadow.inherit = False
        if fill is None:
            sh.fill.background()
        else:
            sh.fill.solid(); paint(sh.fill.fore_color, fill)
        if line is None:
            sh.line.fill.background()
        else:
            paint(sh.line.color, line); sh.line.width = Pt(lw)
            if dash:
                sh.line.dash_style = MSO_LINE.DASH
        if kind == "ROUNDED_RECTANGLE":
            sh.adjustments[0] = min(0.5, 0.09 / min(w, h))
        if name:
            sh.name = name
        return sh

    def box(self, x, y, w, h, head=None, body=None, fill=WHITE, line=BLUE, kind="ROUNDED_RECTANGLE", color=None, head_size=16,
            size=14, align="c", anchor="m", num=None, lw=1.25, dash=False, inset=0.08):
        color = color or (WHITE if fill in (NAVY, PURPLE, BLUE) else INK)
        sh = self.shape(kind, x, y, w, h, fill, line, lw, dash, name=(head or "Box") if isinstance(head, str) else "Box")
        paras = []
        if head:
            paras.append([(head, dict(size=head_size, bold=True, color=color if color == WHITE else NAVY))])
        for b in ([] if body is None else body if isinstance(body, list) else [body]):
            paras.append(b if isinstance(b, list) else [(b, dict(size=size, color=color))])
        if paras:
            write(sh.text_frame, paras, align=align, anchor=anchor, inset=inset)
        if num is not None:
            self.badge(x - 0.13, y - 0.17, num)
        return sh

    def badge(self, x, y, num, d=0.38, fill=PURPLE):
        b = self.shape("ROUNDED_RECTANGLE", x, y, d, d, fill, None, name=f"Step {num}")
        write(b.text_frame, str(num), 16, WHITE, True, "c", "m", 0)

    def text(self, x, y, w, h, text, size=14, color=INK, bold=False, align="l", anchor="t", inset=0.0, bg=None, gap=0, italic=False, name=None):
        t = self.s.shapes.add_textbox(*self._xywh(x, y, w, h))
        if bg:
            t.fill.solid(); paint(t.fill.fore_color, bg)
        if name:
            t.name = name
        write(t.text_frame, text, size, color, bold, align, anchor, inset, gap, italic)
        return t

    def _style(self, ln, color, lw, dash, head, tail):
        paint(ln.color, color); ln.width = Pt(lw)
        if dash:
            ln.dash_style = MSO_LINE.DASH
        el = ln._get_or_add_ln()
        for ref in el.getparent().getparent().iter(qn("a:effectRef")):       # no theme shadow on lines
            ref.set("idx", "0")
        for tag, v in (("a:headEnd", tail), ("a:tailEnd", head)):           # DrawingML head = start of the line
            if v:
                e = etree.SubElement(el, qn(tag)); e.set("type", v); e.set("w", "med"); e.set("len", "med")

    def link(self, a, sa, b, sb, color=NAVY, lw=1.75, dash=False, head="triangle", tail=None):
        """Straight connector glued to two shapes; sides t,l,b,r."""
        side = dict(t=0, l=1, b=2, r=3)
        c = self.s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, 0, 0, 0, 0)
        c.begin_connect(a, side[sa]); c.end_connect(b, side[sb])
        self._style(c.line, color, lw, dash, head, tail)
        return c

    def line(self, pts, color=NAVY, lw=1.75, dash=False, head="triangle", tail=None):
        """Straight or right-angled line through the given points."""
        q = [(x + self.ox, y + self.oy) for x, y in pts]
        if len(q) == 2:
            c = self.s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, *(Inches(v) for v in (*q[0], *q[1])))
            self._style(c.line, color, lw, dash, head, tail)
            return c
        fb = self.s.shapes.build_freeform(int(Inches(q[0][0])), int(Inches(q[0][1])), scale=1.0)
        fb.add_line_segments([(int(Inches(x)), int(Inches(y))) for x, y in q[1:]], close=False)
        sh = fb.convert_to_shape(); sh.fill.background(); sh.shadow.inherit = False; sh.name = "Arrow"
        self._style(sh.line, color, lw, dash, head, tail)
        return sh


# ---------------------------------------------------------------- 1. architecture
def architecture(p):
    X, W, H1, Y1, Y2 = (3.2, 6.42, 9.64), 2.5, 1.55, 0.5, 2.78
    for y, h, t, c in ((0, 2.2, "LEARN WHAT IS NORMAL (no attack labels used)", MIST), (2.3, 2.14, "DECIDE AND EXPLAIN", LILAC)):
        p.shape("ROUNDED_RECTANGLE", 2.95, y, 9.38, h, c, None, name="Lane")
        p.text(3.35, y + 0.03, 6, 0.3, t, 14, MUTED, True)
    logs = p.box(0, Y1, 2.2, H1, "Logs", ["Logins (LANL) or network flows, in time order"], ICE, kind="FLOWCHART_MAGNETIC_DISK")
    b = [p.box(x, Y1, W, H1, h, t, num=i + 1) for i, (x, h, t) in enumerate(zip(X, ("Graph builder", "Temporal memory", "Surprise heads"), (
        "Computer = node. Login = time-stamped arrow. Account rides on it.",
        "TGN: a memory for each computer and account, updated after scoring.",
        "Usual source? Usual destination? Usual manner?")))]
    cal, case = [p.box(x, Y2, W, H1 - 0.02, h, t, num=n, line=PURPLE) for x, n, h, t in (
        (X[2], 4, "Calibrator", "Ranks each surprise against the past 3 days of similar machines: p-value."),
        (X[0], 6, "Case builder", "Walks back along the evidence; gives a plain reason for each step."))]
    watch = p.box(X[1], Y2 - 0.12, W, 0.74, "Swarm watch", "Counts odd logins at once", PURPLE, PURPLE, num="5b")
    flow = p.box(X[1], Y2 + 0.83, W, 0.74, "Evidence flow", "Joins steps: alarm if A \u2265 B", NAVY, NAVY, num="5a")
    ui = p.box(0, Y2, 2.2, H1 - 0.02, "TRAIL Console", ["Security analyst sees the path and decides"], ICE)
    for s, d in ((logs, b[0]), (b[0], b[1]), (b[1], b[2])):
        p.link(s, "r", d, "l") if s is not logs else p.line([(2.2, Y1 + H1 / 2), (3.2, Y1 + H1 / 2)])
    p.link(b[2], "b", cal, "t"); p.link(case, "l", ui, "r")
    ym = Y2 + (H1 - 0.02) / 2
    for y in (Y2 + 0.25, Y2 + 1.2):                                                # the p-values go to both rules, both can open a case
        p.line([(X[2], ym), (X[2] - 0.36, ym), (X[2] - 0.36, y), (X[1] + W, y)]); p.line([(X[1], y), (X[1] - 0.36, y), (X[1] - 0.36, ym), (X[0] + W, ym)])
    p.line([(1.1, Y2 + H1 - 0.02), (1.1, 4.62), (7.67, 4.62), (7.67, Y2 + 1.57)], AMBER)
    p.text(2.6, 4.48, 3.6, 0.28, "analyst sets the budget: k alarms a day", 14, AMBER, True, "c", "m", bg=WHITE)


# ---------------------------------------------------------------- 2. data flow
def _proc(p, x, y, n, t, w=1.74, h=0.86):
    return p.box(x, y, w, h, None, [[(f"{n}  ", dict(size=15, bold=True, color=PURPLE)), (t, dict(size=15, bold=True, color=NAVY))]], WHITE, PURPLE, inset=0.05)


def _ext(p, x, y, t, w=1.74, h=0.86):
    return p.box(x, y, w, h, t, None, ICE, NAVY, "RECTANGLE", head_size=15, inset=0.05)


def _store(p, x, y, t, w=1.74, h=0.42):
    return p.box(x, y, w, h, None, [[(t, dict(size=14, color=INK))]], SAND, AMBER, "RECTANGLE", inset=0.02)


def dfd(p):
    p.shape("ROUNDED_RECTANGLE", 0, 0, 2.62, 4.75, MIST, None, name="Level 0 panel")
    p.text(0.2, 0.06, 2.3, 0.3, "LEVEL 0: whole system", 14, MUTED, True)
    a = _ext(p, 0.3, 0.5, "Log source", 2.02, 0.7)
    s = p.box(0.3, 1.85, 2.02, 1.05, "0  TRAIL", None, NAVY, NAVY, head_size=18)
    u = _ext(p, 0.3, 3.75, "Security analyst", 2.02, 0.7)
    p.link(a, "b", s, "t"); p.text(1.4, 1.37, 1.15, 0.3, "logins")
    p.line([(0.85, 2.9), (0.85, 3.75)]); p.text(0.12, 3.16, 0.68, 0.3, "cases", align="r")
    p.line([(1.75, 3.75), (1.75, 2.9)], AMBER); p.text(1.84, 3.04, 0.76, 0.6, ["alert", "budget"], color=AMBER, bold=True)
    X, Y1, Y2 = (3.0, 5.53, 8.06, 10.59), 1.05, 3.02
    p.text(3.0, 0.06, 4.9, 0.3, "LEVEL 1: inside TRAIL", 14, MUTED, True)
    src, p1, p2, p3 = _ext(p, X[0], Y1, "Log source"), _proc(p, X[1], Y1, 1, "Build graph"), _proc(p, X[2], Y1, 2, "Score surprise"), _proc(p, X[3], Y1, 3, "Calibrate")
    p4, p5, an = _proc(p, X[3], Y2, 4, "Check path and swarm"), _proc(p, X[2], Y2, 5, "Build case"), _ext(p, X[1], Y2, "Security analyst")
    d1, d2 = _store(p, X[2], 0.1, "D1  Memory"), _store(p, X[3], 0.1, "D2  Past scores")
    d3, d4 = _store(p, X[3] - 0.25, 4.3, "D3  Evidence, counts", 1.99), _store(p, X[2], 4.3, "D4  Cases")
    for a, b, t, x in ((src, p1, "logins", 0), (p1, p2, "edges", 1), (p2, p3, "surprise", 2)):
        p.link(a, "r", b, "l"); p.text(X[x] + 1.74, Y1 + 0.13, 0.79, 0.28, t, align="c")
    for a, b, t, x in ((p4, p5, "alarms", 2), (p5, an, "cases", 1)):
        p.link(a, "l", b, "r"); p.text(X[x] + 1.74, Y2 + 0.13, 0.79, 0.28, t, align="c")
    p.link(p3, "b", p4, "t"); p.text(11.55, 2.13, 0.78, 0.28, "p-values")
    for d, q in ((d1, p2), (d2, p3)):
        p.link(d, "b", q, "t", AMBER, tail="triangle")
    p.link(p5, "b", d4, "t", AMBER, tail="triangle"); p.line([(X[3] + 0.87, Y2 + 0.86), (X[3] + 0.87, 4.3)], AMBER, tail="triangle")
    p.line([(6.4, Y2), (6.4, 2.5), (10.95, 2.5), (10.95, Y2)], AMBER)
    p.text(7.1, 2.2, 3.0, 0.28, "alert budget: k alarms a day", 14, AMBER, True, "c")
    for y, f, l, t in ((3.05, ICE, NAVY, "person or system"), (3.45, WHITE, PURPLE, "process"), (3.85, SAND, AMBER, "stored data")):
        p.shape("RECTANGLE", 3.0, y + 0.04, 0.3, 0.22, f, l, name="Key"); p.text(3.4, y, 1.95, 0.3, t, color=MUTED, anchor="m")


# ---------------------------------------------------------------- 3. use case
def _actor(p, x, y, t):
    p.shape("OVAL", x - 0.17, y, 0.34, 0.34, WHITE, NAVY, 2, name="Actor")
    for a, b in (((x, y + .34), (x, y + .9)), ((x - .32, y + .54), (x + .32, y + .54)), ((x, y + .9), (x - .26, y + 1.3)), ((x, y + .9), (x + .26, y + 1.3))):
        p.line([a, b], NAVY, 2, head=None)
    p.text(x - 1.05, y + 1.34, 2.1, 0.55, t, 16, NAVY, True, "c")


def usecase(p):
    p.shape("ROUNDED_RECTANGLE", 2.5, 0, 7.33, 4.75, MIST, RULE, name="System boundary")
    p.text(2.7, 0.05, 3, 0.3, "TRAIL Console", 14, MUTED, True)
    L, R, W, H, Y = 2.95, 6.55, 2.95, 0.66, [0.42 + 0.86 * k for k in range(5)]
    ov = lambda x, y, t, f=WHITE, l=PURPLE: p.box(x, y, W, H, t, None, f, l, "OVAL", head_size=15, inset=0.02)
    left = [ov(L, y, t) for y, t in zip(Y, ("Load a log file", "Set alerts per day", "Watch logins live", "Open a case", "Confirm or dismiss"))]
    launch, res = ov(R, Y[0], "Launch a practice attack"), ov(R, Y[1], "View test results")
    score, host, stop = ov(R, Y[2], "Score and link logins", NAVY, NAVY), ov(R, Y[3], "Inspect one computer"), ov(R, Y[4], "Plan how to stop it")
    _actor(p, 1.05, 1.45, "Security analyst"); _actor(p, 11.28, 0.55, ["Tester or", "demonstrator"])
    for y in Y:
        p.line([(1.5, 2.1), (L, y + H / 2)], MUTED, 1.25, head=None)
    for y in Y[:2]:
        p.line([(10.85, 1.2), (R + W, y + H / 2)], MUTED, 1.25, head=None)
    p.link(left[2], "r", score, "l", dash=True); p.link(host, "l", left[3], "r", dash=True); p.line([(R, Y[4] + H / 2), (L + W - 0.28, Y[3] + H - 0.1)], dash=True)
    p.text(5.72, Y[2] + H / 2 + 0.06, 1.05, 0.26, "\u00abinclude\u00bb", 14, MUTED, align="c")
    p.text(5.72, Y[3] + H / 2 + 0.06, 1.05, 0.26, "\u00abextend\u00bb", 14, MUTED, align="c")
    p.text(5.1, 0.05, 4.6, 0.3, "include = always happens, extend = optional", 14, MUTED, align="r")


# ---------------------------------------------------------------- 4. class
def _cls(p, x, y, w, h, name, attrs, ops, fill=NAVY):
    top = 0.36
    body = p.shape("RECTANGLE", x, y, w, h, WHITE, fill, name=name + " members")
    hd = p.shape("RECTANGLE", x, y, w, top, fill, fill, name=name)
    write(hd.text_frame, name, 16, WHITE, True, "c", "m", 0.02)
    ya = y + top + 0.03
    if attrs:
        ha = 0.235 * len(attrs) + 0.08
        p.text(x + 0.09, ya, w - 0.12, ha, attrs, 14)
        ya += ha + 0.03
    if attrs and ops:
        p.line([(x, ya), (x + w, ya)], fill, 1, head=None); ya += 0.02
    if ops:
        p.text(x + 0.09, ya, w - 0.12, 0.235 * len(ops) + 0.06, ops, 14, BLUE)
    return body


def classes(p):
    _cls(p, 0, 0, 2.45, 1.3, "Hub (server)", ["eng: Engine", "clients, speed"], ["load(), send()"])
    _cls(p, 0, 1.42, 2.45, 1.07, "CaseBook", ["cases, level"], ["alarm(), follow()"], PURPLE)
    _cls(p, 0, 2.61, 2.45, 1.07, "SwarmWatch", ["hourly record, cases"], ["push()"], PURPLE)
    _cls(p, 0, 3.8, 2.45, 0.95, "Landscape (drills)", ["workstations, servers", "admins, visits"], [], BLUE)
    _cls(p, 3.2, 0, 2.85, 4.3, "Engine", ["model: Trail", "flow: EvidenceFlow", "watch: SwarmWatch", "st: Stream", "book: CaseBook", "per_day, clock"],
         ["step(until)", "_pvalues(z, s, u)", "_cases(lo, alarm)", "_swarm(i, j)", "reason(i)", "case(id), host(name)", "set_budget(per_day)", "inject(), inject_swarm()", "respond(case, lock, check)"])
    _cls(p, 6.8, 0, 2.8, 1.75, "Trail (neural network)", ["mem_h, mem_u: memories", "gru_h, gru_u: updaters"], ["forward(), surprise()", "observe(), restore()"], PURPLE)
    _cls(p, 6.8, 2.0, 2.8, 1.45, "EvidenceFlow", ["Wh, Wu: evidence", "threshold, share"], ["push(), host_evidence()"], PURPLE)
    _cls(p, 6.8, 3.67, 2.8, 1.08, "Stream", ["t, src, dst, cred, cats"], ["batches(lo, hi, size)"], BLUE)
    _cls(p, 10.35, 0, 1.98, 0.95, "PairTable", None, ["features()", "update()"], BLUE)
    _cls(p, 10.35, 1.2, 1.98, 0.7, "TimeEnc", None, ["forward()"], BLUE)
    _cls(p, 10.35, 2.15, 1.98, 0.95, "FlowTable", None, ["advance()", "features()"], BLUE)
    own = dict(head=None, tail="diamond", lw=1.5)
    p.line([(2.45, 0.7), (3.2, 0.7)], **own); p.line([(3.2, 1.96), (2.45, 1.96)], **own); p.line([(3.2, 3.15), (2.45, 3.15)], **own)
    for y in (0.9, 2.7, 3.95):
        p.line([(6.05, y), (6.8, y)], **own)
    p.line([(9.6, 0.45), (10.35, 0.45)], **own); p.text(10.0, 0.14, 0.3, 0.28, "3", color=MUTED, align="r")
    p.line([(9.6, 0.9), (10.13, 0.9), (10.13, 1.55), (10.35, 1.55)], **own)
    p.line([(9.6, 1.25), (9.97, 1.25), (9.97, 2.62), (10.35, 2.62)], **own)
    p.line([(9.6, 1.6), (9.8, 1.6), (9.8, 4.2), (9.6, 4.2)], dash=True, lw=1.5)
    p.line([(3.2, 4.05), (2.45, 4.05)], dash=True, lw=1.5)
    p.line([(10.35, 3.65), (10.95, 3.65)], **own); p.text(11.05, 3.5, 1.28, 0.3, "owns", color=MUTED, anchor="m")
    p.line([(10.35, 4.05), (10.95, 4.05)], dash=True, lw=1.5); p.text(11.05, 3.9, 1.28, 0.3, "uses", color=MUTED, anchor="m")
    p.text(2.6, 4.42, 4.1, 0.3, "Dark: data held.  Blue: what it can do.", 14, MUTED, align="c")


# ---------------------------------------------------------------- 5. sequence
def sequence(p):
    X = [1.05, 3.45, 6.0, 9.0, 11.3]
    for x, t, f in zip(X, ("Console screen", "Hub (server)", "Engine", "Trail (model)", "EvidenceFlow"), (BLUE, NAVY, NAVY, PURPLE, PURPLE)):
        p.line([(x, 0.4), (x, 4.75)], MUTED, 1, dash=True, head=None)
        p.box(x - 1.03, 0, 2.06, 0.42, t, None, f, f, head_size=16)
    p.shape("RECTANGLE", 0.1, 3.3, 11.1, 1.4, SAND, AMBER, 1.25, name="Alt frame")
    for x in X[:4]:
        p.line([(x, 3.3), (x, 4.7)], MUTED, 1, dash=True, head=None)
    p.text(1.17, 3.33, 2.2, 0.76, ["only if A \u2265 B, or a new", "record, or an open", "case continues"], 14, AMBER, True)
    p.shape("RECTANGLE", X[2] - 0.07, 0.72, 0.14, 3.72, ICE, BLUE, 1, name="Activation")
    e = 0.07

    def msg(y, a, b, t, ret=False, x=None, w=None, al="c"):
        p.line([(a, y), (b, y)], MUTED if ret else NAVY, 1.5, dash=ret)
        l, r = min(a, b), max(a, b)
        p.text(l if x is None else x, y - 0.275, (r - l) if w is None else w, 0.27, t, 14, INK, align=al)

    def own(y, t):
        p.line([(X[2] + e, y), (X[2] + 0.4, y), (X[2] + 0.4, y + 0.19), (X[2] + e, y + 0.19)], NAVY, 1.5)
        p.text(X[2] + 0.48, y - 0.06, 4.6, 0.3, t, 14, INK, anchor="m")

    msg(0.78, X[1], X[2] - e, "1. step(): login is due")
    msg(1.08, X[2] + e, X[3], "2. forward(), surprise()")
    msg(1.42, X[3], X[2] + e, "3. three surprise scores", True)
    own(1.62, "4. _pvalues(), then p_to_e()")
    msg(2.22, X[2] + e, X[3], "5. observe(): update memory")
    msg(2.63, X[2] + e, X[4], "6. push(e_all, e_cond)", x=X[2] + e, w=2.9)
    msg(3.05, X[4], X[2] + e, "7. evidence A, alarm yes/no, parent", True, x=X[2] + e, w=2.93)
    own(3.62, "8. _cases() and _swarm()")
    msg(4.22, X[2] - e, X[1], "9. path or swarm, reasons", True)
    msg(4.52, X[1], X[0], "10. live \u201ccase\u201d event")


# ---------------------------------------------------------------- 6. activity
def activity(p):
    """Two rules look at the same p-values. Row 2: one path. Row 3: many at once."""
    st = p.shape("OVAL", 0.0, 0.32, 0.32, 0.32, NAVY, NAVY, name="Start")
    b = [p.box(x, 0, 3.0, 0.95, h, t) for x, h, t in zip((0.75, 4.35, 7.95), ("Login arrives", "Score it", "Calibrate"), (
        "account u goes from s to d", "3 surprises from past data", "p-value vs the past 3 days"))]
    p.line([(0.32, 0.48), (0.75, 0.48)])
    for a, c in zip(b, b[1:]):
        p.link(a, "r", c, "l")
    Y, H = (1.28, 3.32), 1.22
    r1 = p.box(8.73, Y[0], 2.97, H, "Rule 1: follow one path", ["A = (1 + W of account) \u00d7 e_all", "+ W of source \u00d7 e_cond", "B = N / k (k alarms a day)"], NAVY, NAVY)
    r2 = p.box(8.73, Y[1], 2.97, H, "Rule 2: count at once", ["odd logins of the last 30 min,", "against the 72 most similar", "hours of the last week"], PURPLE, PURPLE)
    p.line([(10.95, 0.48), (12.1, 0.48), (12.1, Y[1] + H / 2), (11.7, Y[1] + H / 2)]); p.line([(12.1, Y[0] + H / 2), (11.7, Y[0] + H / 2)])
    al = p.box(2.75, Y[0], 2.1, Y[1] + H - Y[0], "Raise alarm", ["Rule 1: A is used up and starts again.", "", "Rule 2: once for every new high."], SAND, AMBER)
    for y, r, t in ((Y[0], r1, "A \u2265 B ?"), (Y[1], r2, "New record?")):
        d = p.shape("DIAMOND", 5.7, y, 2.3, H, SAND, AMBER, 2, name="Decision")
        write(d.text_frame, [[(t, dict(size=18, bold=True, color=NAVY))]], align="c", anchor="m", inset=0)
        p.link(r, "l", d, "r"); p.line([(5.7, y + H / 2), (4.85, y + H / 2)]); p.text(4.95, y + H / 2 - 0.33, 0.65, 0.28, "yes", 16, AMBER, True, "c")
    p.box(5.35, 2.72, 3.0, 0.4, None, [[("no: ", dict(size=14, bold=True, color=AMBER)), ("keep evidence and counts", dict(size=14))]], WHITE, BLUE, inset=0.04)
    p.line([(6.85, Y[0] + H), (6.85, 2.72)]); p.line([(6.85, Y[1]), (6.85, 3.12)])
    end = lambda x, y: (p.shape("OVAL", x, y, 0.4, 0.4, WHITE, NAVY, 2, name="End"), p.shape("OVAL", x + 0.09, y + 0.09, 0.22, 0.22, NAVY, NAVY, name="End dot"))
    p.line([(8.35, 2.92), (8.85, 2.92)]); end(8.85, 2.72); p.text(9.35, 2.77, 2.3, 0.3, "wait for next login", color=MUTED)
    tr = p.box(0, 2.16, 2.05, 1.5, "Build the case", "trace the path or list the swarm, with reasons")
    p.link(al, "l", tr, "r"); p.line([(1.02, 3.66), (1.02, 4.1)]); end(0.82, 4.1); p.text(1.35, 4.15, 1.35, 0.3, "a person decides", color=MUTED)


# ---------------------------------------------------------------- 7. deployment
def deployment(p):
    def node(x, y, w, h, t, fill):
        p.shape("RECTANGLE", x + 0.1, y, w, h - 0.1, RULE, MUTED, 1, name="Node depth")
        p.shape("RECTANGLE", x, y + 0.1, w, h - 0.1, fill, NAVY, 1.5, name=t)
        p.text(x + 0.18, y + 0.14, w - 0.3, 0.34, t, 16, NAVY, True)

    node(0, 0, 3.5, 4.4, "Training (Kaggle, laptop GPU)", MIST)
    p.box(0.3, 0.75, 2.9, 0.95, "Datasets", "LANL and two NetFlow sets", ICE, kind="FLOWCHART_MAGNETIC_DISK", inset=0.04)
    p.box(0.3, 2.0, 2.9, 0.9, "Training code", "code/trail: fit(), score()")
    p.box(0.3, 3.2, 2.9, 0.85, "Saved files", "trained model and scores", SAND, AMBER)
    p.line([(1.75, 1.7), (1.75, 2.0)]); p.line([(1.75, 2.9), (1.75, 3.2)])
    node(4.9, 0, 7.3, 4.4, "Presenting laptop (no internet needed)", ICE)
    p.box(5.2, 0.7, 3.4, 3.4, None, None, WHITE, BLUE)
    p.text(5.3, 0.76, 3.2, 0.3, "Python process, 127.0.0.1:8070", 14, MUTED, True, "c")
    p.box(5.45, 1.14, 2.9, 0.75, "FastAPI server", "Hub")
    p.box(5.45, 2.1, 2.9, 0.75, "Replay engine", "PyTorch model, evidence", NAVY, NAVY)
    p.box(5.45, 3.15, 2.9, 0.75, "Scenario folder", "model, memory, events", SAND, AMBER)
    p.line([(6.9, 1.89), (6.9, 2.1)]); p.line([(6.9, 3.15), (6.9, 2.85)])
    p.box(10.0, 0.7, 1.95, 3.4, "Web browser", ["TRAIL Console", "(HTML and JavaScript)", "draws only what it receives"], WHITE, PURPLE)
    p.line([(10.0, 1.4), (8.35, 1.4)]); p.text(8.66, 1.08, 1.3, 0.28, "clicks (HTTP)", align="c")
    p.line([(8.35, 1.75), (10.0, 1.75)]); p.text(8.66, 1.8, 1.3, 0.52, ["live events", "(SSE)"], align="c")
    p.line([(3.2, 3.6), (5.45, 3.6)], AMBER); p.text(3.68, 3.02, 1.2, 0.52, ["copied", "once"], 14, AMBER, True, "c")
    p.text(0, 4.46, 12.33, 0.29, "SSE = server-sent events: the server pushes each new result to the page. Nothing leaves the laptop during the demo.", 14, MUTED)


ALL = [("1_system_architecture", architecture), ("2_data_flow_level_0_and_1", dfd), ("3_use_case", usecase), ("4_class", classes),
       ("5_sequence", sequence), ("6_activity", activity), ("7_deployment", deployment)]


def powerpoint(src, pdf=None, png_dir=None, px=(1920, 1080)):
    """Export through the installed PowerPoint. Closes only the file it opened; quits only if PowerPoint was not already in use."""
    import subprocess
    q = lambda s: "'" + os.path.abspath(s).replace("'", "''") + "'"
    ps = ["$ErrorActionPreference='Stop'", "$pp=New-Object -ComObject PowerPoint.Application", "$before=$pp.Presentations.Count",
          f"$d=$pp.Presentations.Open({q(src)},-1,0,0)", "try {"]
    if pdf:
        ps.append(f"$d.SaveAs({q(pdf)},32)")
    if png_dir:
        os.makedirs(png_dir, exist_ok=True)
        ps.append(f"foreach($s in $d.Slides){{$s.Export((Join-Path {q(png_dir)} ('{{0:00}}.png' -f $s.SlideIndex)),'PNG',{px[0]},{px[1]})}}")
    ps.append("} finally { $d.Close(); if($before -eq 0 -and $pp.Presentations.Count -eq 0 -and -not $pp.Visible){$pp.Quit()} }")
    subprocess.run(["powershell", "-NoProfile", "-Command", "\n".join(ps)], check=True, timeout=170)


def export(folder):
    import shutil, tempfile
    from pptx import Presentation
    import pymupdf
    pad = 0.2
    prs = Presentation(); prs.slide_width, prs.slide_height = Inches(SIZE[0] + 2 * pad), Inches(SIZE[1] + 2 * pad)
    for name, draw in ALL:
        s = prs.slides.add_slide(prs.slide_layouts[6]); draw(Pen(s, pad, pad))
    from build_theme import set_theme
    set_theme(prs)
    src = os.path.join(folder, "system_design_diagrams.pptx"); prs.save(src)
    tmp = tempfile.mkdtemp()
    w = 2560; powerpoint(src, os.path.join(tmp, "all.pdf"), tmp, (w, round(w * (SIZE[1] + 2 * pad) / (SIZE[0] + 2 * pad))))
    doc = pymupdf.open(os.path.join(tmp, "all.pdf"))
    for k, (name, _) in enumerate(ALL):
        one = pymupdf.open(); one.insert_pdf(doc, from_page=k, to_page=k); one.save(os.path.join(folder, name + ".pdf"))
        open(os.path.join(folder, name + ".svg"), "w", encoding="utf8").write(doc[k].get_svg_image(text_as_path=True))
        shutil.copy(os.path.join(tmp, f"{k + 1:02d}.png"), os.path.join(folder, name + ".png"))
    doc.close(); shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    export(os.path.dirname(os.path.abspath(__file__)))
    print("wrote", len(ALL), "diagrams as PNG, SVG and PDF, plus system_design_diagrams.pptx")
