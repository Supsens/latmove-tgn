"""Opens the real console in Edge and saves real screenshots to ../screenshots. Needs playwright. usage: take_screenshots.py [strategy]"""
import os, subprocess, sys, tempfile, time
import requests
from playwright.sync_api import sync_playwright
H = os.path.dirname(os.path.abspath(__file__)); OUT = os.environ.get("SHOTS", os.path.join(H, "..", "screenshots")); os.makedirs(OUT, exist_ok=True)
strategy = sys.argv[1] if len(sys.argv) > 1 else "admin_theft"; B = "http://127.0.0.1:8073"
pr = subprocess.Popen([os.path.expanduser("~/mp-env/Scripts/python.exe"), "-X", "utf8", os.path.join(H, "server.py"), "--port", "8073"], stdout=open(os.path.join(tempfile.gettempdir(), "trail-shots.log"), "w"), stderr=subprocess.STDOUT, env=dict(os.environ, TRAIL_HOME=tempfile.mkdtemp()))
state = lambda: requests.get(B + "/api/state", timeout=20).json()
post = lambda u, **b: requests.post(B + u, json=b, timeout=60).json()
try:
    for _ in range(80):
        try:
            requests.get(B, timeout=1); break
        except requests.RequestException:
            time.sleep(.5)
    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge"); g = b.new_page(viewport=dict(width=1600, height=900), device_scale_factor=1.5); errs = []
        g.on("console", lambda m: errs.append(m.text) if m.type == "error" else None); g.on("pageerror", lambda e: errs.append(str(e)))
        shot = lambda n: g.screenshot(path=f"{OUT}/{n}.png"); page = lambda n, w=1200: (g.goto(f"{B}/#/{n}"), g.wait_for_timeout(w))
        post("/api/load", network="lanl-redteam"); g.goto(B); g.wait_for_timeout(2500)
        post("/api/control", action="play", speed=1200); t = time.time()
        while time.time() - t < 20 and state()["clock"] - state()["t0"] < 2.2 * 3600:
            g.wait_for_timeout(300)
        post("/api/control", action="pause"); g.wait_for_timeout(700); g.locator("#truth").evaluate("e => e.click()"); g.wait_for_timeout(900); shot("review"); s = state()
        print("red-team day:", s["counts"], [(c["title"], c["steps"], round(c["times"], 1)) for c in s["cases"]][:6]); print("review list:", [(r["host"], r["truth"]) for r in s["review"]]); g.locator("#truth").evaluate("e => e.click()")
        post("/api/load", network="lanl-quiet"); g.wait_for_timeout(1500); post("/api/control", action="play", speed=600); g.wait_for_timeout(5000); shot("live")
        g.click("#attack-open"); g.wait_for_timeout(700); shot("inject"); g.click(f"input[value={strategy}]"); g.click("#launch"); t = time.time()
        while time.time() - t < 30 and not any(x["caught_case"] for x in state()["injected"]):
            g.wait_for_timeout(300)
        g.wait_for_timeout(1500); post("/api/control", action="pause"); g.wait_for_timeout(1200); shot("caught"); s = state(); print("quiet day:", s["counts"], s["injected"])
        g.click(".drill a.button"); g.wait_for_timeout(6000); shot("case")
        for n in ("machines", "results", "how"):
            page(n); shot(n)
        page("data"); g.click("[data-example='picodomain_zeek.zip']"); g.wait_for_selector(".box.good .button", timeout=60000); g.wait_for_timeout(900); shot("import"); g.click("#result .button"); g.wait_for_timeout(2500); shot("pico")
        print("browser errors:", errs); b.close()
finally:
    pr.terminate()
