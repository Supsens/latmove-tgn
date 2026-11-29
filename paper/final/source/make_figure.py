"""Recreate the vector figure from the bundled canonical summary and intervals."""
import csv
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt

base = Path(__file__).resolve().parent
evidence = base / "evidence"
bounds = {r["model_a"]: r for r in json.loads((evidence / "canonical-paired.json").read_text())}
with (evidence / "canonical-summary.csv").open(encoding="utf-8", newline="") as handle:
    rows = list(csv.DictReader(handle))
models = ("tgn", "tgn_no_memory", "tgn_no_time", "tgn_no_edge_features")
labels = ("Base TGN", "No memory", "No time encoding", "No edge features")
plt.rcParams.update({"font.family":"DejaVu Sans","font.size":8,"axes.titlesize":9,"pdf.fonttype":42})
fig, (a,b) = plt.subplots(1, 2, figsize=(6.2,2.25), gridspec_kw={"width_ratios":[1.4,1]})
fig.subplots_adjust(left=.18,right=.97,bottom=.23,top=.81,wspace=.13)
color="#176D70"
a.axvline(0, color="#79869b", ls="--", lw=.8)
for i, name in enumerate(models[1:],1):
    r=bounds[name]; low,high=r["familywise_ci95"]; value=r["mean_ap_difference"]
    a.errorbar(value,-i,xerr=[[value-low],[high-value]],color=color,fmt="o",ms=4,capsize=3,lw=1.3,zorder=3)
a.text(.001,0,"reference",va="center",ha="left",fontsize=7,color="#526070")
a.set(yticks=[0,-1,-2,-3],yticklabels=labels,ylim=(-3.6,.5),xlim=(-.026,.069),xticks=[-.02,0,.02,.04,.06],xlabel="Absolute AP difference")
a.set_title("A   Ranking contrasts",loc="left",fontweight="bold")
b.set_xscale("log"); b.axvline(1,color="#79869b",ls="--",lw=.8)
for i,name in enumerate(models):
    r=next(x for x in rows if x["model"]==name and x["budget_per_million"]=="1000")
    value=float(r["observed_test_alerts_per_million_mean"])/1000
    b.plot(value,-i,marker="o",ms=4,color=color)
    b.text(value*1.17,-i,f"{value:.2f}×",va="center",fontsize=7)
b.set(yticks=[],ylim=a.get_ylim(),xlim=(.4,120),xticks=[1,10,100],xticklabels=["1","10","100"],xlabel="Test alerts / nominal target")
b.set_title("B   Threshold transfer",loc="left",fontweight="bold")
for axis in (a,b):
    axis.spines[["right","top","left"]].set_visible(False)
    axis.spines["bottom"].set_color("#87929c")
    axis.tick_params(axis="both",length=2,color="#87929c")
    axis.tick_params(axis="y",length=0)
fig.savefig(base/"canonical-contrasts.pdf",metadata={"Title":"Canonical contrasts and threshold transfer","CreationDate":None,"ModDate":None})
