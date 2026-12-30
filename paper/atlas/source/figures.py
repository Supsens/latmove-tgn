"""Additional vector figures. The saved article also builds directly from TeX."""

import math
from statistics import mean, median

import matplotlib as mpl

mpl.use("pdf")
import matplotlib.pyplot as plt

from follow import OUT, V, check, data, group, one, rows

ink = "#172C40"
teal = "#00675F"
slate = "#425970"
orange = "#A64513"
rule = "#CBDADE"
mpl.rcParams.update({
    "pdf.fonttype":42,"font.family":"DejaVu Sans","font.size":8.6,"text.color":ink,
    "axes.labelcolor":ink,"axes.edgecolor":rule,"xtick.color":slate,"ytick.color":slate,
    "axes.spines.top":False,"axes.spines.left":False,"axes.spines.right":False,
    "xtick.major.size":2,"ytick.major.size":0,"axes.linewidth":.7,
})


def save(fig, name):
    fig.savefig(OUT/(name+".pdf"),metadata={"CreationDate":None,"ModDate":None})
    plt.close(fig)


def replication():
    table = rows("replication_paired")
    fit = rows("replication_fits")
    fig=plt.figure(figsize=(6.64,2.14))
    ax=fig.add_axes([.269,.236,.37,.658])
    ax.axvline(0,color=ink,lw=.8,zorder=-1)
    ax.set(xlim=(-.33,2.08),ylim=(-.53,8.15),xticks=[0,.5,1,1.5,2],yticks=[])
    ax.set_xticklabels(["0","0.5","1","1.5","2"])
    ax.grid(axis="x",color=rule,lw=.55,zorder=-2)
    ax.set_xlabel("Additional exact matches",labelpad=3)
    for x,text in [(.005,"Set"),(.066,"Paths"),(.157,"Budget"),(.272,"Paired difference"),(.658,"95% interval"),(.884,"W / T / L")]:
        fig.text(x,.94,text,fontsize=8.2,weight="bold")
    i=0
    for v in V:
        for d in ("full","sparse"):
            for cost in ("20","80"):
                kw=dict(fixture=v,density=d)
                r=one(table,left="linkage_tgn",right="linkage",budget=cost,**kw)
                y=7.5-i-(i//4)*.48
                line=.236+.658*(y+.53)/8.68
                color=teal if cost=="20" else slate
                for x,text in [(.005,v if i%4==0 else ""),(.069,("120" if d=="full" else "4") if i%2==0 else ""),(.157,cost)]:
                    fig.text(x,line,text,va="center",fontsize=8.4,weight="bold" if x==.005 else "normal")
                a,b,m=map(float,(r["lower"],r["upper"],r["delta"]))
                check(a<=m<=b,"Interval excludes estimate")
                direct=mean(int(x["linkage_tgn_hits"+cost])-int(x["linkage_hits"+cost]) for x in group(fit,**kw))
                check(abs(direct-m)<1e-12,"Ranker contrast")
                ax.plot([a,b],[y,y],lw=1.3,c=color,solid_capstyle="round")
                ax.scatter([m],[y],c=color,s=19,marker="o" if cost=="20" else "D",edgecolors="white",linewidth=.4,zorder=3)
                fig.text(.658,line,f"[{a:.2f}, {b:.2f}]".replace("-","−"),va="center",fontsize=8.2,color=color)
                fig.text(.931,line," / ".join(r[k] for k in ("wins","ties","losses")),va="center",ha="center",fontsize=8.15)
                i+=1
    fig.add_artist(plt.Line2D([.004,.995],[.564,.564],lw=.57,c=rule,transform=fig.transFigure))
    save(fig,"repeat")


def ages():
    probe=data("ages_browser")
    q=probe["targets"]
    rows42=group(rows("ages_contrasts"),seed="42",scope="source")
    check(len(q)==len(rows42)==50,"Case count")
    fig=plt.figure(figsize=(6.64,2.38))
    axes=[fig.add_axes([.152,y,.823,.3]) for y in (.59,.21)]
    x=list(range(1,51))
    for j,ax in enumerate(axes):
        if j==0:
            original=[median(v[2] for v in t["full"][0]) for t in q]
            swapped=[median(v[2] for v in t["omit"][0]) for t in q]
            ax.set(yscale="log",yticks=[60,3600,86400,864000],ylim=(20,3.1e6))
            ax.set_yticklabels(["1 min","1 h","1 d","10 d"])
            ax.set_ylabel("Age",labelpad=1)
            ax.tick_params(axis="x",bottom=False,labelbottom=False)
        else:
            original=[float(t["score_full"]) for t in rows42]
            swapped=[float(t["score_age_only"]) for t in rows42]
            rule_value=probe["models"]["42"]["threshold"]
            ax.set(ylim=(-.08,1.08),yticks=[0,.5,1],xticks=[1,10,20,30,40,50])
            ax.set_ylabel("Risk",labelpad=11)
            ax.axhline(rule_value,c=ink,ls=(0,(4,2)),lw=.8)
            ax.set_xlabel("Tagged login in chronological order",labelpad=3)
        ax.set_xlim(.1,50.9)
        ax.grid(axis="y",color=rule,lw=.48)
        ax.vlines(x,original,swapped,color="#94A6AE",lw=.94)
        ax.scatter(x,original,s=12,c=teal,zorder=3,linewidth=0,label="Original")
        ax.scatter(x,swapped,s=16,marker="x",c=orange,zorder=4,linewidth=.91,label="Source ages replaced")
    axes[0].legend(loc="lower right",frameon=False,bbox_to_anchor=(1.01,1),ncol=2,borderpad=0,handletextpad=.3,fontsize=8.3)
    fig.text(.01,.941,"Authentication fit 42",weight="bold")
    save(fig,"source_ages")


if __name__=="__main__":
    ages()
    replication()
