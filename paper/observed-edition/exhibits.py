"""Build manuscript quantities and vector artwork from frozen measured tables."""
import csv
import json
import os
from pathlib import Path

os.environ.setdefault("SOURCE_DATE_EPOCH", "1795867200")
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


LABELS = {"legacy": "Whole seconds", "native": "Native time", "agreement": "Agreement/short gap",
          "calibrated": "Fitted ranker"}
SUFFIXES = {"Fast": "", "Slow": "-slow", "Confirm": "-confirm"}


def load(path):
    return json.loads(path.read_bytes())


def generate(evidence, out):
    commands = []
    def define(name, value):
        commands.append(r"\newcommand{\%s}{%s}" % (name, value))

    reports = {}
    table, identities, paired = [], [], []
    for name, suffix in SUFFIXES.items():
        report = load(evidence / ("study" + suffix) / "summary.json")
        meta = load(evidence / ("capture" + suffix) / "metadata.json")
        assert report["reference_count"] == 384 and report["event_count"] == 1536
        reports[name] = report
        blocks = meta["blocks"]
        define(name + "Span", f'{(blocks[-1]["end_ns"]-blocks[0]["start_ns"])/1e9:.3f}')
        define(name + "Ties", report["timing"]["reference_pairs_tied_seconds"])
        rows = {r["arm"]: r for r in report["comparison"] if r["budget"] == 5}
        page_table = []
        for arm, row in rows.items():
            assert row["hits"] <= row["represented"] <= row["generated"] <= row["references"]
            cells = [LABELS[arm], *[str(row[k]) for k in ("generated", "represented", "reviews", "hits")]]
            if name == "Confirm":
                page_table.append(" & ".join(cells) + r"\\")
            else:
                table.append(" & ".join([name if arm == "legacy" else "", *cells]) + r"\\")
        for prefix, field in (("Gen", "generated"), ("Rep", "represented"), ("Hits", "hits")):
            define(name + "Native" + prefix, rows["native"][field])
        define(name + "LegacyHits", rows["legacy"]["hits"])
        identity = {(r["arm"], r["identity"]): r for r in report["identity_at_five"]}
        matched = {(r["baseline"], r["comparison"]): r for r in report["paired"] if r["budget"] == 5}
        if name != "Confirm":
            identities.append(f'In the {name.lower()} run the native model reviewed '
                              f'{identity["native","same"]["hits"]} preserved-principal and '
                              f'{identity["native","changed"]["hits"]} changed-principal transactions.')
            delta = matched["legacy","native"]
            paired.append(f'The native model gained exact hits in {delta["blocks_won"]} {name.lower()} blocks, '
                          f'tied in {delta["blocks_tied"]} and lost in {delta["blocks_lost"]}.')
        else:
            fit = rows["calibrated"]
            delta = matched["native","calibrated"]
            define("ConfirmRows", "\n".join(page_table))
            define("ConfirmNative", rows["native"]["hits"])
            define("ConfirmFit", fit["hits"])
            define("ConfirmText", f'The fitted model won in {delta["blocks_won"]} blocks, tied in '
                   f'{delta["blocks_tied"]} and lost in {delta["blocks_lost"]}. It retrieved '
                   f'{identity["calibrated","same"]["hits"]} preserved-principal and '
                   f'{identity["calibrated","changed"]["hits"]} changed-principal transactions. The native baseline '
                   f'retrieved {identity["native","same"]["hits"]} and {identity["native","changed"]["hits"]}, '
                   f'respectively. Of the 384 true pairs, {fit["generated"]-fit["represented"]} lost their '
                   f'route to a higher-scoring occurrence, and {fit["represented"]-fit["hits"]} survived route '
                   f'selection but fell below the five-review cutoff.')
    define("StageRows", "\n".join(table))
    define("IdentityText", " ".join(identities))
    define("PairedText", " ".join(paired))
    example = next(r for r in reports["Fast"]["examples"] if r["arm"] == "native" and r["stage_at_five"] == "reviewed")
    define("ExampleText",
           f'In fast block {example["block_id"]+1}, the first service called {example["relay_host"]} from '
           f'{example["source_host"]}. The relay called {example["destination_host"]} '
           f'{example["gap_ns"]/1e6:.2f} ms later. The independently returned event IDs begin with '
           + r'\texttt{' + example["first_event_id"][:10] + r'} and \texttt{' + example["terminal_event_id"][:10]
           + f'}}. Together they ranked {example["rank"]} with native timing.')

    dense = load(evidence / "lanl/summary.json")
    assert dense["tagged_terminals"] == dense["raw_reconciled_terminals"] == 50
    covered = dense["continuous_covered_terminals"]
    with (evidence/"lanl/terminals.csv").open(newline="", encoding="utf8") as stream:
        alternatives = [r for r in csv.DictReader(stream) if r["covered"] == "true"]
    assert len(alternatives) == covered
    assignments = sum(int(r["raw_noncycle"]) for r in alternatives)
    distant = sum(int(r["nearest_gap_seconds"]) > 7200 for r in alternatives)
    define("EnterpriseAbstract", f'In unthinned LANL records, {covered} of the original 50 tags had a '
           f'qualifying predecessor within their shift.')
    enterprise = (
        f'We returned to the original LANL authentication and red-team files, verified their archived digests, '
        f'and located the same 50 tagged events by original LogOn ordinal and publisher tuple. Across '
        f'{dense["shift_intervals"]} intervals, each beginning at its original eight-hour boundary and ending at '
        f'the last tagged second, we read all {dense["unique_raw_logons_in_intervals"]:,} LogOn records. All '
        f'{dense["reconciled_sampled_logons"]:,} sampled records in those intervals matched on ordinal and '
        f'normalized telemetry. The published stream contained at least one LogOn in every inspected second. '
        f'An eligible predecessor must be an earlier successful, non-self incoming sign-in '
        f'to the tagged source from a host other than the tagged destination.\n\n'
        f'The sampled intervals supplied such a predecessor for {dense["sampled_covered_terminals"]} tags. '
        f'The continuous intervals supplied one for {covered} of 50. For the remaining {50-covered}, the full '
        f'shift prefix still supplied none. Across the covered terminals there were {assignments} possible '
        f'predecessor assignments. For {distant} terminals even the closest was over two hours earlier. '
        f'These are label-directed coverage counts '
        f'before beam pruning or ranking. LANL does not identify which eligible predecessor, if any, '
        f'belonged to the same incident.\n\n')
    diagnostic = load(evidence / "lanl/replay_summary.json")
    enterprise += diagnostic_paragraph(diagnostic)
    (out/"enterprise.tex").write_text(enterprise, encoding="utf8")
    (out/"numbers.tex").write_text("\n".join(commands)+"\n", encoding="utf8")
    figure(reports, out/"budgets.pdf")


def diagnostic_paragraph(data):
    rows = data["arms"]
    return (r"\subhead{What the rankers surfaced in short continuous windows}" + "\n" +
            f'To check actual queues, we replayed {data["events"]:,} unsampled logons in {data["windows"]} '
            f'cold-start intervals. Each starts at an aligned 30-second boundary and ends at the last tagged '
            f'second in that bucket. Of the 50 tags, only {rows["native"]["generated_tagged_terminals"]} entered '
            f'the candidate inventory as terminals. The continuity and fitted models retained '
            f'{rows["native"]["represented_tagged_terminals"]} and '
            f'{rows["calibrated"]["represented_tagged_terminals"]} tagged terminals as route representatives. '
            f'At a five-review cap per interval, the fixed continuity head recovered '
            f'{rows["native"]["reviewed_tagged_terminals"]} distinct tagged terminal events in '
            f'{rows["native"]["reviews"]} reviews. The fitted ranker recovered '
            f'{rows["calibrated"]["reviewed_tagged_terminals"]} in {rows["calibrated"]["reviews"]} reviews. '
            f'This positive-window diagnostic measures tagged sign-ins in proposed pairs. It cannot establish '
            f'their causal predecessor or population alert precision.\n')


def figure(reports, target):
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8, "pdf.fonttype": 42})
    fig, axes = plt.subplots(1, 2, figsize=(6.9, 2.35), sharey=True, layout="constrained")
    colors = {"legacy":"#747A85", "native":"#007A72", "agreement":"#AD5C26"}
    for ax, title in zip(axes, ("Fast", "Slow")):
        for arm, marker in zip(colors, ("s","o","^")):
            values = sorted((r["budget"], r["hits"]) for r in reports[title]["comparison"] if r["arm"] == arm)
            ax.plot(*zip(*values), marker=marker, lw=1.6, ms=4.3, c=colors[arm], label=LABELS[arm])
        ax.set(title=title + " capture", xticks=[1,5,10], xlabel="Maximum reviews per block", ylim=(-1,24))
        ax.spines[["right","top"]].set_visible(False)
        ax.grid(axis="y", color="#E0E5E3")
        ax.set_axisbelow(True)
    axes[0].set_ylabel("Verified pairs retrieved")
    axes[1].legend(frameon=False, loc="upper left", fontsize=7)
    fig.savefig(target, metadata={"CreationDate":None,"ModDate":None})
    plt.close(fig)
