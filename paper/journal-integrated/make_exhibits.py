"""Regenerate manuscript exhibits from archived evaluation summaries (Python 3 + Matplotlib)."""
import argparse
import csv
import json
from pathlib import Path
from statistics import mean

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def read_csv(file):
    with file.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def load(file):
    return json.loads(file.read_bytes())


def total(rows, field):
    return sum(int(row[field]) for row in rows)


def five(rows, arm):
    return [r for r in rows if r["arm"] == arm and int(r["budget"]) == 5]


def generate(evidence, out):
    if (evidence / "delivery/continuity-edition").is_dir():
        continuity = evidence / "delivery/continuity-edition/evidence"
        observed = evidence / "delivery/observed-edition/evidence"
        fit = evidence / "artifacts/observed-edition/development-receipt.json"
    else:
        continuity, observed = evidence / "continuity", evidence / "observed"
        fit = observed / "fit/development-receipt.json"
    out.mkdir(parents=True, exist_ok=True)
    commands = []

    def define(key, value):
        commands.append(r"\newcommand{\Path%s}{%s}" % (key, value))

    def table(key, rows):
        define(key, "\n".join(" & ".join(map(str, row)) + r" \\" for row in rows))

    old = five(read_csv(continuity / "previous_misses.csv"), "graph")
    composition = [r for r in read_csv(continuity / "previous_queue_composition.csv") if r["arm"] == "graph"]
    for key, field in (("OldRefs", "references"), ("OldAvailable", "available"), ("OldRep", "representatives"),
                       ("OldHits", "hits"), ("OldDeep", "rank_over_50"), ("OldReviews", "reviewed")):
        define(key, total(old, field))
    for key, field in (("Background", "same_background_chain"), ("Mixed", "different_scenarios"),
                       ("Interior", "other_within_incident"), ("Unfinished", "unfinished_prefix")):
        define(key, total(composition, field))

    draws = read_csv(continuity / "synthetic_budgets.csv")
    rows = []
    groups = {}
    for arm, label in (("history", "History"), ("graph", "History + graph"),
                       ("agreement", "Graph + agreement"), ("continuity", "Graph + agreement + context")):
        group = sorted(five(draws, arm), key=lambda r: int(r["seed"]))
        if [int(r["seed"]) for r in group] != list(range(2036, 2052)):
            raise ValueError("Incomplete paired simulation draws")
        groups[arm] = group
        hits, reviews, refs = (total(group, f) for f in ("hits", "reviewed", "references"))
        rows.append([label, hits, f"{100*hits/reviews:.1f}", f"{100*hits/refs:.2f}",
                     f"{mean(float(r['candidate_ap']) for r in group):.3f}"])
    table("SyntheticRows", rows)
    define("Refs", f"{refs:,}")
    define("Ceiling", f"{100*reviews/refs:.2f}")
    define("Reviews", reviews)
    deltas = [int(n["hits"]) - int(g["hits"]) for n,g in zip(groups["continuity"],groups["graph"])]
    define("Wins", sum(d > 0 for d in deltas))
    define("Ties", deltas.count(0))
    define("Losses", sum(d < 0 for d in deltas))

    fitted = load(fit)
    define("FitN", f"{fitted['positives']+fitted['negatives']:,}")
    define("FitPos", fitted["positives"])
    labels = {"legacy":"Whole seconds", "native":"Native time", "agreement":"Agreement/short gap",
              "calibrated":"Pair logistic"}
    rows = []
    reports = []
    for name, dirname in (("Fast","study"),("Slow","study-slow"),("Confirmation","study-confirm")):
        report = load(observed / dirname / "summary.json")
        reports.append(report)
        define(name+"Ties", report["timing"]["reference_pairs_tied_seconds"])
        for arm, label in labels.items():
            matched = five(report["comparison"], arm)
            if not matched:
                continue
            r, = matched
            rows.append([name if arm == "legacy" else "", label,
                         *[r[k] for k in ("generated","represented","reviews","hits")]])
    table("CaptureRows", rows)
    confirm = reports[-1]
    paired, = [r for r in confirm["paired"] if r["baseline"] == "native" and
               r["comparison"] == "calibrated" and r["budget"] == 5]
    for name, field in (("Won","blocks_won"),("Tied","blocks_tied"),("Lost","blocks_lost"),
                        ("Common","common_hits")):
        define("Fit"+name, paired[field])
    for r in confirm["identity_at_five"]:
        if r["arm"] in ("native", "calibrated"):
            define(r["arm"].title()+r["identity"].title(), r["hits"])

    summary, = five(read_csv(continuity / "lanl_summary.csv"), "continuity")
    for name, field in (("Events","events"),("Pairs","candidates"),("Terminals","available_terminals"),
                        ("Slots","reviews"),("Shifts","shifts")):
        define("Sample"+name, f"{int(summary[field]):,}")
    for row in read_csv(continuity / "lanl_fallback.csv"):
        define("Fallback"+("Mixed" if row["mode"] == "continuity_four_history_one" else "Only"),
               row["distinct_tagged_hits"])
    dense = load(observed / "lanl/summary.json")
    for name, field in (("Intervals","shift_intervals"),("Rows","unique_raw_logons_in_intervals"),
                        ("Mapped","reconciled_sampled_logons"),("Covered","continuous_covered_terminals")):
        define("Dense"+name, f"{dense[field]:,}")
    covered = [r for r in read_csv(observed / "lanl/terminals.csv") if r["covered"] == "true"]
    define("Assignments", total(covered, "raw_noncycle"))
    define("Distant", sum(int(r["nearest_gap_seconds"]) > 7200 for r in covered))
    short = load(observed / "lanl/replay_summary.json")
    for name, field in (("Events","events"),("Pairs","candidates"),("Windows","windows")):
        define("Short"+name, f"{short[field]:,}")
    for arm in ("native","calibrated"):
        row = short["arms"][arm]
        for name, field in (("Generated","generated_tagged_terminals"), ("Rep","represented_tagged_terminals"),
                            ("Hits","reviewed_tagged_terminals"), ("Reviews","reviews")):
            define("Short"+arm.title()+name, row[field])
    (out / "path-numbers.tex").write_text("\n".join(commands)+"\n", encoding="utf-8")
    plot(reports, out / "path-stages.pdf")


def plot(reports, target):
    plt.rcParams.update({"font.family":"DejaVu Sans", "font.size":9, "pdf.fonttype":42})
    fig, axes = plt.subplots(1, 3, figsize=(7.1, 2.75), sharey=True, layout="constrained")
    styles = [("legacy","Whole seconds","#656b77","s"),("native","Native time","#007065","o"),
              ("calibrated","Pair logistic","#a84c17","D")]
    for ax, report, title in zip(axes, reports, ("Fast", "Slow", "Confirmation")):
        for arm,label,color,marker in styles:
            series = sorted((r["budget"],r["hits"]) for r in report["comparison"] if r["arm"] == arm)
            if series:
                x,y = zip(*series)
                ax.plot(x,y,color=color,marker=marker,lw=1.7,ms=4,label=label)
        ax.set(title=title, xticks=[1,5,10], xlabel="Reviews per block")
        ax.spines[["top","right"]].set_visible(False)
        ax.grid(axis="y", alpha=.25)
    axes[0].set_ylabel("Exact transactions retrieved")
    axes[-1].legend(loc="upper left",fontsize=7,frameon=False)
    fig.savefig(target,metadata={"CreationDate":None,"ModDate":None})
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", required=True, type=Path, help="Checkout root or extracted evidence directory")
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    generate(args.evidence, args.out)
