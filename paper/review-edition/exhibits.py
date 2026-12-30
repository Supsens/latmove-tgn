"""Regenerate the article's exhibits from the released seed-level measurements."""
import argparse
import csv
from pathlib import Path
from statistics import mean

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

DIAGNOSTICS = "paired_prefix_diagnostics.csv"
BASE, GRAPH = "path_xgb", "path_xgb_plus_frozen_tgnn"
SEEDS = list(range(2028, 2036))
BUDGETS = [1, 5, 10, 25, 50]
BLUE, TEAL = "#415568", "#08736e"


def generate(source, destination):
    with source.open(newline="", encoding="utf-8-sig") as data:
        rows = {(int(r["seed"]), r["arm"], int(r["budget"])): r for r in csv.DictReader(data)}
    def values(arm, budget, field):
        convert = float if field == "candidate_ap" else int
        return [convert(rows[s, arm, budget][field]) for s in SEEDS]

    with (source.parent / DIAGNOSTICS).open(newline="", encoding="utf-8-sig") as data:
        diagnostic = {int(r["seed"]): r for r in csv.DictReader(data)
                      if int(r["budget"]) == 5 and int(r["seed"]) in SEEDS}
    def count(field):
        return sum(int(diagnostic[seed][field]) for seed in SEEDS)

    a, b = [values(arm, 5, "hits") for arm in (BASE, GRAPH)]
    refs = values(BASE, 5, "references")
    assert refs == values(GRAPH, 5, "references")
    assert refs == values(BASE, 5, "available")
    assert values(BASE, 5, "shifts") == [1] * len(SEEDS)
    delta = [y-x for x, y in zip(a, b)]
    total = sum(refs)
    counts = {arm: [sum(values(arm, k, "hits")) for k in BUDGETS] for arm in (BASE, GRAPH)}
    reviewed = sum(values(BASE, 5, "reviewed"))
    aps = [values(arm, 5, "candidate_ap") for arm in (BASE, GRAPH)]
    macros = dict(BaseHits=sum(a), GraphHits=sum(b), Refs=total, Wins=sum(d>0 for d in delta),
                  Ties=delta.count(0), Losses=sum(d<0 for d in delta))
    macros["primarytext"] = (
        f"Across {len(SEEDS)} simulated shifts, each head consumed {reviewed} reviews. The history head retrieved "
        f"{sum(a)}/{total} exact prefixes ({100*sum(a)/total:.2f}\\%). Adding graph scores retrieved "
        f"{sum(b)}/{total} ({100*sum(b)/total:.2f}\\%). The net gain was {sum(delta)} hits, or "
        f"{mean(delta):.1f} per shift. Figure 1 shows how that pooled difference arose.")
    macros["rangeparagraph"] = (
        f"Every one of the {total} completed reference prefixes appeared in its draw's candidate inventory. "
        f"The draws contained {min(refs)} to {max(refs)} references apiece. Paired changes at five reviews "
        f"ranged from {min(delta)} to +{max(delta)}.")
    macros["overlaptext"] = (
        f"A post hoc comparison of event IDs found {count('common_hits')} prefixes common to the two "
        f"top-five queues, {count('tree_only_hits')} retrieved only by the history head and "
        f"{count('graph_only_hits')} only by the augmented head. Both missed {count('neither_hits')}. "
        f"The net gain of {sum(delta)} therefore reflects a change in which incidents received attention. "
        "Even on the four draws with equal hit counts the heads recovered different prefixes.")
    macros["representativetext"] = (
        f"A post hoc check found that {count('tree_exact_representatives')} exact representatives survived "
        f"route deduplication for the history head and {count('graph_exact_representatives')} for the "
        f"augmented head. Of those, {count('tree_below_budget')} and {count('graph_below_budget')}, "
        "respectively, fell below the five-route cutoff. Across these eight draws the final ranking "
        "accounted for every missed prefix.")
    macros["budgetparagraph"] = (
        f"With a single review per shift, the history and augmented heads recovered {counts[BASE][0]} and "
        f"{counts[GRAPH][0]} prefixes respectively. At 50 reviews, they recovered {counts[BASE][-1]} and "
        f"{counts[GRAPH][-1]}. Increasing the budget from five to 50 multiplies the review workload by ten. "
        "These totals show the trade-off on the same eight draws. Estimating the operational value "
        "of those extra reviews requires analyst time and outcome data.")
    macros["apparagraph"] = (
        f"Mean candidate AP across draws was {mean(aps[0]):.3f} for the history head and {mean(aps[1]):.3f} "
        f"for the augmented head. AP increased on all eight draws. In seed 2035, "
        "AP increased while top-five recovery fell by one.")
    macros["conclusiontext"] = (
        f"Adding graph scores improved candidate AP on every replication draw. The primary outcome improved on "
        f"{macros['Wins']} draws, tied on {macros['Ties']} and declined on {macros['Losses']}. "
        "The favorable result from the original five-review queue therefore overstates the typical observed gain.")
    (destination/"measurements.tex").write_text("".join(
        f"\\newcommand{{\\{name}}}{{{val}}}\n" for name, val in macros.items()), encoding="utf-8")
    plt.rcParams.update({"font.size":10,"font.family":"DejaVu Sans","pdf.fonttype":42,
                         "axes.spines.top":False,"axes.spines.right":False})
    fig, ax = plt.subplots(figsize=(6.65, 3.1), layout="constrained")
    for i,(x,y) in enumerate(zip(a,b)):
        ax.plot([x,y],[i,i],c="#c1cdcf",lw=3,zorder=1)
    ax.scatter(a,range(8),s=100,facecolor="white",edgecolor=BLUE,lw=1.8,label="History head",zorder=3)
    ax.scatter(b,range(8),s=30,marker="D",color=TEAL,label="History + graph",zorder=4)
    ax.set(yticks=range(8),yticklabels=[f"{s}   (n = {n})" for s,n in zip(SEEDS,refs)],
           xticks=range(6),xlim=(-.22,5.2),xlabel="Exact prefixes retrieved",ylabel="Seed and references")
    ax.invert_yaxis()
    ax.grid(axis="x",color="#e0e8e8")
    ax.set_axisbelow(True)
    ax.legend(loc="lower right",frameon=False)
    fig.savefig(destination/"seed-results.pdf",metadata={"CreationDate":None})
    plt.close(fig)
    fig, ax = plt.subplots(figsize=(6.65,3), layout="constrained")
    for j,(arm,color,label) in enumerate([(BASE, BLUE,"History head"),(GRAPH,TEAL,"History + graph")]):
        bars=ax.bar([i+(j-.5)*.35 for i in range(5)], counts[arm],width=.33,color=color,label=label)
        ax.bar_label(bars,padding=3,fontsize=9)
    ax.set(xticks=range(5),xticklabels=BUDGETS,xlabel="Reviews per shift",ylabel="Total exact prefixes")
    ax.set_ylim(0,1.22*max(counts[GRAPH]+counts[BASE]))
    ax.legend(loc="upper left",frameon=False)
    fig.savefig(destination/"budget-results.pdf",metadata={"CreationDate":None})
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv",type=Path)
    parser.add_argument("--out",type=Path,default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    generate(args.csv, args.out)
