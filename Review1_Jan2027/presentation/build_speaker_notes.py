"""One printable PDF of speaker notes for each of the four speakers.

Run:  C:\\Users\\nitro\\mp-env\\Scripts\\python.exe -X utf8 build_speaker_notes.py
Text: speaker_notes.py. Pictures: slides_png/NN.png, made by build_deck.py, so run that first after a change of the slides.
"""
import base64, html, io, os, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "speaker_notes_pdf")
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
from speaker_notes import NOTES, PEOPLE

CSS = """
@page { size: A4; margin: 12mm 13mm 14mm 13mm;
  @bottom-left { content: "__NAME__ · Phase-II Review-I · Team 05"; font: 8.5pt "Segoe UI"; color: #5b6675; }
  @bottom-right { content: counter(page) " / " counter(pages); font: 600 9pt "Segoe UI"; color: #12285a; } }
* { box-sizing: border-box; margin: 0; padding: 0; }
body { font: 10.5pt/1.4 "Segoe UI", sans-serif; color: #1b2330; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
h1 { font-size: 23pt; line-height: 1.15; color: #12285a; }
h1 + p { font-size: 11.5pt; color: #44505f; margin: 1mm 0 4mm; }
h4 { font-size: 8.5pt; letter-spacing: .06em; text-transform: uppercase; color: #5b3fa8; margin-bottom: .8mm; }
ul { padding-left: 5mm; } li { margin-bottom: .6mm; }
.part { font-size: 12.5pt; line-height: 1.45; background: #f4f6fc; border-left: 1.4mm solid #12285a; padding: 3mm 4mm; margin-bottom: 4mm; }
.two { display: grid; grid-template-columns: 1.25fr 1fr; gap: 6mm; margin-bottom: 4mm; }
.stuck { background: #e9f6ee; border-left: 1.4mm solid #1d7a46; padding: 2mm 3.5mm; margin-top: 3mm; }
.slide { break-inside: avoid; border-top: .5mm solid #12285a; padding-top: 2.4mm; margin-bottom: 6mm; }
.slide > header { display: flex; align-items: baseline; gap: 3mm; margin-bottom: 2.4mm; }
.slide > header b { font-size: 14pt; color: #12285a; white-space: nowrap; } .slide > header span { font-size: 12pt; font-weight: 600; flex: 1; }
.slide > header i { font-style: normal; font-weight: 600; font-size: 10.5pt; color: #fff; background: #12285a; border-radius: 3mm; padding: .4mm 3mm; white-space: nowrap; }
.body { display: grid; grid-template-columns: 60mm 1fr; gap: 5mm; }
.body img { width: 60mm; border: .25mm solid #c9d0de; display: block; margin-bottom: 2.4mm; }
.nopic { width: 60mm; height: 33.75mm; background: #e3e6ec; margin-bottom: 2.4mm; }
.say p { font-size: 13pt; line-height: 1.38; margin-bottom: 1mm; }
.ask { margin-top: 2.4mm; background: #f6f7fa; padding: 2mm 3mm; } .ask p { margin-bottom: 1mm; } .ask b { color: #12285a; }
.hand { margin-top: 2.4mm; background: #fff3dc; border-left: 1.4mm solid #d98a00; padding: 1.6mm 3mm; font-size: 12pt; }
.long { break-inside: auto; } .body, .ask, .hand, table, tr { break-inside: avoid; } .long > .hand:first-of-type { margin: 0 0 2.8mm; }
table { width: 100%; border-collapse: collapse; margin-top: 2.6mm; } th { text-align: left; font-size: 9pt; color: #fff; background: #12285a; padding: 1mm 2.4mm; }
td { vertical-align: top; padding: 1.5mm 2.4mm; border-bottom: .25mm solid #d5dae5; } td:first-child { white-space: nowrap; font-weight: 600; color: #12285a; } td:last-child { font-size: 12pt; line-height: 1.35; width: 51%; }
"""
esc = lambda s: html.escape(s, quote=False)
clock = lambda s: f"{s // 60}:{s % 60:02d}"


def picture(n):
    path = os.path.join(HERE, "slides_png", f"{n:02d}.png")
    if not os.path.exists(path):
        return '<div class="nopic"></div>'
    from PIL import Image
    with Image.open(path) as im:
        im = im.convert("RGB")
        im.thumbnail((1000, 1000))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=86)
    return f'<img src="data:image/jpeg;base64,{base64.b64encode(buf.getvalue()).decode()}">'


def slide(n):
    d = NOTES[n]
    before = f'<div class="hand"><b>Before the review:</b> {esc(d["before"])}</div>' if "before" in d else ""
    out = [f'<section class="slide{" long" if "steps" in d else ""}"><header><b>Slide {n}</b><span>{esc(d["title"])}</span><i>{clock(d["secs"])} min</i></header>{before}',
           f'<div class="body"><div>{picture(n)}<h4>Point at</h4><p>{esc(d["point"])}</p></div><div class="say"><h4>Say</h4>{"".join(f"<p>{esc(s)}</p>" for s in d["say"])}</div></div>']
    if "steps" in d:
        t, rows = 10, []
        for do, say, secs in d["steps"]:
            rows.append(f"<tr><td>{clock(t)}</td><td>{esc(do)}</td><td>{esc(say)}</td></tr>")
            t += secs
        out.append(f'<table><tr><th>Time</th><th>Do</th><th>Say</th></tr>{"".join(rows)}</table>')
    if "fallback" in d:
        out.append(f'<div class="hand"><b>If something goes wrong</b><ul>{"".join(f"<li>{esc(x)}</li>" for x in d["fallback"])}</ul></div>')
    out.append(f'<div class="ask"><h4>Likely questions</h4>{"".join(f"<p><b>{esc(q)}</b> {esc(a)}</p>" for q, a in d["ask"])}</div>')
    if d["handover"]:
        out.append(f'<div class="hand"><b>Hand over:</b> “{esc(d["handover"])}”</div>')
    return "".join(out) + "</section>"


def order(p):
    """Who speaks before and after each block of slides."""
    blocks = []
    for n in p["slides"]:
        if blocks and n == blocks[-1][-1] + 1:
            blocks[-1].append(n)
        else:
            blocks.append([n])
    who = lambda n: NOTES[n]["speaker"] if n in NOTES else None
    return "".join(f'<li><b>Slides {b[0]} to {b[-1]}.</b> {"Before you: " + who(b[0] - 1) + "." if who(b[0] - 1) else "You start the talk."} '
                   f'{"After you: " + who(b[-1] + 1) + "." if who(b[-1] + 1) else "You end the talk."}</li>' for b in blocks)


def page(p):
    total = sum(NOTES[n]["secs"] for n in p["slides"])
    nums = ", ".join(map(str, p["slides"]))
    top = (f'<h1>{esc(p["name"])}</h1><p>{p["roll"]} · slides {nums} · about {clock(total)} minutes of speaking</p>'
           f'<div class="part"><h4>Your part in simple words</h4>{esc(p["part"])}</div>'
           f'<div class="two"><div><h4>Learn these first</h4><ul>{"".join(f"<li>{esc(x)}</li>" for x in p["learn"])}</ul></div>'
           f'<div><h4>Your turn</h4><ul>{order(p)}</ul><div class="stuck"><h4>If you get stuck, say</h4>“{esc(p["if_stuck"])}”</div></div></div>')
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Speaker notes: {esc(p["name"])}</title><style>{CSS.replace("__NAME__", p["name"])}</style></head>'
            f'<body>{top}{"".join(slide(n) for n in p["slides"])}</body></html>')


def edge():
    for p in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Google\Chrome\Application\chrome.exe"):
        if os.path.exists(p):
            return p
    raise SystemExit("Microsoft Edge or Chrome is needed to print the PDF")


def build(p, tmp):
    import pymupdf
    src, pdf, out = os.path.join(tmp, p["file"] + ".html"), os.path.join(tmp, p["file"] + ".pdf"), os.path.join(OUT, p["file"] + ".pdf")
    with open(src, "w", encoding="utf8") as f:
        f.write(page(p))
    subprocess.run([edge(), "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={os.path.join(tmp, 'profile_' + p['file'])}", "--no-pdf-header-footer",
                    f"--print-to-pdf={pdf}", "file:///" + src.replace("\\", "/")], check=True, timeout=90, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    with pymupdf.open(pdf) as d:
        text, pages = " ".join(pg.get_text() for pg in d), len(d)
    missing = [n for n in p["slides"] if not re.search(rf"Slide {n}\b", text)]
    assert not missing, f"{p['name']}: slides {missing} are not in the PDF"
    with open(pdf, "rb") as a, open(out, "wb") as b:
        b.write(a.read())
    return f"{out}: {pages} pages"


def main():
    assert sorted(NOTES) == sorted(n for p in PEOPLE for n in p["slides"]), "every slide needs exactly one speaker"
    assert all(NOTES[n]["speaker"] == p["name"] for p in PEOPLE for n in p["slides"]), "speaker and slide list do not agree"
    os.makedirs(OUT, exist_ok=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp, ThreadPoolExecutor(4) as pool:
        for line in pool.map(lambda p: build(p, tmp), PEOPLE):
            print(line)


if __name__ == "__main__":
    main()
