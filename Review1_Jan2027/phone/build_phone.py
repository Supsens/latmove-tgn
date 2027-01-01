"""The phone page: the first speaker's words, all slides and the easy guide in one web page.

    C:\\Users\\nitro\\mp-env\\Scripts\\python.exe -X utf8 build_phone.py        (writes index.html and img/)

Nothing is typed twice. Words: ../presentation/speaker_notes.py. Guide: ../guide/build_easy.py (the drawings are made new here,
because the printed ones are too small on a phone). Slides: ../presentation/slides_png and the .pptx, made by build_deck.py.
"""
import html, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); IMG = os.path.join(HERE, "img")
sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, "presentation"), os.path.join(ROOT, "guide")]
import build_easy as G
from speaker_notes import NOTES, PEOPLE

ME = PEOPLE[0]; SHOT = {"caught": "After click 2: the attack is caught", "swarm-stopped": "After click 6: the swarm is stopped"}
e = lambda s: html.escape(s, quote=False)
clock = lambda s: f"{s // 60}:{s % 60:02d}"
long = lambda s: (f"{s // 60} min {s % 60} s" if s % 60 else f"{s // 60} min") if s >= 60 else f"{s} seconds"
short = lambda name: {"Supriyo Senapati": "Supriyo", "M. Bala Rohith": "Bala Rohith", "Ch. Pranava Sri": "Pranava Sri", "E. Deepak": "Deepak"}[name]
NOTES[1]["title"] = "Title slide"
start, t = {}, 0
for n in sorted(NOTES):
    start[n] = t; t += NOTES[n]["secs"]
TOTAL, MINE = t, sum(NOTES[n]["secs"] for n in ME["slides"])


# ---------------------------------------------------------------- pictures
def images():
    from PIL import Image
    os.makedirs(IMG, exist_ok=True)
    jobs = {f"s{n:02d}": os.path.join(ROOT, "presentation", "slides_png", f"{n:02d}.png") for n in range(1, len(TITLES) + 1)} | {k: os.path.join(ROOT, "screenshots", k + ".png") for k in SHOT}
    for name, src in jobs.items():
        out = os.path.join(IMG, name + ".webp")
        if os.path.exists(out) and os.path.getmtime(out) > os.path.getmtime(src):
            continue
        with Image.open(src) as im:
            im.convert("RGB").resize((1600, 900), Image.LANCZOS).save(out, "WEBP", quality=84, method=6)
    return len(jobs)


def titles():
    from pptx import Presentation
    out = []
    for s in Presentation(os.path.join(ROOT, "presentation", "TRAIL_Phase2_Review1.pptx")).slides:
        top = min((sh.top, sh.left, sh.text_frame.text.strip()) for sh in s.shapes if sh.has_text_frame and sh.text_frame.text.strip())
        out.append((re.sub(r"^Backup: (.)", lambda m: m[1].upper(), top[2].replace("\n", " ")), s._element.get("show") == "0"))
    return out


TITLES = titles()
pic = lambda name, alt: f'<button class="pic" type="button"><img src="img/{name}.webp" width="1600" height="900" alt="{html.escape(alt)}" loading="lazy"></button>'
slide_pic = lambda n: pic(f"s{n:02d}", f"Slide {n}: {NOTES[n]['title'] if n in NOTES else TITLES[n - 1][0]}")


# ---------------------------------------------------------------- my part
def blocks():
    out = []
    for n in sorted(NOTES):
        if out and out[-1][0] == NOTES[n]["speaker"]:
            out[-1][1].append(n)
        else:
            out.append((NOTES[n]["speaker"], [n]))
    return out


def talk():
    rows = []
    for who, ns in blocks():
        me = who == ME["name"]; secs = sum(NOTES[n]["secs"] for n in ns)
        rows.append(f'<li><a {"class=me " if me else ""}href="#{"my" if me else "slide"}-{ns[0]}" style="--s:{secs}"><b>{"You" if me else short(who)}</b><time>{clock(start[ns[0]])}</time>'
                    f'<span>Slides {ns[0]} {"and" if len(ns) == 2 else "to"} {ns[-1]}, {long(secs)}</span></a></li>')
    return "\n".join(rows)


say = lambda d: '<div class="say">' + "".join(f"<p>{e(s)}</p>" for s in d["say"]) + "</div>"
ask = lambda d: "<dl>" + "".join(f"<dt>{e(q)}</dt><dd>{e(a)}</dd>" for q, a in d["ask"]) + "</dl>"
hand = lambda d: f'<p class="box orange"><b>Then hand over</b>“{e(d["handover"])}”</p>' if d["handover"] else ""


def mine(n):
    d = NOTES[n]
    return f"""<section id="my-{n}"><p class="k">Slide {n}, {long(d["secs"])}, starts at {clock(start[n])}</p><h2>{e(d["title"])}</h2>
{slide_pic(n)}
<h3>Say</h3>{say(d)}
<h3>Point at</h3><p>{e(d["point"])}</p>
{hand(d)}
<h3>If they ask</h3>{ask(d)}</section>"""


# ---------------------------------------------------------------- slides
def other(n):
    d = NOTES[n]; who = short(d["speaker"])
    if d["speaker"] == ME["name"]:
        return f'<p class="more"><a href="#my-{n}">Your words for this slide</a></p>'
    steps = ""
    if "steps" in d:
        steps = "<h3>The clicks</h3><ol class=\"clicks\">" + "".join(f"<li><p>{e(do)}</p><p class=\"q\">“{e(s)}”</p></li>" for do, s, _ in d["steps"]) + "</ol><h3>If something goes wrong</h3><ul>" + "".join(f"<li>{e(x)}</li>" for x in d["fallback"]) + "</ul>"
    return f'<details><summary>What {who} says</summary>{"<p><b>Before the review:</b> " + e(d["before"]) + "</p>" if "before" in d else ""}{say(d)}{steps}{hand(d)}<h3>If they ask</h3>{ask(d)}</details>'


def slides():
    shown = [n for n, (_, hid) in enumerate(TITLES, 1) if not hid]; assert shown == sorted(NOTES)
    a = "\n".join(f'<section id="slide-{n}"><p class="k">Slide {n}, {short(NOTES[n]["speaker"])}, {long(NOTES[n]["secs"])}</p><h2>{e(NOTES[n]["title"])}</h2>{slide_pic(n)}{other(n)}</section>' for n in shown)
    rest = [n for n in range(1, len(TITLES) + 1) if n not in shown]
    b = "".join(f'<h3>Slide {n}: {e(TITLES[n - 1][0])}</h3>{slide_pic(n)}' for n in rest)
    return a + f"""\n<section id="extra"><h2>{len(rest)} hidden slides, only for questions</h2><p>You do not show these. If the panel asks, type the slide number on the laptop and press Enter. Type {shown[-1]} and Enter to come back.</p>
<details><summary>Show slides {rest[0]} to {rest[-1]}</summary>{b}</details></section>"""


# ---------------------------------------------------------------- guide: drawings for a phone (340 units are about as wide as the screen)
def T(x, y, s, size=14.5, w=400, c="ink", a="middle"):
    return f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{w}" fill="var(--{c})" text-anchor="{a}">{s}</text>'


def A(x1, y1, x2, y2, c="red", w=2.4):
    return f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="var(--{c})" stroke-width="{w}" marker-end="url(#a-{c})"/>'


def svg(w, h, *parts, label=""):
    m = "".join(f'<marker id="a-{c}" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="5.5" markerHeight="5.5" orient="auto"><path d="M0 0L8 4L0 8z" fill="var(--{c})"/></marker>' for c in ("red", "acc"))
    return f'<svg viewBox="0 0 {w} {h}" role="img" aria-label="{html.escape(label)}"><defs>{m}</defs>{"".join(parts)}</svg>'


def doors():
    x = [46 + 76 * i for i in range(4)]
    return svg(340, 126, '<g fill="var(--red)"><circle cx="17" cy="26" r="8"/><path d="M4 58q0 -21 13 -21t13 21z"/></g>', A(31, 42, 43, 42),
               *[f'<rect x="{x[i]}" y="6" width="46" height="72" rx="4" fill="var(--soft)" stroke="var(--{"red" if i == 3 else "blue"})" stroke-width="2"/><circle cx="{x[i] + 37}" cy="44" r="3" fill="var(--{"red" if i == 3 else "blue"})"/>' + T(x[i] + 23, 99, a, 14, 700) + T(x[i] + 23, 118, b, 13.5, 400, "mut") for i, (a, b) in enumerate(G.names)],
               *[A(x[i] + 49, 42, x[i + 1] - 3, 42) for i in range(3)], label="A thief goes from the laptop to the file room, the admin room and the safe")


def steps():
    return '<ol class="steps">' + "".join(f'<li class="{"a" if i < 3 else "b"}"><b>{h}</b>{" ".join(txt)}</li>' for i, (_, h, txt, _) in enumerate(G.ST)) + "</ol>"


def evidence():
    base, k, out = 172, .25, []
    for i, (v, _) in enumerate(G.B):
        x, h, c = 56 + 114 * i, v * k, "red" if v > 200 else "blue"
        out += [f'<rect x="{x - 36}" y="{base - h:.1f}" width="72" height="{h:.1f}" rx="{min(4, h / 2):.1f}" fill="var(--{c})"/>', T(x, base - h - 8, v, 21, 700, c if v > 200 else "ink"), T(x, base + 21, f"Door {i + 1}", 15, 700)]
        out += [T(x, base + 40 + 17 * j, s, 14, 400, "mut") for j, s in enumerate((["odd"], ["odd, starts", "at door 1"], ["odd, starts", "at door 2"])[i])]
    return svg(340, 236, *out, f'<line x1="2" y1="{base}" x2="338" y2="{base}" stroke="var(--ink)" stroke-width="1.5"/><line x1="2" y1="{base - 200 * k}" x2="338" y2="{base - 200 * k}" stroke="var(--ink)" stroke-width="1.8" stroke-dasharray="7 5"/>', T(3, base - 200 * k - 8, "Alarm line: 200", 14.5, 700, "ink", "start"), label="Evidence 9 after door 1, 63 after door 2 and 522 after door 3. The alarm line is at 200.")


def swarm():
    p = [(14, 92), (47, 24), (80, 92), (113, 24), (146, 92)]
    left = svg(160, 112, *[A(a + (c - a) * .2, b + (d - b) * .2, a + (c - a) * .8, b + (d - b) * .8) for (a, b), (c, d) in zip(p, p[1:])], *[f'<circle cx="{x}" cy="{y}" r="8" fill="var(--bg)" stroke="var(--red)" stroke-width="2.4"/>' for x, y in p], label="Five computers joined by arrows")
    right = svg(160, 112, *[f'<g fill="var(--bg)" stroke="var(--acc)" stroke-width="2.2"><path d="M{12 + 40 * i} {17 + 26 * j}h18"/><circle cx="{9 + 40 * i}" cy="{17 + 26 * j}" r="5"/><circle cx="{31 + 40 * i}" cy="{17 + 26 * j}" r="5"/></g>' for i in range(4) for j in range(4)], label="Sixteen separate pairs of computers")
    return f'<div class="duo"><div><b>One intruder: a path</b>{left}</div><div><b>A swarm: no path</b>{right}</div></div>'


def prevented():
    return '<div class="bars">' + "".join(f'<div><span>{n[0].upper() + n[1:]}</span><i><u style="width:{float(G.stop[t][:-1]) / .7:.0f}%"></u></i><b>{G.stop[t]}</b></div>' for n, t in G.SB) + "</div>"


def timeline():
    return '<div class="tl"><div><b>Learn</b>first 34 hours</div><div><b>Practice</b>days 2 to 7</div><div><b>Final exam</b>days 8 to 29</div></div><p class="cap">LANL time line (not to scale). The attack begins after the learning part.</p>'


def phases():
    now = ("Tested on every login", "Learns only normal days", "You choose the alarms a day", "Follows the path step by step", "Also sees swarms")
    for s in (*now, "0.73 to 0.75", "0.016 to 0.069"):
        assert s in G.PAGES[10], s
    return f'<div class="duo ph"><div><b>Phase I</b><strong>0.73 to 0.75</strong>on a small sample that we picked<strong class="r">0.016 to 0.069</strong>when every login was put back</div><div><b>Now: TRAIL</b><ul>{"".join(f"<li>{s}</li>" for s in now)}</ul></div></div>'


DRAW = {0: doors, 2: steps, 3: evidence, 5: swarm, 6: prevented, 7: timeline, 10: phases}
FIRST, SHEET = (0, 2, 3, 5, 8, 9), 13        # "Short of time?" on the cover of the easy guide: its pages 2, 4, 5, 7, 10, 11 and the cheat sheet
assert "Read pages 2, 4, 5, 7, 10 and 11. Keep page 15" in G.COVER and len(G.PAGES) == 14
WORDS = [(1, "Read this page twice. Every other page uses these words.", "Read this part twice. Every other part uses these words."), (3, " The bars are not to scale.", ""),
         (4, "Page 10 explains more.", 'The part <a href="#guide-9">Eight numbers to remember</a> explains more.'), (13, "keep this page with you", "keep it with you")]


def table(m):
    rows = re.findall(r"<tr>(.*?)</tr>", m[0], re.S); head = re.findall(r"<th>(.*?)</th>", rows[0], re.S)
    if len(head) < 3:
        return m[0]
    cells = [re.findall(r"<td>(.*?)</td>", r, re.S) for r in rows[1:]]
    return '<div class="list">' + "".join(f'<div><p class="h">{c[0]}</p>' + "".join(f"<p><span>{h}</span>{x}</p>" for h, x in zip(head[1:], c[1:])) + "</div>" for c in cells) + "</div>"


def chapter(i, src):
    for j, a, b in WORDS:
        if j == i:
            assert src.count(a) == 1, a; src = src.replace(a, b)
    title, body, one = re.fullmatch(r'<section class="pg"><h1>(.*?)</h1><div class="bd">(.*)</div><div class="one"><b>In one line</b>(.*?)</div><p class="no">.*', src, re.S).groups()
    n = body.count("<svg")
    if i in DRAW:
        assert n == 1, (i, n); body = re.sub(r"<svg.*?</svg>", lambda m: DRAW[i](), body, flags=re.S)
    else:
        assert n == (2 if i == 4 else 0), (i, n)        # the two drawings of chapter 5 were made for half a page: large enough for a phone
        for a, b in ((G.RED, "red"), (G.BLUE, "blue"), ("#fff", "bg"), ("#cfe0f6", "soft")):
            body = body.replace(f'"{a}"', f'"var(--{b})"')
    body = re.sub(r"<table>.*?</table>", table, body, flags=re.S)
    body = re.sub(r'<img src="[^"]*/([\w-]+)\.png">', lambda m: pic(m[1], SHOT[m[1]]), body)
    body = body.replace("<h2>", "<h3>").replace("</h2>", "</h3>"); assert "file:" not in body and not re.search(r"\bpages?\b", re.sub("<[^>]*>", "", body + title), re.I), title
    return title, f'<section id="guide-{i + 1}"><p class="k">Part {i + 1} of {len(G.PAGES)}</p><h2>{title}</h2>{body}<p class="box one"><b>In one line</b>{one}</p></section>'


def guide():
    ch = [chapter(i, p) for i, p in enumerate(G.PAGES)]
    toc = "".join(f'<li><a href="#guide-{i + 1}"><span>{t}</span>{"<b>read first</b>" if i in FIRST else "<b>keep open</b>" if i == SHEET else ""}</a></li>' for i, (t, _) in enumerate(ch))
    return toc, "\n".join(b for _, b in ch)


def trail():
    p = [(20, 84), (104, 34), (190, 78), (286, 30)]; names = ("odd", "odd again", "odd again", "alarm")
    return f'<svg viewBox="0 0 340 112" role="img" aria-label="Three odd logins on one path, then an alarm">' + "".join(f'<path d="M{a[0]} {a[1]}L{b[0]} {b[1]}" stroke="#ff9d82" stroke-width="{2 + 2 * i}"/>' for i, (a, b) in enumerate(zip(p, p[1:]))) + \
        "".join(f'<circle cx="{x}" cy="{y}" r="{8 + 2 * i}" fill="{"#ff9d82" if i == 3 else "var(--navy)"}" stroke="#ff9d82" stroke-width="3"/><text x="{x if i else 6}" y="{y + 27 + 2 * i}" font-size="14.5" font-weight="700" fill="#fff" text-anchor="{"middle" if i else "start"}">{names[i]}</text>' for i, (x, y) in enumerate(p)) + "</svg>"


# ---------------------------------------------------------------- the page
LIGHT = dict(bg="#ffffff", ink="#1b2330", head="#12285a", mut="#566074", line="#d3d9e6", soft="#f1eefb", sky="#e8f0fb", warm="#fdf0dc", mint="#e6f5ec", acc="#5b3fa8", blue="#1f63bf", red="#b93a1a", green="#1b7145", navy="#12285a")
DARK = dict(bg="#0f1529", ink="#e6e9f4", head="#d3dcff", mut="#a9b2cd", line="#36406a", soft="#1e2549", sky="#1a2c50", warm="#3b2d19", mint="#173629", acc="#bba9ff", blue="#8ab6ff", red="#ff937c", green="#82d8a9", navy="#1b2b63")
css = lambda d: ";".join(f"--{k}:{v}" for k, v in d.items())
STYLE = f""":root{{color-scheme:light;{css(LIGHT)};--g:max(16px,calc(50vw - 350px))}}
@media(prefers-color-scheme:dark){{:root:not([data-theme=light]){{color-scheme:dark;{css(DARK)}}}}}
:root[data-theme=dark]{{color-scheme:dark;{css(DARK)}}}
""" + """*{box-sizing:border-box;min-width:0}
html{scroll-padding-top:68px;-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font:18px/1.52 Lato,system-ui,sans-serif;overflow-x:clip}
nav{position:sticky;top:0;z-index:2;display:flex;gap:6px;padding:8px var(--g);background:var(--navy)}
nav a{flex:1;min-height:44px;display:grid;place-items:center;border-radius:10px;color:#fff;font-weight:700;text-decoration:none}
nav a[aria-current]{background:#fff;color:#12285a}
main>header{background:var(--navy);color:#fff;padding:14px var(--g) 26px}
main>header p{margin:8px 0 0}
section{padding:30px var(--g) 34px;border-bottom:1px solid var(--line)}
h1{font-size:clamp(31px,8.6vw,44px);line-height:1.06;margin:0;text-wrap:balance}
h2{font-size:clamp(24px,6.6vw,31px);line-height:1.16;margin:0 0 14px;color:var(--head);text-wrap:balance}
h3{font-size:17px;line-height:1.3;margin:22px 0 6px;color:var(--acc)}
p,ul,ol,dl,table{margin:0 0 14px}ul,ol{padding-left:24px}li{margin-bottom:6px}a{color:var(--blue)}
svg{display:block;width:100%;max-width:520px;height:auto;margin:12px auto 16px;font-family:inherit}
:focus-visible{outline:3px solid var(--acc);outline-offset:2px}
.k{color:var(--mut);font-size:15px;margin:0 0 4px}.cap{color:var(--mut);font-size:15px}.g{color:var(--green)}.r{color:var(--red)}
.talk{list-style:none;padding:0;margin:18px 0 10px}.talk li{margin:0 0 4px}
.talk a{display:grid;grid-template-columns:1fr auto;align-content:center;min-height:max(50px,calc(var(--s)*.37px));padding:2px 14px;border-radius:10px;background:#ffffff24;color:#fff;line-height:1.3;text-decoration:none}
.talk .me{background:#fff;color:#12285a}.talk b{font-size:19px}.talk span{grid-column:1/-1;font-size:15px}.talk time{font-variant-numeric:tabular-nums}
.stuck{font-size:25px;line-height:1.25;font-weight:700;color:var(--head);margin:0 0 20px}
.pic{display:block;width:100%;margin:0 0 14px;padding:0;border:1px solid var(--line);border-radius:8px;overflow:hidden;background:#fff;cursor:zoom-in}.pic img{display:block;width:100%;height:auto}
.say p{font-size:21.5px;line-height:1.38;margin:0 0 10px}
dt{font-weight:700;color:var(--head)}dd{margin:0 0 14px}
.box{border-radius:10px;padding:12px 16px;margin:0 0 14px;background:var(--sky)}.box>b:first-child{display:block;color:var(--head)}.orange{background:var(--warm)}.green{background:var(--mint)}.one{background:var(--soft);font-size:19px;line-height:1.4;margin:20px 0 0}
summary,.more a{display:flex;justify-content:space-between;align-items:center;min-height:48px;color:var(--acc);font-weight:700;text-decoration:none;cursor:pointer;list-style:none}
summary::-webkit-details-marker{display:none}summary::after{content:"+";font-size:24px}details[open]>summary::after{content:"\\2212"}.more{margin:0}.more a::after{content:"\\203A";font-size:24px}
.clicks .q{color:var(--mut);margin:2px 0 12px}.clicks p{margin:0}
.toc{padding:0;list-style:none;counter-reset:n;margin:0}.toc li{margin:0;counter-increment:n}
.toc a{display:flex;align-items:center;gap:12px;min-height:48px;border-bottom:1px solid var(--line);color:var(--ink);line-height:1.25;text-decoration:none}.toc a::before{content:counter(n);width:1.4em;text-align:right;color:var(--mut)}.toc span{flex:1}.toc b{flex:none;font-size:14px;color:var(--acc)}
table{width:100%;border-collapse:collapse;font-size:17px;line-height:1.4}th{text-align:left;color:var(--mut);padding:0 10px 6px 0;border-bottom:2px solid var(--head)}td{vertical-align:top;padding:9px 10px 9px 0;border-bottom:1px solid var(--line)}tr>:last-child{padding-right:0}
.list{margin:0 0 22px;border-bottom:1px solid var(--line)}.list>div{padding:10px 0 2px;border-top:1px solid var(--line)}.list p{margin:0 0 6px}.list .h{font-size:18px}.list span{display:block;font-size:14.5px;color:var(--mut);line-height:1.3}
.steps{list-style:none;padding:0;counter-reset:s}.steps li{position:relative;counter-increment:s;min-height:44px;margin:0;padding:0 0 16px 54px}.steps li b{display:block;color:var(--head);font-size:18px;line-height:1.3}
.steps li::before{content:counter(s);position:absolute;left:0;top:0;width:38px;height:38px;border-radius:10px;display:grid;place-items:center;background:var(--blue);color:var(--bg);font-weight:700;font-size:19px}.steps .b::before{background:var(--acc)}
.steps li:not(:last-child)::after{content:"";position:absolute;left:18px;top:42px;bottom:4px;width:2px;background:var(--line)}
.bars{margin:0 0 16px}.bars div{display:grid;grid-template-columns:8.4em 1fr 2.6em;gap:10px;align-items:center;min-height:38px;line-height:1.2}.bars i{display:block}.bars u{display:block;height:24px;border-radius:4px;background:var(--green)}.bars b{font-size:19px}
.duo,.two{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin:0 0 16px}.duo>div>b{display:block;line-height:1.25;color:var(--head)}.ph>div{padding:14px;border-radius:10px;background:var(--warm);font-size:15.5px;line-height:1.35}.ph>div+div{background:var(--mint)}.ph strong{display:block;font-size:21px;line-height:1.15;margin:12px 0 2px}.ph ul{padding-left:18px;margin:10px 0 0}
.tl{display:grid;grid-template-columns:1fr 1.15fr 1.4fr;gap:4px;margin:0 0 6px}.tl div{padding:10px;border-radius:8px;background:var(--sky);font-size:14.5px;line-height:1.3}.tl div:nth-child(2){background:var(--soft)}.tl div:nth-child(3){background:var(--navy);color:#fff}.tl b{display:block;font-size:16px}
.card{border:1px solid var(--line);border-radius:10px;padding:14px 16px 4px}.card h3{margin-top:0}.card svg{max-width:330px}.ti{font-size:19px;line-height:1.4;color:var(--mut)}.ti b{color:var(--head)}
.qa{display:flex;gap:12px;margin-bottom:14px}.qa span{flex:none;width:1.5em;text-align:right;color:var(--acc);font-weight:700}.qa b{color:var(--head)}.qa p{margin:0}
.cheat h3{margin:0 0 2px}.two>div>ol{margin:0}
@media(max-width:600px){.two{grid-template-columns:1fr;gap:12px}.t13,.cheat{gap:0}}
dialog{width:100%;height:100%;max-width:none;max-height:none;margin:0;padding:0;border:0;background:#0b1020;color:#fff}dialog[open]{display:grid;grid-template-rows:auto minmax(0,1fr) auto}
dialog p{margin:0;padding:12px 16px;font-size:15px;line-height:1.3}.pan{display:flex;overflow:auto;overscroll-behavior:contain;touch-action:pan-x pan-y}.pan img{flex:none;margin:auto;height:auto;display:block}
.keys{display:grid;grid-template-columns:1.3fr 1fr 1fr 1.3fr 1.3fr;gap:6px;padding:8px 10px 14px}.keys button{min-height:48px;padding:0;border:0;border-radius:10px;background:#ffffff26;color:#fff;font:700 16px/1 inherit;font-family:inherit;cursor:pointer}.keys .x{background:#fff;color:#12285a}.keys button:disabled{opacity:.35}"""

SCRIPT = """{
const $=s=>document.querySelector(s),all=s=>[...document.querySelectorAll(s)],views=all('main'),pos={};
let cur=null,saved={};
try{saved=JSON.parse(localStorage.getItem('trail-notes')||'{}');history.scrollRestoration='manual'}catch{}
if(saved.v)pos[saved.v]=saved.y;
const keep=()=>{try{localStorage.setItem('trail-notes',JSON.stringify({v:cur.id,y:Math.round(scrollY)}))}catch{}};
// one view at a time; each view remembers how far you have read
function show(id){
  const el=document.getElementById(id)||views[0],v=el.closest('main')||views[0],same=v===cur;
  if(cur&&!same)pos[cur.id]=scrollY;
  cur=v;views.forEach(x=>x.hidden=x!==v);
  all('nav a').forEach(a=>a.hash==='#'+v.id?a.setAttribute('aria-current','page'):a.removeAttribute('aria-current'));
  if(el===v)scrollTo(0,same?0:pos[v.id]||0);else el.scrollIntoView();
  keep();
}
addEventListener('hashchange',()=>show(location.hash.slice(1)));
document.addEventListener('visibilitychange',keep);addEventListener('pagehide',keep);
show(location.hash.slice(1)||saved.v||'my-part');

// a slide on the whole screen: move with one finger, zoom with two fingers or the buttons
const box=$('#zoom'),pan=$('.pan'),big=$('.pan img'),cap=$('#cap');
let z=1,list=[],at=0,d0=0,z0=1;
function zoomTo(n,x=pan.clientWidth/2,y=pan.clientHeight/2){
  const r=big.getBoundingClientRect(),p=pan.getBoundingClientRect(),fx=(p.left+x-r.left)/r.width,fy=(p.top+y-r.top)/r.height;
  z=Math.min(6,Math.max(1,n));big.style.width=z*100+'%';
  const s=big.getBoundingClientRect();pan.scrollLeft+=s.left+fx*s.width-p.left-x;pan.scrollTop+=s.top+fy*s.height-p.top-y;
}
function open(i){
  at=i;const im=list[i].querySelector('img');big.src=im.src;big.alt=im.alt;cap.textContent=im.alt;
  $('#prev').disabled=!i;$('#next').disabled=i===list.length-1;
  z=pan.clientWidth<700?2.4:1;big.style.width=z*100+'%';pan.scrollTo(0,0);
}
document.addEventListener('click',e=>{const b=e.target.closest('.pic');if(!b)return;
  list=[...cur.querySelectorAll('.pic')].filter(x=>!x.closest('details:not([open])'));box.showModal();open(list.indexOf(b))});
$('#prev').onclick=()=>open(at-1);$('#next').onclick=()=>open(at+1);$('#less').onclick=()=>zoomTo(z/1.4);$('#more').onclick=()=>zoomTo(z*1.4);$('#close').onclick=()=>box.close();
box.addEventListener('keydown',e=>{if(e.key==='ArrowLeft'&&at)open(at-1);if(e.key==='ArrowRight'&&at<list.length-1)open(at+1)});
const two=t=>{const p=pan.getBoundingClientRect();return[Math.hypot(t[0].clientX-t[1].clientX,t[0].clientY-t[1].clientY),(t[0].clientX+t[1].clientX)/2-p.left,(t[0].clientY+t[1].clientY)/2-p.top]};
pan.addEventListener('touchstart',e=>{if(e.touches.length===2){d0=two(e.touches)[0];z0=z}},{passive:true});
pan.addEventListener('touchmove',e=>{if(e.touches.length===2&&d0){e.preventDefault();const[d,x,y]=two(e.touches);zoomTo(z0*d/d0,x,y)}},{passive:false});
}"""


def page():
    toc, chapters = guide(); mins = round(MINE / 60)
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>TRAIL review notes</title>
<meta name="claude:search" content="Pocket notes for presenting a student project about TRAIL, a system that finds intruders in computer logins. Three tabs: the first speaker's words for six slides, all slides as pictures that can be enlarged, and an easy guide in 14 short parts with drawings, likely questions and a cheat sheet. Made for a phone, white pages with navy and purple. Also called speaker notes, cue cards or study guide.">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Lato:wght@400;700&display=swap">
<style>
{STYLE}
</style></head><body>
<nav aria-label="Parts of this page"><a href="#my-part">My part</a><a href="#slides">Slides</a><a href="#guide">Guide</a></nav>

<main id="my-part">
<header><h1>You speak twice, about {mins} minutes in all</h1>
<ol class="talk">
{talk()}
</ol>
<p>The clock shows when each part starts. The whole talk is planned for {round(TOTAL / 60)} minutes, so practise it once aloud with a timer.</p></header>
<section><h2>Before you start</h2><p>{e(ME["part"])}</p>
<h3>Learn these first</h3><ul>{"".join(f"<li>{e(x)}</li>" for x in ME["learn"])}</ul>
<h3>If you get stuck, say</h3><p class="stuck">“{e(ME["if_stuck"])}”</p></section>
{chr(10).join(mine(n) for n in ME["slides"])}
</main>

<main id="slides" hidden>
<header><h1>{len(NOTES)} slides, four speakers</h1><p>Tap a slide to make it bigger. Move it with one finger, zoom with two.</p></header>
{slides()}
</main>

<main id="guide" hidden>
<header><h1>TRAIL made easy</h1><p>Not one bad login, but a trail of slightly odd, connected logins.</p>{trail()}<p>All {len(G.PAGES)} parts take about 45 minutes. Short of time? Read the six marked “read first”.</p></header>
<section><ol class="toc">{toc}</ol><p class="cap" style="margin:14px 0 0">Tap “Guide” at the top to come back to this list.</p></section>
{chapters}
</main>

<dialog id="zoom" aria-labelledby="cap"><p id="cap"></p><div class="pan"><img alt=""></div>
<div class="keys"><button id="prev" type="button" aria-label="Previous slide">Prev</button><button id="less" type="button" aria-label="Smaller">&minus;</button><button id="more" type="button" aria-label="Bigger">+</button><button id="next" type="button">Next</button><button id="close" class="x" type="button">Close</button></div></dialog>

<script>
{SCRIPT}
</script>
</body></html>
"""


if __name__ == "__main__":
    n = images(); doc = page()
    with open(os.path.join(HERE, "index.html"), "w", encoding="utf8", newline="\n") as f:
        f.write(doc)
    used = set(re.findall(r'src="img/([\w-]+)\.webp"', doc)); have = {f[:-5] for f in os.listdir(IMG)}
    assert used == have, used ^ have
    print(f"index.html {len(doc) // 1024} KB, {n} pictures {sum(os.path.getsize(os.path.join(IMG, f)) for f in os.listdir(IMG)) // 1024} KB, speaking time {clock(MINE)} of {clock(TOTAL)}")
