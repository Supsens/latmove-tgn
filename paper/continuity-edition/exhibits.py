"""Generate the paper's numerical exhibits directly from published evidence tables."""
import csv
from pathlib import Path
from statistics import mean, median

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


ARMS = ("history", "graph", "agreement", "continuity")
NAMES = {"history": "History", "graph": "Graph", "agreement": "Graph + agreement",
         "continuity": "Graph + agreement + prior context", "rarity": "Pair rarity"}
COLORS = {"history": "#788999", "graph": "#334e66", "agreement": "#ad662d", "continuity": "#00786c"}
BUDGETS = (1, 5, 10, 25, 50)


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as source:
        return list(csv.DictReader(source))


def subset(rows, arm, budget=5):
    return [r for r in rows if r["arm"] == arm and int(r["budget"]) == budget]


def total(rows, field):
    return sum(int(r[field]) for r in rows)


def generate(evidence, dest):
    seeds = read(evidence / "synthetic_budgets.csv")
    real = read(evidence / "lanl_summary.csv")
    previous = read(evidence / "previous_misses.csv")
    composition = read(evidence / "previous_queue_composition.csv")
    aps = {r["arm"]: r for r in read(evidence / "lanl_terminal_ap.csv")}
    positions = read(evidence / "lanl_first_endpoint_sensitivity.csv")
    rows = {a: sorted(subset(seeds, a), key=lambda r: int(r["seed"])) for a in ARMS}
    for group in rows.values():
        if [int(r["seed"]) for r in group] != list(range(2036, 2052)):
            raise ValueError("Expected the sixteen prespecified simulation seeds")
    old, new = rows["graph"], rows["continuity"]
    if [r["references"] for r in old] != [r["references"] for r in new]:
        raise ValueError("The paired simulation denominators differ")
    deltas = [int(b["hits"]) - int(a["hits"]) for a, b in zip(old, new, strict=True)]
    obs = {a: next(iter(subset(real, a))) for a in (*ARMS, "rarity")}
    g, n = obs["graph"], obs["continuity"]
    first = subset(positions, "continuity")[0]
    historic = [r for r in previous if r["arm"] == "graph"]
    comp = [r for r in composition if r["arm"] == "graph"]
    sim_revs, sim_refs = total(new, "reviewed"), total(new, "references")

    numbers = {
        "OldHits": total(historic, "hits"), "OldRefs": total(historic, "references"),
        "OldSlots": total(historic, "reviewed"), "OldDeep": total(historic, "rank_over_50"),
        "Ordinary": total(comp, "same_background_chain"), "Mixed": total(comp, "different_scenarios"),
        "Interior": total(comp, "other_within_incident"), "Incomplete": total(comp, "unfinished_prefix"),
        "SRefs": sim_refs, "SSlots": sim_revs, "SG": total(old, "hits"), "SN": total(new, "hits"),
        "SA": total(rows["agreement"], "hits"), "SH": total(rows["history"], "hits"),
        "Wins": sum(d > 0 for d in deltas), "Ties": deltas.count(0), "Losses": sum(d < 0 for d in deltas),
        "MedianDiff": f"{median(deltas):g}", "Net": f"{sum(deltas):+d}",
        "SynPrec": f"{100 * total(new,'hits')/sim_revs:.1f}",
        "SynRecall": f"{100 * total(new,'hits')/sim_refs:.2f}", "SynMax": f"{100*sim_revs/sim_refs:.2f}",
        "RealRows": f"{int(n['events']):,}", "RealShifts": n["shifts"],
        "RealCandidates": f"{int(n['candidates']):,}", "RealTerms": f"{int(n['available_terminals']):,}",
        "RealTags": n["tagged_terminals"], "RealAvailable": n["available_tagged_terminals"],
        "RealSlots": n["reviews"], "RealOld": g["distinct_tagged_hits"], "RealNew": n["distinct_tagged_hits"],
        "FirstAvail": first["before_dedup_first"], "FirstReps": first["after_dedup_first"],
        "FirstHits": first["reviewed_first"], "FirstDeep": subset(positions, "continuity", 25)[0]["reviewed_first"],
        "OldFifty": total(subset(seeds,"graph",50),"hits"), "NewFifty": total(subset(seeds,"continuity",50),"hits"),
    }
    lines = [rf"\newcommand{{\{k}}}{{{v}}}" for k,v in numbers.items()]
    fallback = {r["mode"]: r for r in read(evidence/"lanl_fallback.csv")}
    mixed, single = fallback["continuity_four_history_one"], fallback["history_events_five"]
    lines += [rf"\newcommand{{\MixedTags}}{{{mixed['distinct_tagged_hits']}}}",
              rf"\newcommand{{\SingleTags}}{{{single['distinct_tagged_hits']}}}"]
    description = (
        "After diagnosing the terminal coverage failure, we held total review capacity fixed and tested "
        "a mixed queue. Four slots per shift went to the continuity model's two-hop leads. One slot went "
        "to a successful, non-self sign-in absent from the generated terminals, ordered by the frozen "
        "history event score. The equal-workload control reviewed five individual sign-ins per shift "
        "with the same history scorer. The mixed queue used "
        f"{mixed['two_hop_reviews']} two-hop and {mixed['single_reviews']} individual reviews, retrieving "
        f"{mixed['distinct_tagged_hits']} of {mixed['tagged_events']} tags, all through individual sign-ins. "
        f"The event-only control retrieved {single['distinct_tagged_hits']} of {single['tagged_events']} "
        f"in {single['reviews']} reviews. These exploratory results favor the individual-event control "
        "for this event endpoint. Both policies leave the missing predecessor unobserved.\n")
    (dest/"fallback.tex").write_text(description,encoding="utf-8")
    def table_command(name, data):
        lines.append(r"\newcommand{\%s}{%s}" % (name, "\n".join(" & ".join(cells) + r" \\" for cells in data)))
    table_command("SyntheticRows", [[NAMES[a], str(total(rows[a],"hits")),
                    f"{100*total(rows[a],'hits')/sim_revs:.1f}", f"{100*total(rows[a],'hits')/sim_refs:.2f}",
                    f"{mean(float(r['candidate_ap']) for r in rows[a]):.3f}"] for a in ARMS])
    def ap_display(value):
        return f"{float(value):.4f}" if value else r"\textemdash"
    table_command("RealResults", [[NAMES[a], str(obs[a]["distinct_tagged_hits"]),
                    ap_display(aps[a]["tagged_event_proxy_ap"]),
                    str(subset(positions,a,25)[0]["reviewed_first"]),
                    str(subset(positions,a,50)[0]["reviewed_first"])] for a in (*ARMS,"rarity")])
    table_command("RealBudgets", [[str(k), *[str(subset(real, a, k)[0]["distinct_tagged_hits"])
                                              for a in ("history", "graph", "agreement", "continuity", "rarity")]]
                                 for k in BUDGETS])
    (dest / "measurements.tex").write_text("\n".join(lines)+"\n", encoding="utf-8")

    plt.rcParams.update({"font.family":"DejaVu Sans","font.size":9,"pdf.fonttype":42,
                         "axes.spines.top":False,"axes.spines.right":False})
    fig, axes = plt.subplots(1,2,figsize=(7.0,2.65), gridspec_kw={"width_ratios":[1.45,1]}, layout="constrained")
    ax = axes[0]
    x = list(range(len(new)))
    for a, mark in (("graph","o"),("continuity","D")):
        ax.plot(x, [int(r["hits"]) for r in rows[a]], marker=mark, markersize=3.8,
                color=COLORS[a], lw=1.35, label="Original graph" if a=="graph" else "Continuity")
    ax.set(xticks=[0,4,8,12,15],xticklabels=[2036,2040,2044,2048,2051], yticks=range(6),
           ylim=(-.25,5.55), xlabel="Simulation seed", ylabel="Exact hits in five reviews")
    ax.grid(axis="y",alpha=.22)
    ax.legend(loc="upper center",bbox_to_anchor=(.5,1.20),ncol=2,frameon=False,fontsize=8)
    ax = axes[1]
    for a,mark in (("graph","o"),("continuity","D")):
        values = [total(subset(seeds,a,k),"hits") for k in BUDGETS]
        ax.plot(range(len(BUDGETS)),values,marker=mark,markersize=4,color=COLORS[a],lw=1.7)
    ax.set(xticks=range(5),xticklabels=BUDGETS,xlabel="Reviews per shift",ylabel="Hits across 16 shifts")
    ax.grid(axis="y",alpha=.22)
    fig.savefig(dest/"fresh-draws.pdf",metadata={"CreationDate":None})
    plt.close(fig)
    return numbers


if __name__ == "__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence",type=Path)
    parser.add_argument("--out",type=Path,default=Path(__file__).resolve().parent)
    args=parser.parse_args()
    generate(args.evidence,args.out)
