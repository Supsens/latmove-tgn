"""Render self-contained, accessible research figures from the staged, verified CSVs."""

import csv
import hashlib
import math
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree as ET


@dataclass(frozen=True)
class Cohort:
    file: str
    source: str
    title: str
    kind: str
    numerator: str
    count: str
    positive: str
    measure: str
    notes: tuple[str, ...]
    model_key: str = "model"
    split: str = ""
    filter_field: str = "split"


COHORTS = (
    Cohort(
        "lanl_full_ap",
        "lanl_flow/matched_full.csv",
        "Full LANL flow test",
        "ENRICHED RETROSPECTIVE TEST",
        "annotation matches",
        "test_events",
        "test_positives",
        "test_AP",
        (
            "XGBoost uses supervised labels; the fixed blend includes XGBoost. The two logistic",
            "fits use different training sets and features. Unmatched events are not known benign.",
        ),
    ),
    Cohort(
        "lanl_kev_panel_ap",
        "lanl_kev/test_panel.csv",
        "LANL matched Kev panel",
        "RETROSPECTIVE SAMPLED PANEL",
        "annotation matches",
        "panel_events",
        "panel_positives",
        "panel_average_precision",
        (
            "All 50 matches plus 1,000 sampled unmatched events; unweighted panel AP only.",
            "Only tuned Kev and matched logistic share the same 256 fit examples and 11 fields.",
        ),
    ),
    Cohort(
        "external_synthetic_full_ap",
        "external_synthetic/full_test.csv",
        "Full external authentication test",
        "PUBLIC SIMULATION",
        "authored positives",
        "test_events",
        "test_positives",
        "test_AP",
        (
            "Frozen logistic transfers from LANL; in-domain logistic is fitted to synthetic data.",
            "The blend includes supervised XGBoost. One simulation is not a production network.",
        ),
    ),
    Cohort(
        "external_synthetic_panel_ap", "external_synthetic/kev_uniform_panel.csv",
        "External authentication: uniform test panel", "SAMPLED PUBLIC SIMULATION",
        "authored positives", "rows", "positives", "sample_AP",
        ("All arms use the same 512 label-blind random draws without replacement from 90,000 test events.",
         "Kev heads use no synthetic fitting; panel AP is not full-test AP. No alert threshold was set."),
    ),
    Cohort(
        "lanl_kev_queue_validation_ap", "lanl_kev/frozen_queue.csv",
        "LANL: validation queue reranking", "CONDITIONAL ON THE FROZEN XGBOOST GATE",
        "annotation matches", "queue_events", "queue_positives", "within_queue_AP",
        ("The gate selects 100 of 100,052 validation events and reaches 35 of 52 annotation matches.",
         "These ranks change only the order of already selected events, not membership or alert volume."),
        "method", "validation",
    ),
    Cohort(
        "lanl_kev_queue_test_ap", "lanl_kev/frozen_queue.csv",
        "LANL: test queue reranking", "CONDITIONAL ON THE FROZEN XGBOOST GATE",
        "annotation matches", "queue_events", "queue_positives", "within_queue_AP",
        ("The gate selects 152 of 250,050 test events and reaches 37 of 50 annotation matches.",
         "The remaining 13 matches are outside every reranker's reach. This is not full-stream Kev AP."),
        "method", "test",
    ),
    Cohort(
        "fusion_lanl_ap", "logistic_tgn_fusion/comparison.csv",
        "Frozen-score fusion: LANL flow test", "EXPLORATORY / ENRICHED RETROSPECTIVE TEST",
        "annotation matches", "test_events", "test_positives", "test_AP",
        ("Meta-heads use only the earlier validation segment; a disjoint later segment sets thresholds.",
         "Compare matched meta-heads to isolate adding TGN. Raw XGBoost remains the strongest arm."),
        "arm", "lanl", "study",
    ),
    Cohort(
        "fusion_external_ap", "logistic_tgn_fusion/comparison.csv",
        "Frozen-score fusion: simulation test", "EXPLORATORY / PUBLIC AUTHENTICATION SIMULATION",
        "authored positives", "test_events", "test_positives", "test_AP",
        ("Separate fits within this simulation; no transfer of fitted coefficients between domains.",
         "Both matched contrasts decrease when TGN is added. Raw XGBoost remains the strongest arm."),
        "arm", "external", "study",
    ),
)
LABELS = {
    "xgboost_supervised": "XGBoost (supervised)",
    "fixed_xgb_tgn": "Fixed XGBoost + TGN",
    "logistic_matched_11": "Logistic (matched, 11 fields)",
    "logistic_supervised_33": "Logistic (33 fields)",
    "tgn": "Base TGN",
    "kev_released": "Kev (released)",
    "kev_tuned": "Kev (tuned head)",
    "kev_frozen_lanl": "Kev (frozen LANL head)",
    "logistic": "Logistic (in-domain)",
    "rarity": "Pair rarity",
    "isolation_forest": "Isolation Forest",
    "static_graphsage": "Static GraphSAGE",
    "logistic_frozen_lanl": "Logistic (frozen LANL)",
    "tgn_no_time": "TGN without time",
    "tgn_no_memory": "TGN without memory",
    "tgn_no_edge_features": "TGN without edge features",
    "tgn_attn": "Attention TGN",
    "base_tgn": "Base TGN",
    "xgboost": "XGBoost (gate score)",
    "gru": "GRU",
    "tgn_gru_mean": "TGN + GRU mean",
    "star_tgn_hybrid": "STAR-TGN hybrid",
    "star_tgn_hybrid_no_risk": "STAR-TGN without risk",
    "star_tgn_hybrid_no_path": "STAR-TGN without path",
    "star_tgn_hybrid_no_sequence": "STAR-TGN without sequence",
    "raw_lr": "Logistic (raw)",
    "raw_tgn": "Base TGN (raw)",
    "raw_xgb": "XGBoost (raw)",
    "meta_lr": "Meta: logistic",
    "meta_lr_tgn": "Meta: logistic + TGN",
    "meta_lr_xgb": "Meta: logistic + XGBoost",
    "meta_lr_xgb_tgn": "Meta: logistic + XGBoost + TGN",
}
INK, SECONDARY, MARK, GRID, BASE = "#172932", "#465963", "#086660", "#dae2e2", "#8b4910"


def element(parent, tag, **attrs):
    return ET.SubElement(parent, tag, {k.replace("_", "-"): str(v) for k, v in attrs.items()})


def line(parent, x1, y1, x2, y2, color, width=1, **attrs):
    return element(
        parent, "line", x1=x1, y1=y1, x2=x2, y2=y2, stroke=color, stroke_width=width, **attrs
    )


def text(parent, x, y, content, size=16, color=INK, **attrs):
    element(parent, "text", x=x, y=y, font_size=size, fill=color, **attrs).text = content


def render(public: Path, spec: Cohort) -> bytes:
    with (public / spec.source).open(newline="", encoding="utf-8") as f:
        rows = [{**r, "model": r[spec.model_key]} for r in csv.DictReader(f)
                if not spec.split or r[spec.filter_field] == spec.split]
    counts = {(int(r[spec.count]), int(r[spec.positive])) for r in rows}
    if len(counts) != 1 or len({r["model"] for r in rows}) != len(rows):
        raise ValueError(f"Figure requires unique arms on one cohort: {spec.source}")
    n, positives = counts.pop()
    if not 0 < positives <= n:
        raise ValueError(f"Invalid event counts: {spec.source}")
    prev = positives / n
    rows.sort(key=lambda r: (-float(r[spec.measure]), r["model"]))
    x, end, start, step = 295, 768, 188, 33
    bottom = start + len(rows) * step - 10
    footer = bottom + 66
    height = footer + 44 + 20 * len(spec.notes)
    chart = ET.Element(
        "svg",
        {
            "xmlns": "http://www.w3.org/2000/svg",
            "width": "876",
            "height": str(height),
            "viewBox": f"0 0 876 {height}",
            "role": "img",
            "aria-labelledby": "title description",
            "data-prevalence": str(prev),
            "data-source-table": spec.source,
        },
    )
    element(chart, "title", id="title").text = f"{spec.title}: average precision"
    baseline = f"{prev:.5f}" if prev < 0.001 else f"{prev:.4f}"
    summary = f"{n:,} events; {positives:,} {spec.numerator}. Constant-score AP: {baseline}."
    names = {r["model"]: LABELS.get(r["model"], r["model"].replace("_", " ")) for r in rows}
    values = "; ".join(f"{names[r['model']]}: {r[spec.measure]}" for r in rows)
    element(chart, "desc", id="description").text = " ".join((summary, values + ".", *spec.notes))
    element(chart, "rect", x=0, y=0, width=876, height=height, fill="#ffffff")
    body = element(chart, "g", font_family="Arial, Helvetica, sans-serif")
    text(body, 32, 28, spec.kind, 12, MARK, font_weight="bold", letter_spacing="1.3")
    text(body, 32, 66, spec.title, 32, font_weight="bold")
    text(body, 33, 94, f"{n:,} events  ·  {positives:,} {spec.numerator}", 18, SECONDARY)
    line(body, 33, 121, 61, 121, BASE, 2, stroke_dasharray="5 4")
    text(body, 70, 126, f"Constant-score AP = prevalence ({baseline})", 15, BASE)
    text(body, 32, 161, "Model", 15, SECONDARY, font_weight="bold")
    text(body, x, 161, "Average precision (0\N{EN DASH}1)", 15, SECONDARY, font_weight="bold")
    text(body, 844, 161, "AP", 15, SECONDARY, text_anchor="end", font_weight="bold")
    for i in range(5):
        fraction = i / 4
        px = x + (end - x) * fraction
        line(body, px, 174, px, bottom, GRID)
        text(body, px, bottom + 22, f"{fraction:g}", 14, SECONDARY, text_anchor="middle")
    ref = x + (end - x) * prev
    line(body, f"{ref:.5f}", 174, f"{ref:.5f}", bottom, BASE, 2, stroke_dasharray="5 4")
    for index, row in enumerate(rows):
        model, raw = row["model"], row[spec.measure]
        value = float(raw)
        if not math.isfinite(value) or not 0 <= value <= 1:
            raise ValueError(f"Invalid AP for {model}: {raw}")
        y = start + index * step
        gx = f"{x + (end - x) * value:.5f}"
        group = element(body, "g", data_model=model, data_ap=raw)
        text(group, 32, y + 5, names[model], 16)
        line(group, x, y, gx, y, MARK, 3)
        element(group, "circle", cx=gx, cy=y, r="4.7", fill=MARK)
        text(group, 844, y + 5, f"{value:.4f}", 16, text_anchor="end", font_weight="bold")
    line(body, 32, footer - 24, 844, footer - 24, GRID)
    for index, note in enumerate(spec.notes):
        text(body, 32, footer + index * 20, note, 15, SECONDARY)
    source = spec.source + (f" ({spec.filter_field}: {spec.split})" if spec.split else "")
    text(body, 32, height - 19, f"Source: {source}", 13, SECONDARY)
    ET.indent(chart, space="  ")
    return ET.tostring(chart, encoding="utf-8", xml_declaration=True) + b"\n"


def transfer_card(rows):
    """Display within-source ranks, never a pooled AP or a cross-source winner."""
    names={"pooled":"Rushan · all scenarios","full SSH":"Security-Gym · eligible SSH",
           "all":"Unraveled · all logons","nonloop":"Unraveled · remote only",
           "fox":"AIT · fox"}
    arms={"graph":"Temporal GNN","neural_no_graph":"No neighbors","logistic":"Logistic",
          "xgb_current":"XGB current","xgb_history":"XGB history"}
    sets={k:{r["arm"]:r for r in rows if r["cohort"]==k} for k in names}
    sets={k:v for k,v in sets.items() if v}
    if not sets or any(set(v)!=set(arms) for v in sets.values()):
        raise ValueError("Missing frozen arms in a transfer figure cohort")
    h=155+len(sets)*60
    chart=ET.Element("svg",{"xmlns":"http://www.w3.org/2000/svg","width":"920","height":str(h),
                            "viewBox":f"0 0 920 {h}","role":"img","aria-labelledby":"title desc"})
    element(chart,"title",id="title").text="How five LANL-frozen models rank on new sources"
    element(chart,"desc",id="desc").text="Within each source: competition rank followed by average precision. Darker teal marks a first rank. Populations and labels differ. The remote-only Unraveled row is a subset."
    element(chart,"rect",width=920,height=h,fill="#ffffff")
    body=element(chart,"g",font_family="Arial, sans-serif")
    text(body,22,33,"Frozen-model transfer: rank within each cohort",25,font_weight="bold")
    text(body,22,56,"Ranks use unrounded average precision within each row. Ties share rank. No target refitting.",15,SECONDARY)
    for j,title in enumerate(arms.values()):
        text(body,292+135*j,85,title,15,text_anchor="middle",font_weight="bold")
    for i,(k,data) in enumerate(sets.items()):
        y=95+i*60
        text(body,22,y+21,names[k],15,font_weight="bold")
        r=next(iter(data.values()))
        text(body,22,y+41,f'{int(r["events"]):,} events / {int(r["positives"]):,} positive',13,SECONDARY)
        for j,arm in enumerate(arms):
            r=data[arm]; x=292+135*j
            cell=ET.SubElement(body,"g",{"data-cohort":k,"data-arm":arm,"data-rank":r["rank"],"data-ap":r["average_precision"]})
            best=int(r["rank"])==1
            element(cell,"rect",x=x-62,y=y,width=124,height=51,rx=5,fill="#155f62" if best else "#eff4f5")
            color="#ffffff" if best else INK
            text(cell,x,y+22,"#"+r["rank"],19,color,text_anchor="middle",font_weight="bold")
            text(cell,x,y+42,f'AP {float(r["average_precision"]):.6f}',13,color,text_anchor="middle")
    text(body,22,h-17,"Source: new_datasets/ranking.csv  |  Workload and missed annotations are reported separately in the CSV.",13,SECONDARY)
    ET.indent(chart,space="  ")
    return ET.tostring(chart,encoding="utf-8",xml_declaration=True)+b"\n"


def write_figures(public):
    folder = public / "figures"
    folder.mkdir()
    result = {}
    for spec in COHORTS:
        path = folder / f"{spec.file}.svg"
        payload = render(public, spec)
        path.write_bytes(payload)
        result[path.relative_to(public).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    with (public/"new_datasets/ranking.csv").open(encoding="utf-8",newline="") as fp:
        card=transfer_card(list(csv.DictReader(fp)))
    path=folder/"new_dataset_ranks.svg"
    path.write_bytes(card)
    result[path.relative_to(public).as_posix()]=hashlib.sha256(card).hexdigest()
    return result
