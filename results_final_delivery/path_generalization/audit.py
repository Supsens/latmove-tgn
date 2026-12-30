"""Compare archived TGN/GRU family holdouts; no generation, training, or replay."""
import argparse
import csv
import hashlib
import json
import math
from collections import defaultdict
from pathlib import Path

from results_final_delivery import audit_scenario_holdouts as historical

ROOT = Path(__file__).resolve().parents[2]
OLD = ROOT / "results_final_delivery/authchain_holdouts_v1/receipt.json"
PINS = {
    OLD: "8b81a359a45754c1cbcd674940fbfe09d5ddf6129e2b9c31b59ec5c4185990ab",
    Path(historical.__file__): "b6dcddb3787276030122caf927cc5ca0d589d1cccd01e990dfc59b160ba57273",
    ROOT/"src/latmove_tgn/datasets/scenario_adapter.py": "74772e7d906475371d955decff02ade9303e2bbdf6d9ae104f40be5916b77126",
    ROOT/"src/latmove_tgn/datasets/scenario_pipeline.py": "b422809973f1e7f36115347e540f90451d0c0516284e9bdd25bbd758e940bd64",
    ROOT/"src/latmove_tgn/evaluation/path_metrics.py": "fa4f46b5c81d0e0174b71af840c3fad79a0a7293f93239297a6a482a91749d4e",
}
PATHSET = {"v1": "f14711c9402c392dac4389257594822607613de37e072ae634daf5e1c934f9ae",
           "v2": "7cec8e2620e486654dc4581e11697d466282837204c5e1d5d62c57a5398b9abb"}
DIRECT = ("entry_in_paths", "prefix2_at_start", "prefix2_eligible", "all_edges_in_union")
ARMS = ("tgn", "gru")


def check(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def count_from_rate(rate, denominator):
    count = float(rate)*denominator
    check(0 <= count <= denominator and math.isclose(count,round(count),abs_tol=1e-8,rel_tol=0),
          "Archived rate does not imply an integer numerator")
    return round(count)


def reconstruct(truth, predicted, allowed):
    """All IDs remain private. Prefix = first two true IDs at start of ONE saved prediction."""
    exact = {tuple(p) for p in predicted}
    union = {e for p in predicted for e in p}
    true_edges = {e for p in truth for e in p}
    check(union <= allowed and true_edges <= allowed and all(truth) and all(predicted),
          "Empty path or event outside its held-out test slice")
    check(sum(map(len,truth))==len(true_edges), "Nonunique truth event-edge identity")
    prefixes = {p[:2] for p in exact if len(p)>=2}
    return dict(hit_paths=sum(bool(union.intersection(p)) for p in truth),
                covered_edges=len(union & true_edges), exact_paths=sum(tuple(p) in exact for p in truth),
                entry_in_paths=sum(p[0] in union for p in truth),
                prefix2_at_start=sum(len(p)>=2 and tuple(p[:2]) in prefixes for p in truth),
                prefix2_eligible=sum(len(p)>=2 for p in truth),
                all_edges_in_union=sum(set(p)<=union for p in truth))


def fixture_truth(events, family, cut, known):
    # Same stable all-events integer mapping as scenario_adapter.events and
    # scenario_pipeline.scenario_event_ids, before the family-specific split.
    events = sorted(events,key=lambda e:(int(e["timestamp"]),e["event_id"]))
    check(len({e["event_id"] for e in events})==len(events),"Duplicate fixture source identifier")
    allowed, grouped = set(), defaultdict(list)
    for i,e in enumerate(events):
        if e["technique"] == family:
            check(int(e["timestamp"])>=cut,"Held-out family occurred before test")
        if int(e["timestamp"])<cut:
            continue
        positive = int(e["is_malicious"]) == 1
        if positive and e["technique"] not in {*known,family}:
            continue
        allowed.add(str(i))
        if positive:
            check(e["technique"]==family,"Unexpected positive family in test")
            grouped[e["path_id"]].append((int(e["path_order"]),str(i)))
    out = []
    for path in grouped.values():
        path.sort()
        check([step for step,_ in path]==list(range(1,len(path)+1)), "Hole in ground-truth order")
        out.append(tuple(key for _,key in path))
    return out, allowed


def cells_for(version, baseline, inputs):
    _, identity = historical.audit(version, historical.PINS[version])
    check(json.loads(json.dumps(identity)) == baseline["sources"][version],
          "Historical cohort, primitive-file set or metric-index identity changed")
    slug = historical.PINS[version][0]
    folder = ROOT / "data/scenarios" / slug
    ds = json.loads((folder/"authchain_manifest.json").read_bytes())
    inputs[(folder/"authchain_manifest.json").relative_to(ROOT).as_posix()] = sha((folder/"authchain_manifest.json").read_bytes())
    index = ROOT / "results_final_matrix/scenario" / f"{version}_combined_50k.csv"
    raw = historical.read_csv(folder/"authchain.csv")
    inputs[(folder/"authchain.csv").relative_to(ROOT).as_posix()] = identity["dataset_sha256"]
    inputs[index.relative_to(ROOT).as_posix()] = identity["cell_index_sha256"]
    source = [r for r in historical.read_csv(index) if r["model_name"] in ARMS]
    counts, files = [], {}
    for family in historical.FAMILIES:
        truth, allowed = fixture_truth(raw, family, ds["validation_end"], ds["known_techniques"])
        n, edges, paths = len(allowed), sum(map(len,truth)), len(truth)
        check((n,edges,paths) == tuple(identity["test_event_positive_path_counts"][family]),"Cohort mismatch")
        for r in sorted((r for r in source if r["held_out_technique"]==family),key=lambda r:(r["model_name"],int(r["seed"]))):
            seed = int(r["seed"])
            k = dict(fixture=version,family=family,arm=r["model_name"],seed=seed,test_events=n,
                     annotated_event_edges=edges,true_paths=paths,predicted_paths=int(r["path_count"]),
                     alert_count=int(r["alert_count"]),event_AP=float(r["average_precision"]),
                     tp_event_alerts=count_from_rate(r["recall"],edges),
                     hit_paths=count_from_rate(r["unseen_technique_recall"],paths),
                     covered_edges=count_from_rate(r["true_edge_coverage"],edges),
                     exact_paths=count_from_rate(r["exact_path_recovery"],paths))
            check(count_from_rate(r["scenario_detection_rate"],paths)==k["hit_paths"],"Path rate conflict")
            check(math.isclose(float(r["precision"]), k["tp_event_alerts"]/k["alert_count"] if k["alert_count"] else 0,
                               abs_tol=1e-12), "Archived event precision/count conflict")
            if seed <= 44:
                p = ROOT / "artifacts" / f"scenario-runs-{version}" / r["run_id"] / "paths.json"
                bits = p.read_bytes()
                files[r["run_id"]] = sha(bits)
                pred = [tuple(prediction["event_ids"]) for prediction in json.loads(bits)]
                check(k["predicted_paths"]==len(pred), "Prediction path count mismatch")
                repeat = reconstruct(truth,pred,allowed)
                check(all(k[key]==val for key,val in repeat.items() if key in k),
                      f"Ordered path or event-edge identity disagrees: {version}/{family}/{seed}/{r['model_name']}")
                k.update({f:repeat[f] for f in DIRECT}, source_grade="direct_saved_path_ids_plus_index")
            else:
                k.update(dict.fromkeys(DIRECT,None),source_grade="pinned_index_only")
            counts.append(k)
    digest = sha("".join(f"{key}:{h}\n" for key,h in sorted(files.items())).encode())
    check(digest == PATHSET[version] and len(counts)==40 and len(files)==24,
          "Saved predicted-path cohort or pinned bytes differ")
    return counts


def summarize(cells):
    def total(field, group):
        return sum(r[field] for r in group)
    families, paired = [], []
    for version in ("v1","v2"):
        for family in historical.FAMILIES:
            group = {}
            for arm in ARMS:
                sub = [r for r in cells if (r["fixture"],r["family"],r["arm"])==(version,family,arm)]
                direct = [r for r in sub if r["entry_in_paths"] is not None]
                check(sorted(r["seed"] for r in sub)==[42,43,44,45,46] and len(direct)==3,"Missing paired seed")
                f = dict(fixture=version,family=family,arm=arm,unique_true_paths=sub[0]["true_paths"],
                    unique_true_event_edges=sub[0]["annotated_event_edges"],test_events_per_seed=sub[0]["test_events"],
                    n_seeds=5,n_direct_seeds=3,all_seed_path_replays=total("true_paths",sub),
                    all_seed_true_edge_replays=total("annotated_event_edges",sub),
                    direct_path_replays=total("true_paths",direct))
                for field in ("hit_paths","covered_edges","exact_paths","tp_event_alerts","alert_count","predicted_paths"):
                    f[field] = total(field,sub)
                for field in DIRECT:
                    f[field] = total(field,direct)
                for name,n,d in (("any_path_rate","hit_paths","all_seed_path_replays"),
                                  ("edge_coverage","covered_edges","all_seed_true_edge_replays"),
                                  ("exact_path_rate","exact_paths","all_seed_path_replays"),
                                  ("direct_entry_rate","entry_in_paths","direct_path_replays"),
                                  ("direct_prefix2_rate","prefix2_at_start","prefix2_eligible")):
                    f[name] = f[n]/f[d] if f[d] else None
                group[arm] = f
                families.append(f)
            paired.append({"fixture":version,"family":family,"contrast":"TGN minus GRU",
                "all_seed_path_replays_per_arm":group["tgn"]["all_seed_path_replays"],
                "direct_path_replays_per_arm":group["tgn"]["direct_path_replays"],
                **{f"delta_{k}":group["tgn"][k]-group["gru"][k] for k in
                  ("any_path_rate","edge_coverage","exact_path_rate","direct_entry_rate","direct_prefix2_rate")}})
    return families, paired


def build(out):
    if out.exists(): raise FileExistsError(f"Target already exists: {out}")
    inputs = {}
    for p, h in PINS.items():
        check(sha(p.read_bytes())==h, f"Pinned source changed: {p.name}")
        inputs[p.relative_to(ROOT).as_posix()]=h
    baseline = json.loads(OLD.read_bytes())
    cells = [r for version in ("v1","v2") for r in cells_for(version,baseline,inputs)]
    families, paired = summarize(cells)
    out.mkdir(parents=True,exist_ok=False)
    outputs = {}
    for name,rows in (("seed_cells.csv",cells),("family_comparison.csv",families),("paired_family.csv",paired)):
        with (out/name).open("x",encoding="utf-8",newline="") as stream:
            w = csv.DictWriter(stream,rows[0],lineterminator="\n")
            w.writeheader(); w.writerows(rows)
        outputs[name]=sha((out/name).read_bytes())
    rec = dict(schema="authchain_passive_family_path_audit/v1",budget_per_million=50000,
        metric_units="Event-edges are unique event IDs; hit = at least one in any predicted path. Exact = full ordered IDs equal a single prediction.",
        entry_definition="First annotated true event is present anywhere in saved paths (not all isolated alerts). This is not initial network/perimeter compromise.",
        prefix_definition="First two ordered true events start one predicted path. Denominator excludes truth paths shorter than two. All-edges-in-union ignores order and fragmentation.",
        scope="Posthoc archived in-project fixtures, not external attack generalization. Repeats reuse the same paths across 5 seeds; not independent incidents. No new model fit, threshold, synthetic event or attack replay.",
        grades="48 cells on seeds 42-44 directly recalculate IDs and corroborate indexed rates; 32 on seeds 45-46 use only pinned index. No imputation of entry or prefix metrics. Legacy STAR excluded.",
        source_sha256=inputs, retained_predicted_path_set_sha256=PATHSET,
        implementation_sha256=sha(Path(__file__).read_bytes()), output_sha256=outputs)
    with (out/"receipt.json").open("x",encoding="utf-8",newline="\n") as f:
        json.dump(rec,f,indent=2,allow_nan=False); f.write("\n")
    print(f"80 seed cells, 48 direct-ID reconstructions, 16 arm/family rows, 8 paired comparisons: {out}")
    return rec


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    build(parser.parse_args().out)
