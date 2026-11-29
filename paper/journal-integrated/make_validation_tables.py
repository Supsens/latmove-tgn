"""Emit tables for the replication and the two external service-trace slices."""
import argparse
import csv
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def write_tables(evidence, out):
    with (evidence/"replication/comparison.csv").open(newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 12
    by_cell = {(r["routes"],r["pace"],r["arm"]):r for r in rows}
    commands = []
    def define(name, value):
        commands.append(r"\newcommand{\Validation" + name + "}{" + value + "}")
    def table(name, values):
        define(name, "\n".join(" & ".join(map(str,row)) + r" \\" for row in values))
    release = json.loads((evidence/"journal-prototype/workstation-verification.json").read_bytes())
    assert release["status"] == "verified" and release["artifact"] == "Tracepoint-Journal-Windows.zip"
    define("Manifest", f"{release['files_verified']:,}")
    data = []
    arms = ("native", "calibrated", "all-occurrences")
    for key, name in (("primary","A"),("confirm","B")):
        for pace, display in (("primary","Fast"),("slow","Slow")):
            metrics = [by_cell[key,pace,arm] for arm in arms]
            assert all(int(r["reviews"]) == 60 and int(r["references"]) == 384 for r in metrics)
            data.append((name,display,*(int(r["hits"]) for r in metrics)))
    table("CrossRows",data)
    for i, name in enumerate(("Native","Fitted","Uncapped")):
        define(name,str(sum(row[2+i] for row in data)))
    data = []
    policy = json.loads((evidence/"policy/results.json").read_bytes())["policies"]
    names = ("native", "calibrated", "shortest_gap")
    yields = [[(policy[arm]["1"]["hits"], policy[arm]["1"]["reviews"]) for arm in names]]
    for file, label in (("alibaba_rpc.json","Initial"),("alibaba_followup.json","Follow-up")):
        result = json.loads((evidence/"public"/file).read_bytes())
        ranks = [result["review"][arm] for arm in ("native","calibrated","shortest_gap")]
        assert all(r["reviews"] == 50 for r in ranks)
        assert result["reference_counts"]["eligible_unique_links"] == result["proposed_reference_links"]
        data.append((label, f"{result['source_rows']:,}", f"{result['admitted_rows']:,}",
                     f"{result['reference_counts']['unique_publisher_links']:,}",
                     f"{result['proposed_reference_links']:,}", f"{result['unique_proposals']:,}"))
        yields.append([(r["hits"],r["reviews"]) for r in ranks])
    table("RpcRows",data)
    out.mkdir(exist_ok=True,parents=True)
    (out/"validation-numbers.tex").write_text("\n".join(commands)+"\n",encoding="utf8",newline="\n")
    draw_yields(yields, out/"transfer-yield.pdf")


def draw_yields(results, output):
    plt.rcParams.update({"font.family":"DejaVu Sans", "font.size":9, "pdf.fonttype":42})
    fig, axes = plt.subplots(1, 3, figsize=(7.2, 2.0), sharey=True, layout="constrained")
    titles = ("Controlled confirmation", "Production, initial", "Production, follow-up")
    methods = ("Native continuity", "Fitted ranker", "Shortest gap")
    colors = ("#007065", "#a84c17", "#414c5a")
    for ax, title, rows in zip(axes, titles, results, strict=True):
        for y, (hits, reviewed), color in zip((2,1,0), rows, colors, strict=True):
            x = 100 * hits / reviewed
            ax.hlines(y, 0, x, color=color, linewidth=2.2)
            ax.plot(x,y,"o",color=color,markersize=5)
            ax.text(x+4,y,f"{hits}/{reviewed}",va="center",fontsize=8)
        ax.set(title=title, xlim=(-3,111), ylim=(-.55,2.55), xticks=(0,50,100))
        ax.set_yticks((2,1,0),methods)
        ax.tick_params(axis="y",length=0)
        ax.spines[["top","right","left"]].set_visible(False)
        ax.grid(axis="x",alpha=.16)
    fig.supxlabel("Exact matches per 100 pair reviews (%)",fontsize=9)
    fig.savefig(output, metadata={"CreationDate":None,"ModDate":None})
    plt.close(fig)


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence",type=Path,default=Path("evidence"))
    parser.add_argument("--out",type=Path,default=Path("generated"))
    args=parser.parse_args()
    write_tables(args.evidence,args.out)
