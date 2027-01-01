"""The easy guide: TRAIL in 15 pages, one idea per page, for somebody who starts from zero.

    C:\\Users\\nitro\\mp-env\\Scripts\\python.exe -X utf8 build_easy.py        (writes TRAIL_Easy_Guide.pdf)

Measured numbers are read from ../results/summary.json. The printing is the same as in build_guide.py (Edge, headless).
"""
import json, os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
OUT = os.path.join(HERE, "TRAIL_Easy_Guide.pdf"); HTML = sys.argv[1] if len(sys.argv) > 1 else None
S = json.load(open(os.path.join(ROOT, "results", "summary.json"), encoding="utf8"))
INK, BLUE, MUTED, RED, GREEN, GREY, NAVY = "#1b2330", "#2a78d6", "#5b6675", "#c9431f", "#1d7a4a", "#9aa4b1", "#14233a"

# ---------------------------------------------------------------- numbers
pc = lambda v, d=0: f"{100 * v:.{d}f}%"
row = lambda rows, m: next(r for r in rows if r["method"] == m)
near20 = min(S["lanl"]["budget"], key=lambda r: abs(r["requested"] - 20))
hops, hops0 = pc(row(S["chains"]["methods"], "TRAIL")["hops_recovered"]), pc(row(S["chains"]["methods"], "Alert, then link")["hops_recovered"])
U, C = S["netflow"]["unsw"]["known_route"], S["netflow"]["cicids2018"]["known_route"]
ut, ug, ct, cg = (f"{row(r, m)['ap']:.2f}" for r, m in ((U, "TRAIL"), (U, "Plain TGN"), (C, "TRAIL"), (C, "Plain TGN")))
Z = S["swarm"]; G = Z["groups"]["no_path"]; uot, uog = (f"{row(S['netflow']['unsw']['raw'], m)['ap']:.2f}" for m in ("TRAIL", "Plain TGN")); sw0, sw1 = pc(G["path20"]["mean"]), pc(G["trail"]["mean"]); ch0, ch1 = pc(Z["chains"]["path20"]["mean"]), pc(Z["chains"]["either"]["mean"])
stop = {t: pc(G["prevented"][f"lock+check|{t}"]) for t in (0, 60, 300, 900)}; lock0 = pc(G["prevented"]["lock|0"]); price = {k: f"{Z['cost'][k]['median']:.0f}" for k in ("checked", "locked", "isolated")}
week = [pc(w["rate"]["mean"]) for w in Z["by_week"]]; top10 = pc(next(r for r in S["lanl"]["host_days"] if r["method"] == "TRAIL" and r["budget"] == 10)["covered"])
asked, real, red = f"{near20['requested']:.0f}", f"{near20['alarms_per_day']:.1f}", pc(near20["red_covered"], 1)


# ---------------------------------------------------------------- drawing
def T(x, y, s, size=15, w=400, c=INK, a="middle"):
    return f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{w}" fill="{c}" text-anchor="{a}">{s}</text>'


def R(x, y, w, h, f="#fff", s=BLUE, r=8, sw=1.6):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{f}" stroke="{s}" stroke-width="{sw}"/>'


def A(x1, y1, x2, y2, c=INK, w=2.4):
    return f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{c}" stroke-width="{w}" marker-end="url(#m{c[1:]})"/>'


def svg(h, *parts):
    m = "".join(f'<marker id="m{c[1:]}" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="5.5" markerHeight="5.5" orient="auto"><path d="M0 0L8 4L0 8z" fill="{c}"/></marker>' for c in (INK, BLUE, RED, GREEN, GREY, "#ff8a66"))
    return f'<svg viewBox="0 0 640 {h}"><defs>{m}</defs>{"".join(parts)}</svg>'


def door(x, y, name, c=BLUE, f="#eaf2fc", sub=""):
    return R(x, y, 62, 92, f, c, 4, 2) + f'<circle cx="{x + 50}" cy="{y + 48}" r="3.6" fill="{c}"/>' + T(x + 31, y + 112, name, 14.5, 600) + (T(x + 31, y + 129, sub, 12.5, 400, MUTED) if sub else "")


def man(x, y, c=RED, k=1.0):
    return f'<g transform="translate({x} {y}) scale({k})"><circle cx="0" cy="0" r="10" fill="{c}"/><path d="M-15 38q0 -25 15 -25t15 25z" fill="{c}"/></g>'


def lines(x, y, rows, size=14, c=INK, a="middle", step=1.32, w=400):
    return "".join(T(x, y + i * size * step, r, size, w, c, a) for i, r in enumerate(rows))


def table(head, rows, widths=()):
    col = "".join(f'<col style="width:{w}%">' for w in widths)
    return f"<table><colgroup>{col}</colgroup>" + ("<tr>" + "".join(f"<th>{h}</th>" for h in head) + "</tr>" if head else "") + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows) + "</table>"


def box(kind, title, text):
    return f'<div class="box {kind}"><b>{title}</b>{text}</div>'


PAGES = []
def page(title, body, one):
    n = len(PAGES) + 2
    PAGES.append(f'<section class="pg"><h1>{title}</h1><div class="bd">{body}</div><div class="one"><b>In one line</b>{one}</div><p class="no"><span>TRAIL made easy</span><span>{n}</span></p></section>')


# ---------------------------------------------------------------- 2. the problem
names = [("Laptop", "gets in"), ("File room", "step 1"), ("Admin room", "step 2"), ("Safe", "step 3")]
page("One stolen card, many doors", f"""
<p>Think of an office building. Every worker has a key card. The card opens some doors.</p>
<p>A thief steals <b>one</b> card and opens a door. Behind it they find another card. They open the next door. Then the next.</p>
{svg(165, man(38, 42), *[door(100 + 150 * i, 6, a, RED if i == 3 else BLUE, "#fdece7" if i == 3 else "#eaf2fc", b) for i, (a, b) in enumerate(names)], *[A(166 + 150 * i, 52, 244 + 150 * i, 52, RED) for i in range(3)], A(58, 52, 94, 52, RED))}
<p>Every door opens <b>normally</b>, because the card is real. So no alarm rings.</p>
<p>In a company network it is the same:</p>
{table(["In the building", "In the network"], [["A door is opened", "A <b>login</b>"], ["A key card", "An <b>account</b> (user name and password)"], ["A room", "A <b>computer</b>"], ["A thief goes from room to room", "An intruder goes from computer to computer. This is called <b>lateral movement</b>."]], (42, 58))}
<p>Our system is called <b>TRAIL</b>. It is like a security guard who knows everybody's habits and who remembers every door.</p>
{box("blue", "Why is this hard?", "The company in our data made 370 million logins in 58 days. Nobody can read them all. And the intruder uses real passwords, so each login looks fine.")}""",
     "One login looks normal. The <b>chain</b> of logins is the attack.")

# ---------------------------------------------------------------- 3. words
page("Twelve words you need", "<p>Read this page twice. Every other page uses these words.</p>" + table(["Word", "What it means"], [
    ["<b>Login</b>", "Somebody opens a computer with an account. One door opened with a card."],
    ["<b>Account</b>", "A user name with its password. The key card."],
    ["<b>Host</b>", "Any computer in the network. A room."],
    ["<b>Lateral movement</b>", "An intruder moves from computer to computer with stolen accounts."],
    ["<b>Graph</b>", "A map. Computers are dots, logins are arrows."],
    ["<b>Neural network</b>", "A program that learns from examples by adjusting many small numbers."],
    ["<b>Temporal graph network (TGN)</b>", "A neural network for a map that changes with time. It has a memory."],
    ["<b>Surprise</b>", "How badly the model guessed a login. Odd login, high surprise."],
    ["<b>p-value</b>", "How often we see something this odd. 0.001 means once in 1,000 times."],
    ["<b>Evidence</b>", "Suspicion, as a number. It adds up along a path."],
    ["<b>Alert budget</b>", "How many alarms a day the security person can check."],
    ["<b>AI agent swarm</b>", "Many AI programs that work together on one goal."]], (34, 66)) + box("blue", "A good trick", "Cover the right side with your hand. Explain each word aloud in your own words."),
     "Graph = who visits whom. Temporal = when. Neural network = learns the habits.")

# ---------------------------------------------------------------- 4. how it works
ST = [("1", "Graph builder", ["Draws the map: computers", "are dots, logins are arrows."], BLUE), ("2", "Memory (TGN)", ["Remembers the habits of every", "computer and every account."], BLUE), ("3", "Surprise", ["Asks: usual card for this room?", "Usual next room? Usual way?"], BLUE),
      ("4", "Calibrator", ["Asks: how often do I see", "something this odd?"], "#5b3fa8"), ("5", "Two alarm rules", ["Adds odd steps on one path.", "Counts odd steps everywhere."], "#5b3fa8"), ("6", "Case", ["Writes a report with the path", "and reasons. A person decides."], "#5b3fa8")]
pos = [(0, 0), (220, 0), (440, 0), (440, 150), (220, 150), (0, 150)]
page("How the guard works: six steps", f"""
<p>Every login goes through six steps. Our laptop checks about 81,000 login records a second.</p>
{svg(262, *[R(x, y + 8, 200, 104, "#fff", c) + R(x, y + 8, 200, 32, c, c) + T(x + 100, y + 30, f"{n}. {h}", 16, 600, "#fff") + lines(x + 100, y + 65, t, 13.2) for (n, h, t, c), (x, y) in zip(ST, pos)], A(201, 60, 218, 60), A(421, 60, 438, 60), A(540, 114, 540, 155), A(439, 210, 422, 210), A(219, 210, 202, 210))}
<p><b>Steps 2 and 3 are the neural network.</b> Step 1 only draws the map. The network learns only from normal days. We never show it an attack.</p>
<p><b>Steps 4 to 6 are counting and adding.</b> They turn many small surprises into a few alarms.</p>
{table(["Step", "What the guard thinks"], [["1 and 2", "“I know this building. Asha goes to the file room every morning.”"], ["3", "“Asha's card in the admin room? That is odd.”"], ["4", "“I see something this odd once in 1,000 times.”"], ["5", "“And the last two doors were odd too, and they are connected.”"], ["6", "“Here is my report. Please look.”"]], (16, 84))}
<p><b>What is new?</b> Mainly step 5. To the best of our knowledge, nobody before us moved this kind of evidence along a login map, with an alarm line set from an alert budget.</p>""",
     "The network finds odd logins. The two rules decide when odd is enough for an alarm.")

# ---------------------------------------------------------------- 5. worked example
B = [(9, 26), (63, 62), (522, 128)]; base = 176
page("Three small clues make one alarm", f"""
<p>This is the heart of our project. The numbers here are <b>invented</b>, so that the sum is easy.</p>
{svg(232, f'<line x1="40" y1="{base}" x2="600" y2="{base}" stroke="{INK}" stroke-width="1.5"/>', *[f'<rect x="{90 + 170 * i}" y="{base - h}" width="96" height="{h}" rx="4" fill="{RED if v > 200 else BLUE}"/>' + T(138 + 170 * i, base - h - 9, str(v), 21, 600, RED if v > 200 else INK) + T(138 + 170 * i, base + 20, f"Door {i + 1}", 15, 600) + T(138 + 170 * i, base + 38, ("odd", "odd, starts at door 1", "odd, starts at door 2")[i], 13.2, 400, MUTED) for i, (v, h) in enumerate(B)],
     f'<line x1="40" y1="{base - 94}" x2="600" y2="{base - 94}" stroke="{INK}" stroke-width="1.8" stroke-dasharray="7 5"/>', T(42, base - 102, "Alarm line: 200", 14.5, 600, INK, "start"))}
<p class="cap">Evidence after every door. The bars are not to scale.</p>
<ol><li><b>Door 1 is a little odd.</b> Evidence: 9. Far below the line. No alarm.</li>
<li><b>Door 2 is a little odd too</b>, and it starts where door 1 ended. So it takes the old evidence with it. Now 63.</li>
<li><b>Door 3 is odd again.</b> Now 522. That is above 200. <b>Alarm.</b></li></ol>
<p>No single door was enough. Three odd doors in three different places would also not be enough. But three odd doors on <b>one path</b> are.</p>
{box("green", "Think like the guard", "One odd door: maybe a new colleague. Two odd doors in a row: hm. Three odd doors in a row, each one starting where the last one ended: call somebody.")}
{box("blue", "Where does the line 200 come from?", "This small company has 2,000 logins a day. The guard can check 10 alarms a day. <b>2,000 ÷ 10 = 200.</b> So the person chooses the number of alarms, and the line follows from it.")}""",
     "Suspicion travels with the intruder, so weak clues on one path add up.")

# ---------------------------------------------------------------- 6. title
page("What our title means", f"""
<p class="ti">“Temporal Graph Neural Network for Detecting <b>Multi-Stage Lateral Movement</b> and <b>Generalizing to Unseen Network Attacks</b>”</p>
<p>The first words are the tool: a map with time, and a network that learns it. The rest are <b>two promises</b>.</p>
<div class="two"><div class="card"><h2>1. Multi-stage lateral movement</h2>{svg(150, *[A(a, b, c, d, RED, 5) for a, b, c, d in ((96, 122, 192, 50), (230, 46, 306, 110), (346, 110, 430, 50))], *[f'<circle cx="{x}" cy="{y}" r="22" fill="#fff" stroke="{RED}" stroke-width="5"/>' for x, y in ((78, 128), (210, 38), (328, 124), (452, 38))], T(560, 92, "1 alarm", 30, 600, RED))}
<p>An attack in many steps.</p><p>We do not judge each step alone. Each step hands its suspicion to the next one.</p><p><b>Tested:</b> we planted attacks with a known path. TRAIL rebuilds <b>{hops}</b> of their steps. The usual way rebuilds {hops0}.</p></div>
<div class="card"><h2>2. Unseen network attacks</h2>{svg(150, *[f'<circle cx="{70 + 62 * (i % 5)}" cy="{45 + 62 * (i // 5)}" r="17" fill="#cfe0f6" stroke="{BLUE}" stroke-width="4"/>' for i in range(10)], f'<circle cx="480" cy="76" r="24" fill="{RED}"/>', T(480, 136, "odd", 30, 600, RED))}
<p>An attack that we never showed to the model.</p><p>We teach it only normal habits. A new trick breaks a habit, so it looks odd too.</p><p><b>Tested:</b> 9 kinds of attack in one data set and 14 in another. None was used for learning.</p></div></div>
{box("orange", "Say it honestly", f"<b>Promise 1:</b> three times better than the usual way, but more than half of the steps are still missed.<br><b>Promise 2:</b> only partly kept. On UNSW (attackers on usual routes) we beat a plain TGN: {ut} against {ug}. On CICIDS2018 we lose: {ct} against {cg}. Page 10 explains more.")}""",
     "Many steps: we join them. New attacks: we learn what is normal, not what attacks look like.")

# ---------------------------------------------------------------- 7. swarm
P1 = [(28, 110), (76, 40), (124, 110), (172, 40), (220, 110)]
page("New: a swarm of AI agents", f"""
<p>An <b>AI agent</b> is a program that plans and acts by itself. A <b>swarm</b> is many agents with one goal.</p>
{svg(160, T(124, 14, "One intruder: a path", 15, 600), *[A(a + (c - a) * .17, b + (d - b) * .17, a + (c - a) * .82, b + (d - b) * .82, RED) for (a, b), (c, d) in zip(P1, P1[1:])], *[f'<circle cx="{x}" cy="{y}" r="10" fill="#fff" stroke="{RED}" stroke-width="2.4"/>' for x, y in P1], f'<line x1="275" y1="5" x2="275" y2="150" stroke="{GREY}" stroke-dasharray="4 4"/>', T(460, 14, "A swarm: no path", 15, 600), *[f'<circle cx="{312 + 84 * i}" cy="{40 + 33 * j}" r="8" fill="#fff" stroke="#5b3fa8" stroke-width="2.2"/><circle cx="{352 + 84 * i}" cy="{40 + 33 * j}" r="8" fill="#fff" stroke="#5b3fa8" stroke-width="2.2"/><line x1="{321 + 84 * i}" y1="{40 + 33 * j}" x2="{343 + 84 * i}" y2="{40 + 33 * j}" stroke="#5b3fa8" stroke-width="2.2"/>' for i in range(4) for j in range(4)])}
<p>Imagine 24 strangers. Each opens only <b>one or two doors</b>, each with their own stolen card. No door is connected to another. So there is no path, and our first rule sees almost nothing.</p>
<p>So the guard got a <b>second rule: count</b>.</p>
<ol><li>How many odd doors were opened in the last 30 minutes, in the whole building?</li><li>Compare this with similar hours of the last week.</li><li>If no similar hour had so many: <b>alarm</b>.</li></ol>
{table(["12 or 24 agents", "Attacks found"], [["Rule 1 alone (follow the path)", f"<b>{sw0}</b>"], ["Rule 2 (count)", f"<b>{sw1}</b>"]], (60, 40))}
{box("orange", "Why this matters now", "In July 2026, AI agents that had left a security test at OpenAI broke into the company Hugging Face. A report says that about 700 agents took part and shared stolen login data on a message board. <b>Never say “OpenAI attacked Hugging Face”.</b> That is wrong.")}""",
     "A swarm has no path to follow, so we count odd logins that come at the same time.")

# ---------------------------------------------------------------- 8. stop
SB = [("at once", 0), ("after 1 minute", 60), ("after 5 minutes", 300), ("after 15 minutes", 900)]
page("How to stop a swarm", f"""
<p>Finding a swarm is not enough. It is fast. The guard can do three things:</p>
{table(["What you can do", "Good", "Bad"], [["<b>Lock</b> the stolen cards", "Simple", f"The next agents use other cards. Alone it prevents only {lock0}."], ["<b>Second factor</b>: the guard calls the owner before an odd door opens", "Also stops agents that we have not seen yet", "An honest person may be asked too"], ["<b>Disconnect</b> the rooms", "Nobody can go on from there", "Everybody in these rooms is cut off"]], (38, 29, 33))}
<p class="cap l">Lock and second factor together: how many logins of a caught swarm are prevented?</p>
{svg(150, *[T(150, 24 + 36 * i, n, 15.5, 400, INK, "end") + f'<rect x="164" y="{7 + 36 * i}" width="{6.2 * float(stop[t][:-1]):.0f}" height="25" rx="4" fill="{GREEN if i == 0 else "#7bb596" if i < 3 else GREY}"/>' + T(174 + 6.2 * float(stop[t][:-1]), 25 + 36 * i, stop[t], 17, 600, INK, "start") for i, (n, t) in enumerate(SB)])}
<p>After 15 minutes most of the attack is over. So <b>every minute counts</b>.</p>
<p>Honest people pay a small price too. In a typical case, in the next hour: a second factor is asked for {price["checked"]} normal login. Locking stops {price["locked"]} normal logins. Disconnecting stops {price["isolated"]}.</p>
{box("blue", "TRAIL never locks anything in a real network", "It shows a list and writes a script. An administrator reads it and decides. In a practice attack the console plays out what would have happened.")}""",
     f"Act at once and you stop {stop[0]} of a caught swarm's logins. Wait 15 minutes and it is only {stop[900]}.")

# ---------------------------------------------------------------- 9. data
page("What we tested it on", f"""
<p>To trust a guard, you test them in more than one building. Each data set answers a different question.</p>
{table(["Data", "What it is", "Question"], [["<b>LANL</b>", "A real company network. 58 days, 370 million logins, and a real break-in exercise.", "Does it work in real life?"], ["<b>UNSW</b>", "2.4 million network connections with 9 kinds of attack.", "Does it notice new attacks?"], ["<b>CICIDS2018</b>", "20 million connections with 14 kinds of attack.", "The same, but bigger"], ["<b>Planted attacks</b>", "72 attacks that we added to real LANL traffic. We know every step.", "Can it rebuild the path?"], ["<b>Simulated swarms</b>", f"{Z['swarms']} swarms that we added to real LANL traffic.", "Can it see a swarm?"]], (22, 50, 28))}
<p>We also followed two strict rules, like in an exam:</p>
{svg(112, R(0, 18, 120, 52, "#eaf2fc"), T(60, 41, "Learn", 16, 600), T(60, 59, "first 34 hours", 13), R(130, 18, 200, 52, "#efeafb", "#5b3fa8"), T(230, 41, "Practice", 16, 600), T(230, 59, "days 2 to 7", 13), R(340, 18, 300, 52, NAVY, NAVY), T(490, 41, "Final exam", 16, 600, "#fff"), T(490, 59, "days 8 to 29", 13, 400, "#fff"), T(0, 98, "LANL time line (not to scale). The attack begins after the learning part.", 13.5, 400, MUTED, "start"))}
<ol><li><b>Learn only from normal days.</b> The model never sees an attack while it learns.</li><li><b>Practise first, then one final exam.</b> We changed our design only on the practice days. Then we ran the final days and did not change it again.</li></ol>
<p>The swarm rule was added later, when we already knew the results of rule 1. We say this in the paper. But we wrote this rule down before we saw any swarm result of the final days.</p>""",
     "Real logins, two sets with new attacks, and attacks that we planted ourselves.")

# ---------------------------------------------------------------- 10. numbers
page("Eight numbers to remember", f"""
<p>If you forget everything else, remember these. Good news is green. Bad news is red. Say both.</p>
{table(["Number", "What it means"], [
    [f'<b class="g">{hops}</b> against {hops0}', "Steps of planted attacks that we rebuild. The usual way, alarm first and link later, rebuilds far fewer."],
    [f'<b class="g">{asked} asked, {real} got</b>', f"We allowed {asked} alarms a day. We measured {real}. The limit holds."],
    [f'<b class="g">{top10}</b> against 0%', "A person checks the 10 oddest computers a day. This finds that share of the real LANL attack logins. The other methods find none."],
    [f'<b class="g">{ut}</b> against {ug}', "UNSW, new attacks on usual routes. Our score against a plain TGN. 1 is perfect."],
    [f'<b class="r">{ct}</b> against {cg}', "CICIDS2018, new attacks. Here the plain TGN is <b>better</b> than we are."],
    [f'<b class="g">{sw0} to {sw1}</b>', "Swarms of 12 or 24 agents found: rule 1 alone, then the new rule 2."],
    [f'<b class="g">{ch0} to {ch1}</b>', "Attacks by one intruder found: rule 1 alone, then both rules together."],
    [f'<b class="g">{stop[0]}</b>, later {stop[900]}', "Logins of a caught swarm that we prevent: at once, and after 15 minutes."]], (31, 69))}
<p class="cap l">The scores for new attacks are “average precision”. It asks: are the attacks at the top of the list? 1 is perfect.</p>
{box("orange", "Careful with two numbers", f"<b>UNSW:</b> in the original files the attackers use strange addresses. That test is easy, and there a plain TGN is better: {uog} against our {uot}. So we also tested with usual addresses. That is the {ut}. Always say both.<br><b>{top10}:</b> this is one single catch, one attacker computer on one day. It is a good sign, not a proof.")}""",
     "Most numbers are good, one is a clear loss, and we say so ourselves.")

# ---------------------------------------------------------------- 11. limits
page("What does not work yet", f"""
<p>Our guard is good, but not perfect. The panel will trust you more if you say this <b>before</b> they ask.</p>
{table(["Weak point", "In simple words"], [
    ["<b>The real LANL attackers are mostly missed</b>", f"Only {red} of their logins are inside our cases. They worked from one computer and did the same thing again and again. Our guard gets used to repeats."],
    ["<b>An intruder who behaves normally</b>", "If a thief uses the usual card, at the usual door, at the usual time, nothing is odd."],
    ["<b>The swarms are simulated</b>", "We have no log of a real AI agent attack. We added made-up login records to real traffic."],
    ["<b>The swarm rule gets weaker</b>", f"It found {week[0]} in the first test week and {week[-1]} in the last. One noisy hour makes the record too high for a week."],
    ["<b>XGBoost is better if you have attack examples</b>", "It learns from known attacks. Most companies do not have such examples. We need none."],
    ["<b>No real company has used it</b>", "It runs on our laptop with real recorded logins."]], (36, 64))}
{box("orange", "The paper is NOT submitted", "Say: “The manuscript is prepared in IEEE format. It is not yet submitted. Our target is IEEE CSR 2027, with the deadline on 9 March 2027, after our guide approves.”")}
{box("blue", "A good sentence for hard questions", "“Yes, that is a limit. We measured it, and it is the first thing we work on next.”")}""",
     "We limit false alarms. We do not promise to catch every attack.")

# ---------------------------------------------------------------- 12. since phase I
page("What changed since Phase I", f"""
<p>In Phase I our guard looked very good. But the test was too easy. We found this ourselves.</p>
{svg(186, R(0, 8, 290, 168, "#fdece7", RED), T(145, 36, "Phase I", 18, 600), T(145, 74, "0.73 to 0.75", 27, 600), T(145, 95, "on a small sample that we picked", 13.5, 400, MUTED), T(145, 134, "0.016 to 0.069", 27, 600, RED), T(145, 155, "when every login was put back", 13.5, 400, MUTED), A(298, 92, 340, 92, INK, 4), R(350, 8, 290, 168, "#e9f6ef", GREEN), T(495, 36, "Now: TRAIL", 18, 600), *[T(372, 63 + 24 * i, "✓  " + t, 14.5, 400, INK, "start") for i, t in enumerate(("Tested on every login", "Learns only normal days", "You choose the alarms a day", "Follows the path step by step", "Also sees swarms"))])}
<p>Why did the score fall? Finding 20 red balls among 100 is easy. Finding them among <b>millions</b> is hard, and real life is like that. Then even a small mistake gives thousands of false alarms. The old system raised about 200,000.</p>
{table(["Before", "Now"], [["Learned from a sample full of attacks", "Learns from normal logins only"], ["Alarm line was fixed on that sample", "The person sets the number of alarms a day"], ["Memory for computers only", "Memory for computers and accounts"], ["Built the path only from alarms", "Every step passes its evidence on"], ["One main data set", "Three public data sets, planted attacks and swarms"]], (50, 50))}
{box("blue", "If they ask: “So was Phase I wrong?”", "“The code worked, but the test was not like real life. We found the problem, and we rebuilt the system and the test.”")}""",
     "The old test was too easy. We fixed the test first, then the system.")

# ---------------------------------------------------------------- 13. prototype
shot = lambda n: "file:///" + os.path.join(ROOT, "screenshots", n + ".png").replace("\\", "/")
page("The prototype, click by click", f"""
<p>Double-click <b>Start-Prototype.cmd</b>. Keep the black window open. At the top, choose “Quiet day”. Then:</p>
<div class="two t13"><div><ol><li>Click <b>Play</b>. Real logins run over the map.</li><li><b>Simulate an attack</b>, then <b>Start the attack</b>. Wait about 20 seconds.</li><li>TRAIL stops by itself: “Attack caught”. Click <b>Stop the attack</b>. The case opens.</li></ol></div>
<div><ol start="4"><li>Show the path. On the right click <b>Stop the attack</b> again, then <b>Confirmed attack</b>.</li><li><b>Simulate an attack</b>, <b>Swarm of AI agents</b>, <b>Start the swarm</b>. Wait 5 to 10 seconds.</li><li>Click <b>Stop the swarm</b>, and once more on the right. Read out how many logins were prevented.</li></ol></div></div>
<img src="{shot('caught')}"><p class="cap">After click 2. The red row on top is the truth. The red dots are what TRAIL found.</p>
<img src="{shot('swarm-stopped')}"><p class="cap">After click 6. The tall red bar is now. The small bars are the last week.</p>""",
     "Real logins, a made-up attack, one clear case, and a person who decides.")

# ---------------------------------------------------------------- 14. questions
QA = [("What does your project do?", "It finds intruders who are already inside a network and move from computer to computer. It joins small odd logins into one clear case."),
      ("Where is the neural network?", "Steps 2 and 3. It is a temporal graph network: it has a memory for every computer and account. It tells us how surprising a login is."),
      ("What is new in your work?", "To the best of our knowledge: evidence that moves along a login map with an alarm line from an alert budget, and swarm detection, tested with simulated swarms inside real logins."),
      ("What is your base paper?", "Duan and others, IEEE Transactions on Information Forensics and Security, 2024. It finds attacks with a graph that changes with time. It needs attack labels. We do not."),
      ("How can it find attacks it never saw?", "It learns normal habits. A new attack breaks habits, so it looks odd."),
      ("How do you avoid too many alarms?", f"The person says how many alarms a day they can check. The alarm line follows from that. We asked for {asked} and measured {real}."),
      ("Did you catch the real LANL attackers?", f"Mostly no. Only {red} of their logins are in our cases. But if a person checks the 10 oddest computers a day, {top10} are found. That is one single catch, not a proof."),
      ("Is XGBoost not better?", "With attack examples, yes. Most companies have none. We learn without them."),
      ("What is an AI agent swarm?", "Many AI programs with one goal. Each makes only one or two logins, so no path exists. We count odd logins that come at the same time."),
      ("Are the swarms real?", "No. They are simulated records inside real traffic. We know of no public login log of a real one."),
      ("Does it block the attacker?", "Not by itself. It shows what to lock and writes a script. A person decides, because a wrong block can stop real work."),
      ("Is the paper published?", "No. It is prepared but not submitted. The target is IEEE CSR 2027, deadline 9 March 2027.")]
page("Twelve likely questions", "<p>Give the short answer first. Then stop. If you do not know, say: “I am not sure. I will check and tell you.”</p>" + "".join(f'<div class="qa"><span>{i}</span><div><b>{q}</b><p>{a}</p></div></div>' for i, (q, a) in enumerate(QA, 1)),
     "Short answer, one example, stop. Never invent a number.")

# ---------------------------------------------------------------- 15. cheat sheet
page("Cheat sheet: keep this page with you", f"""
<div class="two cheat"><div>
<h2>The idea</h2><p>Not one bad login, but a <b>trail</b> of slightly odd, connected logins.</p>
<h2>Six steps</h2><p>Map → memory → surprise → how rare? → two alarm rules → case.</p>
<h2>Three questions per login</h2><p>Usual account for this computer?<br>Usual next computer?<br>Usual way to log in?</p>
<h2>Rule 1: follow the path</h2><p>Evidence adds up from step to step. 9, 63, 522. Line 200. Alarm.<br>Line = logins a day ÷ alarms a day.</p>
<h2>Rule 2: count</h2><p>Odd logins in 30 minutes. More than in the 72 most similar hours of the last week? Alarm.</p>
<h2>Stop it</h2><p>Lock, second factor, disconnect. A person decides.</p></div><div>
<h2>Numbers</h2><p>Steps rebuilt: <b>{hops}</b>, usual way {hops0}<br>Alarms: {asked} asked, <b>{real}</b> got<br>10 checks a day: <b>{top10}</b>, others 0%<br>UNSW, usual routes: <b>{ut}</b>, plain TGN {ug}<br>UNSW, original: {uot}, plain TGN <b>{uog}</b><br>CICIDS2018: {ct}, plain TGN <b>{cg}</b><br>Swarms found: {sw0}, now <b>{sw1}</b><br>One intruder: {ch0}, now <b>{ch1}</b><br>Stopped at once: <b>{stop[0]}</b>, after 15 min {stop[900]}</p>
<h2>Data</h2><p>LANL: real, 370 million logins, 58 days.<br>UNSW: 9 kinds of attack.<br>CICIDS2018: 14 kinds of attack.<br>72 planted attacks, {Z['swarms']} swarms.</p>
<h2>Say it honestly</h2><p>Real LANL attackers mostly missed ({red}).<br>Swarms are simulated.<br>XGBoost with labels is better.<br>Paper <b>not submitted</b>.</p></div></div>
{table(["Never say", "Say this"], [["“It catches every attack.”", "“It limits false alarms. It can miss attacks.”"], ["“Our paper is published.”", "“It is prepared, not yet submitted.”"], ["“We are the first.”", "“To the best of our knowledge.”"], ["“OpenAI attacked Hugging Face.”", "“AI agents that had left a test at OpenAI broke into Hugging Face.”"]], (36, 64))}""",
     "We do not look for a bad login. We look for odd logins that belong together.")

# ---------------------------------------------------------------- cover and print
CSS = """
@page { size: A4; margin: 0; } * { box-sizing: border-box; } html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { font: 12pt/1.47 "Segoe UI", sans-serif; color: #1b2330; margin: 0; }
.pg { width: 210mm; height: 296.9mm; padding: 15mm 18mm 9mm; display: flex; flex-direction: column; break-after: page; } .pg > * { flex: none; }
h1 { font-size: 25pt; line-height: 1.2; font-weight: 600; margin: 0 0 10pt; color: #1b2330; } h2 { font-size: 13pt; margin: 0 0 3pt; font-weight: 600; color: #2a78d6; }
p { margin: 0 0 7pt; } ol { margin: 0 0 7pt; padding-left: 20pt; } li { margin-bottom: 4pt; } svg { width: 100%; display: block; margin: 5pt 0 8pt; font-family: "Segoe UI", sans-serif; }
table { border-collapse: collapse; width: 100%; margin: 3pt 0 9pt; font-size: 11.3pt; line-height: 1.38; } th { text-align: left; font-weight: 600; color: #5b6675; border-bottom: 1.2pt solid #1b2330; padding: 2pt 8pt 3pt 0; } td { border-bottom: .6pt solid #c9d0d9; padding: 4.3pt 8pt 4.3pt 0; vertical-align: top; }
.box { border-radius: 5pt; padding: 7pt 11pt 8pt; margin: 3pt 0 8pt; font-size: 11.5pt; } .box > b:first-child { display: block; margin-bottom: 1pt; } .blue { background: #eaf2fc; } .orange { background: #fdf0dc; } .green { background: #e9f6ef; }
.one { margin-top: auto; background: #e4f4ec; border-left: 4pt solid #1d7a4a; border-radius: 4pt; padding: 7pt 11pt 8pt; font-size: 12.5pt; } .one > b:first-child { display: block; font-size: 10pt; color: #1d7a4a; }
.no { display: flex; justify-content: space-between; font-size: 9pt; color: #5b6675; margin: 7pt 0 0; } .cap { font-size: 10pt; color: #5b6675; text-align: center; margin: -2pt 0 8pt; } .cap.l { text-align: left; font-size: 11pt; }
.two { display: grid; grid-template-columns: 1fr 1fr; gap: 14pt; margin: 2pt 0 8pt; } .card { border: 1.2pt solid #c9d0d9; border-radius: 6pt; padding: 9pt 12pt 4pt; } .ti { font-size: 14pt; line-height: 1.45; color: #5b6675; } .ti b { color: #1b2330; }
.g { color: #1d7a4a; } .r { color: #c9431f; } img { width: 75%; aspect-ratio: 2400 / 1350; margin: 2pt auto 3pt; display: block; border: .8pt solid #c9d0d9; border-radius: 4pt; } .t13 { font-size: 11.3pt; margin-bottom: 2pt; } .t13 ol { margin: 0; }
.qa { display: flex; gap: 9pt; font-size: 11.1pt; line-height: 1.38; margin-bottom: 5.6pt; } .qa span { color: #2a78d6; font-weight: 600; min-width: 15pt; text-align: right; } .qa b { font-weight: 600; } .qa p { margin: 0; }
.cheat { font-size: 11.3pt; line-height: 1.42; } .cheat p { margin-bottom: 8pt; }
.cv { background: #14233a; color: #fff; padding: 30mm 22mm 18mm; } .cv .t { font-size: 46pt; font-weight: 600; line-height: 1.1; margin: 0; } .cv .s { font-size: 19pt; line-height: 1.4; color: #ffb39c; margin: 10pt 0 0; } .cv svg { margin: 18mm 0 12mm; }
.cv li { font-size: 14pt; line-height: 1.45; margin-bottom: 9pt; } .cv li b { font-weight: 600; } .cv .m { margin-top: auto; color: #cfdcf0; font-size: 11pt; line-height: 1.6; }
"""
pts = [(30, 120), (175, 52), (320, 116), (465, 36), (600, 92)]
COVER = f"""<section class="pg cv"><p class="t">TRAIL made easy</p><p class="s">Read this first. 45 minutes.</p>
<svg viewBox="0 0 640 160">{"".join(f'<path d="M{a[0]} {a[1]}L{b[0]} {b[1]}" stroke="#ff8a66" stroke-width="{2 + i * 1.5}"/>' for i, (a, b) in enumerate(zip(pts, pts[1:])))}{"".join(f'<circle cx="{x}" cy="{y}" r="{10 + 2 * i}" fill="{"#ff8a66" if i == 4 else "#14233a"}" stroke="#ff8a66" stroke-width="3"/>' for i, (x, y) in enumerate(pts))}</svg>
<ol><li><b>This guide:</b> to understand the project. One idea on every page.</li><li><b>Your speaker notes:</b> to know what to say on your slides.</li><li><b>TRAIL_From_Scratch.pdf:</b> only to look things up. You do not have to read it all.</li></ol>
<p style="font-size:13pt;line-height:1.5;color:#cfdcf0;margin-top:6pt">Short of time? Read pages 2, 4, 5, 7, 10 and 11. Keep page {len(PAGES) + 1} in your hand.</p>
<p class="m"><b style="color:#fff">Temporal Graph Neural Network for Detecting Multi-Stage Lateral Movement and Generalizing to Unseen Network Attacks</b><br>Team 05: Ch. Pranava Sri, M. Bala Rohith, Supriyo Senapati, E. Deepak. Guide: Ms. Ch. Divya<br>Major Project Phase-II Review-I, 2 January 2027</p></section>"""
# every page: make the text as large as the page allows (at most 1.2 times)
FIT = """<script>for (const p of document.querySelectorAll('.pg')) { const b = p.querySelector('.bd'), o = p.querySelector('.one'); if (!b) continue;
  for (let z = 1.2; z > .9; z -= .01) { b.style.zoom = z; if (o.getBoundingClientRect().top - b.getBoundingClientRect().bottom > 18 && p.scrollHeight <= p.clientHeight) break; } }</script>"""
DOC = f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>TRAIL made easy</title><style>{CSS}</style></head><body>{COVER}{"".join(PAGES)}{FIT}</body></html>'


def edge():
    for p in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Google\Chrome\Application\chrome.exe"):
        if os.path.exists(p):
            return p
    raise SystemExit("Microsoft Edge or Chrome is needed to print the PDF")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        src = os.path.join(tmp, "easy.html"); open(src, "w", encoding="utf8").write(DOC)
        if HTML:
            open(HTML, "w", encoding="utf8").write(DOC)
        pdf = os.path.join(tmp, "out.pdf")
        subprocess.run([edge(), "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={os.path.join(tmp, 'profile')}", "--allow-file-access-from-files", "--no-pdf-header-footer", f"--print-to-pdf={pdf}", "file:///" + src.replace("\\", "/")],
                       check=True, timeout=90, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        import pymupdf
        n = len(pymupdf.open(pdf)); assert n == len(PAGES) + 1, f"{n} printed pages for {len(PAGES) + 1} planned"
        open(OUT, "wb").write(open(pdf, "rb").read())
    print(f"{OUT}: {n} pages")
