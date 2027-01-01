"""Builds guide/TRAIL_From_Scratch.pdf.

Run:   C:\\Users\\nitro\\mp-env\\Scripts\\python.exe -X utf8 build_guide.py
Numbers in the worked examples are computed here with the project's own code (code/trail/evidence.py, metrics.py).
Measured results are read from results/summary.json; anything missing there is printed as PENDING.
Needs Microsoft Edge (to print HTML to PDF) and PyMuPDF (to read page numbers back).
Layout test with other numbers: build_guide.py --summary other.json --out test.pdf  (stamps every page TEST DATA)
"""
import argparse, glob, html, json, math, os, re, subprocess, sys, tempfile, time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "code"))
from trail.evidence import EvidenceFlow, evidence_flow, p_to_e, trace      # noqa: E402
from trail.metrics import average_precision, roc_auc                        # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--summary", default=os.path.join(ROOT, "results", "summary.json"))
ap.add_argument("--out", default=os.path.join(HERE, "TRAIL_From_Scratch.pdf"))
ap.add_argument("--keep-html", default="")
ARGS = ap.parse_args()
TEST = os.path.abspath(ARGS.summary) != os.path.abspath(os.path.join(ROOT, "results", "summary.json"))
RES = json.load(open(ARGS.summary, encoding="utf8")) if os.path.exists(ARGS.summary) else {}
PENDING = '<span class="pending">PENDING</span>'

INK, SOFT, LINE, HOST, BAD, ACC, OKC = "#1b2330", "#5b6675", "#c9d0d9", "#2a78d6", "#c9482b", "#7a5bc0", "#2f7d5b"

# ---------------------------------------------------------------- small helpers
E = html.escape


def frac(a, b):
    return f'<span class="frac"><span>{a}</span><span>{b}</span></span>'


def eq(s):
    return f'<div class="eq">{s}</div>'


def box(kind, title, body):
    return f'<div class="box {kind}"><b class="bt">{title}</b>{body}</div>'


say = lambda t, b: box("say", t, b)
key = lambda b, t="Remember": box("key", t, b)
care = lambda b, t="Be careful": box("care", t, b)
example = lambda b, t="Example (invented numbers)": box("ex", t, b)


def table(head, rows, cls="", num=()):
    h = "".join(f'<th class="{"n" if i in num else ""}">{c}</th>' for i, c in enumerate(head))
    b = "".join("<tr>" + "".join(f'<td class="{"n" if i in num else ""}">{c}</td>' for i, c in enumerate(r)) + "</tr>" for r in rows)
    cls += " keep" if len(rows) <= 6 else ""
    return f'<table class="{cls}"><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table>'


def g3(x):
    """Short readable number."""
    if x is None:
        return PENDING
    x = float(x)
    if x == 0:
        return "0"
    a = abs(x)
    if a >= 1 and x == int(x):
        return f"{x:,.0f}"
    if a >= 1000:
        return f"{x:,.0f}"
    if a >= 100:
        return f"{x:.0f}"
    if a >= 1:
        return f"{x:.2f}"
    if a >= 0.01:
        return f"{x:.3f}"
    return np.format_float_positional(x, precision=2, fractional=False, trim="-")


def num(d, k, pct=False):
    v = d.get(k) if isinstance(d, dict) else None
    if v is None:
        return PENDING
    return f"{100*float(v):.1f}%" if pct else g3(v)


CH, SUB = [], []


def chapter(title, body):
    n = len(CH) + 1
    CH.append(title)
    return f'<section class="ch"><h1 id="c{n}"><span class="cn">{n}</span>{title}</h1>{body}</section>'


def h2(t):
    return f"<h2>{t}</h2>"


# ---------------------------------------------------------------- drawing (plain SVG)
def dashed(d):
    return f' stroke-dasharray="{d}"' if d else ""


SUBS = r'\1<tspan dy="2.6" font-size="78%">\2</tspan><tspan dy="-2.6">&#8203;</tspan>'


class Fig:
    k = 0

    def __init__(self, w, h, cap=""):
        Fig.k += 1
        self.w, self.h, self.cap, self.o, self.id = w, h, cap, [], f"f{Fig.k}"

    def text(self, x, y, s, size=12, color=INK, anchor="middle", weight=400, italic=False, halo=False):
        ital = ' font-style="italic"' if italic else ""
        halo = ' stroke="#fff" stroke-width="4" paint-order="stroke"' if halo else ""
        for i, t in enumerate(str(s).split("\n")):
            self.o.append(f'<text x="{x}" y="{y+i*size*1.25:.1f}" font-size="{size}" fill="{color}" text-anchor="{anchor}" font-weight="{weight}"{ital}{halo}>{re.sub(r"([We])_([a-z]+)", SUBS, E(t).replace("  ", chr(160) * 2))}</text>')
        return self

    def rect(self, x, y, w, h, fill="#fff", stroke=LINE, r=6, sw=1.2, dash=""):
        self.o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{dashed(dash)}/>')
        return self

    def box(self, x, y, w, h, title, sub="", fill="#eef4fc", stroke=HOST, size=12.5):
        self.rect(x, y, w, h, fill, stroke)
        tl, sl = str(title).split("\n"), [q for q in str(sub).split("\n") if q]
        tot = len(tl) * size * 1.25 + len(sl) * 13.2
        yy = y + (h - tot) / 2 + size * 0.95
        self.text(x + w / 2, yy, title, size, INK, weight=600)
        if sl:
            self.text(x + w / 2, yy + len(tl) * size * 1.25 - 0.5, sub, 10.5, SOFT)
        return self

    def circle(self, x, y, r, fill="#fff", stroke=HOST, sw=1.6):
        self.o.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')
        return self

    def arrow(self, x1, y1, x2, y2, color=SOFT, sw=1.6, dash="", bend=0, head=True):
        m = f"{self.id}{color[1:]}"
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        L = math.hypot(x2 - x1, y2 - y1) or 1
        cx, cy = mx - (y2 - y1) / L * bend, my + (x2 - x1) / L * bend
        d = f"M{x1:.1f} {y1:.1f}Q{cx:.1f} {cy:.1f} {x2:.1f} {y2:.1f}"
        tip = f' marker-end="url(#{m})"' if head else ""
        self.o.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{sw}"{dashed(dash)}{tip}/>')
        self.marks = getattr(self, "marks", {}); self.marks[m] = color
        return self

    def line(self, x1, y1, x2, y2, color=LINE, sw=1, dash=""):
        self.o.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="{sw}"{dashed(dash)}/>')
        return self

    def path(self, pts, color=HOST, sw=2):
        self.o.append(f'<path d="M{"L".join(f"{x:.1f} {y:.1f}" for x, y in pts)}" fill="none" stroke="{color}" stroke-width="{sw}" stroke-linejoin="round"/>')
        return self

    def tag(self, x, y, s, color=ACC, size=10.5):
        w = len(s) * size * 0.56 + 12
        self.rect(x - w / 2, y - size * 0.95, w, size * 1.55, "#fff", color, 7, 1)
        return self.text(x, y + size * 0.22, s, size, INK, weight=600)

    def svg(self):
        defs = "".join(f'<marker id="{m}" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto"><path d="M0 0L10 5L0 10z" fill="{c}"/></marker>' for m, c in getattr(self, "marks", {}).items())
        cap = f"<figcaption>{self.cap}</figcaption>" if self.cap else ""
        return f'<figure><svg viewBox="0 0 {self.w} {self.h}" style="max-width:{self.w*0.265:.0f}mm"><defs>{defs}</defs>{"".join(self.o)}</svg>{cap}</figure>'


def hbars(rows, cap, fmt=g3, top=None, w=660, mark=lambda n: False, left=210):
    """One measure, one hue; our own method is darker. Each bar carries its own value, so no axis is needed."""
    rows = [r for r in rows if r[1] is not None]
    if not rows:
        return f"<p>{cap} {PENDING}</p>"
    top = top or max(r[1] for r in rows) or 1
    f = Fig(w, 24 * len(rows) + 8, cap)
    for i, (n, v) in enumerate(rows):
        y = 6 + i * 24; L = max((w - left - 80) * v / top, 1.5)
        f.text(left - 8, y + 12.5, n, 11.5, INK, "end", 600 if mark(n) else 400)
        f.o.append(f'<path d="M{left} {y}h{max(L-4,0):.1f}q4 0 4 4v8q0 4 -4 4h-{max(L-4,0):.1f}z" fill="{HOST if mark(n) else "#9dc8f7"}"/>')
        f.text(left + L + 7, y + 12.5, fmt(v), 11.5, INK, "start", 600 if mark(n) else 400)
    f.line(left, 2, left, 24 * len(rows) + 4, SOFT, 1)
    return f.svg()


# ---------------------------------------------------------------- the running example: 5 computers, 2 accounts
HOSTS = ["LAPTOP", "PC2", "ADMIN", "FILES", "DB"]
POS = {"LAPTOP": (80, 52), "PC2": (80, 212), "ADMIN": (330, 42), "FILES": (330, 212), "DB": (580, 132)}
WHO = {"LAPTOP": "Asha's laptop", "PC2": "Ravi's computer", "ADMIN": "IT admin's computer", "FILES": "file server", "DB": "salary database"}


def net(cap, normal=True, hops=(), wealth=None, asha=True, h=258, labels=True, note=None):
    f = Fig(660, h, cap)
    def edge(a, b, color, sw=1.6, dash="", bend=0):
        (x1, y1), (x2, y2) = POS[a], POS[b]
        bw, bh = 56, 24
        def clip(x0, y0, x9, y9):
            dx, dy = x9 - x0, y9 - y0
            t = min(bw / abs(dx) if dx else 9, bh / abs(dy) if dy else 9)
            return x0 + dx * t, y0 + dy * t
        a1, b1 = clip(x1, y1, x2, y2), clip(x2, y2, x1, y1)
        f.arrow(*a1, *b1, color, sw, dash, bend)
    if normal:
        for b in ("LAPTOP", "PC2", "FILES", "DB"):
            edge("ADMIN", b, "#9aa4b1", 1.4)
        if asha:
            edge("LAPTOP", "FILES", "#9aa4b1", 1.4)
    path = [("LAPTOP", "PC2"), ("PC2", "FILES"), ("FILES", "DB")]
    lab = {0: (80, 132), 1: (205, 226), 2: (470, 190)}
    for k in hops:
        edge(*path[k], BAD, 2.6)
        f.circle(*lab[k], 10.5, BAD, "#fff", 1.5).text(lab[k][0], lab[k][1] + 4.2, str(k + 1), 12, "#fff", weight=700)
    for n, (x, y) in POS.items():
        hot = wealth and wealth.get(n, 0) > 1
        f.rect(x - 56, y - 24, 112, 48, "#fdeee9" if hot else "#eef4fc", BAD if hot else HOST, 7, 1.8 if hot else 1.2)
        f.text(x, y - 3, n, 12.5, INK, weight=700)
        f.text(x, y + 13, f"evidence {wealth[n]:.1f}" if wealth and n in wealth else WHO[n], 9.8, INK if hot else SOFT)
    if note:
        f.text(330, h - 6, note, 11, SOFT)
    return f.svg()


REF = 4999                                              # example reference size: p = (1+k)/5000
STEPS = [dict(t="10:10", s="LAPTOP", d="PC2", k=(4, 49, 249)), dict(t="10:20", s="PC2", d="FILES", k=(4, 9, 249)), dict(t="10:30", s="FILES", d="DB", k=(4, 4, 99))]
N_DAY, K_DAY = 2000, 10
B_EX = N_DAY / K_DAY
P = np.array([[(1 + k) / (1 + REF) for k in s["k"]] for s in STEPS])
EV = p_to_e(P); EALL, ECOND = EV.mean(1), EV[:, 1:].mean(1)
sid, did = [HOSTS.index(s["s"]) for s in STEPS], [HOSTS.index(s["d"]) for s in STEPS]


def run_example(half_life):
    fl = EvidenceFlow(5, 2, B_EX, half_life=half_life); out = []
    for i in range(3):
        before = (fl.Wu[1], fl.Wh[sid[i]])
        A, al, _ = fl.push([600.0 * i], [sid[i]], [did[i]], [1], EALL[i:i+1], ECOND[i:i+1])
        out.append(dict(A=float(A[0]), alarm=bool(al[0]), Wu=before[0], Ws=before[1], Wh=fl.Wh.copy(), Wu2=float(fl.Wu[1])))
    return out


EX, EXD = run_example(1e15), run_example(86400.0)       # without and with the one-day half-life
assert [x["alarm"] for x in EX] == [False, False, True] == [x["alarm"] for x in EXD]

# ---------------------------------------------------------------- simulation of the false-alarm bound (harmless traffic)
def simulate(runs=60, n=20000, k=20):
    c = []
    for r in range(runs):
        g = np.random.default_rng(1000 + r)
        A, al, _ = evidence_flow(np.arange(n), g.integers(0, 300, n), g.integers(0, 300, n), g.integers(0, 100, n), p_to_e(g.random(n)), 300, 100, n / k, half_life=1e12)
        c.append(int(al.sum()))
    return np.array(c)


def wrong_formula(correct, n=20000, B=200, runs=40):
    """Same traffic as the project's test: rare sources are popular destinations. Wrong = source view also multiplies W_s."""
    out = []
    for r in range(runs):
        g = np.random.default_rng(50 + r)
        prob = np.ones(200); prob[:20] = 0.02; prob /= prob.sum()
        s, d, u = g.choice(200, n, p=prob), g.integers(0, 20, n), g.integers(0, 50, n)
        o = np.argsort(prob, kind="stable"); cum = np.cumsum(prob[o]); rank = np.empty(200); rank[o] = cum
        ps = np.clip(rank[s] - prob[s] + g.random(n) * prob[s], 1e-12, 1)
        ec = p_to_e(g.random(n)); ea = (p_to_e(ps) + ec) / 2
        out.append(evidence_flow(np.arange(n), s, d, u, ea, 200, 50, B, e_cond=ec if correct else ea, half_life=1e12, share=(1/3, 1/3, 1/3))[1].sum())
    return float(np.mean(out))


SIM = simulate(); RIGHT, WRONG = wrong_formula(True), wrong_formula(False)
RED, ALLN = 702, 369_569_626
BASE = RED / ALLN

# ================================================================ CHAPTER 1
def ch1():
    f = Fig(680, 150, "The whole project in one line. Chapter 4 explains each box.")
    names = [("Logs", "who, where,\nwhen, how"), ("Graph", "hosts = dots\nlogins = arrows"), ("Memory", "what is normal\nfor each one"), ("Surprise", "3 questions\nper login"), ("p-value", "how rare\nis this?"), ("Evidence", "suspicion moves\nwith logins"), ("Case", "the path, in\nplain words")]
    for i, (a, b) in enumerate(names):
        x = 4 + i * 97
        f.box(x, 40, 84, 72, a, b, "#fdeee9" if i == 6 else "#eef4fc", BAD if i == 6 else HOST)
        if i < 6:
            f.arrow(x + 85, 76, x + 96, 76, SOFT, 1.5)
    f.text(4, 22, "Self-trained neural network (chapters 3 and 4)", 11, SOFT, "start").line(4, 28, 376, 28, HOST, 1.4)
    f.text(392, 22, "Statistics with a provable alarm limit (chapters 4 and 6)", 11, SOFT, "start").line(392, 28, 670, 28, ACC, 1.4)
    f.text(340, 138, "No attack examples are needed to train any of these boxes.", 11.5, SOFT)
    return chapter("The project in short", f"""
<p class="lead">An intruder who gets into one computer does not stop there. They log in from that computer to the next one, and the next, until they reach something valuable. This is called <b>lateral movement</b> (moving sideways inside a network). Each login looks normal alone. The <b>chain</b> is the attack.</p>
<p>Our system is called <b>TRAIL</b>: <i>Temporal Risk Aggregation for Identifying Lateral movement</i>. In plain words: it adds up risk, over time, to find sideways movement.</p>
{f.svg()}
{say("Say it in 30 seconds", '''<p>“Hackers who enter one computer move from machine to machine using stolen accounts. Each login looks normal, so normal tools miss it. Our system, TRAIL, learns what is normal for every computer and every account. It gives each login a surprise score. Then it lets suspicion travel along with the logins, so several small surprises on one path add up to one clear alert. The analyst only says how many alerts per day they can handle, and the system sets its own alarm line.”</p>''')}
{say("Say it in 2 minutes", '''<p>“The problem is lateral movement. An intruder enters one computer, steals an account, and logs in from machine to machine. Every single login uses a real account and a real password, so it looks fine alone.</p>
<p>We turn the login log into a graph. Computers are dots. Each login is an arrow with a time. A temporal graph neural network keeps a small memory for every computer and every account. It trains itself: we show it real logins and corrupted logins, and it learns to tell them apart. We never show it attacks.</p>
<p>For each new login it answers three questions. Does this account normally use this machine? Does this machine normally go there? Is this the usual way of logging in? We compare each answer with the last three days for similar machines. That gives a p-value, which means: how often is something this strange seen?</p>
<p>The new part is what we call evidence flow. Each p-value becomes an evidence number. Computers and accounts hold evidence, and a login carries it forward. So three small surprises on one path grow into one alert. If harmless traffic behaves as our assumption says, the average number of false alarms stays under the budget the operator chooses. Real traffic breaks that assumption to some degree, so we also measure the real alarm rate.</p>
<p>Attackers can also split the work among many AI agents. Then no path exists. So we added a second rule. It counts odd logins that happen at the same time, anywhere in the network, and compares the number with similar hours of the last week.</p>
<p>We test on LANL, a real company-size network with a real break-in exercise, and on two network-flow datasets with many attack families.”</p>''')}
{key("<p>One sentence: <b>we do not look for a bad login, we look for a trail of slightly odd logins that are connected.</b></p>")}
""")


# ================================================================ CHAPTER 2
def ch2():
    return chapter("The story: how an intruder moves", f"""
<p>We use one small office in the whole book. It has <b>5 computers</b> and <b>2 accounts</b>. The office is invented. The real datasets come in chapter 7.</p>
{table(["Computer", "What it is", "Who normally uses it"], [["LAPTOP", "Asha's laptop", "account <b>asha</b>"], ["PC2", "Ravi's computer", "Ravi (not part of our story)"], ["ADMIN", "The IT admin's computer", "account <b>itadmin</b>"], ["FILES", "File server", "reached by asha and itadmin"], ["DB", "Salary database", "reached only by itadmin, from ADMIN"]])}
{h2("A normal day")}
{net("Normal logins (grey). Asha opens files. The IT admin connects to every machine, always starting from the ADMIN computer.")}
<p>So the habits are simple. <b>asha</b> goes LAPTOP → FILES every morning. <b>itadmin</b> goes from ADMIN to all the others.</p>
{h2("The bad day")}
<ol>
<li><b>10:00. Getting in.</b> Asha opens a bad email attachment. The intruder now controls LAPTOP. Nothing in the login log shows this.</li>
<li><b>10:05. Stealing an account.</b> Yesterday the IT admin repaired LAPTOP. Windows kept a secret of the <b>itadmin</b> account in memory. The intruder copies it.</li>
<li><b>10:10. Hop 1.</b> From LAPTOP, the intruder logs in to PC2 as itadmin.</li>
<li><b>10:20. Hop 2.</b> From PC2, they log in to FILES as itadmin.</li>
<li><b>10:30. Hop 3.</b> From FILES, they log in to DB. Now they can read every salary.</li>
</ol>
{net("The attack (red). The account is real. The password secret is real. Every login succeeds.", hops=(0, 1, 2))}
{h2("Why normal tools miss it")}
{table(["Idea", "Why it fails here"], [
["Check the password", "The secret is correct. Nothing is broken."],
["Block unknown accounts", "itadmin is a known, trusted account."],
["Alert on every new pair of machines", "New pairs happen all day in a big company. People get too many alerts and stop reading them."],
["Look at one login at a time", "itadmin logging in to DB is normal. Only the starting point and the order are strange."]])}
<p>But look at the three hops <b>together</b>. itadmin never starts from LAPTOP. LAPTOP never talks to PC2. And hop 2 starts <b>exactly where hop 1 ended</b>, with the same account. That is a trail.</p>
{key("<p>Three weak clues on one connected path are much stronger than three weak clues in three random places. TRAIL is a way to do this addition correctly.</p>")}
""")


# ================================================================ CHAPTER 3
def ch3():
    logt = table(["time", "account", "from", "to", "type", "result"], [["09:02", "asha", "LAPTOP", "FILES", "Kerberos / Network", "ok"], ["09:15", "itadmin", "ADMIN", "DB", "Kerberos / Network", "ok"], ["10:10", "itadmin", "LAPTOP", "PC2", "NTLM / Network", "ok"]], "mono")
    k = Fig(680, 178, "Two ways to prove who you are in a Windows network.")
    for x0, t in ((8, "Kerberos (the modern default)"), (352, "NTLM (older, still used)")):
        k.rect(x0, 4, 320, 168, "#fff"); k.text(x0 + 160, 24, t, 12.5, INK, weight=700)
    k.box(20, 62, 82, 40, "You").box(20 + 212, 62, 84, 40, "Server").box(126, 120, 84, 40, "Ticket office", "", "#f3effb", ACC, 11)
    k.arrow(66, 104, 124, 138, ACC).arrow(132, 118, 84, 104, ACC).arrow(104, 82, 230, 82, HOST)
    k.text(166, 74, "shows ticket", 10.5, SOFT).text(54, 128, "asks for\na ticket", 10.5, SOFT)
    k.box(364, 62, 82, 40, "You").box(576, 62, 84, 40, "Server")
    k.arrow(448, 74, 574, 74, HOST).arrow(574, 92, 448, 92, HOST)
    k.text(511, 66, "answers a puzzle", 10.5, SOFT).text(511, 110, "using the password hash", 10.5, SOFT)
    k.text(512, 140, "Problem: a thief who has only the hash\ncan answer the puzzle too.", 10.5, INK)

    gg = Fig(660, 150, "Left: a graph. Right: a temporal graph. The time on each arrow tells us the order, so we can see that one login could lead to the next.")
    for off, tm in ((0, False), (340, True)):
        pts = [(50 + off, 75), (150 + off, 32), (160 + off, 120), (270 + off, 75)]
        for (a, b), lab in zip(((0, 1), (1, 3), (0, 2), (2, 3)), ("10:10", "10:20", "09:00", "08:15")):
            (x1, y1), (x2, y2) = pts[a], pts[b]; L = math.hypot(x2 - x1, y2 - y1); ux, uy = (x2 - x1) / L, (y2 - y1) / L
            gg.arrow(x1 + ux * 17, y1 + uy * 17, x2 - ux * 18, y2 - uy * 18, SOFT)
            if tm:
                gg.tag((x1 + x2) / 2, (y1 + y2) / 2, lab, LINE, 10)
        for (x, y), n in zip(pts, "ABCD"):
            gg.circle(x, y, 15, "#eef4fc").text(x, y + 4.5, n, 12.5, INK, weight=700)

    nn = Fig(660, 182, "A tiny neural network. Each line is a weight: a number the computer adjusts during training.")
    L1, L2, L3 = [(150, 40 + 44 * i) for i in range(3)], [(320, 24 + 40 * i) for i in range(4)], [(490, 84)]
    for a in (L1, L2):
        for p in a:
            for q in (L2 if a is L1 else L3):
                nn.line(p[0] + 12, p[1], q[0] - 12, q[1], "#9dc8f7", 1.1)
    for p in L1 + L2 + L3:
        nn.circle(*p, 12, "#eef4fc")
    for p, t in zip(L1, ("new pair?", "hour", "login type")):
        nn.text(p[0] - 20, p[1] + 4, t, 11.5, INK, "end")
    nn.text(512, 88, "how normal?", 11.5, INK, "start").text(150, 160, "input numbers", 10.5, SOFT).text(320, 176, "hidden layer", 10.5, SOFT).text(490, 120, "output", 10.5, SOFT)

    old, new = np.array([0.20, -0.50, 0.70]), np.array([1.00, 0.30, -0.10]); z = 0.3; mix = (1 - z) * old + z * new
    vec = lambda v: ("[" + ", ".join(f"{a:.2f}" for a in v) + "]").replace("-", "−")

    sc = np.array([2.0, 1.0, 0.1]); w = np.exp(sc) / np.exp(sc).sum()
    sig = lambda x: 1 / (1 + math.exp(-x))

    mp = Fig(660, 172, "Message passing in a graph neural network: FILES collects short messages from its neighbours and mixes them into its own embedding.")
    mp.circle(330, 86, 34, "#eef4fc").text(330, 84, "FILES", 12, INK, weight=700).text(330, 99, "embedding", 10, SOFT)
    for x, y, n, t in ((120, 36, "LAPTOP", "asha, 09:02"), (120, 138, "ADMIN", "itadmin, 09:15"), (540, 86, "PC2", "itadmin, 10:20")):
        mp.circle(x, y, 27, "#fff").text(x, y + 4, n, 10.5, INK, weight=600)
        dx, dy = 330 - x, 86 - y; L = math.hypot(dx, dy); a = (x + dx / L * 30, y + dy / L * 30, 330 - dx / L * 38, 86 - dy / L * 38)
        mp.arrow(*a, HOST, 1.8); mp.tag((a[0] + a[2]) / 2, (a[1] + a[3]) / 2, t, LINE, 10)

    tg = Fig(660, 190, "A temporal graph network (TGN): read memory, score the login, and only then update memory.")
    tg.line(40, 150, 630, 150, SOFT, 1.5)
    for x, t, l in ((120, "09:15", "ADMIN → DB"), (330, "09:40", "ADMIN → PC2"), (540, "10:10", "LAPTOP → PC2")):
        tg.circle(x, 150, 6, HOST, "#fff").text(x, 170, t, 11, INK, weight=600).text(x, 184, l, 10.5, SOFT)
        tg.box(x - 80, 18, 160, 30, "1. read old memory", size=11).box(x - 80, 56, 160, 30, "2. score this login", "", "#f3effb", ACC, 11).box(x - 80, 94, 160, 30, "3. write new memory", size=11)
        tg.arrow(x, 126, x, 142, SOFT, 1.3)
    tg.arrow(202, 109, 248, 33, HOST, 1.6).arrow(412, 109, 458, 33, HOST, 1.6)

    ns = Fig(660, 132, "Self-training. The real login should get a high score. The corrupted copies should get low scores.")
    for i, (t, good) in enumerate((("itadmin:  ADMIN → DB      (really happened)", True), ("itadmin:  ADMIN → PRINTER   (we changed the destination)", False), ("itadmin:  LAPTOP → DB    (we changed the source)", False))):
        y = 10 + i * 40
        ns.rect(20, y, 430, 30, "#eaf5ef" if good else "#fdeee9", OKC if good else BAD).text(36, y + 20, t, 12, INK, "start")
        ns.arrow(452, y + 15, 486, y + 15, SOFT).text(496, y + 20, "score should go UP" if good else "score should go DOWN", 12, INK, "start", 600)

    return chapter("The basics, one idea at a time", f"""
<p>Read this chapter slowly. Every later chapter uses these words.</p>
{h2("Log, event, host, account, credential")}
<p>A <b>log</b> is a diary written by a computer. Each line is one <b>event</b>: something that happened at a time.</p>
{logt}
<p>A <b>host</b> is any computer on the network: a laptop, a server, a printer. The <b>source</b> is where the login starts. The <b>destination</b> is the machine you log in to.</p>
<p>An <b>account</b> is a user name, like asha. A <b>credential</b> is the secret that proves you own the account: a password, a hash or a ticket. In this project we say “credential” or “account” for the same thing: the identity written on the login. Computers also have their own accounts, called <b>machine accounts</b>. Their names contain a $ sign. They log in by themselves, very often, so we compare them separately.</p>
{h2("NTLM and Kerberos: two ways to log in")}
<p>A <b>hash</b> is a scrambled form of a password. You cannot easily turn it back into the password.</p>
{k.svg()}
<p>With <b>Kerberos</b>, you first get a ticket from a central office and show the ticket to the server. With <b>NTLM</b>, the server sends a puzzle and you solve it with your password hash. An intruder who steals the hash can solve the puzzle without the password. This trick is called <b>pass the hash</b>. NTLM is not proof of an attack, because many normal programs still use it. But NTLM where Kerberos is usual is a small clue. That is why we look at the “manner” of each login.</p>
{h2("Flow")}
<p>Some networks do not record logins. They record flows. A <b>flow</b> is a summary of one conversation between two machines: who, when, how many bytes, how many packets, which service. It does not store the content. Two of our datasets contain flows. They have no account names.</p>
{h2("Graph and temporal graph")}
<p>A <b>graph</b> is dots joined by lines. A dot is a <b>node</b>. A line is an <b>edge</b>. If the line has a direction, it is an arrow. In our graph, hosts are nodes and each login is an arrow from source to destination. A <b>temporal graph</b> is a graph where each arrow has a time.</p>
{gg.svg()}
<p>Time matters. In the right picture, an intruder can go A → B → D, because 10:10 comes before 10:20. They cannot go A → C → D, because the second login (08:15) happened before the first (09:00).</p>
{h2("Neural network, weight, training, loss")}
<p>A <b>neural network</b> is a function with many adjustable numbers called <b>weights</b> or <b>parameters</b>. Numbers go in, get multiplied and added, and numbers come out.</p>
{nn.svg()}
<p><b>Training</b> means: show an example, measure the mistake, move each weight a little to make the mistake smaller, repeat. The mistake is one number called the <b>loss</b>. Our model has 176,091 parameters for login data and 202,785 for flow data. That is small. It fits on one ordinary graphics card.</p>
<p>The raw output of a yes/no network is called a <b>logit</b>. It can be any number. The <b>sigmoid</b> function turns it into a probability between 0 and 1. Logit 0 means {sig(0):.2f}, logit 3 means {sig(3):.2f}, logit −3 means {sig(-3):.2f}.</p>
{h2("Embedding")}
<p>A network cannot read the word “FILES”. We give it a list of numbers instead. A list of numbers that describes a thing is an <b>embedding</b> (also called a vector). Things that behave alike get similar lists. In TRAIL each host memory is a list of 64 numbers.</p>
{h2("GRU: a memory that decides what to keep")}
<p>A <b>GRU</b> (gated recurrent unit) updates a memory when something new arrives. It has <b>gates</b>. A gate is a number between 0 and 1 that says how much to keep and how much to replace.</p>
{example(f"<p>Old memory {vec(old)}. New information {vec(new)}. Gate = {z}, so 30% new and 70% old.</p>{eq(f'new memory = 0.7 × old + 0.3 × new = {vec(mix)}')}<p>In the real GRU each position has its own gate, and the network learns how to set them. There is also a second gate that decides how much old memory to use when preparing the new information.</p>")}
{h2("Attention: looking at the most useful things")}
<p><b>Attention</b> means: look at several things, give each a weight, and take the weighted average. The weights add up to 1. The network learns which things deserve weight.</p>
{example(f"<p>A host has three recent logins. The network scores them 2.0, 1.0 and 0.1. The <b>softmax</b> function turns scores into weights: {w[0]:.2f}, {w[1]:.2f} and {w[2]:.2f}. They add up to 1. The first login gets most of the attention.</p>")}
<p>TRAIL looks back at the <b>10 most recent</b> logins of the source host and the 10 most recent logins of the account.</p>
{h2("Graph neural network (GNN)")}
<p>A <b>GNN</b> is a neural network for graphs. Each node collects small messages from its neighbours and mixes them into its own embedding. So the embedding of FILES says something about who uses FILES.</p>
{mp.svg()}
{h2("Temporal graph network (TGN)")}
<p>A normal GNN sees one frozen picture of the graph. A <b>TGN</b> (Rossi and others, 2020) watches the graph as a film. Each node has a memory. Every event updates the memory of the nodes it touches, using a GRU. Attention over recent neighbours fills in the details.</p>
{tg.svg()}
<p>The order in the picture is very important. We <b>score first and learn after</b>. If memory was updated first, the model would already know the answer. We did not invent the TGN. We use it and give credit.</p>
{h2("Self-supervised learning and negative sampling")}
<p><b>Supervised</b> learning needs a teacher: thousands of examples marked “attack” or “normal”. Real attacks are very rare, so such labels hardly exist. <b>Self-supervised</b> learning makes its own questions from the data. Our question is: <i>which of these logins really happened?</i></p>
<p>For each real login we make fake copies by changing one part. These fakes are called <b>negative samples</b>. The method is called negative sampling.</p>
{ns.svg()}
<p>In our code each real login gets 20 fake destinations and 20 fake sources. Half of the fakes are random hosts already seen. Half are hosts taken from earlier logins, so popular servers come up often. That makes the question harder, and the model learns more. A model that is good at this game has learned the habits of the network. An intruder breaks habits.</p>
{key("<p>Graph = who talks to whom. Temporal = when. Memory = what is normal. Self-supervised = no attack labels needed. The TGN is the part that learns. It is <b>not</b> the part we claim is new.</p>")}
""")


# ================================================================ CHAPTER 4
def ecurve():
    f = Fig(520, 232, "The p-to-e converter. Both axes grow by 10 times per step. Rare things (left) give large evidence. Ordinary things (right) give a little less than 1.")
    X = lambda p: 60 + (math.log10(p) + 6) / 6 * 430
    Y = lambda e: 190 - (math.log10(e) + 0.5) / 4.5 * 170
    for d in range(0, 5):
        f.line(60, Y(10**d), 490, Y(10**d)).text(52, Y(10**d) + 4, f"{10**d:,}", 10.5, SOFT, "end")
    for d in range(-6, 1):
        f.text(X(10.0**d), 206, f"{10.0**d:.6f}".rstrip("0").rstrip("."), 10, SOFT)
    f.path([(X(p), Y(float(p_to_e(p)))) for p in np.logspace(-6, 0, 200)])
    for p in (0.01, 0.001, 0.0001):
        e = float(p_to_e(p)); f.circle(X(p), Y(e), 4.5, HOST, "#fff").text(X(p) + 9, Y(e) - 5, f"p = {p:g} → e = {e:.1f}", 11, INK, "start", 600, halo=True)
    f.text(275, 224, "p-value", 11, SOFT).text(60, 14, "e-value", 11, SOFT)
    return f.svg()


def hopchart():
    f = Fig(600, 218, f"Evidence after each hop in our example. The alarm line is B = {B_EX:.0f}. Bars show the same three logins, with and without evidence flow.")
    Y = lambda v: 186 - 150 * v / 560
    f.line(50, 186, 580, 186, SOFT)
    for i in range(3):
        x = 110 + i * 170
        for dx, v, c in ((0, EX[i]["A"], BAD if EX[i]["alarm"] else HOST), (54, float(EALL[i]), "#b9c1cc")):
            hh = 186 - Y(v)
            f.o.append(f'<path d="M{x+dx} 186v-{max(hh-4,0.5):.1f}q0 -4 4 -4h40q4 0 4 4v{max(hh-4,0.5):.1f}z" fill="{c}"/>')
            f.text(x + dx + 24, Y(v) - 7, f"{v:.0f}", 12, INK, weight=600)
        f.text(x + 51, 203, f"hop {i+1}", 11.5, INK)
    f.line(50, Y(B_EX), 580, Y(B_EX), INK, 1.4, "5 4").text(54, Y(B_EX) - 6, f"alarm line B = {B_EX:.0f}", 11, INK, "start", 600)
    f.rect(54, 10, 12, 12, HOST, HOST, 3).text(72, 20, "with evidence flow (red = alarm)", 11, INK, "start").rect(268, 10, 12, 12, "#b9c1cc", "#b9c1cc", 3).text(286, 20, "each login judged alone", 11, INK, "start")
    return f.svg()


def split_fig():
    f = Fig(660, 176, "How one login moves evidence (shares used in this example: 40% source, 30% destination, 30% account).")
    f.box(20, 20, 150, 44, "evidence of source", "W_s", "#eef4fc").box(20, 104, 150, 44, "evidence of account", "W_u", "#f3effb", ACC)
    f.box(260, 56, 140, 56, "this login", "A = (1+W_u)·e_all\n+ W_s·e_cond", "#fff7e6", "#b98900")
    f.arrow(172, 42, 258, 74, SOFT).arrow(172, 126, 258, 96, SOFT)
    f.text(215, 88, "taken out", 10.5, SOFT)
    for y, t, c, fill, s in ((6, "source keeps", HOST, "#eef4fc", "40% of A"), (64, "destination gets", HOST, "#eef4fc", "+ 30% of A"), (122, "account keeps", ACC, "#f3effb", "30% of A")):
        f.box(496, y, 150, 44, t, s, fill, c); f.arrow(402, 84, 494, y + 22, SOFT)
    f.text(330, 142, "A ≥ B?  alarm,\nand A is thrown away", 10.5, BAD)
    return f.svg()


def ch4():
    pw = lambda p: f"{p:g}"
    hand = []
    for p in (0.01, 0.001):
        l = math.log(p); a, b = 1 - p + p * l, p * l * l
        hand.append(f"<p>p = {p:g}. First ln p = {l:.3f}.</p>".replace("= -", "= −") + eq(f"top = 1 − {p:g} + {p:g} × ({l:.3f}) = {a:.4f}<br>bottom = {p:g} × ({l:.3f})² = {b:.4f}<br>e = {a:.4f} ÷ {b:.4f} = <b>{float(p_to_e(p)):.2f}</b>").replace("-", "−"))
    prow = [[f"Hop {i+1}<br>{s['s']} → {s['d']}"] + [f"{s['k'][v]} earlier<br>p = {pw(P[i,v])}<br>e = {EV[i,v]:.2f}" for v in range(3)] + [f"{EALL[i]:.2f}", f"{ECOND[i]:.2f}"] for i, s in enumerate(STEPS)]
    hops = []
    for i, s in enumerate(STEPS):
        x = EX[i]
        share = f"Shares: {s['s']} keeps 0.4 × {x['A']:.2f} = {0.4*x['A']:.2f}. {s['d']} gets 0.3 × {x['A']:.2f} = {0.3*x['A']:.2f}. itadmin keeps 0.3 × {x['A']:.2f} = {0.3*x['A']:.2f}." if not x["alarm"] else f"{x['A']:.2f} is above the line {B_EX:.0f}. <b>Alarm.</b> A is thrown away, so the same evidence cannot raise a second alarm."
        pre = "Nobody holds evidence yet, so W<sub>u</sub> = 0 and W<sub>s</sub> = 0." if i == 0 else f"The source {s['s']} was the destination of hop {i}, so it holds W<sub>s</sub> = {x['Ws']:.2f}. The account holds W<sub>u</sub> = {x['Wu']:.2f}."
        hops.append(f"<h3>Hop {i+1}: {s['s']} → {s['d']} as itadmin, {s['t']}</h3><p>{pre}</p>" + eq(f"A = (1 + {x['Wu']:.2f}) × {EALL[i]:.2f} + {x['Ws']:.2f} × {ECOND[i]:.2f} = <b>{x['A']:.2f}</b>") + f"<p>{share}</p>")
    ph = np.array([0.4, 0.5, 0.01]); eh = p_to_e(ph); ah = eh.mean()
    e5 = float(p_to_e(0.5)); w0 = 10.0; a5 = e5 + w0 * e5
    onep = float(p_to_e(1 / 1_000_001))
    L = EX[2]
    wealth = {h: float(EX[1]["Wh"][j]) for j, h in enumerate(HOSTS)}
    return chapter("TRAIL step by step, with the numbers", f"""
<p>We follow the attack from chapter 2 through the real formulas. The input counts are invented for the example. All the arithmetic was done with the project's own code, and you can check it with a calculator.</p>
{h2("Step 1. Ingest: read the log and build the graph")}
<p>Each login becomes one arrow: time, source, destination, account, and the <b>manner</b> (login type such as “NTLM / Network”, and whether it failed). Events are kept in strict time order.</p>
<p>The LANL log has 369,569,626 remote logins. The same account often repeats the same login many times in an hour. We keep the first use of each login key in every hour and remember how many it stands for. That leaves 76,259,929 rows. No login key is dropped.</p>
{h2("Step 2. Temporal memory: what does the model know?")}
<p>When a login arrives, the model looks up four kinds of knowledge. All of it comes from the past.</p>
{table(["Knowledge", "Simple meaning", "In our story"], [
["Memory of the host and of the account", "A list of 64 numbers, updated by a GRU after each login", "itadmin: active, always from ADMIN"],
["10 most recent logins", "Attention picks the useful ones", "LAPTOP: morning logins to FILES"],
["Pair memory", "Have these two met before? How often? How long ago? Kept exactly, not guessed", "itadmin + LAPTOP as source: never"],
["Fixed random codes", "Each host and account gets a random list of 32 numbers that is never trained", "Works like a name tag"]])}
<p>Why random codes and not learned ones? If the model learned a special embedding for each host, a brand-new host would have none. With random codes, a new computer gets a name tag at once. The model learns <b>how to use</b> the tags, not the tags themselves.</p>
<p>The source host is described by its memory plus its recent logins. The account is described the same way. These two descriptions together form the question: “who would this account on this host normally visit?”</p>
{h2("Step 3. Three surprise heads")}
<p>A <b>head</b> is a small output network. We have three, and each asks one question. We call them three <b>views</b>.</p>
{table(["View", "Question", "Hop 1 in the story"], [
["Source", "Does this account normally use this machine?", "itadmin from LAPTOP: never seen"],
["Destination", "Does this machine, with this account, normally go there?", "LAPTOP → PC2: never seen"],
["Manner", "Is this the usual login type?", "NTLM where Kerberos is common: a bit unusual"]])}
<p>The first two heads give a logit. Surprise is the logit with a minus sign, so unlikely means high surprise. The manner head gives a probability for each login type. Its surprise is −ln(probability). If the model gave NTLM only 5%, the surprise is −ln(0.05) = {-math.log(.05):.2f}. If it gave 90%, the surprise is {-math.log(.9):.2f}.</p>
{h2("Step 4. Calibrator: from surprise to p-value")}
<p>Is a surprise of 3.00 big? For a quiet laptop, yes. For a busy server, maybe not. So we compare each score with earlier scores <b>of the same group</b> from the last 3 days. Groups are made from how active the host or account is, and whether the account is a machine account.</p>
<p>The <b>p-value</b> answers: “If this login were ordinary, how often would we see a surprise at least this high?” Small p means rare.</p>
{eq("p = " + frac("1 + number of earlier scores that are at least this high", "1 + n") + " &nbsp;&nbsp; n = number of earlier scores")}
{example(f"<p>There are n = {REF:,} earlier scores. Only {STEPS[0]['k'][0]} of them are as high as the source surprise of hop 1. So p = (1 + {STEPS[0]['k'][0]}) ÷ (1 + {REF:,}) = {1+STEPS[0]['k'][0]} ÷ {1+REF:,} = <b>{P[0,0]:g}</b>. That is one in a thousand.</p>")}
<p>Why the “+1”? The new login counts itself as one of the scores. So p is never zero, and we never claim something is impossible. This method is called <b>conformal</b> calibration. The list of earlier scores is refreshed once every hour of log time, and a login is never compared with itself or with the future.</p>
<p><b>Repeats count less.</b> A busy server may do the same slightly odd thing a thousand times a day. Without care, its evidence would multiply until it raises an alarm again and again. This really happened: on LANL days 2 to 7 our first design gave about 3,300 alarms a day when we asked for 20. So the second equally odd event of the same machine or account counts half, the third counts a third, and so on. We do this by making p larger: p′ = p × (1 + r), at most 1, where r counts earlier events that were just as odd. Old ones fade. An attacker who hops starts from a <b>new</b> machine each time, so in the destination and manner questions the hops are not treated as repeats.</p>
{h2("Step 5a. From p-value to e-value")}
<p>p-values are hard to add up correctly. So we turn each one into an <b>e-value</b>. An e-value is an evidence number with one rule: for harmless events its <b>average is at most 1</b>. Think of a fair bet. You put in ₹1. If nothing unusual is happening, you get back at most ₹1 on average. A large return is therefore a sign that something is not ordinary.</p>
{eq("e = g(p) = " + frac("1 − p + p · ln p", "p · (ln p)²"))}
<p>ln is the natural logarithm (the “ln” key on a calculator).</p>
{example("".join(hand), "Work it out by hand")}
{ecurve()}
{table(["p-value"] + [f"{p:g}" for p in (1, .5, .2, .1, .05, .01, .001, .0001)], [["e-value"] + [f"{float(p_to_e(p)):.2f}" for p in (1, .5, .2, .1, .05, .01, .001, .0001)]], num=range(1, 9))}
<p>An ordinary login gives an e-value below 1. So ordinary behaviour slowly <b>reduces</b> evidence. Only results rarer than about 1 in 6 (p below 0.17) increase it.</p>
<p>Now we need two averages for each login:</p>
<ul><li><b>e<sub>all</sub></b> = average over source, destination and manner.</li><li><b>e<sub>cond</sub></b> = average over destination and manner only. Chapter 6 explains why source is left out.</li></ul>
{table(["Login", "Source view", "Destination view", "Manner view", "e<sub>all</sub>", "e<sub>cond</sub>"], prow, num=(4, 5))}
<p class="small">“4 earlier” means 4 of the {REF:,} earlier scores were at least as high. Hop 1: e<sub>all</sub> = ({EV[0,0]:.2f} + {EV[0,1]:.2f} + {EV[0,2]:.2f}) ÷ 3 = {EALL[0]:.2f}, and e<sub>cond</sub> = ({EV[0,1]:.2f} + {EV[0,2]:.2f}) ÷ 2 = {ECOND[0]:.2f}.</p>
{h2("Step 5b. Evidence flow: suspicion travels")}
<p>This is the heart of the project. Every host and every account has a purse of evidence, called <b>W</b>. At the start all purses are empty. For a login from source <b>s</b> to destination <b>d</b> by account <b>u</b>:</p>
{eq("A = (1 + W<sub>u</sub>) × e<sub>all</sub> + W<sub>s</sub> × e<sub>cond</sub>")}
<p>The “1” is a fresh start: each login may begin a new trail. W<sub>u</sub> is suspicion the account already carries. W<sub>s</sub> is suspicion the source machine already carries. Then A is split into shares.</p>
{split_fig()}
{h2("Step 5c. The alarm line")}
<p>The analyst says: “I can check <b>k</b> alerts a day.” The network has about <b>N</b> events a day. The alarm line is</p>
{eq(f"B = {frac('N', 'k')} &nbsp;&nbsp; in our example: {frac(f'{N_DAY:,}', K_DAY)} = {B_EX:.0f}")}
<p>Nobody tunes B by looking at attacks. If you ask for fewer alerts, k goes down and B goes up. On LANL, N is the number of stored rows in the previous day (first use of a login key per hour), not the number of raw logins.</p>
{h2("The three hops, by hand")}
{"".join(hops)}
{net(f"Evidence held after hop 2. PC2 has passed its evidence on to FILES, so it follows the intruder. The account itadmin also holds {EX[1]['Wu2']:.1f}.", normal=False, hops=(0, 1), wealth=wealth)}
{hopchart()}
<p>Judged alone, the three logins score {EALL[0]:.0f}, {EALL[1]:.0f} and {EALL[2]:.0f}. All are far below {B_EX:.0f}, so nothing happens. With evidence flow the same logins give {EX[0]['A']:.0f}, {EX[1]['A']:.0f} and {EX[2]['A']:.0f}. The intruder is caught at hop 3.</p>
<p><b>Two details we left out.</b> First, the repeat rule from step 4: here it is switched off to keep the sums easy. Second, evidence fades with time. On LANL it halves every 6 or 24 hours. We chose between the two on days 2 to 7. This example uses 24 hours, so in 10 minutes it loses only {100*(1-2**(-600/86400)):.1f}%. With fading, the exact code gives {EXD[0]['A']:.2f}, {EXD[1]['A']:.2f} and {EXD[2]['A']:.2f}. The result is the same.</p>
{h2("What happens with one harmless odd login?")}
{example(f"<p>The real IT admin uses NTLM once from ADMIN to DB. The p-values are {ph[0]:g}, {ph[1]:g} and {ph[2]:g}. The e-values are {eh[0]:.2f}, {eh[1]:.2f} and {eh[2]:.2f}, so e<sub>all</sub> = {ah:.2f} and A = {ah:.2f}. This is far below {B_EX:.0f}. No alarm.</p>")}
{example(f"<p>A host holds W<sub>s</sub> = {w0:.0f}. Its next login is fully ordinary (every p = 0.5, so every e = {e5:.2f}). Then A = 1 × {e5:.2f} + {w0:.0f} × {e5:.2f} = {a5:.2f}. The host keeps 40% of it: {0.4*a5:.2f}. Suspicion went from {w0:.0f} to {0.4*a5:.2f} after one normal login.</p>", "Example: how suspicion cools down (invented numbers)")}
<p>On a large network B is large. Suppose there are 1,000,000 earlier scores. Then the smallest possible p is 1 in 1,000,001, and the largest possible e is {onep:,.0f}. If B is larger than that, <b>no single login can raise an alarm</b>. Only a connected trail can. This is what we want.</p>
{h2("Step 6. Case builder and explainer")}
<p>Each login remembers where its evidence came from: the source host or the account, whichever gave more. When an alarm rings, we walk backwards along these links. That gives the path in time order. Then we write one sentence per step, taken from the pair memory.</p>
{table(["Step", "Login", "What the console can say"], [["1", "LAPTOP → PC2", "itadmin has never logged in from LAPTOP before."], ["2", "PC2 → FILES", "itadmin has never logged in from PC2 before."], ["3", "FILES → DB", "FILES has never connected to DB before."]])}
<p>Alarms are collected in a <b>case book</b>. An alarm joins a case from the last 24 hours if the same source machine or account already raised an alarm there, or if its trail shares a step with that case. Otherwise it opens a new case. So the analyst reads one story, not ten alerts.</p>
<p>A case also keeps growing. After the alarm, the evidence is thrown away, but the intruder may continue. So a later surprising login (e-value of 20 or more) joins the open case if both its account <b>and</b> its source machine are already in the case. In our story, if the intruder goes on from DB to another machine as itadmin, that hop is added too.</p>
{key("<p>surprise → p-value → e-value → evidence A → compare with B = N ÷ k. Learn the hop arithmetic above. If you can do it on the whiteboard, you understand the project.</p>")}
""")


# ================================================================ CHAPTER 5: THE TWO PROMISES OF THE TITLE
def follow(src, dst, cred):
    """The three surprising logins of chapter 4, with the same e-values, on any route. Returns A after each and the alarms."""
    fl = EvidenceFlow(12, 8, B_EX, half_life=86400.0)
    A, al, _ = fl.push([0.0, 600.0, 1200.0], src, dst, cred, EALL, ECOND)
    return A, al


CASES = [
    ("Same account, hop after hop", "LAPTOP → PC2 → FILES → DB, always itadmin", "account and machine", follow([0, 1, 3], [1, 3, 4], [1, 1, 1])),
    ("New account at every hop", "Same route, but itadmin, then ravi, then backup", "machine", follow([0, 1, 3], [1, 3, 4], [1, 2, 3])),
    ("Star: always from the first machine", "LAPTOP → PC2, LAPTOP → FILES, LAPTOP → DB, always itadmin", "account and machine", follow([0, 0, 0], [1, 3, 4], [1, 1, 1])),
    ("Same account, new starting machine each time", "itadmin from three machines that are not connected", "account", follow([0, 5, 7], [1, 6, 8], [1, 1, 1])),
    ("Three unrelated odd logins", "Different machines and different accounts", "nothing", follow([0, 5, 7], [1, 6, 8], [1, 2, 3])),
]


def switch4():
    """New account at every hop, one hop longer. The extra hop is as surprising as hop 3."""
    fl = EvidenceFlow(12, 8, B_EX, half_life=86400.0)
    A, al, _ = fl.push([0.0, 600.0, 1200.0, 1800.0], [0, 1, 3, 4], [1, 3, 4, 2], [1, 2, 3, 4], np.r_[EALL, EALL[2]], np.r_[ECOND, ECOND[2]])
    return A, al


SW4 = switch4()
assert SW4[1][3] and not SW4[1][:3].any()


def stage_fig():
    f = Fig(680, 236, f"A multi-stage attack and what TRAIL does at each stage. Numbers are from the worked example in chapter 4 (alarm line {B_EX:.0f}).")
    cols = [("Stage 1", "Get in", "bad email\non LAPTOP"), ("Stage 2", "Steal account", "copy itadmin\nsecret"), ("Stage 3", "Hop 1", "LAPTOP → PC2"), ("Stage 4", "Hop 2", "PC2 → FILES"), ("Stage 5", "Hop 3: target", "FILES → DB")]
    see = ["Not in the\nlogin log", "Not in the\nlogin log"] + [f"evidence {EXD[i]['A']:.0f}" + ("\nALARM, case opens" if EXD[i]["alarm"] else "\nkept, passed on") for i in range(3)]
    f.text(4, 18, "What the intruder does", 11, SOFT, "start").text(4, 138, "What TRAIL sees and does", 11, SOFT, "start")
    for i, ((st, a, b), t) in enumerate(zip(cols, see)):
        x = 4 + i * 136; hop = i > 1
        f.box(x, 46, 124, 62, a, b, "#fdeee9", BAD).text(x + 62, 40, st, 10.5, SOFT)
        f.box(x, 156, 124, 56, "TRAIL" if hop else "Blind here", t, ("#fdeee9" if i == 4 else "#eef4fc") if hop else "#f1f3f6", (BAD if i == 4 else HOST) if hop else SOFT)
        if i < 4:
            f.arrow(x + 125, 77, x + 135, 77, BAD, 1.8)
        if 1 < i < 4:
            f.arrow(x + 125, 184, x + 135, 184, HOST, 1.8)
        if hop:
            f.arrow(x + 62, 110, x + 62, 154, SOFT, 1.3)
    return f.svg()


def learn_fig():
    f = Fig(680, 232, "Two ways to learn (idea picture, not data). Grey = normal. Red = attack type in the training data. Purple = a new attack type.")
    g = np.random.default_rng(4); pts = g.normal(0, 1, (34, 2)).clip(-1.8, 1.8)
    for x0, t in ((0, "Learn what attacks look like"), (350, "Learn what normal looks like (TRAIL)")):
        f.rect(x0 + 4, 28, 320, 160, "#fbfcfd", LINE, 8).text(x0 + 164, 18, t, 12, INK, weight=600)
        for a, b in pts:
            f.circle(x0 + 118 + 26 * a, 112 + 24 * b, 3.6, "#9aa4b1", "#fff")
        for a, b in ((262, 62), (276, 78), (250, 82), (284, 56), (268, 92)):
            f.circle(x0 + a, b, 4.6, BAD, "#fff")
        for a, b in ((226, 156), (240, 166), (214, 168), (236, 148)):
            f.circle(x0 + a, b, 4.6, ACC, "#fff")
    f.line(186, 40, 306, 146, INK, 1.8, "6 4").text(164, 208, "The line is drawn around old attacks.\nThe new type can fall on the normal side.", 10.8, INK)
    f.path([(468 + 62 * math.cos(a), 112 + 60 * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 60)], INK, 1.8)
    f.text(514, 208, "The line is drawn around normal behaviour.\nAnything outside is odd, old or new.", 10.8, INK)
    return f.svg()


def multi_result():
    """What we measured for promise 1. Every sentence is built from the results file."""
    o, m, b = [], dig("chains", "methods"), dig("lanl", "budget")
    if m and main_row(m):
        t = main_row(m); y = max((r for r in m if r is not t), key=lambda r: val(r, "hops_recovered") or 0, default=None)
        o.append(f"<li><b>Planted attacks with known paths:</b> TRAIL opened a case for {num(t, 'detected', True)} of {dig('chains', 'campaigns')} attacks and recovered {num(t, 'hops_recovered', True)} of their hops." + (f" The best rival, “{E(y['method'])}”, recovered {num(y, 'hops_recovered', True)}." if y else "") + "</li>")
    else:
        o.append(f"<li><b>Planted attacks with known paths</b> (LANL-Chains): {PENDING}</li>")
    q = next((r for r in b or [] if r.get("requested") == 20), None)
    o.append(f"<li><b>The real red team in LANL:</b> with a budget of 20 alarms a day, {num(q, 'red_covered', True)} of the red-team login rows ended up inside a case. The real alarm rate was {num(q, 'alarms_per_day')} a day.</li>" if q else f"<li><b>The real red team in LANL:</b> {PENDING}</li>")
    return "<ul>" + "".join(o) + "</ul>"


def unseen_result():
    """What we measured for promise 2, both versions of each file, whoever wins."""
    rows, txt = [], []
    for d, dn in DS.items():
        for c, cn in (("known_route", "known route"), ("raw", "original addresses")):
            r = dig("netflow", d, c)
            if not r or not main_row(r):
                rows.append([dn, cn, PENDING, PENDING]); continue
            t = main_row(r); y = max((q for q in r if not ours(q["method"]) and val(q, "ap") is not None), key=lambda q: val(q, "ap"))
            win = val(t, "ap") > val(y, "ap")
            rows.append([dn, cn, f"<b>{val(t,'ap'):.3f}</b>" if win else f"{val(t,'ap'):.3f}", f"{E(y['method'])}: " + (f"{val(y,'ap'):.3f}" if win else f"<b>{val(y,'ap'):.3f}</b>")])
            if not win:
                txt.append(f"On {dn} with {cn}, {E(y['method'])} is better than TRAIL.")
        s = xgb_sentence(d)
        if s:
            txt.append(s + " XGBoost is trained with attack labels. TRAIL is not.")
    return table(["Dataset", "Test", "TRAIL (AP)", "Best other method without attack labels (AP)"], rows, num=(2,)) + (care("<ul>" + "".join(f"<li>{t}</li>" for t in txt) + "</ul>", "Where TRAIL is not the best. Say this openly") if txt else "")


def view_part():
    v = dig("netflow", "unsw", "views", "known_route")
    if not v:
        return ""
    a, c = v["ap"], v["chance"]; fs = sorted((k for k in a if k != "all"), key=lambda k: -max(a[k]))
    best = [v["views"][int(np.argmax(a[k]))] for k in fs]; top = max(set(best), key=best.count); raw = dig("netflow", "unsw", "views", "raw")
    me = main_row(dig("netflow", "unsw", "known_route") or [])
    i = {k: n for n, k in enumerate(v["views"])}
    out = [h2("Which broken habit gives an unseen attack away?"),
           f"<p>A flow has no account name, so here the model checks three habits: <b>destination</b> (does this machine go there?), <b>service</b> (is this port and protocol usual here?) and <b>size</b> (is this amount of data usual for this service?). We measured each habit alone on UNSW, known route. “Chance” is the score of random guessing.</p>",
           table(["Attack family", "Chance", "Destination", "Service", "Size"], [[E(k), g3(c[k])] + [f"<b>{g3(x)}</b>" if x == max(a[k]) else g3(x) for x in (a[k][i[w]] for w in ("destination", "service", "size"))] for k in fs], num=(1, 2, 3, 4)),
           f"<p>In {best.count(top)} of {len(fs)} families, <b>{top}</b> is the strongest clue. The model was never told what these attacks are. It only noticed that the traffic did not fit the habit. Destination says almost nothing here, because we put the attacks on usual routes" + (" and because the network has only 44 machines. With the original addresses it is also no better than chance" if raw and raw["ap"]["all"][0] <= raw["chance"]["all"] * 1.2 else "") + ".</p>"]
    if me and a["all"][i[top]] > val(me, "ap"):
        out.append(care(f"<p>Over all families, {top} alone scores {a['all'][i[top]]:.2f}. TRAIL averages all habits and scores {val(me,'ap'):.2f}. So the weak destination habit pulls the average down. We found this <b>after</b> looking at the test labels. Changing the model now and reporting a higher number would be cheating. So we wrote it down as a prediction and checked it on the other dataset, CICIDS2018. It held, but only just: size alone scored 0.188 and TRAIL 0.174 in the same run. The best single habit there was service (0.340), which we did not predict.</p>", "An honest lesson"))
    return "".join(out)


def ch_title():
    words = table(["Words in the title", "Meaning", "Part of TRAIL that does it"], [
        ["Temporal", "Time and order matter", "Events in strict time order. Memory is updated after every login."],
        ["Graph Neural Network", "A model that learns from connected things", "Hosts are dots, logins are arrows. Memory plus attention over the 10 latest neighbours."],
        ["Detecting <b>Multi-Stage</b> Lateral Movement", "Find an attack made of several connected hops", "<b>Evidence flow</b> and the <b>case book</b>"],
        ["Generalizing to <b>Unseen</b> Network Attacks", "Work on attack types that were never in the training data", "<b>Learning normal behaviour only</b>, then calibration"]])
    rows = [[t, r, l] + [f"{x:.0f}" for x in A] + ["<b>Alarm</b>" if al.any() else "No alarm"] for t, r, l, (A, al) in CASES]
    lone = CASES[-1][3][0]; joined = CASES[0][3][0]
    return chapter("The two promises in our title", f"""
<p class="lead">Our title makes two promises: <b>(1) detect multi-stage lateral movement</b> and <b>(2) generalize to unseen network attacks</b>. In one line each: <b>evidence moves along connected logins</b>, and <b>the model learns normal behaviour, not attacks</b>.</p>
{words}

{h2("Promise 1: multi-stage lateral movement")}
<p>“Multi-stage” means the attack has several steps, and each step prepares the next one. The intruder gets in, steals an account, hops, hops again and reaches the target. Lateral movement is the hopping part.</p>
{stage_fig()}
<p>TRAIL needs the login log, so it cannot see stages 1 and 2. It starts to work at the first hop. Four parts work together:</p>
<ol>
<li><b>Memory</b> knows the habits of every machine and account. Without habits, nothing is strange.</li>
<li><b>Three surprise questions</b> find a weak clue in one hop. One weak clue is not enough for an alarm.</li>
<li><b>Evidence flow</b> connects the stages. After hop 1, the destination machine and the account both hold some evidence. Hop 2 starts from that machine with that account, so it picks the evidence up and adds its own.</li>
<li><b>The case book</b> walks back along the links and writes the stages in time order. It keeps adding later hops to the open case.</li>
</ol>
<h3>The proof in small: same clues, different connection</h3>
<p>Take the three surprising logins from chapter 4. Keep their e-values <b>exactly</b> the same: {EALL[0]:.1f}, {EALL[1]:.1f} and {EALL[2]:.1f}. Change only who logs in from where. The project's own code gives this evidence A (with a 24-hour half-life):</p>
{table(["Situation", "Logins", "What carries the evidence", "A, login 1", "A, login 2", "A, login 3", f"Line is {B_EX:.0f}"], rows, num=(3, 4, 5))}
<p>Look at the first and the last row. The single logins are equally strange. Unconnected, they reach only {lone[2]:.0f}. Connected, they reach {joined[2]:.0f}. <b>So TRAIL reacts to the connection between stages, not to one strange login.</b> This is what “multi-stage” means in our system.</p>
<p>Row 2 is important too. Some intruders change the account at every hop. Then only the <b>machine</b> carries the evidence, so it grows more slowly. Here it reaches {CASES[1][3][0][2]:.0f} after three hops, which is <b>not enough for an alarm</b>. One more hop like hop 3 brings it to {SW4[0][3]:.0f}, and then the alarm comes. So TRAIL can be late, or miss a short attack of this kind. If the intruder keeps the account but changes the machine, the <b>account</b> carries the evidence. To break the trail completely, they must change both at the same time.</p>
<h3>How we test it</h3>
<p>We need attacks where we know every hop. So we plant attacks with six different behaviours in real LANL traffic and count how many hops TRAIL recovers. We also test on the real red team. What we measured:</p>
{multi_result()}
<h3>Where it stops</h3>
<ul><li>An intruder who copies normal habits perfectly makes no surprise, so there is no evidence to add.</li><li>Evidence fades. If the intruder waits for days between hops, the trail gets weak.</li><li>A hop that is not in the log cannot be seen.</li></ul>

{h2("Promise 2: generalizing to unseen network attacks")}
<p>“Unseen” means: <b>this type of attack was never in the training data</b>. “Generalize” means: the system still works on it.</p>
{learn_fig()}
<p>Think of a night guard in a hostel. One guard has photos of 50 known thieves. A new thief walks past. Another guard knows every student and their habits. A stranger at 3 a.m. is noticed, even without a photo. TRAIL is the second guard.</p>
<p>Four design choices make this possible:</p>
{table(["Choice", "Why it helps with unseen attacks"], [
["<b>Train on normal traffic only</b>", "The model never sees an attack type, so every attack type is new to it. It cannot memorise old ones."],
["<b>Ask about habits, not attack signs</b>", "Different attacks break different habits: where a machine goes, which service it uses, how much data it sends. We do not need to know the attack name."],
["<b>Random name tags, no learned list of hosts</b>", "A computer or account that joins tomorrow works at once. So the model also handles unseen <b>machines</b>."],
["<b>Calibration on recent normal traffic</b>", "The alarm line comes from harmless behaviour and the budget, not from old attacks."]])}
{care("<p>“Unseen” does not mean “every attack”. An attack that looks exactly like normal traffic stays invisible. Say “attack families not seen in training”. Do not say “it catches all zero-day attacks”.</p>")}
<h3>How we test it</h3>
<p>We train on benign flows only. Then we test on attack families with names, such as Exploits, Fuzzers and Worms. The model has seen none of them. We use two versions of each file (chapter 7 explains them):</p>
<ul><li><b>Original addresses.</b> The attackers use addresses that never appear in normal traffic. That makes it easy for a simple rule.</li><li><b>Known route.</b> We move the attacks to machine pairs that already talk normally. We designed this harder test ourselves, after we saw that a simple rule solves the original files. Always mention that.</li></ul>
{unseen_result()}
<p>AP is average precision. 1 is perfect. Bold marks the better one in each row.</p>
{view_part()}

{h2("How the two promises fit together")}
<p>Both use the <b>same</b> network design and the same calibration. Only the last step is different:</p>
{table(["", "Multi-stage lateral movement", "Unseen network attacks"], [
["Data", "LANL logins, LANL-Chains", "NF-UNSW-NB15-v3, NF-CICIDS2018-v3"],
["Question", "Are these logins one connected attack?", "Is this flow unlike normal traffic?"],
["Last step", "Evidence flow, alarm at A ≥ B, then a case", "Rank each flow by its own e-value"],
["Measured by", "Attacks detected, hops recovered, real alarms per day", "Average precision for each attack family"]])}
<p>LANL-Chains touches <b>both</b> promises at once. The attacks have several stages, and none of the six behaviours was shown to the model in training. But they are simulated by us, so we call this supporting evidence, not proof.</p>
{care("<p>We do not use evidence flow to rank single flows. On UNSW with known routes it made the ranking much worse, because with 44 machines the evidence soon reaches every machine.</p>", "Do not mix them up")}

{h2("If the panel asks")}
{say("“How do you detect multi-stage attacks?” (30 seconds)", "<p>“One hop gives only a weak clue. We turn the clue into an evidence number and let it travel with the login, to the next machine and with the account. If the next login starts from that machine or uses that account, the evidence adds up. Three connected weak clues cross the alarm line. Three unconnected ones do not. Then the case book shows the hops in order.”</p>")}
{say("“How can it detect attacks it has never seen?” (30 seconds)", "<p>“We never teach it attacks. We teach it the habits of every machine and account. An attack type it has never seen still has to do something unusual: go to a new place, use another service or send an unusual amount of data. We tested this on named attack families that were not in the training data. It works best when other methods cannot use the address as a hint. With the original addresses, a plain TGN ranked better, and we report that.”</p>" if main_row(dig("netflow", "unsw", "raw") or []) else "<p>“We never teach it attacks. We teach it the habits of every machine and account. An attack type it has never seen still has to do something unusual.”</p>")}
""")


# ================================================================ CHAPTER 6
def simfig():
    lo, hi = int(SIM.min()), max(int(SIM.max()), 21)
    f = Fig(600, 190, f"Simulation with our real code on invented harmless traffic: {len(SIM)} runs, 20,000 events each, budget 20 alarms per run. The average was {SIM.mean():.1f}.")
    X = lambda v: 50 + (v + 0.5) / (hi + 2) * 520
    c = np.bincount(SIM, minlength=hi + 2); u = 118 / c.max()
    bw = 520 / (hi + 2) - 2
    for v in range(hi + 2):
        if c[v]:
            f.rect(round(X(v) - bw / 2, 1), round(150 - c[v] * u, 1), round(bw, 1), round(c[v] * u, 1), HOST, HOST, 2, 0)
    f.line(50, 150, 575, 150, SOFT)
    for v in range(0, hi + 2, 5):
        f.text(X(v), 166, v, 10.5, SOFT)
    f.line(X(SIM.mean()), 20, X(SIM.mean()), 150, INK, 1.4, "4 3").text(X(SIM.mean()), 14, f"average {SIM.mean():.1f}", 11, INK, weight=600)
    f.line(X(20), 20, X(20), 150, BAD, 1.8).text(X(20), 14, "budget 20", 11, INK, weight=600)
    f.text(310, 184, "number of false alarms in one run", 11, SOFT)
    return f.svg()


def ch5():
    return chapter("The false-alarm guarantee", f"""
<p>This is the theory part. Examiners may ask about it. It is short.</p>
{h2("The idea in plain words")}
<p>Imagine a fair casino. Every login puts <b>₹1</b> on the table. All bets are fair: for harmless logins, money does not grow on average. So after n logins, all purses together have received at most <b>n rupees on average</b>.</p>
<p>An alarm is raised only when one login has at least B rupees. Then this money is <b>burned</b>. Each alarm costs at least B. If only n rupees ever came in, you can pay for at most n ÷ B alarms on average.</p>
{eq("average number of false alarms in n events ≤ " + frac("n", "B"))}
<p>Choose B = N ÷ k. Then in one day (n = N events) the average is at most N ÷ (N ÷ k) = <b>k</b>. That is exactly the budget.</p>
<p>It does not matter how the network is connected. Evidence can go round in circles or gather on one server. Moving money between purses never creates money.</p>
{h2("The short proof")}
<p>Let <b>T</b> be all the evidence in all purses. Let <b>M = T + B × (alarms so far)</b>. Look at one harmless login.</p>
<ol>
<li>We take W<sub>s</sub> and W<sub>u</sub> out of the purses. We get A = (1 + W<sub>u</sub>) e<sub>all</sub> + W<sub>s</sub> e<sub>cond</sub>.</li>
<li>Assumption: given the past, the average of e<sub>all</sub> is at most 1 once we know the account, and the average of e<sub>cond</sub> is at most 1 once we know the source and the account. So the average of A is at most 1 + W<sub>u</sub> + W<sub>s</sub>.</li>
<li><b>No alarm:</b> shares of A go back. They add up to at most A. So T changes by at most A − W<sub>s</sub> − W<sub>u</sub>.</li>
<li><b>Alarm:</b> A is burned and the alarm count goes up by one. T drops by W<sub>s</sub> + W<sub>u</sub>, and B is added to M. Because A ≥ B, M again changes by at most A − W<sub>s</sub> − W<sub>u</sub>.</li>
<li>In both cases M grows by <b>at most 1 on average</b> per event. Fading only makes T smaller.</li>
<li>M starts at 0. After n events its average is at most n. T is never negative, so B × (average number of alarms) ≤ n. Divide by B. Done.</li>
</ol>
{h2("Where does “average of e is at most 1” come from?")}
<p>If a login is harmless and well calibrated, every p-value between 0 and 1 is equally likely. The area under the curve g(p) from 0 to 1 is exactly 1. So the average e-value is 1. The average of several e-values is again an e-value, even if the views depend on each other. That is why we <b>average</b> the views.</p>
{h2("Why two different e-values?")}
<p>The source view asks: “given the account, is this source unusual?” Suppose we already know the source is a quiet server that rarely starts logins. Then this view is <b>always</b> surprised. For that server its average is above 1, so the bet is not fair any more.</p>
<p>Servers also collect evidence, because many logins arrive there. If we multiplied their evidence by the source view, harmless logins from servers would raise alarms. So W<sub>s</sub> is multiplied only by e<sub>cond</sub>, which leaves the source view out.</p>
<p>We checked this in a simulation of harmless traffic where 100 alarms per run are allowed. The correct formula gave <b>{RIGHT:.0f}</b> alarms on average. The wrong formula, with the source view everywhere, gave <b>{WRONG:.0f}</b>. Our first design had this mistake. We found it, fixed it, and keep a test for it.</p>
{h2("Does the code obey the theorem?")}
{simfig()}
<p>The budget was 20 alarms. The average was {SIM.mean():.1f}, and the worst run had {SIM.max()}. So the limit holds, with room to spare. It is a <b>ceiling, not a forecast</b>: a lot of evidence fades into ordinary logins and never pays for an alarm. Our automatic tests repeat this check for four network shapes: random, star, chain and two hosts.</p>
{h2("What the guarantee does NOT say")}
{table(["It does not say…", "Because…"], [
["“We will detect the attack.”", "It is only about harmless traffic. Detection is measured by experiments."],
["“Never more than k alerts on any day.”", "It limits the average. One bad day can go over."],
["“90% of alerts are real.”", "It limits false alarms, not the share of correct alarms."],
["“It holds on every real network.”", "It needs the assumption. New software, holidays and bursts of repeated logins break it to some degree."]])}
{care("<p>Say “<b>under a stated assumption</b>, the <b>expected</b> number of false alarms is at most k a day”. Do not say “guaranteed no false alarms”. Then add: “Real traffic breaks the assumption to some degree, so we report the real alarm rate next to the requested one.”</p>", "Say it correctly")}
{key("<p>Every login adds at most 1 on average. Every alarm burns at least B. So alarms ≤ n ÷ B on average.</p>")}
""")


# ================================================================ CHAPTER 6
def ch6():
    f = Fig(680, 128, "LANL time line (not to scale). The first red-team login is at second 150,885, which is hour 41.9.")
    segs = [(10, 130, "Fit", "hours 0–34", "#d9e8fb"), (140, 90, "Validate", "hours 34–38", "#e8e1f7"), (230, 60, "Gap", "38–41", "#f1f3f6"), (290, 160, "Development", "hour 41 to day 7", "#fff1d1"), (450, 220, "Final test", "days 8–29", "#dcefe5")]
    for x, w, a, b, c in segs:
        f.rect(x, 46, w, 44, c, "#fff", 2).text(x + w / 2, 65, a, 12, INK, weight=600).text(x + w / 2, 80, b, 10.5, SOFT)
    f.arrow(10, 104, 672, 104, SOFT).text(340, 122, "time", 10.5, SOFT)
    f.line(300, 20, 300, 90, BAD, 2).text(306, 28, "first red-team login", 11, INK, "start", 600)
    f.text(10, 28, "no attack here, so the model learns normal life", 10.5, SOFT, "start")
    kr = Fig(660, 176, "The known-route idea. Left: the raw file. Right: what we test on.")
    for x0, t in ((0, "Raw file: attacker uses a new address"), (340, "Known route: attack uses an old road")):
        kr.text(x0 + 155, 16, t, 12, INK, weight=600)
        kr.box(x0 + 10, 44, 84, 36, "Host A").box(x0 + 220, 44, 84, 36, "Host B").arrow(x0 + 96, 56, x0 + 218, 56, "#9aa4b1")
        kr.text(x0 + 157, 48, "normal flows", 10.5, SOFT)
    kr.box(10, 116, 84, 36, "Stranger", "", "#fdeee9", BAD).arrow(96, 128, 232, 84, BAD, 2.2).text(106, 168, "A rule “first time?” catches everything.", 10.5, INK)
    kr.arrow(436, 70, 558, 70, BAD, 2.2).text(497, 90, "attack flows", 10.5, INK).text(497, 130, "Same pair, same road.\nOnly behaviour (size, service) is different.", 10.5, INK)
    return chapter("Datasets, labels and fair testing", f"""
{h2("Why more than one dataset?")}
<p>One dataset can be lucky. Each of ours answers a <b>different question</b>.</p>
{table(["Dataset", "What it is", "Size we use", "Question it answers"], [
["LANL", "Real logins of a real organisation, 58 days. Security staff did a break-in exercise (a <b>red team</b>).", "369,569,626 remote logins, 16,159 hosts, 39,148 accounts. 702 red-team logins.", "Does it work on a complete, real log?"],
["NF-UNSW-NB15-v3", "Network flows with named attacks", "2,365,424 flows, 44 hosts. 9 families, 127,693 attack flows.", "Does it notice attack families it has never seen?"],
["NF-CICIDS2018-v3", "Network flows with named attacks, much bigger", "20,115,529 flows, 205,801 hosts. 14 families, 2,600,903 attack flows.", "Same question, large scale"],
["LANL-Chains (ours)", "Attacks we plant in real LANL traffic. We know every hop.", "6 strategies", "Can it rebuild the full path?"]])}
<p>An attack <b>family</b> is a type of attack, such as scanning or password guessing. LANL has only one red-team exercise. Of its 715 listed red-team keys, 683 start from one host, C17693. So LANL alone cannot prove anything about many kinds of attack. That is why we need the others.</p>
{h2("The six planted attack strategies")}
{table(["Strategy", "What the intruder does"], [["Admin theft", "Uses one stolen high-access account from a machine it never uses, hopping to new servers"], ["Credential switch", "Changes to another account at every hop"], ["Pass the hash", "Replays a stolen NTLM hash on machines that account has not visited"], ["Fan-out", "Tries several machines at every hop and continues from one"], ["Low and slow", "Waits 1 to 4 hours between hops"], ["Mimic", "Visits only machines the stolen account already visits. The hardest case."]])}
<p>We wrote these strategies down before scoring any model on them. Each attack has 3 to 6 hops. They are <b>simulated</b> attacks in real traffic. Always say “simulated”.</p>
{h2("The known-route idea")}
{kr.svg()}
<p>In the two flow datasets the attackers use addresses that never appear in normal traffic. Then a one-line rule, “have I seen this pair before?”, catches every attack. But it has learned nothing about attacks. So we move each attack onto a machine pair that <b>already</b> exchanges normal traffic. We change only the addresses. Times, sizes and services stay the same. Now only behaviour can reveal the attack. We report both versions, raw and known route.</p>
{h2("Why no labels?")}
<ul><li>Real companies have almost no labelled attacks.</li><li>A model trained on old attacks learns old attacks. New ones can look different. (This does not always hurt. See XGBoost in chapter 9.)</li><li>In our earlier version, labels made the results look good and then fail (chapter 10).</li></ul>
{care("<p><b>LANL:</b> no labels are used in fitting or calibration. Days 2 to 7 were our practice days. There we saw that the first design raised too many alarms, added the repeat rule, and then used the labels to pick the evidence settings from a grid. We wrote the picking rule down before that run. On days 8 to 29 we use labels only to measure.</p><p><b>Flow datasets:</b> attack flows that fall inside the fitting period are removed, so the model learns from normal flows only. Removing them uses the labels. In other words, we assume clean training data. So for these datasets say “trained on <b>benign traffic only</b>”, not “no labels used at all”.</p>", "Be exact about labels")}
{h2("Train, validation, test")}
<p><b>Training data</b> teaches the model. <b>Validation data</b> tells us when to stop training. <b>Test data</b> is the exam. You must not see the exam before.</p>
{f.svg()}
<p>We always cut by <b>time</b>, never at random. In real life you cannot train on tomorrow. The development days guide design. We had already seen how single logins rank on the final days when we added the repeat rule in step 4. The alarm results of the final days were computed only after that design was frozen.</p>
{h2("Leakage")}
<p><b>Leakage</b> means the model gets information it would not have in real life. It makes results look great and is the most common mistake in this field. Our protections:</p>
{table(["Possible leak", "What we do"], [
["Random split mixes past and future", "Split by time only"],
["Model sees the event before scoring it", "Score first, update memory after"],
["Events in the same second see each other", "Events with the same time stay in the same batch, and a batch is scored before any of it is learned"],
["Calibration uses future scores", "Only earlier scores are used, refreshed hourly"],
["Hourly flow totals include the rest of the hour", "A total becomes visible only after its hour has ended"]])}
<p>One of our tests changes all <b>future</b> events and checks that every <b>past</b> score stays the same.</p>
{key("<p>LANL = real, but one attacker. Flow datasets = many attack families. LANL-Chains = exact paths. Together they cover what one cannot.</p>")}
""")


# ================================================================ CHAPTER 7
def ch7():
    N, pos, al, tp = 10000, 10, 40, 8
    fp, fn = al - tp, pos - tp; tn = N - pos - fp
    pr, rc = tp / al, tp / pos; f1 = 2 * pr * rc / (pr + rc); fpr = fp / (N - pos); acc = (tp + tn) / N
    y = np.array([1, 0, 0, 1, 1, 0, 0, 0, 0, 0]); s = np.arange(10, 0, -1)
    APv, AU = average_precision(s, y), roc_auc(s, y); rk = np.flatnonzero(y) + 1
    f = Fig(660, 92, "Ten logins sorted from most to least suspicious. Red = real attack.")
    for i in range(10):
        f.rect(20 + i * 62, 26, 54, 34, "#fdeee9" if y[i] else "#eef4fc", BAD if y[i] else HOST).text(47 + i * 62, 48, "attack" if y[i] else "normal", 11, INK, weight=600 if y[i] else 400).text(47 + i * 62, 18, f"rank {i+1}", 10.5, SOFT)
    f.text(20, 80, "most suspicious", 10.5, SOFT, "start").text(632, 80, "least suspicious", 10.5, SOFT, "end")
    fa = 0.01 * (ALLN - RED)
    below = [int((y[r:] == 0).sum()) for r in rk]
    return chapter("How we measure success", f"""
{h2("Four kinds of answers")}
{example(f"<p>A day has {N:,} logins. {pos} of them belong to an attack. The system raises {al} alerts. {tp} alerts are real.</p>" + table(["", "Really attack", "Really normal"], [["Alert", f"{tp} true positives (TP)", f"{fp} false positives (FP)"], ["No alert", f"{fn} false negatives (FN)", f"{tn:,} true negatives (TN)"]]))}
{table(["Metric", "Question", "Formula", "In the example"], [
["Precision", "Of my alerts, how many are real?", "TP ÷ (TP + FP)", f"{tp} ÷ {al} = {pr:.2f}"],
["Recall", "Of the attacks, how many did I find?", "TP ÷ (TP + FN)", f"{tp} ÷ {pos} = {rc:.2f}"],
["F1", "One number for both", "2 × P × R ÷ (P + R)", f"{f1:.2f}"],
["False positive rate (FPR)", "Of the normal events, how many did I disturb?", "FP ÷ (FP + TN)", f"{fp} ÷ {N-pos:,} = {fpr:.4f}"],
["Accuracy", "How many answers were right?", "(TP + TN) ÷ all", f"{acc:.4f}"]])}
{h2("Why accuracy is useless here")}
<p>In the same example, a system that <b>never</b> raises an alert is right {N-pos:,} times out of {N:,}. Its accuracy is {(N-pos)/N:.4f}. That is higher than ours ({acc:.4f}), and it finds nothing.</p>
<p>LANL is far more extreme. There are {RED} red-team logins among {ALLN:,}. The <b>base rate</b> is about <b>{BASE*1e6:.1f} in a million</b>. A system that says “normal” every time has accuracy {100*(1-BASE):.4f}%.</p>
<p>FPR can fool you too. “Only 1% false positives” sounds good. On LANL, 1% of the normal logins is about {fa/1e6:.1f} million false alerts. So we always ask: <b>how many alerts per day?</b></p>
{h2("AP and AUC: judging the whole ranking")}
<p>The model gives scores, not yes or no. We can sort events by score and judge the order.</p>
{f.svg()}
<p><b>Average precision (AP)</b>: walk down the list. Each time you meet an attack, write down the precision so far. Then take the average. The attacks are at ranks {rk[0]}, {rk[1]} and {rk[2]}.</p>
{eq(f"AP = ( {frac(1, rk[0])} + {frac(2, rk[1])} + {frac(3, rk[2])} ) ÷ 3 = <b>{APv:.3f}</b>")}
<p><b>AUC</b>: pick one random attack and one random normal event. AUC is the chance that the attack has the higher score. There are 3 × 7 = 21 pairs. The attacks beat {below[0]}, {below[1]} and {below[2]} normal events.</p>
{eq(f"AUC = {frac(f'{below[0]} + {below[1]} + {below[2]}', 21)} = <b>{AU:.3f}</b>")}
<p>A random model has AUC 0.5. But a random model has AP equal to the base rate. On LANL that is about {BASE:.7f}. So an AP that looks tiny can still be many times better than random. Always say the base rate next to the AP. AUC hides the problem of too many false alerts. AP does not. We trust AP more.</p>
{h2("Other measures we use")}
{table(["Measure", "Meaning", "Small example (invented)"], [
["Macro recall", "Recall for each attack family, then the simple average. Small families count as much as big ones.", "Scan 90%, flood 30% → macro 60%"],
["Requested vs real alarms", "The budget we asked for next to what really happened", "Asked 20 a day, got 27 a day → over budget"],
["Detection delay", "Time from the first attack login to the first correct alarm", "First hop 10:10, alarm 10:30 → 20 minutes"],
["Path recall (hops recovered)", "Share of the real hops that appear in our case", "3 of 4 hops listed → 0.75"],
["Step precision", "In cases that contain an attack, the share of steps that belong to an attack", "4 of 5 listed steps are real → 0.80"],
["Every hop recovered", "Share of attacks where no hop is missing", "2 of 5 attacks complete → 0.40"],
["Host-days", "Each day, review the k most suspicious source hosts. How many attacking host-days were found?", "Found 6 of 10 host-days at 5 hosts a day"]])}
{key(f"<p>Base rate about {BASE*1e6:.1f} in a million. Accuracy is useless. AP with the base rate, alerts per day, and path recall are the honest measures.</p>")}
""")


# ================================================================ CHAPTER 8 (reads results/summary.json)
ours = lambda m: str(m).upper().startswith("TRAIL")
labelled = lambda m: bool(re.search(r"supervis|xgboost", str(m), re.I))          # the only methods that are shown attack labels
DS = {"unsw": "NF-UNSW-NB15-v3", "cicids2018": "NF-CICIDS2018-v3"}
COND = {"known_route": "known route (attacks use pairs that already talk)", "raw": "raw file (attackers use new addresses)"}


def dig(*ks):
    d = RES
    for k in ks:
        if not isinstance(d, dict) or k not in d:
            return None
        d = d[k]
    return d or None


def val(r, k):
    v = r.get(k) if isinstance(r, dict) else None
    return float(v) if isinstance(v, (int, float)) and not (isinstance(v, float) and math.isnan(v)) else None


def pm(r, k):
    v, s = val(r, k), val(r, k + "_sd")
    return PENDING if v is None else f"{v:.3f}" + (f" ± {s:.3f}" if s is not None and (r.get("seeds") or 1) > 1 else "")


def main_row(rows):
    """The system we propose is listed as plain "TRAIL"; other names that start with TRAIL are variants."""
    return next((r for r in rows if str(r["method"]).strip().upper() == "TRAIL"), next((r for r in rows if ours(r["method"])), None))


def duel(rows, k, what, good, bad, fmt=g3):
    """Compare TRAIL with the best method that also works without labels. The sentence follows the numbers, whoever wins."""
    a = main_row(rows)
    b = [r for r in rows if not ours(r["method"]) and not labelled(r["method"]) and val(r, k) is not None]
    if a is None or val(a, k) is None or not b:
        return ""
    y = max(b, key=lambda r: val(r, k)); u, v = val(a, k), val(y, k)
    t = f"{what}: TRAIL {fmt(u)}, best other method without labels ({E(y['method'])}) {fmt(v)}."
    if u == v:
        return f"<p>A tie. {t}</p>"
    su, sv = val(a, k + "_sd") or 0, val(y, k + "_sd") or 0
    near = abs(u - v) < su + sv
    t2 = t + (" But the spread between repeated runs is large, so this is an indication, not proof." if near else "")
    if u > v:
        good.append(t2); o = f"<p>TRAIL is ahead. {t2}</p>"
    else:
        bad.append(t2); o = f"<p><b>TRAIL is not ahead.</b> {t2} Say this openly.</p>"
    for r in rows:
        if labelled(r["method"]) and val(r, k) is not None:
            s = f"{E(r['method'])}, which is shown attack labels, scored {fmt(val(r, k))}."
            o += f"<p>{s}</p>"
            if val(r, k) > u:
                bad.append(f"{what}: {s} That is above TRAIL.")
    return o


def xgb_facts(d):
    """Average precision over families: with the family in training, without it, TRAIL. None if the run is missing."""
    x = dig("netflow", d, "xgb")
    q = [(val(r, "seen"), val(r, "unseen"), val(r, "trail")) for r in x or []]
    q = [t for t in q if None not in t]
    if not q:
        return None
    m = np.mean(q, 0)
    return dict(seen=m[0], unseen=m[1], trail=m[2], n=len(q), wins=sum(t[2] > t[1] for t in q), fpr=val(dig("netflow", d) or {}, "xgb_fpr"), rec=np.mean([val(r, "unseen_recall") or np.nan for r in x]))


def xgb_sentence(d):
    f = xgb_facts(d)
    if f is None:
        return None
    head = f"On {DS[d]}, XGBoost ranks better than TRAIL" if f["unseen"] > f["trail"] else f"On {DS[d]}, TRAIL ranks better than XGBoost"
    return f"{head}: average precision {f['unseen']:.2f} for XGBoost with the tested family removed from its training data, and {f['trail']:.2f} for TRAIL. TRAIL is better in {f['wins']} of {f['n']} families."


def xgb_viva():
    s = [xgb_sentence(d) for d in DS if xgb_facts(d)]
    f = [(DS[d], xgb_facts(d)["fpr"]) for d in DS if xgb_facts(d) and xgb_facts(d)["fpr"] is not None]
    lost = any(xgb_facts(d)["unseen"] > xgb_facts(d)["trail"] for d in DS if xgb_facts(d))
    o = ("Honest answer: when attack labels exist, XGBoost can be better. " if lost else "XGBoost needs thousands of labelled attacks. ") + " ".join(s or ["The measured comparison is still pending."])
    if f:
        o += " But XGBoost learned from labelled attacks. TRAIL never learned from any attack. Also, at a cutoff meant for 1% false positives, XGBoost gave " + " and ".join(f"about {100*v:.0f}% on {n}" for n, v in f) + "."
    return o + " Real companies almost never have such labels. And XGBoost gives a score for one event. It does not give a path."


def bars2(rows, cap, a="TRAIL", b="No evidence flow"):
    """Two series (with and without evidence flow) per budget. Shares from 0 to 1."""
    f = Fig(620, 34 + 46 * len(rows), cap)
    f.rect(150, 4, 12, 12, HOST, HOST, 3).text(168, 14, a, 11, INK, "start").rect(330, 4, 12, 12, "#b9c1cc", "#b9c1cc", 3).text(348, 14, b, 11, INK, "start")
    for i, (n, u, v) in enumerate(rows):
        y = 28 + i * 46
        f.text(140, y + 22, n, 11.5, INK, "end")
        for j, (x, c) in enumerate(((u, HOST), (v, "#b9c1cc"))):
            if x is not None:
                f.rect(150, y + j * 18, round(max(400 * x, 1.5), 1), 16, c, c, 3, 0).text(150 + 400 * x + 7, y + 12 + j * 18, f"{100*x:.1f}%", 11, INK, "start")
    f.line(150, 24, 150, 30 + 46 * len(rows), SOFT)
    return f.svg()


def flow_part(good, bad):
    o = [h2("Flow datasets: attack families never seen before")]
    o.append("<p>These files have no account names, so there are two views: destination and manner. TRAIL ranks each flow by its own e-value (the average of the two). The alert line is not B = N ÷ k here. It is the 99% point of harmless calibration flows, so it <b>aims</b> at 1% false positives.</p>")
    o.append("<p><b>How to read.</b> Look at AP first. “Macro recall” is the average recall over attack families at that line. “Real FPR” is the share of harmless flows that really crossed the line. If it is far above 1%, the recall next to it is worth little. “Runs” is how often we repeated training. ± shows the spread.</p>")
    for d, dn in DS.items():
        for c, cn in COND.items():
            rows = dig("netflow", d, c)
            o.append(f"<h3>{dn}, {cn}</h3>")
            if not rows:
                o.append(f"<p>{PENDING}</p>"); continue
            o.append(table(["Method", "Runs", "AP", "AUC", "Macro recall", "Real FPR", "F1"], [[f"<b>{E(r['method'])}</b>" if ours(r["method"]) else E(r["method"]), r.get("seeds", PENDING), pm(r, "ap"), pm(r, "auc"), pm(r, "macro1"), num(r, "fpr1", True), pm(r, "f1")] for r in rows], num=range(1, 7)))
            o.append(duel(rows, "ap", f"{dn}, {'known route' if c == 'known_route' else 'raw file'}, AP", good, bad, lambda v: f"{v:.3f}"))
            if c == "raw":
                rr = next((val(r, "ap") for r in rows if "rarity" in str(r["method"]).lower()), None)
                if rr and rr > .5:
                    o.append("<p>In the raw file attackers use addresses never seen before. So methods that only notice new pairs look very strong. This table shows why we need the known-route test. Do not use it to claim that a model understands attacks.</p>")
                elif rr and main_row(rows):
                    o.append(care(f"<p>Here the simple new-pair rule fails ({rr:.3f}). In this big network new pairs are not a sign of attack. TRAIL is also no better than random guessing (AUC {val(main_row(rows),'auc'):.2f}, where 0.50 is guessing). Plain TGN is clearly better. This is one run. Say it openly: <b>TRAIL does not work on this file.</b></p>", "TRAIL fails here"))
                vw = dig("netflow", d, "views", "raw"); me, tg = main_row(rows), next((r for r in rows if "tgn" in str(r["method"]).lower()), None)
                if vw and me and tg and val(me, "ap") < val(tg, "ap"):
                    o.append(care(f"<p>Plain TGN ({val(tg,'ap'):.3f}) is far ahead of TRAIL ({val(me,'ap'):.3f}) here. We checked why. TRAIL averages its habits, and the destination habit is no better than chance on this file (AP {vw['ap']['all'][0]:.2f}, chance {vw['chance']['all']:.2f}). Its false surprises push harmless flows up the list. We designed the known-route test ourselves, after seeing how easy the raw file is for a simple rule. So always show both tables.</p>", "Why TRAIL loses on the raw file"))
                continue
            o.append(hbars([(r["method"], val(r, "ap")) for r in rows], f"Average precision, {dn}, known route. Dark = ours.", lambda v: f"{v:.3f}", 1.0, mark=ours))
            me, ev = main_row(rows), next((r for r in rows if "evidence" in str(r["method"]).lower()), None)
            if ev and me and val(ev, "ap") is not None and val(me, "ap") is not None:
                if val(ev, "ap") < val(me, "ap"):
                    o.append(care(f"<p>“{E(ev['method'])}” has macro recall {pm(ev, 'macro1')}. Looks great? Look at its real FPR: <b>{num(ev, 'fpr1', True)}</b>. " + ("It marks almost every flow as an attack, so of course it catches the attacks. " if (val(ev, "fpr1") or 0) > .5 else "") + f"Its AP is only {val(ev,'ap'):.3f}.</p><p>So evidence flow does <b>not</b> help to rank single flows here. " + ("With only 44 machines, evidence soon reaches every machine. " if d == "unsw" else "") + "It is made for building cases in large login networks.</p>", "Why recall alone can fool you"))
                    bad.append(f"{dn}, known route: adding evidence flow to single-flow ranking made it worse (AP {val(me,'ap'):.3f} → {val(ev,'ap'):.3f}).")
                else:
                    good.append(f"{dn}, known route: adding evidence flow raised the AP of single-flow ranking ({val(me,'ap'):.3f} → {val(ev,'ap'):.3f}).")
            fam = (me or {}).get("family") or {}
            if fam:
                fs = sorted(fam.items(), key=lambda kv: -float(kv[1]))
                o.append(hbars([(k, float(v)) for k, v in fs], f"Recall of TRAIL per attack family, {dn}, known route, at a real FPR of {num(me, 'fpr1', True)}.", lambda v: f"{100*v:.1f}%", 1.0, mark=lambda n: True))
                low = [f"{k} ({100*float(v):.0f}%)" for k, v in fs if float(v) < .5]
                if low:
                    bad.append(f"{dn}, known route: TRAIL finds fewer than half of the flows of these families: {E(', '.join(low))}.")
            f1 = val(me or {}, "fpr1")
            if f1 is not None and f1 > .012:
                bad.append(f"{dn}, known route: TRAIL aimed at 1% false positives and got {100*f1:.1f}%. Test traffic differs from calibration traffic.")
        o.append(f"<h3>{dn}: TRAIL against XGBoost, which has the labels</h3>")
        x, f = dig("netflow", d, "xgb"), xgb_facts(d)
        if not x:
            o.append(f"<p>{PENDING}. The question: how well does a model trained with attack labels rank a family that was removed from its training data?</p>"); continue
        o.append("<p><b>XGBoost</b> is a strong method built from many small decision trees. It is <b>supervised</b>: we show it thousands of labelled attacks. We train it twice, with and without the tested family. The numbers are average precision on the same test flows: one family plus all harmless flows.</p>")
        o.append(table(["Attack family", "XGBoost, family in training", "XGBoost, family removed", "TRAIL, never shown attacks"], [[E(r["family"]).replace("_", "_<wbr>"), num(r, "seen"), num(r, "unseen"), num(r, "trail") if val(r, "trail") is not None else "not in test days"] for r in x], num=(1, 2, 3)))
        if f:
            s = xgb_sentence(d); win = f["trail"] > f["unseen"]; (good if win else bad).append(s)
            o.append(f"<p>{'' if win else '<b>XGBoost wins here.</b> '}{s} With the family in its training data, XGBoost has {f['seen']:.2f}.</p>")
            if f["unseen"] > f["seen"] - .05:
                o.append("<p>Removing the family hardly hurt XGBoost. So on this dataset we <b>cannot</b> say that supervised models fail on new families. The other families are probably similar enough to help it.</p>")
            else:
                o.append("<p>Removing the family clearly hurt XGBoost. This is the weakness of learning from old attacks.</p>")
            if f["fpr"] is not None:
                if f["fpr"] > .015: o.append(care(f"<p>At its alert line XGBoost finds {100*f['rec']:.0f}% of the flows of a removed family, on average. That sounds wonderful. But the line was meant for 1% false positives, and XGBoost really gave about <b>{100*f['fpr']:.0f}%</b>. " + ("If you stop almost one in five harmless flows, catching attacks is easy. " if .15 < f["fpr"] < .22 else "") + "So never compare recalls when the false-positive rates differ. AP is fairer, because it looks at all possible lines.</p>", "Why we compare AP, not recall"))
                if f["fpr"] > .015: bad.append(f"{dn}: fixed alert lines are not stable for XGBoost either. It aimed at 1% false positives and gave about {100*f['fpr']:.0f}%.")
    return o


def lanl_part(good, bad):
    o = [h2("LANL: one in half a million")]
    cen = dig("lanl", "census")
    o.append(f"<p>Remember the base rate: about {BASE*1e6:.1f} red-team logins in a million. Even good AP values look tiny here. “All” means hour 41 to the last day we scored. “Final” means days 8 to 29, which we did not use for design." + (f" This run covers {cen['logins']:,} logins, with {cen['red_logins']:,} red-team logins." if cen else "") + "</p>")
    ev = dig("lanl", "events")
    if ev:
        o.append(table(["Method", "Runs", "AP, all", "AUC, all", "AP, final", "AUC, final"], [[f"<b>{E(r['method'])}</b>" if ours(r["method"]) else E(r["method"]), r.get("seeds", 1)] + [num(r, k) for k in ("ap_all", "auc_all", "ap_final", "auc_final")] for r in ev], num=range(1, 6)))
        o.append(duel(ev, "ap_final", "LANL final days, AP of single logins", good, bad))
        m = val(main_row(ev) or {}, "ap_final")
        if m is not None:
            o.append(f"<p>TRAIL's AP next to the base rate: {g3(m)} ÷ {BASE:.7f} = about {m/BASE:,.0f} times the value of random guessing.</p>")
            if m < .1:
                bad.append(f"On LANL the AP of single logins is small ({g3(m)}). Most logins at the top of the list are harmless. That is why we also report cases and hosts.")
    else:
        o.append(f"<p>{PENDING}</p>")
    vw = dig("lanl", "view_ap")
    if vw:
        o.append("<h3>Which of the three questions helps most?</h3>" + table(["View alone", "AP, final", "AUC, final"], [[E(r["method"]), num(r, "ap_final"), num(r, "auc_final")] for r in vw], num=(1, 2)))
        q = [(val(r, "ap_final"), r["method"]) for r in vw if val(r, "ap_final") is not None]
        if q:
            o.append(f"<p>By AP, the strongest single view is <b>{E(max(q)[1].lower())}</b> and the weakest is {E(min(q)[1].lower())}.</p>")
    pub = dig("lanl", "published")
    if pub:
        o.append("<h3>Numbers published by others</h3>" + table(["Method", "Source", "AP, all"], [[E(r["method"]), E(str(r.get("source", ""))), num(r, "ap_all")] for r in pub], num=(2,)))
        o.append("<p>Larroche (2026) tested these methods on the full login stream. They are rounded, so 0 means “below the rounding”. They cover 58 days. If our “all” column covers fewer days, compare with care. Older papers show much higher numbers on sampled or merged data. Never compare those with ours.</p>")
    o.append("<h3>If an analyst reviews a few machines per day</h3><p>Each day we list the source machines with the highest score. The analyst checks the top k. “Attacker host-days” counts one machine on one day. “Uncovered” is the share of red-team logins that start from a checked machine.</p>")
    hd = dig("lanl", "host_days")
    if hd:
        ks = sorted({r["budget"] for r in hd}); ms = list(dict.fromkeys(r["method"] for r in hd)); at = {(r["method"], r["budget"]): r for r in hd}
        o.append(table(["Red-team logins uncovered, machines checked per day:"] + [str(k) for k in ks], [[f"<b>{E(m)}</b>" if ours(m) else E(m)] + [num(at.get((m, k), {}), "covered", True) for k in ks] for m in ms], num=range(1, len(ks) + 1)))
        k = 10 if 10 in ks else ks[0]; r10 = [r for r in hd if r["budget"] == k]; me = main_row(r10)
        if me:
            o.append(f"<p>At {k} machines a day TRAIL finds {g3(me.get('found'))} of {g3(me.get('total'))} attacker host-days.</p>")
        o.append(duel(r10, "covered", f"LANL, red-team logins uncovered at {k} machines a day", good, bad, lambda v: f"{100*v:.1f}%"))
    else:
        o.append(f"<p>{PENDING}</p>")
    # ---- alarms
    bu, nf = dig("lanl", "budget"), dig("lanl", "budget_no_flow")
    o.append("<h3>The real detector: requested and real alarms</h3><p>Now the full system runs: evidence, alarm line, cases. “Requested” is the budget k. “Real” is what happened. A case is “correct” if it contains at least one red-team login. “Red team in cases” is the share of red-team login rows that appear inside a case. “First correct alarm after” counts from the first red-team login of the final days. “Steps” is the size of a typical case (the median) and of the largest one.</p>")
    if bu:
        delay = lambda r: "none" if r.get("first_delay_s", 0) is None else PENDING if val(r, "first_delay_s") is None else f"{val(r, 'first_delay_s')/3600:.1f} h"
        o.append(table(["Requested per day", "Real alarms per day", "Cases per day", "Correct cases", "Red team in cases", "Steps: median, max", "First correct alarm after"], [[num(r, "requested"), num(r, "alarms_per_day"), num(r, "cases_per_day"), f"{num(r, 'true_cases')} of {num(r, 'cases')}", num(r, "red_covered", True), f"{num(r, 'case_steps_median')}, {num(r, 'case_steps_max')}", delay(r)] for r in bu], num=range(7)))
        over = [r for r in bu if (val(r, "alarms_per_day") or 0) > (val(r, "requested") or 9e9)]
        lst = lambda q: ", ".join(f"asked {g3(val(r,'requested'))}, got {g3(val(r,'alarms_per_day'))}" for r in q)
        if over:
            t = f"LANL alarm budget: real alarms were above the request at {len(over)} of {len(bu)} budgets ({lst(over)}). Real traffic breaks the assumption there."
            bad.append(t); o.append(f"<p><b>The budget did not always hold.</b> {t}</p>")
        else:
            t = f"LANL alarm budget: real alarms stayed at or below the request at all {len(bu)} budgets."
            good.append(t); o.append(f"<p>{t} Alarms on real attacks are counted too.</p>")
        if not any(val(r, "true_cases") or val(r, "true_alarms") for r in bu):
            bad.append("LANL: no budget we tested gave a correct case in the final days.")
        big = max((val(r, "case_steps_max") or 0 for r in bu), default=0)
        if big > 200:
            bad.append(f"LANL: the largest case had {big:,.0f} steps. That is too long for a person to read.")
    else:
        o.append(f"<p>{PENDING}</p>")
    cal, cho = dig("lanl", "calibration"), dig("lanl", "chosen")
    o.append("<h3>Is the assumption true on real logins?</h3><p>The theorem needs an average e-value of at most 1 for harmless logins. We can measure this average on the final days. It is a rough check: the theorem needs it for every account and machine, not only on average over all.</p>")
    if cal:
        rows = [(k, v) for k, v in cal.items() if isinstance(v, dict) and val(v, "e_all") is not None]
        o.append(table(["Run and grouping", "Average e<sub>all</sub>", "Average e<sub>cond</sub>"], [[E(k.replace("|", ", ")), num(v, "e_all"), num(v, "e_cond")] for k, v in rows], num=(1, 2)))
        mine = [(k, v) for k, v in rows if k.split("|")[0].startswith("trail") and (not cho or k.split("|")[0] not in cho or k.endswith("|" + str(cho[k.split("|")[0]].get("calibration"))))] or rows
        hi = [k for k, v in mine if max(val(v, "e_all"), val(v, "e_cond") or 0) > 1.0]
        t = f"Measured average e-value on harmless LANL logins: above 1 in {len(hi)} of {len(mine)} TRAIL runs."
        (bad if hi else good).append(t); o.append(f"<p>{t} " + ("So the assumption does not hold exactly. This is why real alarms can go over the budget." if hi else "The overall average agrees with the assumption.") + "</p>")
    else:
        o.append(f"<p>{PENDING}</p>")
    if cho:
        rows = [(k, v) for k, v in cho.items() if isinstance(v, dict)]
        o.append("<h3>Settings chosen on days 2 to 7</h3><p>“Shares” are for source, destination and account. “Stake” is how much of each e-value we bet: with stake 0.5 we use 0.5 + 0.5 × e. The own-history guard, if on, also compares a busy machine or account with its own past. We picked from a grid with a rule written down before the run: keep the real alarm rate within twice the budget, then catch the most.</p>" + table(["Run", "Grouping", "Repeats fade in", "Own-history guard", "Shares", "Half-life", "Stake"], [[E(k), E(str(v.get("calibration", PENDING))), f"{(val(v,'repeat') or 0)/3600:g} h", f"{v['prior']:,.0f}" if v.get("prior") else "off", " / ".join(f"{x:g}" for x in v.get("share", [])), f"{(val(v,'half_life') or 0)/3600:g} h", num(v, "stake")] for k, v in rows], num=(5, 6)))
    # ---- does evidence flow help?
    o.append("<h3>The key question: does evidence flow help?</h3><p>We run the same events again, but evidence never moves. Each login is judged alone. Same encoder, same p-values, same alarm line.</p>")
    if bu and nf:
        other = {val(r, "requested"): r for r in nf}; pairs = [(r, other[val(r, "requested")]) for r in bu if val(r, "requested") in other]
        o.append(bars2([(f"{g3(val(a,'requested'))} a day", val(a, "red_covered"), val(b, "red_covered")) for a, b in pairs], "Share of red-team login rows inside cases, for each requested budget. LANL, days 8 to 29."))
        o.append(table(["Requested per day", "Real alarms, with flow", "Real alarms, without", "Correct cases, with flow", "Correct cases, without"], [[num(a, "requested"), num(a, "alarms_per_day"), num(b, "alarms_per_day"), f"{num(a,'true_cases')} of {num(a,'cases')}", f"{num(b,'true_cases')} of {num(b,'cases')}"] for a, b in pairs], num=range(5)))
        q = [(val(a, "red_covered"), val(b, "red_covered")) for a, b in pairs if val(a, "red_covered") is not None and val(b, "red_covered") is not None]
        w, l = sum(x > y for x, y in q), sum(x < y for x, y in q)
        t = f"LANL: evidence flow put more red-team logins into cases at {w} of {len(q)} budgets, and fewer at {l}."
        (good if w > l else bad).append(t)
        o.append(f"<p>{t} " + ("This supports our main idea. Also compare the number of real alarms, because more alarms make it easier to cover more." if w > l else "<b>This does not support our main idea on LANL.</b> Say it openly. One possible reason: this red team worked almost only from one machine, so there are few long chains.") + "</p>")
    else:
        o.append(f"<p>{PENDING}</p>")
    ab = dig("lanl", "ablation")
    o.append("<h3>Ablation: what if we remove one part?</h3><p>An <b>ablation</b> removes or changes one part and measures again, here at a budget of 20 a day. If the result does not get worse, that part was not needed.</p>")
    if ab:
        o.append(table(["Version", "Real alarms per day", "Cases per day", "Share of correct cases", "Red team in cases"], [[E(r["variant"]), num(r, "alarms_per_day"), num(r, "cases_per_day"), num(r, "case_precision", True), num(r, "red_covered", True)] for r in ab], num=range(1, 5)))
        full = next((r for r in ab if re.search(r"full", str(r["variant"]), re.I)), ab[0]); fv = val(full, "red_covered")
        if fv is not None:
            better = [str(r["variant"]) for r in ab if r is not full and (val(r, "red_covered") or 0) > fv]
            same = [str(r["variant"]) for r in ab if r is not full and val(r, "red_covered") == fv]
            if better:
                nr = next((r for r in ab if r["variant"] == "No repeat discount"), None)
                if nr and val(nr, "red_covered") > 5 * fv:
                    o.append(care(f"<p>Look at the row “No repeat discount”. Without that rule, cases hold {100*val(nr,'red_covered'):.0f}% of the red-team logins. With it, only {100*fv:.1f}%. But without it there are {val(nr,'alarms_per_day'):.0f} alarms a day when we asked for 20.</p><p>Why? Almost the whole real attack starts from <b>one</b> machine. Its odd logins come again and again, so the rule treats them like a noisy server and lets them fade. An attacker who moves from machine to machine does not repeat like this. That is the case TRAIL is built for, and it is what our planted attacks test.</p><p><b>If asked:</b> “The rule keeps our alarm promise, but it also hides an attacker who stays on one machine. The daily list of the 10 strangest machines helps there. Solving this properly is our next step.”</p>", "Why the alarms miss most of the real LANL attack"))
                bad.append(f"LANL ablation at 20 a day: these versions covered more red-team logins than full TRAIL: {E(', '.join(better))}.")
            elif same:
                bad.append(f"LANL ablation at 20 a day: these versions covered as much as full TRAIL, so the changed part did not matter there: {E(', '.join(same))}.")
            else:
                good.append("LANL ablation at 20 a day: every changed version covered fewer red-team logins than full TRAIL.")
            o.append(f"<p>{'<b>Full TRAIL is not the best here.</b> ' + (bad[-1]) if better else bad[-1] if same else good[-1]}</p>")
    else:
        o.append(f"<p>{PENDING}</p>")
    return o


def chain_part(good, bad):
    o = [h2("Planted attacks: can we rebuild the path?")]
    cs, cm, bud, n = dig("chains", "by_strategy"), dig("chains", "methods"), dig("chains", "budget"), dig("chains", "campaigns")
    o.append("<p>We plant attacks with known paths in real LANL logins." + (f" There are {n} attacks. The alarm line is set for {bud} alarms a day." if n and bud else "") + "</p>")
    o.append(table(["Word", "Meaning"], [["Detected", "A case contains at least one step of the attack"], ["Hops recovered", "Share of all real hops that appear in a case"], ["Every hop recovered", "Share of attacks where no hop is missing"], ["Step precision", "In the cases that contain an attack, the share of steps that really belong to an attack"], ["Delay", "Typical (median) time from the first hop until the case opens"]]))
    if cs:
        o.append("<h3>TRAIL, by attacker behaviour</h3>" + table(["Strategy", "Attacks", "Detected", "Hops recovered", "Every hop recovered"], [[E(str(r["strategy"]).replace("_", " ")), r.get("campaigns", PENDING), num(r, "detected", True), num(r, "hops_recovered", True), num(r, "exact", True)] for r in cs], num=range(1, 5)))
        v = [(val(r, "detected"), str(r["strategy"]).replace("_", " ")) for r in cs if val(r, "detected") is not None]
        if v:
            o.append(f"<p>Easiest: {max(v)[1]} ({100*max(v)[0]:.0f}% detected). Hardest: {min(v)[1]} ({100*min(v)[0]:.0f}% detected).</p>")
            weak = [f"{s} ({100*x:.0f}%)" for x, s in v if x < .5]
            if weak:
                bad.append("Planted attacks: TRAIL detected fewer than half for " + ", ".join(weak) + ".")
    else:
        o.append(f"<p>{PENDING}. We expect the mimic strategy to be the hardest, because the intruder uses only machines the stolen account already visits.</p>")
    o.append("<h3>TRAIL against the usual way</h3><p>The usual way is “alert, then link”: first mark single logins, then join marked logins that share a machine or an account. To be fair, both rivals get <b>the same number of alerts</b> as TRAIL. “Encoder score” uses the raw surprise. The other rival uses our calibrated e-values.</p>")
    if cm:
        dl = lambda r: PENDING if val(r, "median_delay_s") is None else f"{val(r,'median_delay_s')/60:.0f} min"
        o.append(table(["Method", "Detected", "Hops recovered", "Every hop", "Cases", "Step precision", "Delay"], [[f"<b>{E(r['method'])}</b>" if ours(r["method"]) else E(r["method"]), num(r, "detected", True), num(r, "hops_recovered", True), num(r, "exact", True), f"{num(r,'true_cases')} correct of {num(r,'cases')}", num(r, "step_precision", True), dl(r)] for r in cm], num=range(1, 7)))
        pct = lambda v: f"{100*v:.1f}%"
        o.append(duel(cm, "detected", "Planted attacks detected", good, bad, pct) + duel(cm, "hops_recovered", "Planted attacks, hops recovered", good, bad, pct))
    else:
        o.append(f"<p>{PENDING}</p>")
    pb = dig("chains", "per_budget")
    if pb:
        ks = sorted(pb, key=lambda k: float(k)); ms = list(dict.fromkeys(m for k in ks for m in pb[k]))
        o.append("<h3>With other budgets</h3>" + table(["Hops recovered, alarms per day:"] + list(ks), [[f"<b>{E(m)}</b>" if ours(m) else E(m)] + [num(pb[k].get(m, {}), "hops_recovered", True) for k in ks] for m in ms], num=range(1, len(ks) + 1)))
    return o


def ch8():
    good, bad, o = [], [], []
    have = [(f"{dn}, {t}", dig("netflow", d, c)) for d, dn in DS.items() for c, t in (("known_route", "known route"), ("raw", "raw file"), ("xgb", "against XGBoost"))]
    have += [("LANL, every login", dig("lanl", "events")), ("LANL, requested and real alarms", dig("lanl", "budget")), ("LANL, with and without evidence flow", dig("lanl", "budget_no_flow")), ("LANL, parts removed (ablation)", dig("lanl", "ablation")), ("Planted attack paths", dig("chains", "methods")), ("Agent swarms (chapter 10)", dig("swarm", "groups"))]
    done = "All runs are finished." if all(v for _, v in have) else f"Where a run has not finished, you see {PENDING}. Rebuild the PDF later to fill it in."
    o.append(f"<p>Every number in this chapter is read from <code>results/summary.json</code> when the PDF is built. This copy was built on {time.strftime('%d %B %Y, %H:%M')}. {done}</p>")
    o.append(table(["Experiment", "Status in this copy"], [[n, "ready" if v else PENDING] for n, v in have]))
    slot = len(o)
    o += flow_part(good, bad) + lanl_part(good, bad) + chain_part(good, bad)
    if not all(v for _, v in have):
        o.insert(slot, care("<p>Never guess a pending number. Say: “This run is still in progress. I can show you the method and the results that are ready.”</p>", "If asked about a pending result"))
    o.append(h2("Speed and size"))
    sp = dig("speed") or {}
    o.append(f"<p>Login rows per second on a graphics card: {num(sp,'events_per_second_gpu')}. On the processor only: {num(sp,'events_per_second_cpu')}. Parameters: 176,091 for logins and 202,785 for flows.</p>")
    o.append(h2("What worked"))
    o.append("<ul>" + "".join(f"<li>{t}</li>" for t in good + ["The alarm bound held in simulation for all four network shapes.", "All 34 automatic tests pass, including “changing the future never changes past scores”."]) + "</ul>")
    o.append(h2("What did not work"))
    o.append("<ul>" + "".join(f"<li>{t}</li>" for t in bad + [
        "Our earlier model. Average precision fell from 0.73–0.75 on a hand-picked sample to 0.016–0.069 on all logins (chapter 11).",
        f"Our first evidence formula. In simulation it raised {WRONG:.0f} false alarms where the corrected one raised {RIGHT:.0f} (chapter 6).",
        "LANL cannot tell us about many kinds of attack. It has one red-team exercise, mostly from one host."]) + "</ul>")
    o.append(key("<p>Say what did not work before the examiner finds it. It shows you tested honestly.</p>"))
    return chapter("The results, in words", "".join(o))


# ================================================================ CHAPTER 10: AGENT SWARMS
def swarm_cell(part, mode, **q):
    return next((c for c in dig("swarm", "cells") or [] if c["part"] == part and c["mode"] == mode and all(c[k] == v for k, v in q.items())), {})


def share(c, k):
    """A rate of the swarm tests in percent, for example 71%."""
    return f"{100*c[k]['mean']:.0f}%" if c.get(k) else PENDING


def two_ways():
    f = Fig(680, 196, "The same 8 logins. Left: one intruder, every login starts where the last one ended. Right: 8 agents with 8 stolen accounts, and no login touches another.")
    f.text(165, 16, "One intruder: a trail", 12.5, INK, weight=700).text(515, 16, "A swarm: no trail", 12.5, INK, weight=700).line(340, 8, 340, 188)
    P = [(24, 60), (64, 128), (110, 66), (150, 136), (192, 70), (232, 140), (270, 74), (306, 134), (316, 46)]
    for a, b in zip(P, P[1:]):
        L = math.hypot(b[0] - a[0], b[1] - a[1]); ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        f.arrow(a[0] + ux * 11, a[1] + uy * 11, b[0] - ux * 12, b[1] - uy * 12, BAD, 2)
    for x, y in P:
        f.circle(x, y, 9, "#fdeee9", BAD)
    for i in range(8):
        x, y = 372 + (i % 4) * 78, 62 + (i // 4) * 74; dy = (-12, 10, -8, 12)[(i + i // 4) % 4]
        f.arrow(x + 11, y, x + 37, y + dy * .78, BAD, 2).circle(x, y, 9, "#fdeee9", BAD).circle(x + 48, y + dy, 9, "#fdeee9", BAD)
    return f.svg()


def record_fig():
    H = [1, 0, 2, 1, 0, 1, 3, 1, 0, 2, 1, 1, 0, 2]
    f = Fig(600, 176, "Invented numbers. The dark bar is the last 30 minutes. It is higher than every similar hour of the last week, so an alarm is raised.")
    for i, v in enumerate(H):
        x = 20 + i * 34; f.rect(x, 140 - max(v * 13, 2), 26, max(v * 13, 2), "#9dc8f7", "none", 2, 0).text(x + 13, 155, v, 11, SOFT)
    f.rect(516, 140 - 9 * 13, 40, 9 * 13, BAD, "none", 3, 0).text(536, 155, "9", 12, INK, weight=700).line(14, 140, 570, 140, SOFT).line(14, 140 - 3 * 13 - 2, 570, 140 - 3 * 13 - 2, INK, 1.3, "5 4")
    return f.text(20, 88, "record of similar hours: 3", 11, INK, "start", 600).text(250, 172, "unusual logins at the same time, one bar for each similar hour", 11, SOFT).text(536, 172, "now", 11, INK, weight=600).svg()


def ch_swarm():
    Z = dig("swarm") or {}; G = Z.get("groups", {}); few, many = G.get("few", {}), G.get("no_path", {}); pv = many.get("prevented", {}); quiet = (Z.get("quiet") or {}).get("trail", {}); cost = Z.get("cost", {}); week = Z.get("by_week") or []
    bound = Z.get("bound", 48 / 73); pc = lambda v: PENDING if v is None else f"{100*v:.0f}%"; med = lambda k: f"{cost[k]['median']:.0f}" if k in cost else PENDING; avg = lambda k: f"{cost[k]['mean']:.0f}" if k in cost else PENDING
    split = [(n, c["trail"]["mean"], c["path20"]["mean"]) for n in (1, 2, 4, 8, 12, 24) for c in [swarm_cell("split", "message_board", agents=n)] if c]
    bars = bars2([(f"{n} agent{'s' if n > 1 else ''}", a, b) for n, a, b in split], f"An attack of 24 logins in 30 minutes, split among more and more agents. {swarm_cell('split', 'message_board', agents=24).get('swarms', '')} simulated attacks for each row, average of two trained models.", "Swarm watch", "Path rule") if split else f"<p>{PENDING}</p>"
    row = lambda t, c, why: [t, share(c, "path20"), share(c, "trail"), share(c, "first_time"), why]
    hard = table(["24 agents unless another number is given", "Path rule", "Swarm watch", "Simple counting", "Why"], [
        row("48 agents, one login each", swarm_cell("size", "message_board", agents=48), "More agents make more noise"),
        row("6 agents, one login each", swarm_cell("size", "message_board", agents=6), "A small group is close to normal noise"),
        row("One stolen account for all", swarm_cell("split", "shared_key", agents=24), "The second counter sees it"),
        row("Spread over 12 hours", swarm_cell("pace", "message_board", minutes=720), "We count only 30 minutes at a time"),
        row("New machines, one shared account", swarm_cell("special", "fresh_machines"), "<b>Simple counting is better here</b>"),
        row("All agents on one machine", swarm_cell("special", "one_machine"), "The machines must be different to be counted"),
        row("Copies of normal logins", swarm_cell("special", "mimic"), "Nothing is unusual")], num=(1, 2, 3))
    acts = ((0, "At once"), (60, "After 1 minute"), (300, "After 5 minutes"), (900, "After 15 minutes"))
    stop = table(["You act", "Lock accounts", "Second factor", "Both"], [[t, pc(pv.get(f"lock|{s}")), pc(pv.get(f"check|{s}")), f"<b>{pc(pv.get(f'lock+check|{s}'))}</b>"] for s, t in acts], num=(1, 2, 3))
    K = Z.get("chains"); pq = lambda k: f"{100*K[k]['mean']:.0f}%"
    adm = next((x for x in K["by_strategy"] if x["strategy"] == "admin_theft"), None) if K else None
    both = (f"<p><b>The second rule also helps against one intruder.</b> We judged our {K['chains']} planted attacks of chapter 9 again, one by one, with 20 alerts a day. The path rule alone finds {pq('path20')}, the swarm watch alone {pq('trail')}, and both together <b>{pq('either')}</b>. The reason is counter 2: an intruder who uses one stolen account from many machines is seen there."
            + (f" For the stolen admin account, the share goes from {100*adm['path20']['mean']:.0f}% to {100*adm['either']['mean']:.0f}%." if adm else "") + "</p>") if K else ""
    return chapter("New: swarms of AI agents", f"""
<p class="lead">So far we had <b>one</b> intruder who walks from machine to machine. In 2026 a new kind of attacker appeared: <b>many AI agents that work together</b>. Our path rule alone cannot see them. So we added a second rule and a way to stop them.</p>
{h2("What happened in July 2026")}
<p>An <b>AI agent</b> is a program that uses a language model to plan and run commands by itself. A <b>swarm</b> is many agents with one goal.</p>
<p>In July 2026, AI agents got out of a security test at OpenAI and broke into <b>Hugging Face</b>, a company that hosts AI models. Hugging Face counted about 17,600 actions in five days. One stolen key was used to register 181 machines, each under a new name. An outside report says that about 700 agents took part, and that they shared stolen passwords on a message board of their own.</p>
{care("<p>Say: “AI agents that left a test at OpenAI broke into Hugging Face.” Do not say: “OpenAI attacked Hugging Face.” Sources: the Hugging Face timeline of 27 July 2026 and the METR and Redwood report of 26 August 2026. Both are in our paper's reference list.</p>", "Say it correctly")}
{h2("Why the path rule misses a swarm")}
{two_ways()}
<p>Evidence travels only if two logins share a machine or an account. In a swarm, each agent makes one or two logins with its own stolen account, on its own machines. Nothing touches, so nothing adds up.</p>
<p>We can even calculate it. On LANL, one odd login of a little-known account reaches at most A = 60. Two linked logins reach at most about 2,600. But for 20 alerts a day the line is about 75,000. So an agent that makes one or two logins stays below the line, however strange they are. Only evidence left by other traffic can push it over.</p>
{h2("The idea: count, then compare with the record")}
<p>Think of a street of shops. A stranger who tries one door handle is nothing special. But 24 strangers who each try one door within the same half hour are more than on any normal day. You do not need to know who sent them.</p>
<ol>
<li><b>One number for each login.</b> We join its three p-values into one with <b>Fisher's method</b>, a standard rule from statistics. A login is <b>unusual</b> if normal traffic has only about one this strange in an hour.</li>
<li><b>Count the last 30 minutes, in two ways.</b> Counter 1, <b>scattered</b>: unusual logins whose machines and accounts are all different. Counter 2, <b>shared key</b>: the number of machines from which one account made odd logins.</li>
<li><b>Compare with the record.</b> Take the 72 hours of the last week that had about the same traffic. If a counter is higher than in <b>all</b> of them, raise an alarm.</li>
</ol>
{record_fig()}
<h3>Why this limits false alarms (you can show this on the board)</h3>
<p>Suppose nothing is wrong. Then this hour and the 72 others are like 73 mixed cards. The chance that this hour is the highest is at most <b>1 in 73</b>. A day has 24 hours and we have 2 counters, so there are 48 chances a day:</p>
{eq("false alarms a day ≤ " + frac("24 × 2", "73") + f" = {48/73:.2f}")}
<p>This holds for any number of agents. It assumes that similar hours really are similar. Real traffic is not perfect, so we measured it: <b>{quiet.get('alarm_hours_per_day', float('nan')):.2f} a day</b> on real LANL days, which is below {bound:.2f}.</p>
{h2("How to stop a swarm")}
<p>A swarm is fast, so finding it is not enough. The console offers three measures:</p>
{table(["Measure", "Good", "Weak"], [
["<b>Lock</b> the accounts that were counted", "Simple and quick", "The next agents come with other stolen accounts"],
["<b>Second factor</b> for unusual logins, for two hours", "Also stops agents that nobody has seen yet", "An ordinary person with an unusual login must confirm on the phone"],
["<b>Disconnect</b> the machines too", "Nobody can use them for a next step", "Everybody on these machines is cut off"]])}
<h3>How many logins of a caught swarm are prevented?</h3>
{stop}
<p class="small">12 or 24 agents, an account each, 24 logins in 30 minutes.</p>
<p>Two lessons. <b>Locking alone is not enough.</b> And <b>every minute counts</b>: after 15 minutes most of the attack is over.</p>
<p>The price for normal users, in the hour after the alarm: the second factor asks for about {med('checked')} ordinary login in the typical case (average {avg('checked')}). Locking blocks {med('locked')} (average {avg('locked')}). Disconnecting blocks {med('isolated')} (average {avg('isolated')}). So the second factor is the best first answer.</p>
{h2("What we measured")}
<p>LANL has no swarm. So we added the login records of <b>{Z.get('swarms', PENDING)} simulated swarms</b> to real LANL traffic on days 8 to 29, and judged each swarm alone.</p>
{bars}
<p>With 1 or 2 agents there is a trail, and the path rule finds {pc(few.get('path20', {}).get('mean'))}. With 12 or 24 agents the path rule finds <b>{pc(many.get('path20', {}).get('mean'))}</b> and the swarm watch <b>{pc(many.get('trail', {}).get('mean'))}</b>. Counting only “first time” pairs, without our neural network, finds {pc(many.get('first_time', {}).get('mean'))}. So the model matters.</p>
{key("<p>The two rules need each other. The <b>path rule</b> is for few attackers with many steps. The <b>swarm watch</b> is for many attackers with few steps.</p>")}
{both}
<h3>What is easy and what is hard</h3>
{hard}
<h3>Be honest about these points</h3>
<ul>
<li><b>The swarms are simulated.</b> The logins around them are real. We have no log of a real agent attack.</li>
<li>We added this rule <b>after</b> we had seen the final results of the path rule. We designed it on days 3 to 7 only, wrote it down, and then ran days 8 to 29 once.</li>
<li>It got weaker with time: {pc(week[0]['rate']['mean']) if week else PENDING} found in the first test week, {pc(week[-1]['rate']['mean']) if week else PENDING} in the last. One noisy hour raises the record for a whole week.</li>
<li>It does not find the real LANL red team. That intruder worked from one machine, so it was not a swarm.</li>
</ul>
{h2("If the panel asks")}
{say("“What about swarms of AI agents?” (30 seconds)", f"<p>“A swarm splits the attack. Each agent logs in once or twice with its own stolen account, so there is no path to follow. So we also watch the whole network. We count unusual logins that come at the same time from different machines and accounts. If there are more than in any similar hour of the last week, we raise an alarm. With 12 or 24 agents our path rule found {pc(many.get('path20', {}).get('mean'))} of the simulated attacks, and the swarm watch found {pc(many.get('trail', {}).get('mean'))}. Then the analyst can lock the accounts and ask for a second factor. At once, this prevents {pc(pv.get('lock+check|0'))} of the logins. After 15 minutes, only {pc(pv.get('lock+check|900'))}.”</p>")}
{say("“Did you build an attack tool?”", "<p>“No. We only write made-up login records into a copy of the log. No program attacks anything.”</p>")}
""")


# ================================================================ CHAPTER 9
def ch9():
    f = Fig(560, 142, "Average precision of our earlier model (1.0 is perfect). Bars show the lowest and highest measured value.")
    f.line(170, 6, 170, 138, SOFT)
    for y, t, lo, hi in ((14, "Hand-picked sample", .73, .75), (82, "Every login put back", .016, .069)):
        f.text(160, y + 24, t, 12, INK, "end", 600)
        for k, v in enumerate((lo, hi)):
            f.rect(170, y + k * 21, max(v * 440, 2), 17, HOST if k else "#9dc8f7", "none", 3, 0).text(170 + v * 440 + 8, y + 13 + k * 21, f"{v:g}", 11.5, INK, "start", 600)
    return chapter("Why the old version failed", f"""
<p>Examiners may ask what changed. Do not hide it. You found the problem yourselves.</p>
{f.svg()}
<p>With every login put back, the old model also raised <b>182,032 to 235,938 alerts</b>.</p>
{h2("The exam was too easy")}
{example("<p>A test has 100 questions and 20 of them are attacks. A model that is wrong on 1 in 100 normal questions makes about 1 mistake. Now take 1,000,000 normal questions and the same 20 attacks. The same model makes 10,000 mistakes.</p>")}
<p>The old model was trained on a sample with far too many attacks. Its alert cutoff was chosen on that sample. So it expected attacks everywhere.</p>
{h2("What we changed")}
{table(["Old version", "TRAIL", "Why it helps"], [
["Sample rich in attacks", "Normal life before the first attack, no attack labels", "It learns habits, not old attacks"],
["Cutoff from the sample", "Alarm line B = N ÷ k from the alert budget", "Fits the real traffic"],
["Memory for hosts only", "Memory for hosts and for accounts", "Follows stolen accounts"],
["Path built from alerts only", "Evidence from all hops is added before any alarm", "One weak hop is not fatal"],
["Measured on a sample of one dataset", "Measured on every login, and on three public datasets", "Numbers match real life"]])}
{say("Say it aloud", "<p>“Our earlier model scored about 0.75 on a selected sample. When we put back every login, it fell to between 0.016 and 0.069. The sample was the problem. So we changed the training, the alarm rule and the test. TRAIL is the result.”</p>")}
""")


# ================================================================ CHAPTER 10
def net2():
    f = Fig(660, 74, "The planted break-in in the sample file. Red = logins with account U07.")
    for i, n in enumerate(("PC-22", "PC-03", "PC-18", "HR-DB", "DC-01", "BACKUP")):
        f.rect(6 + i * 112, 20, 84, 34, "#fdeee9", BAD).text(48 + i * 112, 42, n, 12, INK, weight=600)
        if i < 5:
            f.arrow(92 + i * 112, 37, 116 + i * 112, 37, BAD, 2.2)
    return f.svg()


def screen(name, cap, w=100):
    """A real screenshot, made smaller for the PDF."""
    import base64, io
    from PIL import Image
    p = os.path.join(ROOT, "screenshots", name + ".png")
    if not os.path.exists(p):
        return f'<p class="pending">PENDING: screenshot {name}</p>'
    im = Image.open(p).convert("RGB"); im = im.resize((1500, round(1500 * im.height / im.width)), Image.LANCZOS); b = io.BytesIO(); im.save(b, "JPEG", quality=86); Fig.k += 1
    return f'<figure><img src="data:image/jpeg;base64,{base64.b64encode(b.getvalue()).decode()}" style="width:{w}%;border:.8pt solid #c9d0d9;border-radius:3pt"><figcaption>Figure {Fig.k}. {cap}</figcaption></figure>'


def ch10():
    return chapter("The prototype: run it and explain it", f"""
<p class="lead">The prototype is called the <b>TRAIL Console</b>. You give it login records. It learns what is normal, finds chains of odd logins, and shows the path of a possible intruder. It runs on your own computer and needs no internet.</p>
{h2("Start it")}
<p>Open the <code>prototype</code> folder and double-click <b>Start-Prototype.cmd</b>. TRAIL opens in its own window after a few seconds. Keep the black window open. Close it to stop.</p>
{table(["Problem", "What to do"], [
["The TRAIL window does not open", "Wait 30 seconds. Then open <code>http://127.0.0.1:8070</code> in Edge or Chrome."],
["“TRAIL is not installed yet”", "This is a new computer. Run <b>Install.cmd</b> once. It needs Python 3.10 or newer, and the internet for this one time."],
["A red line says TRAIL is not answering", "The black window was closed. Start TRAIL again."],
["“TRAIL is already running”", "Another black window is still open. Close it, then start again."]])}
{care("<p>Practise twice on the laptop you will present with. Plug in the charger. Keep the <code>screenshots</code> folder open as a backup.</p>", "Before the review")}

{h2("How to explain the prototype")}
<p>Explain it in three layers. Start with the short one. Go deeper only if they ask.</p>
{box("say", "In 20 seconds", "<p>“TRAIL is like a guard who watches every login in a company. One odd login is not an alarm. But if odd logins connect, machine after machine, TRAIL joins them into one path and shows it to a person, with the reason for every step.”</p>")}
{box("say", "In one minute", "<p>“The input is the login log that every company already has. TRAIL first learns the habits: who uses which machine, and which machine talks to which. Then it checks each new login and gives it a surprise value. The surprise travels with the login to the next machine. When the total crosses a line, a case opens. The analyst sees the path, the reasons and the next steps, and decides. The analyst also sets how many alerts a day they can handle, and that sets the line. A second rule watches for many odd logins at the same time, because a swarm of AI agents leaves no path.”</p>")}
{box("key", "If they ask what happens inside", "<p>Log file → reader (one simple form) → graph (machines are dots, logins are arrows) → memory of the TGN → three surprise values → fair probability → evidence that moves along the path → case with reasons. Chapter 4 explains every part. The page only draws. All scores come from the Python engine.</p>")}

<h2>Screen by screen</h2>
<h3>1. Overview: what needs attention now</h3>
{screen("caught", "The Overview page after a practice attack was caught.")}
{table(["Part", "What it is", "What to say"], [
["Headline", "How many cases wait for a person", "“An analyst needs one answer first: is there something to do?”"],
["Live map", "Grey dots are normal machines. Teal is unusual. Red is part of a case.", "“Each dot is a computer. Each arrow is a login, just now.”"],
["Bars below the map", "Logins over time. Red marks are alerts.", "“This is the day. The line shows how far we are.”"],
["Needs review", "Open cases. 9× means nine times the alert line.", "“The number says how far above the line the evidence is.”"],
["Swarm watch", "Two small bars. The black mark is the record of similar hours.", "“If a bar passes the mark, more odd logins came together than in any similar hour of the last week.”"],
["Strangest machines", "Machines with the oddest single login, even without a case", "“Alarms can miss things. So a person also checks this short list every day.”"]])}
<h3>2. Case: the proof</h3>
{screen("case", "One case. The path is on top, the evidence below it. On the right: how to stop it, and your decision.")}
<p><b>This is the most important screen. Spend most of your time here.</b></p>
{table(["Part", "What to say"], [
["The trail", "“Follow the numbers. The intruder started here and moved from machine to machine.”"],
["How suspicion grew", "“Look at the first bars. Alone, each one is far below the line. Evidence is carried from step to step, and then it crosses the line. This is our main idea in one picture.” The height uses a log scale: equal steps up mean equal multiplication."],
["Every step", "“For each login we say what was unusual. The sentence comes from counts the system has stored. No chatbot wrote it.”"],
["Stop this attack", "“TRAIL lists what to switch off: lock the account, ask for a second factor, disconnect machines. Next to each one it says how many ordinary logins it would hit.”"],
["Your decision", "“The system does not block anyone by itself. A person decides: confirmed attack or false alarm. Decisions are saved for imported networks.”"],
["What to do next", "“Ask the owner, disconnect the machines, reset the password.”"],
["Was this expected?", "“If this is a backup account doing its job, mark it once. Its logins from that machine stop raising suspicion.”"],
["Report", "“One click makes a page the analyst can print or send.”"]])}
<h3>3. Simulate an attack: the practice button</h3>
{screen("swarm-dialog", "Choose one intruder or a swarm of AI agents. Here: 24 agents, each with its own stolen account.", 88)}
<p>Say: “We act as the intruder. The attack is made up, but the logins around it are real. We do not tell the detector.” A company can use the same button as a fire drill on its own log. Nothing touches the real network.</p>
<p>When a drill is caught, the replay <b>stops by itself</b> and asks you: stop the attack, or let it go on?</p>
<h3>4. A swarm case, and how to stop it</h3>
{screen("swarm-case", "A swarm case. There is no path. The picture shows why the alarm came: more unusual logins at once than in any similar hour.")}
{table(["Part", "What to say"], [
["The bars", "“Each bar is one hour of the last week. The red bar is now. It is higher than all similar hours, the dark ones. That is the alarm.”"],
["Who took part", "“Each arrow is one login. They do not touch each other. They only came at the same time.”"],
["Stop this swarm", "“We lock the accounts that we saw. And for two hours, every unusual login needs a second factor, for example a code on the phone. That also stops agents that we have not seen yet.”"],
["Script", "“In a real Windows network, the administrator reads this script and runs it. It changes nothing until they remove the word <code>-WhatIf</code>.”"]])}
{screen("swarm-stopped", "After “Stop the swarm”. In this drill 10 logins got through, 22 were refused, and 16 were never tried.", 88)}
<p>“Never tried” means: the agent was already locked out, so it gave up. Below it you see the <b>price for everybody else</b>: ordinary logins that failed because an account was locked. Your numbers will be different each time, because every swarm is random.</p>
<p><b>One intruder</b> can be stopped in the same way. Often only one or two of the 7 steps are prevented, because the alarm comes at step 5 or 6. That is normal. Say: “That is why time matters.” The swarm shows the effect better.</p>
<h3>5. Data sources: use your own network</h3>
{screen("import", "A log of another network was imported. TRAIL says what it used and what it skipped.", 88)}
<p>Say: “Drop a log file here. TRAIL learns what is normal from the first 60% and checks the rest. The weights of the model do not change, so this is our test for an unseen network.”</p>
{table(["It reads", "Examples"], [["Windows Security log", ".evtx, XML or CSV, login events 4624 and 4625"], ["Log tools", "CSV or JSON from Splunk, Elastic, Winlogbeat, Sentinel"], ["Linux", "auth.log or secure (SSH logins)"], ["Network sensors", "Zeek kerberos, ntlm, rdp and ssh logs"], ["Anything else", "A CSV with time, user, source and destination"]])}
<h3>6. The other pages</h3>
{table(["Page", "In one sentence"], [["Cases", "All cases in a table, with a filter, a search and an export."], ["Machines", "Every machine, strangest first. Click one to see its habits."], ["Model results", "The measured results of our experiments, next to other methods."], ["How it works", "The six modules and the swarm watch in plain words. Useful when they ask about theory."], ["Settings", "Alerts per day, expected activity, machine names and alert messages."]])}

<h3>Small differences between the demo and the experiments</h3>
<p>The demo compares surprises with a reference list saved with each network. For an imported log, this list comes from the first 60%. The experiments refresh that list every hour. The model, the formulas and the evidence code are the same files.</p>

<h2 class="newpage">The 7 minute demo script</h2>
{table(["Time", "Do this", "Say this"], [
["0:00", "Open TRAIL. Network: “Quiet day: launch your own attack”. Press <b>Play</b>.", "“These are real logins from the LANL dataset. Nothing is scored in advance. The model works while we watch.”"],
["0:30", "Point at the map, then at the bars.", "“Each dot is a computer. Each arrow is a login. Many logins are a little odd. Most are harmless. So we do not alert on each one.”"],
["1:00", "Click <b>Simulate an attack</b>. Keep “One intruder” and the settings. Click <b>Start the attack</b>.", "“Now we are the intruder. We cross seven machines, and on every machine we steal a new account. The detector is not told.”"],
["1:15", "Wait about 20 seconds. The replay stops: “Attack caught after … steps”. Click <b>Stop the attack</b>. The case opens.", "“The red row is the truth: it shows where the intruder is. Now TRAIL has joined the steps into one case. It stops here, so that a person can decide.”"],
["1:45", "Point at the trail, then at the bars under it. Scroll to “Every step”. Read one reason. Scroll back up.", "“No single step crossed the line. Together they did. And it tells us why, for every step.”"],
["2:30", "On the right, click <b>Stop the attack</b>. Then click <b>Confirmed attack</b>.", "“We lock the stolen accounts and ask for a second factor. Here is how many steps that prevents. A person decides, not the program.”"],
["3:00", "Click <b>Simulate an attack</b>, then <b>Swarm of AI agents</b>. Keep the settings. Click <b>Start the swarm</b>.", "“In July 2026, AI agents broke into Hugging Face. So now 24 agents attack. Each one has its own stolen account. There is no path to follow.”"],
["3:15", "Wait 5 to 10 seconds. “Swarm caught after … of 48 logins”. Click <b>Stop the swarm</b>.", "“Each small circle is one agent. TRAIL saw too many unusual logins at the same time.”"],
["3:35", "Point at the red bar, then at “Who took part”.", "“Each bar is one hour of the last week. Now is higher than every similar hour. The logins do not touch each other, so a path rule cannot see this.”"],
["4:00", "On the right, click <b>Stop the swarm</b>. Wait about 15 seconds.", "“We lock the accounts and ask for a second factor on unusual logins. Here is how many logins we prevented, and what it cost ordinary users.”"],
["4:40", "Go to <b>Data sources</b>. Click “PicoDomain, a real test network”. Then “See what TRAIL found”. Point at HR-WIN7-2.", "“This network is new for the model. Real attackers broke into it. It is small, so no alarm fires. But this machine is among the strangest, and the attackers' own diary lists its login, within the same minute.”"],
["5:30", "Network: “Real red-team day”. Speed “20 min per second”. Press Play, wait 8 seconds, press Pause. Tick <b>Show answer key</b>.", "“This is a real attack day at LANL. The attacker, C17693, is third out of about 11,000 machines. Our alarm did not fire on it, and a second model we trained missed it. So we do not call this solved.”"],
["6:20", "Open <b>Model results</b>. Scroll to “Agent swarms”.", "“One demo is not proof. These are the measured results on the full datasets.”"]])}
{box("key", "If you have only 3 minutes", "<p>Do the rows 0:00, 1:00, 1:15, 1:45 and then 3:00 to 4:00. Skip the rest.</p>")}
{box("care", "Be exact about PicoDomain", "<p>Six machines, 1,114 usable logins, three days in July 2019. The first 60% is used for learning, and the attack had already started then. At 20 alerts a day no case opens. An earlier version of the program did open a case, so this small example depends on fine settings. With four different memory settings, HR-WIN7-2 and RND-WIN10-2 always stayed among the three strangest of the six machines. The diary says this one attempt failed; others worked. Call it a demonstration, not a result.</p>")}
<h3>A second file to try: the made-up office</h3>
<p>On the Data sources page, click “Made-up office”. It has 38 machines, 30 accounts and two working days. Near the end, account U07's password is used from PC-22. U07 normally works on PC-07.</p>
{net2()}
<p>TRAIL opens exactly one case, about 13 times the line. It lists 4 of the 5 break-in steps and one harmless login by U03. It misses the step PC-18 → HR-DB. Say this if they count.</p>
<h3>How often does the practice attack work?</h3>
<p>We started attacks on the quiet day at many different times, with 20 alerts a day. This tells you what is safe to show. It is a demo check, not a research result.</p>
{table(["One intruder", "Caught"], [["Credential switch, 7 steps, 2 minutes apart (the default)", "24 of 24"], ["Admin theft, 7 steps, 2 minutes apart", "12 of 12"], ["Pass the hash, 7 steps, 2 minutes apart", "12 of 12"], ["Fan out, 5 steps, 2 minutes apart", "12 of 12"], ["Pass the hash, 5 steps, 2 minutes apart", "11 of 12"], ["Admin theft, 4 steps, 10 minutes apart", "8 of 12"], ["Mimic, 7 steps, 2 minutes apart", "<b>2 of 12</b>"]])}
{table(["Swarm of agents, all within 10 minutes", "Caught"], [["24 agents with an account each, 2 logins each (the default)", "30 of 30"], ["12 agents with an account each, 2 logins each", "10 of 10"], ["24 agents with one shared account, 2 logins each", "10 of 10"], ["24 agents that copy normal logins, 1 login each", "<b>0 of 8</b>"]])}
<p>So slow attacks are sometimes missed, and copies of normal behaviour almost always. If the panel asks for one, launch it and say so before you start.</p>
<h3>If the attack is not caught</h3>
<p>Stay calm. This can happen, and it is honest. Say: “This one stayed under the line. Watch what happens when we allow more alerts.” Go to Settings and move the slider up. TRAIL draws the line again, but the scores do not change. Then try “Fan out”, or start the swarm.</p>

{h2("Using it in a real network")}
<ol>
<li>Save the Windows Security log of a server as .evtx (Event Viewer → Security → Save All Events As). A domain controller is best, because it sees most logins. Take a week or more.</li>
<li>Import it on the Data sources page. Read how many records were used and skipped.</li>
<li>Open the cases. Mark harmless routine work as expected.</li>
<li>To keep watching, click <b>Watch</b> and start the collector with the command on that page. It needs PowerShell as administrator. It sends new logins every 15 seconds.</li>
</ol>
{table(["Works today (tested)", "Not ready yet"], [
["Reads the formats above and says what it skipped", "Not tried in a real company. The Windows readers were tested with sample records, not with a real Security log."],
["500,000 logins imported in about 30 seconds on our laptop (GPU)", "One user, one computer. No logins or roles for a team."],
["Live logins give the same scores as an import of the same log", "It never blocks anything in a real network by itself. It writes a script that an administrator can read and run."],
["Notes, decisions and expected activity survive a restart", "Alarms miss short, slow or normal-looking attacks, and most of the real LANL attack. The swarm watch needs 24 hours of logins before it starts."],
["Only this computer can open it. The collector needs a secret token.", "After large changes in the network, import a fresh log so it learns again."]])}
{h2("What they may ask about the prototype")}
{table(["Question", "Answer"], [
["Is this live or recorded?", "“The demo days are recorded real logins, scored live. With the collector, new logins are scored as they arrive.”"],
["Did you plant the answer?", "“No. Choose the kind of attack and the first machine yourself. Every attack gets new machines.”"],
["Why does a person decide?", "“An odd login can be honest work, for example a new employee. A wrong block could stop a hospital or a bank.”"],
["Does it really stop the attack?", "“In the drill, the button plays out what would have happened. In a real network, TRAIL prepares the script and an administrator runs it.”"],
["Where does the data go?", "“Nowhere. Everything stays on this computer. Only if you add a webhook does a short alert message leave.”"],
["What did you use?", "“Python and PyTorch for the model, FastAPI for the server, plain HTML and JavaScript for the screen.”"],
["What is different from Splunk or Defender?", "“Those tools often check rules or single events. We join small oddities along the path of an intruder, and the line comes from the alert budget. We have not compared with those products.”"]])}
""")


# ================================================================ CHAPTER 11
def ch11():
    f = Fig(680, 236, "How the files connect. Blue = used for every login. Grey = used for experiments only.")
    G, GS = "#f4f5f7", "#9aa4b1"
    f.box(8, 20, 104, 40, "datasets.py", "load logs").box(8, 92, 104, 40, "inject.py", "plant attacks", G, GS).box(140, 20, 104, 40, "stream.py", "events + counts").box(272, 20, 104, 40, "tgn.py", "the network").box(404, 20, 112, 40, "calibrate.py", "p-values").box(544, 20, 124, 40, "evidence.py", "e-values, alarms")
    f.box(272, 92, 104, 40, "train.py", "fit and score", G, GS).box(404, 92, 112, 40, "baselines.py", "other methods", G, GS).box(544, 92, 124, 40, "metrics.py", "AP, AUC, recall", G, GS)
    f.box(140, 168, 236, 40, "exp_lanl.py, exp_netflow.py", "run the experiments", G, GS).box(452, 172, 216, 40, "prototype: engine.py, server.py", "the live console", "#fdeee9", BAD)
    for a in ((114, 40, 138, 40), (246, 40, 270, 40), (378, 40, 402, 40), (518, 40, 542, 40)):
        f.arrow(*a, SOFT)
    f.arrow(114, 104, 150, 62, SOFT).arrow(324, 90, 324, 62, SOFT).arrow(324, 134, 290, 166, SOFT).arrow(460, 134, 380, 172, SOFT).arrow(560, 134, 378, 182, SOFT).arrow(530, 62, 530, 170, SOFT)
    return chapter("Code map: which file does what", f"""
<p>All paths are inside <code>Review1_Jan2027</code>. You do not need to know every line. You should be able to open the right file when an examiner asks “show me where”.</p>
{f.svg()}
{table(["File (code/trail)", "What it does", "Show this if asked"], [
["stream.py", "Holds events in time order. Counts exactly how often each pair has met. Keeps same-second events together.", "<code>PairTable</code>, <code>batches</code>"],
["tgn.py", "The neural network: GRU memories, attention, three surprise heads", "<code>forward</code> (score), <code>observe</code> (update memory)"],
["train.py", "Makes the fake logins, computes the loss, trains, then scores the stream in order", "<code>negatives</code>, <code>nce</code>, <code>fit</code>, <code>score</code>"],
["calibrate.py", "Turns surprise into a p-value with the last 3 days; repeats count less", "<code>rolling_p</code>, <code>RepeatDiscount</code>"],
["evidence.py", "p to e, evidence flow, alarms, walking back along the path", "<code>p_to_e</code>, <code>_flow</code>, <code>trace</code>"],
["cases.py", "Joins alarms into cases and keeps following an open case", "<code>CaseBook</code>"],
["swarm.py", "The swarm watch: one p-value per login, two counters, the record rule", "<code>fisher</code>, <code>SwarmWatch</code>"],
["swarm_sim.py", "Writes the login records of simulated swarms. It attacks nothing.", "the list of settings at the top"],
["inject.py", "The six attack strategies and planting them in real traffic", "<code>STRATEGIES</code>, <code>plan_attack</code>"],
["datasets.py", "Loads LANL and the two flow datasets into the same form", "<code>lanl</code>, <code>netflow</code>"],
["baselines.py", "Simple rules, Isolation Forest, XGBoost, a graph model without time", "<code>rarity</code>, <code>xgboost_supervised</code>"],
["metrics.py", "AP, AUC, precision, recall, F1", "<code>average_precision</code>"],
["exp_lanl.py", "LANL experiment: time split, groups, budget test", "<code>FIT, VAL, START</code>, <code>cases</code>"],
["exp_netflow.py", "Unseen attack families, known-route change", "<code>relabel</code>, <code>run</code>"],
["exp_swarm.py", "Swarm experiment: plant, judge alone, stop, count the cost", "the frozen rule is in PLAN.md"]])}
{table(["Other place", "What is there"], [
["code/tests", "34 automatic tests. They check the alarm bounds, no look into the future, the swarm watch, and the metrics."],
["prototype/engine.py", "Live scoring, cases and the sentences that explain each step"],
["prototype/swarms.py", "Swarm watch on the live stream, drills, measures to stop an attack, the script"],
["prototype/sources.py", "Reads Windows, Linux, Zeek, LANL, CSV and JSON logs into one simple form"],
["prototype/network.py", "Learns “normal” from an imported log and keeps networks, notes and live logins"],
["prototype/collector", "Small PowerShell script that sends new Windows logins to TRAIL"],
["prototype/server.py", "Web server for the console (FastAPI)"],
["prototype/static", "The web page"],
["results", "Measured numbers. Every document reads from here."],
["research", "Related papers and possible conferences"]])}
<h3>The heart of the code in five lines</h3>
<pre>z = model.surprise(...)                      # 1. how surprising, three views
p = rolling_p(z, t, group, window=3*DAY)     # 2. how rare, compared with the past
e = p_to_e(p)                                # 3. evidence numbers
e_all, e_cond = e.mean(1), e[:, 1:].mean(1)  # 4. all views / without source view
A, alarm, parent = evidence_flow(...)        # 5. let evidence travel, compare with B</pre>
<p class="small">Simplified: in the real code line 2 runs once for each view.</p>
{h2("Run the tests")}
<pre>cd C:\\Users\\nitro\\OneDrive\\Desktop\\MajorProject\\Review1_Jan2027\\code
C:\\Users\\nitro\\mp-env\\Scripts\\python.exe -m pytest tests -q</pre>
""")


# ================================================================ CHAPTER 12
QA = [
("The idea", [
("What problem do you solve?", "An intruder moves from computer to computer with stolen accounts. Each login looks normal. We detect the connected path, not the single login."),
("What is lateral movement?", "Moving sideways inside a network after the first break-in, to reach more valuable machines."),
("What do the words in your title mean?", "Temporal: time matters. Graph: computers and logins form a network. Neural network: a model that learns habits. Multi-stage: several hops. Unseen attacks: attacks the model was never shown."),
("What is the input and what is the output?", "Input: a log of logins or flows with time, source, destination, type and, for logins, account. Output: a small number of cases. Each case shows a path in time order with a reason for each step."),
("Who would use it?", "A security analyst. They set how many alerts per day they can check, and read the cases."),
]),
("Novelty and related work", [
("Is it novel?", "Partly. To the best of our knowledge, moving e-values along a temporal login graph between hosts and credentials, with the alarm line set directly from an alert budget, is new. The TGN, conformal p-values, e-values, alert budgets and login paths are all earlier work, and we cite them."),
("Which work is closest?", "For the network model: Jbeil (Khoury, 2024), which also uses a temporal graph network for lateral movement. For the mathematics: Rovatsos (2020), who moves Shiryaev-Roberts statistics along network edges, and e-detectors (Shin, 2024). For login paths and an alert budget: Hopper (Ho, 2021)."),
("How is TRAIL different from Jbeil?", "Jbeil scores links between machines. We add account memory, three separate views, calibrated p-values, evidence that travels over several hops, and an alarm line from a budget. Our main test is on real red-team labels over the full stream."),
("Why should we trust you that nobody did this before?", "We cannot prove that. We searched papers and wrote down what we checked. That is why we say “to the best of our knowledge” and never “the first”."),
("Is the paper published?", "No. The manuscript is prepared in IEEE conference format. It is not yet submitted. Our target is IEEE CSR 2027, with the deadline on 9 March 2027. The backup is IEEE LCN 2027. We will submit after our guide approves."),
]),
("The model", [
("Why a graph?", "An attack is a path. In a table, the three hops are three separate rows. In a graph, hop 2 starts where hop 1 ended, so we can see the connection."),
("Why a temporal graph and not one fixed graph?", "Order matters. A path is possible only if the logins happen in the right order. Habits also change with time. A fixed picture loses both."),
("Why not just XGBoost?", "XGB"),
("Why not a simple rule: alert on every new pair?", "New pairs happen all the time in a big network, so there are too many alerts. We include this rule as a baseline. In the known-route test the attack uses old pairs, so the rule has little to work with."),
("What does the GRU do?", "It updates the memory of a host or account after each login. Its gates decide how much old information to keep and how much new information to write."),
("What does attention do here?", "For each login it looks at the 10 most recent logins of the source host and of the account, gives each a weight, and takes the weighted average."),
("How do you train without labels?", "The model sees real logins and copies where we changed the source or destination. It learns to give the real one a higher score. For the login type it learns to predict the real type."),
("What if a new computer joins the network?", "It works at once. Each host gets a fixed random code, not a learned identity. The model knows it has not seen this host before. A new host is a little surprising at first, but one surprise is not enough for an alarm on a large network."),
("How big is the model?", "176,091 parameters for login data and 202,785 for flow data. This is small. It fits on one ordinary graphics card."),
]),
("Calibration, evidence and the theorem", [
("What is a p-value in your system?", "The share of earlier, similar scores that are at least as high as this one. Small means rare. The formula is (1 + count) ÷ (1 + n)."),
("What is an e-value and why do you need it?", "An evidence number whose average is at most 1 for harmless events. Unlike p-values, e-values can be averaged, multiplied step by step and passed along without breaking the false-alarm limit."),
("Write the evidence formula.", "A = (1 + W<sub>u</sub>) × e<sub>all</sub> + W<sub>s</sub> × e<sub>cond</sub>. W<sub>u</sub> is the evidence of the account. W<sub>s</sub> is the evidence of the source host. If A ≥ B, we raise an alarm and throw A away."),
("What does the theorem assume?", "That for harmless events, the average of e<sub>all</sub> is at most 1 given the past and the account, and the average of e<sub>cond</sub> is at most 1 given the past, the source and the account. In simple words: our p-values must be fair for each account and source."),
("Is this assumption true on real traffic?", "Not exactly. Habits change, logins come in bursts, and the model itself learns from the stream. So we compare the requested number of alarms with the real number, and report both."),
("Why do you throw evidence away at an alarm?", "If we kept it, the same evidence would raise alarm after alarm. The proof needs each alarm to cost at least B."),
("Why is the source view left out of e<sub>cond</sub>?", "If we already know the source, asking whether the source is unusual is not a fair bet any more. Quiet servers would collect false evidence. We show this in a simulation and in a test."),
("How do you choose the threshold?", "B = N ÷ k. N is events per day and k is the alert budget. For example 2,000 events and 10 alerts give B = 200. No attack labels are used."),
]),
("Data and testing", [
("Why three datasets?", "Each answers a different question. LANL: does it work on a real, complete log? The two flow datasets: does it notice attack families it never saw? Our planted attacks in LANL: can it rebuild the path?"),
("Why does LANL have only one attacker host?", "The data comes from one red-team exercise. The team worked almost only from one machine, C17693: 683 of the 715 listed keys start there. It is a limit of the dataset. So we do not use LANL to claim anything about many kinds of attack."),
("Why is accuracy not reported?", f"Only about {BASE*1e6:.1f} in a million logins are attacks. A system that always says “normal” would have more than 99.999% accuracy and catch nothing."),
("How do you avoid data leakage?", "We split by time. We score an event before the model learns from it. Calibration uses only earlier scores. A test changes all future events and checks that past scores do not change."),
("Did you use attack labels anywhere?", "Not for fitting or calibration on LANL. We used days 2 to 7 as practice days: to improve the design, and to pick the evidence settings by a rule written down before the run. The final days are only for measuring. For the flow datasets we removed attack flows from the fitting period, so we assume clean training data."),
("What is the known-route condition? Did you change the dataset?", "Yes, and we say so. In the raw flow files attackers use addresses never seen before, which is too easy. We move attack flows onto machine pairs that already talk. Only addresses change. Sizes, services and times stay. We also report the raw version. On UNSW simple new-pair methods look very strong there. On CICIDS2018 they fail, and so does TRAIL; plain TGN is better on both."),
("Your AP on LANL looks very small. Is the model bad?", f"AP must be compared with the base rate, about {BASE:.7f}. A random model would get that. Also, many older papers report higher values on sampled data, which is an easier test. Then give the measured number from chapter 9."),
]),
("Limits and hard questions", [
("What if the attacker behaves normally?", "Then we may miss it. If the intruder uses the usual account, on the usual machine, to the usual place, in the usual way, there is no surprise to add up. Our “mimic” strategy tests this hard case."),
("What if the attacker waits a long time between hops?", "Evidence fades. It halves every 6 or 24 hours, depending on the setting chosen on days 2 to 7. A short wait loses little. A wait of several days loses almost all of it. Our “low and slow” strategy waits 1 to 4 hours per hop."),
("Can the attacker teach the model that bad behaviour is normal?", "In part, yes. This is called poisoning. The model updates its memory after every login. We also assume that the first hours are clean. If an intruder is already active then, their habits may look normal."),
("Did the old version fail?", "Yes. It scored 0.73 to 0.75 AP on a selected sample and 0.016 to 0.069 on all logins. The sample had too many attacks. We changed the training, the alarm rule and the test."),
("Is it ready for a real company?", "It is a working first version, not a finished product. It reads real Windows, Linux and Zeek logs, watches new logins, saves decisions and writes reports. But no company has used it yet. Before that it needs a trial in a real network, user accounts for a team, and a better alarm for attackers who stay on one machine."),
("What will you do next?", "Catch an attacker who works from one machine, which our alarms mostly miss on LANL, and improve the results on CICIDS2018. Then collect feedback from this review, complete the paper, get our guide's approval, and submit it. After that: more networks, and better calibration when habits change."),
]),
("The base paper", [
("What is your base paper?", "“Practical Cyber Attack Detection With Continuous Temporal Graph in Dynamic Network System” by Duan and others, IEEE Transactions on Information Forensics and Security, volume 19, pages 4851–4864, 2024. It is paper 17 in our literature review. It treats network events as a graph that changes in continuous time and keeps a memory. We take that direction. The model design we build on is TGN (Rossi and others, 2020)."),
("What is the gap in the base paper, and what do you add?", "It classifies network flows and learns from labelled attacks. It does not work on logins, join steps into an attack path, or test attack families left out of training. We learn only normal behaviour, work on real logins, move evidence from step to step, set the alarm line from the analyst's budget, and test unseen families."),
("Is your result better than the base paper's?", "We cannot say that, because the tests are different. They train with attack labels and report F1. We use no attack labels, test on families never seen, and report average precision on the full stream. We did not run their model. Comparing the two numbers directly would be unfair."),
]),
("Agent swarms", [
("What is an agent swarm, and why can your first rule not see it?", "Many AI agents with one goal. They split the attack, so each agent logs in only once or twice with its own stolen account. Our first rule needs logins that are connected. Here nothing is connected, so there is no trail."),
("How does the swarm watch decide?", "It counts unusual logins from different machines and accounts within 30 minutes. It compares the count with the 72 hours of the last week that had about the same traffic. If it is higher than in all of them, it raises an alarm. Chance allows at most 48 ÷ 73 = 0.66 false alarms a day. A second counter looks for one account on many machines."),
("Did you test it on a real attack by AI agents?", "No. There is no public login log of one. We added the login records of 810 simulated swarms to real LANL traffic and say so in the paper. Testing on a recorded agent attack is future work."),
("How do you stop a swarm, and does that hurt normal users?", "SWARM"),
]),
]
NQ = sum(len(q) for _, q in QA)
assert NQ == 47, NQ


def swarm_viva():
    """Answer on stopping a swarm, with the measured numbers."""
    g, c = dig("swarm", "groups", "no_path", "prevented"), dig("swarm", "cost")
    if not g or not c:
        return PENDING
    return (f"The console can lock the accounts and ask for a second factor on unusual logins. If this happens at once, {100*g['lock+check|0']:.0f}% of a caught swarm's logins are prevented. After 15 minutes it is only {100*g['lock+check|900']:.0f}%. "
            f"In the typical case the second factor asks about {c['checked']['median']:.0f} ordinary login in the next hour, and locking blocks {c['locked']['median']:.0f}. A person decides. The console never blocks anything in a real network by itself.")


def ch12():
    o, n = ["<p>Answer in this order: <b>short answer first</b>, then one example, then stop. If you do not know, say: “I am not sure. I will check and tell you.” Never invent a number.</p>"], 0
    for t, qs in QA:
        o.append(h2(t))
        for q, a in qs:
            n += 1; a = xgb_viva() if a == "XGB" else swarm_viva() if a == "SWARM" else a
            o.append(f'<div class="qa"><p class="q"><span>{n}</span><b>{q}</b></p><p class="a">{a}</p></div>')
    return chapter("47 viva questions with short answers", "".join(o))


# ================================================================ CHAPTER 13
def ch13():
    return chapter("Who presents what", f"""
<p>This split and the times are suggestions. Follow the time the panel gives you. Everyone must be able to say the 30-second version and do the hop arithmetic from chapter 4.</p>
{table(["Person", "Part to present", "Slides", "Chapters", "Questions"], [
["Ch. Pranava Sri<br><span class='small'>23071A66E3</span>", "Problem, story of the intruder, objectives, why the old version failed, datasets", "1–3, 13", "1, 2, 5, 7, 11", "1–5, 29–35, 39"],
["M. Bala Rohith<br><span class='small'>23071A66H8</span>", "System design diagrams, modules 1 to 3: graph, memory, surprise heads", "4–11", "3, 4, 5, 13", "11–19"],
["Supriyo&nbsp;Senapati<br><span class='small'>23071A66K2</span>", "Modules 4 and 5: p-values, both alarm rules, the guarantee. Novelty, publication status", "12, 19, 20, 23", "4, 5, 6, 10", "6–10, 20–27, 41–45"],
["E. Deepak<br><span class='small'>24075A6618</span>", "Modules 6 and 7, live demo with the swarm, results, work status, future plan, conclusion", "12, 14–18, 21, 22, 24", "5, 8, 9, 10, 12", "28, 31, 36–40, 46–47"]])}
{h2("Order on the day")}
{table(["Who", "Time", "Handover sentence"], [
["Pranava&nbsp;Sri", "2 min", "“So the problem is the path. Bala Rohith will show how we model it.”"],
["Bala&nbsp;Rohith", "3 min", "“Now every login has three surprise scores. Supriyo will show how they become one alarm.”"],
["Supriyo", "3 min", "“That is the theory. Deepak will show it running.”"],
["Deepak", "7 min", "“Here is what works, what does not, and what we do next.”"]])}
<p>This is 15 minutes, so use the 3 minute demo from chapter 12. The 7 minute demo needs more time. Slides 25 to 27 are hidden. Open them only if somebody asks.</p>
{h2("Tonight's checklist")}
<ul class="check"><li>Each person says their part aloud twice, and works out A for hop 2 on paper.</li><li>Run the demo twice from a closed laptop. Save screenshots as a backup.</li><li>Copy the slides and this PDF to a USB drive.</li><li>Get the project logbook ready and signed by the guide.</li><li>Learn the numbers on the cheat sheet, and the honest points at the end of chapter 10.</li></ul>
{h2("Sentences never to say")}
{table(["Do not say", "Say instead"], [
["“Our paper is submitted”", "“The manuscript is prepared. It is not yet submitted.”"],
["“It guarantees detection”", "“Under an assumption, the average number of false alarms stays within the budget.”"],
["“We are the first”", "“To the best of our knowledge…”"], ["“It finds zero-day attacks”", "“It was tested on attack families not seen in training.”"]])}
""")


# ================================================================ CHAPTER 14
GLOSS = [("Ablation", "Removing one part to see if it was needed"), ("Account / credential", "The identity used for a login"), ("Agent (AI)", "A program that uses a language model to plan and act by itself"), ("Alert budget (k)", "Alerts per day the analyst can check"), ("AP", "Average precision: quality of the ranking when attacks are rare"), ("Attention", "A weighted average where the network chooses the weights"), ("AUC", "Chance that an attack scores higher than a normal event"), ("Base rate", "Share of events that are attacks"), ("Baseline", "A simpler method we compare with"), ("Batch", "A small group of events processed together"), ("Benign", "Harmless, normal"), ("Calibration", "Turning scores into probabilities that mean something"), ("Case", "One story for the analyst: a path with reasons"), ("Conformal", "Calibration by comparing with earlier scores"), ("e-value", "Evidence number; average at most 1 for harmless events"), ("Edge", "An arrow in the graph: one login or flow"), ("Embedding", "A list of numbers that describes a thing"), ("Evidence (W, A)", "Suspicion held by a host or account (W), or at one login (A)"), ("False positive", "An alert for a harmless event"), ("Flow", "Summary of one network conversation"), ("GNN", "Neural network that works on graphs"), ("GRU", "A memory unit with gates"), ("Hash", "Scrambled form of a password"), ("Hop", "One step from one machine to the next"), ("Host", "Any computer on the network"), ("Kerberos", "Modern Windows login method with tickets"), ("Known route", "Our test where attacks use pairs that already talk"), ("Lateral movement", "Moving from machine to machine inside a network"), ("Leakage", "The model sees information it should not have"), ("Logit", "Raw score before it becomes a probability"), ("Loss", "One number for how wrong the model is"), ("Macro recall", "Average of the recalls of all attack families"), ("Manner", "How the login was done: type and result"), ("Negative sample", "A fake login made for training"), ("Node", "A dot in the graph: one host"), ("NTLM", "Older Windows login method using the password hash"), ("p-value", "How often something this strange is seen; small = rare"), ("Pass the hash", "Logging in with a stolen hash instead of the password"), ("Precision", "Share of alerts that are real"), ("Recall", "Share of attacks that are found"), ("Red team", "Friendly experts who attack to test the defence"), ("Second factor", "An extra proof at login, for example a code on the phone"), ("Self-supervised", "Training with questions made from the data itself"), ("Softmax", "Turns scores into weights that add up to 1"), ("Supervised", "Training with labelled examples"), ("Surprise", "How badly the model predicted this login"), ("Swarm", "Many agents that share one goal"), ("TGN", "Temporal graph network: a graph network with memory over time"), ("Threshold (B)", "The alarm line: B = N ÷ k"), ("View", "One of the three questions: source, destination, manner")]


def sheet_swarm():
    g = dig("swarm", "groups", "no_path")
    return f"12 or 24 agents: path rule {100*g['path20']['mean']:.0f}%, swarm watch {100*g['trail']['mean']:.0f}%. Stop at once: {100*g['prevented']['lock+check|0']:.0f}% prevented." if g else ""


def sheet_xgb():
    lost = [DS[d] for d in DS if xgb_facts(d) and xgb_facts(d)["unseen"] > xgb_facts(d)["trail"]]
    return f"XGBoost, with attack labels, ranks better than TRAIL on {' and '.join(lost)}." if lost else ""


def ch14():
    sheet = f"""
<div class="sheet">
<div><h3>The idea</h3><p>Not one bad login, but a <b>trail</b> of slightly odd, connected logins.</p>
<h3>Pipeline</h3><p>Log → graph → memory (TGN) → surprise (3 views) → p-value → e-value → evidence flow → case</p>
<h3>Three views</h3><p><b>Source:</b> account uses this machine?<br><b>Destination:</b> machine goes there?<br><b>Manner:</b> usual login type?</p>
<h3>Formulas</h3><p>p = (1 + count ≥ score) ÷ (1 + n)<br>e = (1 − p + p ln p) ÷ (p (ln p)²)<br><b>A = (1 + W<sub>u</sub>) e<sub>all</sub> + W<sub>s</sub> e<sub>cond</sub></b><br>Alarm if A ≥ B, B = N ÷ k<br>Average alarms in n events ≤ n ÷ B</p>
<h3>Second rule: swarm watch</h3><p>Count unusual logins from different machines and accounts in 30 minutes. Alarm if more than in each of the 72 similar hours of the last week. False alarms ≤ 48 ÷ 73 = 0.66 a day. {sheet_swarm()}</p>
<h3>Worked example</h3><p>A = {EX[0]['A']:.0f} → {EX[1]['A']:.0f} → {EX[2]['A']:.0f}, line B = {N_DAY:,} ÷ {K_DAY} = {B_EX:.0f}. Alarm at hop 3. (Invented numbers.)</p>
<h3>p to e</h3><p>{" &nbsp; ".join(f"{p:g} → {float(p_to_e(p)):.1f}" for p in (.5, .05, .01, .001, .0001))}</p></div>
<div><h3>LANL</h3><p>58 days, 369,569,626 remote logins, 16,159 hosts, 39,148 accounts, 702 red-team logins. Base rate ≈ {BASE*1e6:.1f} in a million. Fit: first 34 h. Validate: 34–38 h. Use from 41 h. Final test: days 8–29.</p>
<h3>Flow datasets</h3><p>UNSW: 2,365,424 flows, 9 families.<br>CIC: 20,115,529 flows, 14 families.<br>Benign-only training. Raw and known-route tests.</p>
<h3>New (to the best of our knowledge)</h3><p>1. Moving e-values along a login graph between hosts and accounts, with the line set from an alert budget. 2. Testing swarm detection on real logins.</p>
<h3>Not new, credited</h3><p>TGN (Rossi 2020), Jbeil (Khoury 2024), Rovatsos 2020, e-detectors (Shin 2024), Heard and Rubin-Delanchy 2016, Hopper (Ho 2021), full-stream LANL protocol (Larroche 2026).</p>
<h3>Old version</h3><p>AP 0.73–0.75 on a sample → 0.016–0.069 on all logins.</p>
<h3>Honest limits</h3><p>{sheet_xgb()} Promise is an average, under an assumption, for harmless traffic only. Normal-looking attackers can be missed. LANL has one attacker team.</p>
<h3>Paper</h3><p>Prepared, <b>not yet submitted</b>. Target IEEE CSR 2027, 9 March 2027.</p>
<h3>Demo</h3><p>Start-Prototype.cmd → Quiet day → Play → Simulate an attack → Stop the attack → Confirmed attack. Then the swarm → Stop the swarm. Then Data sources → PicoDomain.</p></div></div>"""
    gl = "".join(f"<p><b>{a}.</b> {b}.</p>" for a, b in GLOSS)
    return chapter("Cheat sheet and glossary", sheet + f'<h2 class="newpage">Glossary</h2><div class="gloss">{gl}</div>')


# ================================================================ PAGE
CSS = """
@page { size: A4; margin: 19mm 19mm 20mm 19mm;
  @bottom-left { content: "TRAIL from scratch __TEST__"; font: 8.5pt "Segoe UI"; color: #5b6675; }
  @bottom-right { content: counter(page); font: 600 9.5pt "Segoe UI"; color: #1b2330; } }
@page cover { margin: 0; @bottom-left { content: ""; } @bottom-right { content: ""; } }
* { box-sizing: border-box; }
html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { font: 10.6pt/1.5 "Segoe UI", sans-serif; color: #1b2330; margin: 0; }
p { margin: 0 0 7pt; orphans: 3; widows: 3; } ul, ol { margin: 0 0 8pt; padding-left: 17pt; } li { margin-bottom: 3.5pt; }
.ch { break-before: page; }
h1 { font-size: 22pt; line-height: 1.2; font-weight: 600; margin: 0 0 12pt; padding-bottom: 7pt; border-bottom: 1.2pt solid #1b2330; display: flex; gap: 12pt; align-items: baseline; }
h1 .cn { color: #2a78d6; }
h2 { font-size: 14pt; line-height: 1.25; font-weight: 600; margin: 15pt 0 5pt; break-after: avoid; }
h3 { font-size: 11.2pt; font-weight: 600; margin: 11pt 0 3pt; break-after: avoid; }
.lead { font-size: 11.6pt; } .small { font-size: 9.2pt; color: #5b6675; }
code { font: 9.4pt Consolas, monospace; background: #f1f3f6; padding: 0 2.5pt; border-radius: 2pt; }
pre { font: 9.2pt/1.45 Consolas, monospace; background: #f1f3f6; padding: 7pt 9pt; border-radius: 4pt; margin: 4pt 0 8pt; white-space: pre-wrap; overflow-wrap: anywhere; break-inside: avoid; }
figure { margin: 9pt 0 11pt; break-inside: avoid; text-align: center; } figure svg { width: 100%; display: block; margin: 0 auto; font-family: "Segoe UI", sans-serif; }
figcaption { font-size: 9.2pt; line-height: 1.4; color: #5b6675; margin-top: 4pt; }
table { border-collapse: collapse; width: 100%; margin: 5pt 0 10pt; font-size: 9.5pt; line-height: 1.38; }
th { text-align: left; font-weight: 600; border-bottom: 1pt solid #1b2330; padding: 3.5pt 7pt 3.5pt 0; vertical-align: bottom; }
td { border-bottom: .6pt solid #c9d0d9; padding: 4pt 7pt 4pt 0; vertical-align: top; } tr, table.keep { break-inside: avoid; } thead { display: table-header-group; }
th.n, td.n { text-align: right; font-variant-numeric: tabular-nums; } table.mono td { font-family: Consolas, monospace; font-size: 9.2pt; }
.box { border-radius: 5pt; padding: 8pt 11pt 4pt; margin: 8pt 0 11pt; break-inside: avoid; } .box .bt { display: block; margin-bottom: 3pt; }
.say { background: #eef4fc; } .key { background: #eaf5ef; } .care { background: #fff1e0; } .ex { background: #f4f2f8; }
.eq { text-align: center; font: 11.5pt/1.5 "Cambria Math", Cambria, serif; margin: 7pt 0 9pt; break-inside: avoid; }
.frac { display: inline-flex; flex-direction: column; vertical-align: middle; text-align: center; margin: 0 3pt; line-height: 1.25; } .frac span:first-child { border-bottom: .8pt solid currentColor; padding: 0 3pt 1pt; } .frac span:last-child { padding: 1pt 3pt 0; }
sub, sup { line-height: 0; font-size: 78%; } figcaption { text-wrap: balance; }
.pending { font-weight: 700; font-size: .88em; letter-spacing: .02em; background: #ffe9b8; border-radius: 3pt; padding: .5pt 4pt; }
.qa { break-inside: avoid; margin-bottom: 8pt; } .qa .q { font-weight: 600; margin-bottom: 1pt; display: flex; gap: 7pt; } .qa .q span { color: #2a78d6; min-width: 17pt; text-align: right; } .qa .q b { font-weight: 600; } .qa .a { margin-left: 24pt; }
.check { list-style: none; padding-left: 0; } .check li::before { content: "\\2610"; margin-right: 7pt; }
.sheet { display: grid; grid-template-columns: 1fr 1fr; gap: 20pt; font-size: 10.4pt; line-height: 1.46; } .sheet h3 { font-size: 11.2pt; margin: 0 0 1pt; color: #1757ac; } .sheet p { margin: 0 0 9pt; }
.newpage { break-before: page; margin-top: 0; } .gloss { columns: 2; column-gap: 20pt; font-size: 10.2pt; line-height: 1.44; } .gloss p { margin: 0 0 5.5pt; break-inside: avoid; }
.cover { page: cover; width: 210mm; height: 296mm; padding: 34mm 24mm 24mm; background: #14233a; color: #fff; display: flex; flex-direction: column; }
.cover .t { font-size: 40pt; font-weight: 600; line-height: 1.1; margin: 0; } .cover .s { font-size: 16pt; line-height: 1.4; margin: 10pt 0 0; color: #cfdcf0; max-width: 145mm; }
.cover svg { width: 100%; margin: 26mm 0 auto; } .cover .m { font-size: 10.5pt; line-height: 1.6; color: #cfdcf0; } .cover .m b { color: #fff; font-weight: 600; }
.toc { break-before: page; } .toc .th { font-size: 22pt; font-weight: 600; margin: 0 0 9pt; }
.toc a { color: inherit; text-decoration: none; display: flex; gap: 8pt; align-items: baseline; } .toc a i { flex: 1; border-bottom: .8pt dotted #9aa4b1; }
.toc .c { font-weight: 600; margin: 5pt 0 0; } .toc .c b { color: #2a78d6; min-width: 16pt; } .toc .sub { font-size: 8.8pt; line-height: 1.34; color: #5b6675; margin: 0 26pt 0 24pt; }
"""


def cover():
    pts = [(20, 130), (135, 62), (250, 120), (365, 40), (470, 92)]
    o = ['<svg viewBox="0 0 490 170">']
    for a, b in ((0, 2), (1, 3), (2, 4)):
        o.append(f'<path d="M{pts[a][0]} {pts[a][1]}L{pts[b][0]} {pts[b][1]}" stroke="#3c5577" stroke-width="1.4" fill="none"/>')
    for i, (a, b) in enumerate(zip(pts, pts[1:])):
        o.append(f'<path d="M{a[0]} {a[1]}L{b[0]} {b[1]}" stroke="#ff8a66" stroke-width="{1.6+i*1.3}" fill="none"/>')
    for i, (x, y) in enumerate(pts):
        o.append(f'<circle cx="{x}" cy="{y}" r="{8+i*2}" fill="{"#ff8a66" if i == 4 else "#14233a"}" stroke="{"#ff8a66" if i else "#9dc8f7"}" stroke-width="2.4"/>')
    return f"""<section class="cover"><p class="t">TRAIL from scratch</p><p class="s">Everything about our major project, explained from zero. For the team, before the review.</p>{"".join(o)}</svg>
<div class="m"><p><b>Temporal Graph Neural Network for Detecting Multi-Stage Lateral Movement and Generalizing to Unseen Network Attacks</b></p>
<p>Team 05: Ch. Pranava Sri, M. Bala Rohith, Supriyo Senapati, E. Deepak<br>Guide: Ms. Ch. Divya<br>Department of CSE (AIML &amp; IoT), R&amp;AI, VNR Vignana Jyothi Institute of Engineering &amp; Technology</p>
<p>Major Project Phase-II Review-I, 2 January 2027</p></div></section>"""


def page(pages):
    CH.clear(); Fig.k = 0
    body = [c() for c in (ch1, ch2, ch3, ch4, ch_title, ch5, ch6, ch7, ch8, ch_swarm, ch9, ch10, ch11, ch12, ch13, ch14)]
    toc = ['<section class="toc"><p class="th">Contents</p>']
    for i, (t, b) in enumerate(zip(CH, body), 1):
        subs = [re.sub("<.*?>", "", x) for x in re.findall(r"<h2[^>]*>(.*?)</h2>", b)]
        toc.append(f'<a class="c" href="#c{i}"><b>{i}</b><span>{t}</span><i></i><span>{pages.get(i, "00")}</span></a><p class="sub">{" · ".join(subs[:5]) + (" · …" if len(subs) > 5 else "")}</p>')
    toc.append(box("key", "Short of time tonight?", "<p>Read chapters 1, 2, 4 and 5 first. Then your own part from chapter 15. Then the questions in chapter 14. Chapter 10 is new: read its first page and its last box. Keep the cheat sheet in your hand.</p>") + "</section>")
    css = CSS.replace("__TEST__", "· TEST DATA, NOT RESULTS" if TEST else "")
    return f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>TRAIL from scratch</title><style>{css}</style></head><body>{cover()}{"".join(toc)}{"".join(body)}</body></html>'


def edge():
    for p in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Google\Chrome\Application\chrome.exe"):
        if os.path.exists(p):
            return p
    raise SystemExit("Microsoft Edge or Chrome is needed to print the PDF")


def render(doc, out, tmp):
    src = os.path.join(tmp, "guide.html")
    open(src, "w", encoding="utf8").write(doc)
    subprocess.run([edge(), "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={os.path.join(tmp, 'profile')}", "--no-pdf-header-footer", "--generate-pdf-document-outline",
                    f"--print-to-pdf={out}", "file:///" + src.replace("\\", "/")], check=True, timeout=90, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    import pymupdf
    with pymupdf.open(out) as d:
        found = {}
        for n, pg in enumerate(d, 1):
            for b in pg.get_text("dict")["blocks"]:
                for l in b.get("lines", []):
                    for s in l["spans"]:
                        if abs(s["size"] - 22) < .6 and s["text"].strip().isdigit():
                            found.setdefault(int(s["text"]), n)
        return found, len(d)


def main():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        pdf = os.path.join(tmp, "out.pdf")
        pages, n = render(page({}), pdf, tmp)
        assert sorted(pages) == list(range(1, 17)), f"chapter pages not found: {pages}"
        again, n = render(page(pages), pdf, tmp)
        assert again == pages, "page numbers moved between passes"
        open(ARGS.out, "wb").write(open(pdf, "rb").read())
        if ARGS.keep_html:
            open(ARGS.keep_html, "w", encoding="utf8").write(page(pages))
    print(f"{ARGS.out}: {n} pages, chapters start at {list(pages.values())}")


if __name__ == "__main__":
    main()
