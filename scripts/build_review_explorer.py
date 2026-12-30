"""Build the self-contained research figure from the edition's measured counts."""

import argparse
import csv
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
EDITION = ROOT / "delivery/review-edition"
TEMPLATE = ROOT / "packaging/review-edition/budget-explorer.html"
ARMS = ("path_xgb", "path_xgb_plus_frozen_tgnn")
BUDGETS = (1, 5, 10, 25, 50)
SEEDS = range(2027, 2036)


def figure_rows(source, diagnostics):
    """Require a complete matched panel and valid cumulative recovery counts."""
    with source.open(newline="", encoding="utf-8-sig") as stream:
        panel = {}
        for row in csv.DictReader(stream):
            seed = int(row["seed"])
            budget = int(row["budget"])
            key = (seed, budget, row["arm"])
            if seed not in SEEDS or budget not in BUDGETS or key[2] not in ARMS or key in panel:
                raise ValueError(f"Unexpected or duplicate experiment cell {key}")
            reviewed, hits, refs = (int(row[k]) for k in ("reviewed", "hits", "references"))
            if refs <= 0 or not 0 <= hits <= min(refs, reviewed) or not 0 <= reviewed <= budget:
                raise ValueError(f"Invalid review or recovery counts in cell {key}")
            panel[key] = (reviewed, hits, refs)

    with diagnostics.open(newline="", encoding="utf-8-sig") as stream:
        matched = {}
        for row in csv.DictReader(stream):
            key = (int(row["seed"]), int(row["budget"]))
            if key in matched:
                raise ValueError(f"Duplicate overlap diagnostic {key}")
            matched[key] = row
    figure = []
    for seed in SEEDS:
        previous = [0, 0]
        reference_count = None
        for budget in BUDGETS:
            keys = [(seed, budget, arm) for arm in ARMS]
            if any(key not in panel for key in keys):
                raise ValueError(f"Missing matched arms for seed {seed}, budget {budget}")
            rows = [panel[key] for key in keys]
            reviewed, _, refs = rows[0]
            if reference_count is None:
                reference_count = refs
            if any(r[0] != reviewed or r[2] != reference_count for r in rows):
                raise ValueError(f"Unmatched workload or denominator for seed {seed}")
            hits = [r[1] for r in rows]
            if any(h < old for h, old in zip(hits, previous, strict=True)):
                raise ValueError(f"Decreasing cumulative matches for seed {seed}")
            previous = hits
            diagnostic = matched.pop((seed, budget))
            common, only_tree, only_graph, neither = (int(diagnostic[name]) for name in
                ("common_hits", "tree_only_hits", "graph_only_hits", "neither_hits"))
            if (min(common, only_tree, only_graph, neither) < 0
                or hits != [common + only_tree, common + only_graph]
                or common + only_tree + only_graph + neither != refs):
                raise ValueError(f"Overlap does not reconcile for seed {seed}, budget {budget}")
            figure.append(dict(seed=seed, budget=budget, reviewed=reviewed, refs=refs,
                               tree=hits[0], graph=hits[1], common=common, neither=neither))
    if matched:
        raise ValueError("Unexpected overlap diagnostic cells")
    return figure


def build(source, output):
    chart = figure_rows(source, source.with_name("paired_prefix_diagnostics.csv"))
    template = TEMPLATE.read_text(encoding="utf-8")
    if template.count("__MEASURED_ROWS__") != 1:
        raise ValueError("Figure template must have one data slot")
    html = template.replace("__MEASURED_ROWS__", json.dumps(chart, separators=(",", ":")))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(html.encode("utf-8"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=EDITION / "evidence/prefix_budgets.csv")
    parser.add_argument("--out", type=Path, default=EDITION / "Review-Budget-Explorer.html")
    args = parser.parse_args()
    build(args.source, args.out)
