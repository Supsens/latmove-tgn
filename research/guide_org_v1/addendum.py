"""Build a standalone, local LaTeX/PDF addendum from completed, aggregate results."""

import argparse
import csv
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

NAMES = {
    "temporal_gnn": "Temporal graph neural",
    "static_mlp": "Static neural",
    "logistic": "Logistic regression",
    "static_xgb": "Static XGBoost",
    "history_xgb": "History XGBoost",
}


def render_tex(ev, cohort):
    def point(v, signed=False):
        return "--" if v is None else format(v, "+.4f" if signed else ".4f")

    def tab(rows):
        return "\n".join(" & ".join(map(str, row)) + r" \\" for row in rows)

    comp = ev["comparison"]
    primary = max(r["ap"] for r in comp)
    leaders = [NAMES[r["arm"]] for r in comp if r["ap"] == primary]
    finding = (
        f"{leaders[0]} ranked first"
        if len(leaders) == 1
        else " and ".join(leaders) + " tied for first"
    )
    versus = next(
        r for r in ev["uncertainty"] if (r["left"], r["right"]) == ("temporal_gnn", "history_xgb")
    )
    if versus["ci_lower"] is None:
        interval = "The data did not yield a usable site-resampling interval."
    elif versus["ci_lower"] > 0:
        interval = (
            "The prespecified interval favors the graph over the history tree "
            "for pooled AP on this sample."
        )
    elif versus["ci_upper"] < 0:
        interval = (
            "The prespecified interval favors the history tree over the graph "
            "for pooled AP on this sample."
        )
    else:
        interval = (
            "The prespecified interval for the graph versus the history tree includes zero; "
            "this test does not distinguish their pooled AP."
        )
    lat = next(r for r in ev["lateral"] if r["arm"] == "temporal_gnn")
    vals = dict(
        ORGS=f"{ev['organizations']:,}",
        N=f"{ev['incidents']:,}",
        POS=f"{ev['positives']:,}",
        PREV=f"{ev['prevalence'] * 100:.2f}" + r"\%",
        MIXED=f"{ev['macro_ap_organizations']:,}",
        FINDING=finding + f" on pooled AP ({primary:.4f}).",
        INTERVAL=interval,
        LATERAL=f"The held-out lateral-category subset contained {lat['incidents']:,} incidents, "
        f"of which {lat['positives']:,} were graded true positive. The graph selected "
        f"{lat['reviewed']:,} subset incidents in the overall shift queues, including "
        f"{lat['hits']:,} true positives; it did not get a separate budget.",
        ROWS=tab(
            [
                NAMES[r["arm"]],
                point(r["ap"]),
                point(r["auroc"]),
                point(r["macro_ap"]),
                f"{r['competitive_hits']:,}/{r['competitive_reviewed']:,}",
            ]
            for r in comp
        ),
        UNC=tab(
            [
                NAMES[r["left"]] + " minus " + NAMES[r["right"]],
                point(r["estimate"], True),
                "[" + point(r["ci_lower"], True) + ", " + point(r["ci_upper"], True) + "]",
            ]
            for r in ev["uncertainty"]
        ),
        COHORT=tab(
            [
                r["split"].capitalize(),
                *(
                    f"{int(r[k]):,}"
                    for k in (
                        "observed_incidents",
                        "labeled_incidents",
                        "labeled_orgs",
                        "any_history",
                    )
                ),
            ]
            for r in cohort
        ),
    )
    tex = Path(__file__).with_name("addendum.template.tex").read_text(encoding="utf-8")
    for key, value in vals.items():
        tex = tex.replace("@@" + key + "@@", value)
    if "@@" in tex:
        raise ValueError("unfilled template field")
    return tex


def publish(out):
    ev = json.loads((out / "evaluation.json").read_text(encoding="utf-8"))
    with (out / "cohort.csv").open(encoding="utf-8", newline="") as stream:
        tex = render_tex(ev, list(csv.DictReader(stream)))
    stem = "GUIDE-Triage-Addendum"
    source = out / (stem + ".tex")
    source.write_text(tex, encoding="utf-8", newline="\n")
    engine = shutil.which("pdflatex")
    if engine is None:
        print(f"LaTeX source ready at {source}; install pdflatex to compile the PDF.")
        return
    with tempfile.TemporaryDirectory(prefix="guide-typeset-", dir=out) as staged:
        subprocess.run(
            [
                engine,
                "-interaction=nonstopmode",
                "-halt-on-error",
                "-no-shell-escape",
                f"-output-directory={staged}",
                str(source.resolve()),
            ],
            check=True,
            capture_output=True,
            timeout=120,
        )
        shutil.copyfile(Path(staged) / (stem + ".pdf"), out / (stem + ".pdf"))
    print(f"Paper addendum: {out / (stem + '.pdf')}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("results_final_delivery/guide_org_v1"))
    publish(parser.parse_args().out.resolve())


if __name__ == "__main__":
    main()
