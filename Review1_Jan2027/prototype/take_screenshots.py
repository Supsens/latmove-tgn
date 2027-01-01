"""Opens the real console in Edge and saves real screenshots to ../screenshots. Needs playwright.
usage: take_screenshots.py [strategy] [parts]   parts: day, drill, swarm, pages (default: all, one after the other)"""
import os, socket, subprocess, sys, tempfile, time
import requests
from playwright.sync_api import sync_playwright
H = os.path.dirname(os.path.abspath(__file__)); OUT = os.environ.get("SHOTS", os.path.join(H, "..", "screenshots")); os.makedirs(OUT, exist_ok=True)
strategy = sys.argv[1] if len(sys.argv) > 1 else "credential_switch"; parts = sys.argv[2:] or ["day", "drill", "swarm", "pages"]
with socket.socket() as s:
    s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
B = f"http://127.0.0.1:{port}"
pr = subprocess.Popen([os.path.expanduser("~/mp-env/Scripts/python.exe"), "-X", "utf8", os.path.join(H, "server.py"), "--port", str(port)], stdout=open(os.path.join(tempfile.gettempdir(), f"trail-shots-{port}.log"), "w"), stderr=subprocess.STDOUT, env=dict(os.environ, TRAIL_HOME=tempfile.mkdtemp()))
state = lambda: requests.get(B + "/api/state", timeout=20).json()
post = lambda u, **b: requests.post(B + u, json=b, timeout=60).json()
short = lambda a: {k: v for k, v in a.items() if k not in ("agents", "path")}


def until(g, done, limit):
    t = time.time()
    while time.time() - t < limit and not done():
        g.wait_for_timeout(300)


def day(g, shot, page):
    """Two hours of the real red-team day, with the answer key."""
    post("/api/load", network="lanl-redteam"); g.goto(B); g.wait_for_timeout(2500)
    post("/api/control", action="play", speed=1200); until(g, lambda: state()["clock"] - state()["t0"] >= 2.2 * 3600, 20)
    post("/api/control", action="pause"); g.wait_for_timeout(700); g.locator("#truth").evaluate("e => e.click()"); g.wait_for_timeout(900); shot("review"); s = state()
    print("red-team day:", s["counts"], [(c["title"], c["steps"], round(c["times"], 1)) for c in s["cases"]][:6]); print("review list:", [(r["host"], r["truth"]) for r in s["review"]])


def drill(g, shot, page):
    """One intruder on the quiet day: start, caught, the case."""
    post("/api/load", network="lanl-quiet"); g.goto(B); g.wait_for_timeout(1500); post("/api/control", action="play", speed=600); g.wait_for_timeout(5000); shot("live")
    g.click("#attack-open"); g.wait_for_timeout(700); shot("inject"); g.click(f"input[value={strategy}]"); g.click("#launch")
    until(g, lambda: any(x["caught_case"] for x in state()["injected"]), 30); g.wait_for_timeout(1500); shot("caught"); print("one intruder:", [short(a) for a in state()["injected"]])
    g.click("#drill-stop"); g.wait_for_timeout(6000); shot("case")


def swarm(g, shot, page):
    """24 agents on the quiet day: start, caught, the case, stopped. A swarm that is missed is started again, and the output says so."""
    for turn in range(4):
        post("/api/load", network="lanl-quiet"); post("/api/control", action="reset"); g.goto(B); g.wait_for_timeout(1500); post("/api/control", action="play", speed=1200); g.wait_for_timeout(3500)
        g.click("#attack-open"); g.wait_for_timeout(500); g.click("#who-swarm"); g.wait_for_timeout(400); shot("swarm-dialog"); g.click("#launch")
        until(g, lambda: any(x["caught_case"] or state()["clock"] > x["ends_at"] for x in state()["injected"]), 50); a = state()["injected"][0]; print("swarm:", short(a))
        if a["caught_case"]: break
        print("missed, started again")
    g.wait_for_timeout(1500); shot("swarm-caught"); g.click("#drill-stop"); g.wait_for_timeout(1500); shot("swarm-case")
    g.click("#stop"); g.wait_for_timeout(1000); until(g, lambda: state()["clock"] >= state()["injected"][0]["ends_at"] + 60, 40); post("/api/control", action="pause"); g.wait_for_timeout(1200); shot("swarm-stopped")
    print("after the response:", short(state()["injected"][0])); g.mouse.move(5, 880); page("overview"); shot("swarm-after")


def pages(g, shot, page):
    """The other pages, and an import of the Zeek example."""
    post("/api/load", network="lanl-quiet"); g.goto(B); g.wait_for_timeout(1500); post("/api/control", action="play", speed=1200); g.wait_for_timeout(5000); post("/api/control", action="pause")
    for n in ("machines", "results", "how"):
        page(n); shot(n)
    g.evaluate("document.getElementById('page').scrollTop = 900"); g.wait_for_timeout(300); shot("how-swarm")
    page("data"); g.click("[data-example='picodomain_zeek.zip']"); g.wait_for_selector(".box.good .button", timeout=60000); g.wait_for_timeout(900); shot("import"); g.click("#result .button"); g.wait_for_timeout(2500); shot("pico")


try:
    for _ in range(120):
        try:
            requests.get(B, timeout=1); break
        except requests.RequestException:
            time.sleep(.5)
    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge"); g = b.new_page(viewport=dict(width=1600, height=900), device_scale_factor=1.5); errs = []
        g.on("console", lambda m: errs.append(m.text) if m.type == "error" else None); g.on("pageerror", lambda e: errs.append(str(e)))
        shot = lambda n: g.screenshot(path=f"{OUT}/{n}.png"); page = lambda n, w=1200: (g.goto(f"{B}/#/{n}"), g.wait_for_timeout(w))
        for n in parts:
            dict(day=day, drill=drill, swarm=swarm, pages=pages)[n](g, shot, page)
        print("browser errors:", errs); b.close()
finally:
    pr.terminate()
