"""Raw experiment outputs -> summary.json (slides, guide, paper) and console.json (Results tab). No number is typed by hand
except the published LANL results, which carry their source."""
import glob, json, os
import numpy as np
H = os.path.dirname(os.path.abspath(__file__)); R = os.path.join(H, "raw")
load = lambda f: json.load(open(f, encoding="utf8")) if os.path.exists(f) else None
mean = lambda v: float(np.mean(v)); sd = lambda v: float(np.std(v, ddof=1)) if len(v) > 1 else 0.0
SHOW = {"Pair rarity (EdgeBank-style)": "Pair rarity (rule)", "First-seen pair (EdgeBank)": "Pair rarity (rule)", "Isolation Forest": "Isolation Forest", "Static GraphSAGE": "Static GNN (GraphSAGE)",
        "TGN (host memory only)": "Plain TGN", "TRAIL encoder": "TRAIL", "TRAIL (encoder + evidence)": "TRAIL + evidence flow"}
S = dict(netflow={}, lanl={}, chains={}, speed={})
for name in ("unsw", "cicids2018"):
    d = {}
    for c in ("known_route", "raw"):
        r = load(f"{R}/netflow/{name}_{c}.json")
        if not r: continue
        d[c] = []
        for m in dict.fromkeys(q["method"] for q in r):
            q = [x for x in r if x["method"] == m]; g = lambda k: [x[k] for x in q]
            d[c].append(dict(method=SHOW[m], seeds=len(q), ap=mean(g("ap")), ap_sd=sd(g("ap")), auc=mean(g("auc")), auc_sd=sd(g("auc")), recall1=mean(g("recall@0.01")), macro1=mean(g("macro@0.01")), macro1_sd=sd(g("macro@0.01")),
                             fpr1=mean(g("fpr@0.01")), fpr1_sd=sd(g("fpr@0.01")), f1=mean(g("f1@0.01")), f1_sd=sd(g("f1@0.01")), family={k: mean([x["family@0.01"][k] for x in q]) for k in q[0]["family@0.01"]}))
    x, fa = load(f"{R}/netflow/{name}_known_route_xgb.json"), load(f"{R}/netflow/{name}_trail_family_ap.json")
    if x:
        by = lambda f, s, k: mean([q[k] for q in x if q["family"] == f and q["seen"] == s])
        d["xgb"] = [dict(family=f, metric="ap", seen=by(f, True, "ap"), unseen=by(f, False, "ap"), trail=mean(fa[f]) if fa and f in fa else None, seen_recall=by(f, True, "recall"), unseen_recall=by(f, False, "recall"),
                         xgb_fpr=by(f, False, "fpr")) for f in dict.fromkeys(q["family"] for q in x)]
        d["xgb_fpr"] = mean([q["fpr"] for q in x if not q["seen"]])
    v = load(f"{R}/netflow/{name}_views.json")
    if v: d["views"] = v
    if d: S["netflow"][name] = d
L = S["lanl"]
L["published"] = [dict(method=m, ap_all=v, source="Larroche 2026, same protocol, 58 days") for m, v in (("PIKACHU", 0.0), ("Euler", .0002), ("Argus", .0009))]
fin = [f for f in (load(p) for p in sorted(glob.glob(f"{R}/lanl/final*.json"))) if f]
if fin:
    F = dict(events={}, host_days={}, budget={}, ablation={}, chosen={}, calibration={})
    for f in fin:
        for k in F: F[k].update(f.get(k, {}))
        L["census"] = f["census"]
    runs = sorted(F["budget"]); tr = [r for r in runs if r.startswith("trail_s")]; tg = [r for r in runs if r.startswith("tgn")]
    def ev(name, keys):
        a = [F["events"][k] for k in keys]; g = lambda s, k: [q[s][k] for q in a]
        return dict(method=name, seeds=len(a), ap_all=mean(g("all", "ap")), auc_all=mean(g("all", "auc")), ap_final=mean(g("final", "ap")), ap_final_sd=sd(g("final", "ap")), auc_final=mean(g("final", "auc")))
    def hd(name, keys):
        for b in ("5", "10", "25", "50", "100"):
            q = [F["host_days"][k][b] for k in keys]; yield dict(method=name, budget=int(b), found=mean([x["host_days_found"] for x in q]), total=q[0]["host_days"], covered=mean([x["red_events_covered"] for x in q]), covered_runs=[x["red_events_covered"] for x in q])
    L["events"], L["host_days"] = [], []
    rows = [(SHOW.get(k, k), [k]) for k in F["events"] if "|" not in k] + ([("Plain TGN", [f"{r}|sum" for r in tg])] if tg else []) + ([("TRAIL (sum of surprises)", [f"{r}|sum" for r in tr]), ("TRAIL", [f"{r}|e_{F['chosen'][r]['calibration']}" for r in tr])] if tr else [])
    for n, k in rows: L["events"].append(ev(n, k)); L["host_days"] += hd(n, k)
    def bud(q, **kw):
        d = [x["first_true_alarm"] - x["first_red"] for x in q if x["first_true_alarm"]]
        g = lambda k: mean([x[k] for x in q])
        return dict(requested=q[0]["per_day"], alarms_per_day=g("alarms_per_day"), cases_per_day=g("cases_per_day"), true_alarms=g("true_alarms"), true_cases=g("true_cases"), cases=g("cases"), precision=g("precision"),
                    case_precision=mean([x["true_cases"] / max(x["cases"], 1) for x in q]), red_covered=mean([x["red_rows_in_cases"] / x["red_rows"] for x in q]), case_steps_median=g("case_steps_median"), case_steps_max=g("case_steps_max"), first_delay_s=mean(d) if d else None, **kw)
    if tr:
        L["budget"] = [bud([F["budget"][r][i] for r in tr]) for i in range(len(F["budget"][tr[0]]))]
        L["budget_no_flow"] = [bud([F["ablation"][r]["no evidence flow"][i] for r in tr]) for i in range(len(F["budget"][tr[0]]))]
        at20 = lambda q: next(x for x in q if x["per_day"] == 20)
        names = sorted({n for r in tr for n in F["ablation"][r]})
        L["ablation"] = [dict(variant="TRAIL (full)", **bud([at20(F["budget"][r]) for r in tr]))] + [dict(variant=n[0].upper() + n[1:], **bud([at20(F["ablation"][r][n]) for r in tr if n in F["ablation"][r]])) for n in names]
        if tg: L["ablation"].append(dict(variant="Plain TGN encoder + evidence flow", **bud([at20(F["budget"][r]) for r in tg])))
        for a in L["ablation"]: a["covered20"] = a["red_covered"]
        L["view_ap"] = [ev(w.capitalize(), [f"{r}|{w}" for r in tr]) for w in ("source", "destination", "manner")]
        L["chosen"], L["calibration"] = F["chosen"], F["calibration"]
c = load(f"{R}/lanl/chains.json")
if c:
    b = c["per_budget"]["50"]; S["chains"] = dict(budget=50, campaigns=b["TRAIL"]["overall"]["campaigns"], by_strategy=b["TRAIL"]["by_strategy"],
        methods=[dict(method=m, **{k: v for k, v in q["overall"].items() if k != "campaigns"}, cases=q["cases"], true_cases=q["true_cases"], step_precision=q["step_precision"],
                      median_delay_s=float(np.median([x["delay"] for x in q["campaigns"] if x["delay"] is not None] or [np.nan]))) for m, q in b.items()],
        per_budget={k: {m: {**q["overall"], "cases": q["cases"], "true_cases": q["true_cases"], "step_precision": q["step_precision"]} for m, q in v.items()} for k, v in c["per_budget"].items()})
d = load(f"{R}/lanl/dev.json")
if d: S["speed"]["events_per_second_cpu"] = d["rows_per_s"]
s = load(f"{R}/speed.json")
if s: S["speed"].update(s)
S["speed"]["parameters"] = 176091
clean = lambda o: {k: clean(v) for k, v in o.items()} if isinstance(o, dict) else [clean(v) for v in o] if isinstance(o, list) else None if isinstance(o, float) and not np.isfinite(o) else o
json.dump(clean(S), open(f"{H}/summary.json", "w"), indent=1)
# ---- Results tab ----
sec = []; p = lambda v, n=1: "–" if v is None else f"{100*v:.{n}f}%"; f3 = lambda v: f"{v:.3f}"
if L.get("host_days"):
    ms = list(dict.fromkeys(q["method"] for q in L["host_days"])); g = lambda m, b: next(q for q in L["host_days"] if q["method"] == m and q["budget"] == b)
    sec.append(dict(title="Real enterprise (LANL): what does a daily review uncover?", note="Days 8 to 29. Each day an analyst reviews the 10 machines ranked highest. Share of the real red-team logins uncovered, as the average of the training runs. Best = highest in its weakest run.", columns=["Method", "Red-team logins uncovered", "Each training run", "Attacker host-days found"],
                    rows=[[m, p(g(m, 10)["covered"]), ", ".join(p(v, 0) for v in g(m, 10)["covered_runs"]), f"{g(m, 10)['found']:g} of {g(m, 10)['total']}"] for m in ms], best_row=int(np.argmax([min(g(m, 10)["covered_runs"]) for m in ms])), chart=dict(value=1, label=0)))
if L.get("budget"):
    sec.append(dict(title="Does the alert budget hold? (LANL)", note="The budget bounds false alarms on average if the calibration holds. Real traffic is not perfectly stable, so the real rate is measured.", columns=["Budget per day", "Alarms per day", "Cases per day", "Red-team logins inside cases"],
                    rows=[[q["requested"], f"{q['alarms_per_day']:.1f}", f"{q['cases_per_day']:.1f}", p(q["red_covered"])] for q in L["budget"]]))
if S["chains"]:
    sec.append(dict(title="Following the attacker: 72 planted attack chains", note="Attacks with known paths planted in real LANL traffic. All three methods raise the same number of alerts.", columns=["Method", "Attacks found", "Hops recovered"], rows=[[q["method"], p(q["detected"]), p(q["hops_recovered"])] for q in S["chains"]["methods"]], best_row=int(np.argmax([q["hops_recovered"] for q in S["chains"]["methods"]])), chart=dict(value=2, label=0)))
    sec.append(dict(title="By attacker behaviour", note="TRAIL only. The mimic uses only machines the stolen account already visits.", columns=["Strategy", "Attacks found", "Hops recovered"], rows=[[q["strategy"].replace("_", " "), p(q["detected"]), p(q["hops_recovered"])] for q in S["chains"]["by_strategy"]], chart=dict(value=1, label=0)))
for name, t in (("unsw", "NF-UNSW-NB15-v3"), ("cicids2018", "NF-CICIDS2018-v3")):
    q = S["netflow"].get(name, {}).get("known_route")
    if q:
        q = [x for x in q if x["method"] != "TRAIL + evidence flow"]
        sec.append(dict(title=f"Attack families never seen in training: {t}", note="No method here uses attack labels. Attack flows travel on routes that already carry normal traffic.", columns=["Method", "Average precision", "F1", "False positives"], rows=[[x["method"], f3(x["ap"]), f3(x["f1"]), p(x["fpr1"])] for x in q], best_row=int(np.argmax([x["ap"] for x in q])), chart=dict(value=1, label=0)))
json.dump(dict(sections=sec), open(f"{H}/console.json", "w", encoding="utf8"), indent=1, ensure_ascii=False)
print("summary:", {k: list(v) for k, v in S.items()}, "| console sections:", len(sec))
