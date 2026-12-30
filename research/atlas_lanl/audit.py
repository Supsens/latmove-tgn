"""Audit LANL event decisions on two distinct retrospective panels."""

import argparse
import csv
import hashlib
import io
import json
import math
from pathlib import Path
from statistics import mean, median
from zipfile import ZipFile

import numpy as np
import polars as pl

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SHADOW = "results_final_delivery/supervised_temporal_shadow_v1/"
PINS = {
    "data": (
        "artifacts/portable/flow-20261115-v3/dataset/portable-flow-inputs.bin",
        "7ff3e790787144889eb1e8e291fed4ee525e24c04dfc4be9f0fdc7fb84300f08",
    ),
    "scores": (
        "artifacts/portable/flow-controls-s42-slice03-output-v1/latmove-output/"
        "snapshot-1795509142957390585-c0960f36accd.bin",
        "c0960f36accd214ff0df33b3c42d37fcaeb500b5392528e222dc365c79e5a86b",
    ),
    "validation": (
        SHADOW + "lanl_validation.parquet",
        "63e12ba1a7b72cfd7466a09b9e750bfac59fe26baeb080ef1149bc663fac1ebf",
    ),
    "test": (
        SHADOW + "lanl_test.parquet",
        "577ee0e800cab7bd8d9d64d1d84a95abd54babeef1240246a7186764552e27af",
    ),
    "rules": (
        SHADOW + "rules.json",
        "0348c7da2db5324db71c245a2eb87966878e56c7d7093ffb78d068288ee3c50b",
    ),
    "historical": (
        "results_final_matrix/lanl/lanl_per_seed_all.csv",
        "5b878c41c3911a9da2fc5846845e3b8fea22b34064600426daea02ac94184e7e",
    ),
    "static": (
        "artifacts/runs_aws/graphsage-s42-b1000-7a7a427c51/manifest.json",
        "63d0f516c5f3ba7435c9dc0715cd95c381a39a47f28aa3f00a3cdfd454774c78",
    ),
}
KEYS = ["event_id", "timestamp", "label"]
FLOW = "feature_flow_matched_1800s"
WINDOWS = (60, 300, 1800)
LINK = "One minus the sigmoid of the learned link logit. Larger values indicate an atypical link."
TAG = "Positive-class output from a supervised fit to retained annotations."
ARMS = {
    "tgn": ("tgn", "Base TGN", LINK),
    "attention": ("tgn_attn", "Attention TGN", LINK),
    "tree": ("xgboost_supervised", "XGBoost", TAG),
    "isolation": (
        "isolation_forest",
        "Isolation Forest",
        "Anomaly percentile against training scores.",
    ),
    "gru": ("gru", "GRU", LINK),
    "graph": (
        "graph",
        "Supervised TGNN",
        "Sigmoid output of the class-weighted authentication model.",
    ),
    "history": ("xgb_history", "History tree", TAG),
}
OLD = {
    "tgn": "Base TGN",
    "graphsage": "Static GraphSAGE",
    "gru": "GRU",
    "isolation_forest": "Isolation Forest",
    "rarity": "Pair rarity",
}


def check(condition, why):
    if not condition:
        raise ValueError(why)


def pinned(root):
    files = {}
    for key, (relative, expected) in PINS.items():
        path = root / relative
        if key in ("historical", "static"):
            observed = hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        else:
            with path.open("rb") as stream:
                observed = hashlib.file_digest(stream, "sha256").hexdigest()
        check(observed == expected, "Changed input " + relative)
        files[key] = path
    return files


def performance(tp, fp, positives, negatives):
    fn, tn = positives - tp, negatives - fp
    check(min(tp, fp, fn, tn) >= 0 and positives and negatives, "Impossible confusion matrix")
    return dict(
        tp=tp,
        fp=fp,
        fn=fn,
        tn=tn,
        alerts=tp + fp,
        precision=tp / (tp + fp) if tp + fp else 0.0,
        recall=tp / positives,
        f1=2 * tp / (2 * tp + fp + fn),
        fpr=fp / negatives,
    )


def ranking_ap(y, score):
    order = np.argsort(-score, kind="stable")
    edges = np.flatnonzero(np.r_[np.diff(score[order]) != 0, True]) + 1
    cumulative = np.cumsum(y[order])[edges - 1]
    return float(np.dot(np.diff(cumulative, prepend=0), cumulative / edges) / y.sum())


def decision(validation, test, rule):
    check(np.isfinite(validation).all() and np.isfinite(test).all(), "Nonfinite scores")
    cap = len(validation) // 1000
    check(cap > 0, "Insufficient validation events")
    value = float(np.partition(validation, -cap)[-cap])
    strict = np.count_nonzero(validation >= value) > cap
    semantics = "strict" if strict else "inclusive"
    check(
        value == rule["threshold"] and semantics == rule["threshold_semantics"],
        "Archived rule differs from validation order statistic",
    )
    return value, ">" if strict else ">=", test > value if strict else test >= value


def compare(row, archived):
    for key in ("precision", "recall", "f1", "average_precision", "false_alerts_per_million"):
        val = (
            row["ap"]
            if key == "average_precision"
            else (row["fpr"] * 1e6 if key == "false_alerts_per_million" else row[key])
        )
        check(math.isclose(float(archived[key]), val, abs_tol=1e-12), f"Mismatch in {key}")


def historical(files):
    """Reconstruct integer counts from saved historical summary rows, without imputing delays."""
    meta = json.loads(files["static"].read_bytes())
    check(
        meta["split_event_counts"] == dict(train=25000, validation=100000, test=100700)
        and meta["labelled_event_count"] == 700,
        "Historical split changed",
    )
    with files["historical"].open(newline="", encoding="utf8") as stream:
        runs = [
            r
            for r in csv.DictReader(stream)
            if int(r["alert_budget_per_million"]) == 1000 and r["model_name"] in OLD
        ]
    rows, models = [], []
    for arm, name in OLD.items():
        seeds = []
        for r in runs:
            if r["model_name"] != arm:
                continue
            check(
                r["dataset_hash"] == meta["dataset_hash"]
                and int(r["validation_event_count"]) == 100000,
                "Mismatched historical model",
            )
            tp = round(float(r["recall"]) * 700)
            fp = round(float(r["false_alerts_per_million"]) / 10)
            delay = (
                int(float(r["detection_delay_seconds"])) if r["detection_delay_seconds"] else None
            )
            check((delay is None) == (tp == 0), "Inconsistent historical detection interval")
            row = dict(
                id=arm,
                name=name,
                seed=int(r["seed"]),
                run=r["run_id"],
                threshold=float(r["threshold"]),
                operator=">" if r["threshold_semantics"] == "strict" else ">=",
                ap=float(r["average_precision"]),
                delay=delay,
                **performance(tp, fp, 700, 100000),
            )
            compare(row, r)
            seeds.append(row)
        check(sorted(t["seed"] for t in seeds) == list(range(42, 47)), "Missing or repeated seed")
        rows.extend(seeds)
        models.append(
            dict(
                id=arm,
                name=name,
                medianF1=median(t["f1"] for t in seeds),
                hitSeeds=sum(t["tp"] > 0 for t in seeds),
                **{k: mean(t[k] for t in seeds) for k in ("ap", "f1", "fpr")},
            )
        )
    return dict(events=100700, positives=700, seeds=5, models=models), rows


def parquet(archive, member):
    return pl.read_parquet(io.BytesIO(archive.read(member)))


def score_audit(files, validation, test, protocol):
    labels = test["label"].to_numpy()
    times = test["timestamp"].to_numpy()
    first = int(times[labels == 1].min())
    flows = test[FLOW].to_numpy() == 1
    auth_val, auth_test = (pl.read_parquet(files[x]) for x in ["validation", "test"])
    rules = json.loads(files["rules"].read_bytes())
    rows, vectors = [], {}
    with ZipFile(files["scores"]) as archive:
        for key, (arm, name, meaning) in ARMS.items():
            use_flow = arm not in rules
            if use_flow:
                path = f"evidence/results/lanl-flow/runs/{arm}-s42/"
                rule = json.loads(archive.read(path + "manifest.json"))
                check(
                    rule["dataset_hash"] == protocol["dataset_hash"]
                    and rule["seed"] == 42
                    and rule["protocol"]["feature_columns"] == protocol["feature_columns"],
                    "Unexpected score source",
                )
                v, s = (parquet(archive, path + x + "scores.parquet") for x in ("validation_", ""))
                check(
                    s.select("source", "destination")
                    .rename({"source": "source_host", "destination": "destination_host"})
                    .equals(test.select("source_host", "destination_host")),
                    "Wrong endpoints",
                )
                column = "anomaly_score"
            else:
                v, s, column, rule = auth_val, auth_test, arm, rules[arm]
            check(
                v.select(KEYS).equals(validation.select(KEYS))
                and s.select(KEYS).equals(test.select(KEYS)),
                "Misaligned prediction keys",
            )
            values = s[column].to_numpy()
            threshold, operator, flags = decision(v[column].to_numpy(), values, rule)
            hits = flags & (labels == 1)
            tp, fp = int(hits.sum()), int((flags & (labels == 0)).sum())
            row = dict(
                id=key,
                name=name,
                threshold=threshold,
                operator=operator,
                flow=use_flow,
                scoreMeaning=meaning,
                ap=ranking_ap(labels, values),
                flowAlerts=int((flows & flags).sum()),
                delay=int(times[hits].min()) - first if tp else None,
                **performance(tp, fp, 50, 250000),
            )
            if use_flow:
                compare(row, rule["metrics"])
                check(
                    np.array_equal(flags, s["is_alert"].to_numpy())
                    and s.filter(pl.col("is_alert")).equals(
                        parquet(archive, path + "alerts.parquet")
                    ),
                    "Archived queue differs from replay",
                )
                check(
                    row["delay"] == rule["metrics"]["detection_delay_seconds"], "First-hit mismatch"
                )
            rows.append(row)
            vectors[key] = values, flags
    return rows, vectors, first


def event(e):
    return dict(
        id=str(e["event_id"]),
        time=e["timestamp"],
        source=e["source_host"],
        destination=e["destination_host"],
        auth=e["authentication_type"],
        success=e["success"],
    )


def aggregate(e, window):
    def val(key):
        return e[f"feature_flow_{key}_{window}s"]

    return dict(
        seconds=window,
        start=e["timestamp"] - window,
        end=e["timestamp"],
        count=int(val("count")),
        bytes=int(val("bytes")),
        packets=int(val("packets")),
        duration=int(val("duration")),
        tcp=val("tcp_fraction"),
        udp=val("udp_fraction"),
    )


def cases(test, vectors):
    chosen = [
        (
            151212402,
            "attention",
            "The attention score crosses its frozen cutoff. A TCP flow completed on this "
            "directed pair in the prior minute. No archived tag matches this sign-in.",
        ),
        (
            151996530,
            "attention",
            "The first tagged alert for the attention model follows the first test tag by "
            "30 seconds. No same-pair flow completed in the preceding 30 minutes.",
        ),
        (
            152000761,
            "graph",
            "The first tagged alert for the authentication-only graph follows two earlier "
            "tagged attempts on the same pair. The graph uses authentication history only.",
        ),
        (
            160742562,
            "tgn",
            "This is the only base TGN alert with a completed same-pair flow in the preceding "
            "30 minutes. Its annotation status is unmatched.",
        ),
        (
            197244237,
            "tree",
            "The supervised tree crosses its cutoff with earlier same-pair traffic. "
            "This sign-in has no matching tag.",
        ),
    ]
    results = []
    for ordinal, model, reason in chosen:
        i = int(np.flatnonzero(test["event_id"].to_numpy() == ordinal).item())
        e = test.row(i, named=True)
        hosts = [e["source_host"], e["destination_host"]]
        prior = test.filter(
            (pl.col("timestamp") < e["timestamp"])
            & (pl.col("source_host").is_in(hosts) | pl.col("destination_host").is_in(hosts))
        ).tail(5)
        scores = {
            key: dict(score=float(values[i]), alert=bool(flags[i]))
            for key, (values, flags) in vectors.items()
        }
        check(scores[model]["alert"], "Exemplar is not an alert")
        results.append(
            dict(
                **event(e),
                logon=e["logon_type"],
                tagged=bool(e["label"]),
                model=model,
                reason=reason,
                scores=scores,
                flows=[aggregate(e, w) for w in WINDOWS],
                prior=[event(p) for p in prior.iter_rows(named=True)],
            )
        )
    return results


def write_csv(path, rows):
    with path.open("w", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def build(root=ROOT, out=HERE):
    files = pinned(root)
    with ZipFile(files["data"]) as dataset:
        protocol = json.loads(dataset.read("dataset/manifest.json"))
        val, test = (
            parquet(dataset, "dataset/" + key + ".parquet") for key in ("validation", "test")
        )
    for frame, n, tags in [(val, 100052, 52), (test, 250050, 50)]:
        check(
            len(frame) == n
            and frame["label"].sum() == tags
            and frame["event_id"].n_unique() == n
            and frame["timestamp"].is_sorted(),
            "Wrong cohort",
        )
    check(
        len(protocol["feature_columns"]) == 33 and test["feature_flow_source_available"].min() == 1,
        "Missing flow source",
    )
    coverage = []
    for w in WINDOWS:
        selected = test.filter(pl.col(f"feature_flow_matched_{w}s") == 1)
        coverage.append(dict(seconds=w, events=len(selected), tags=selected["label"].sum()))
    models, vectors, first = score_audit(files, val, test, protocol)
    old, seeds = historical(files)
    result = dict(
        events=len(test),
        positives=test["label"].sum(),
        firstTag=first,
        coverage=coverage,
        models=models,
        cases=cases(test, vectors),
        historical=old,
    )
    out.mkdir(exist_ok=True, parents=True)
    for key, rows in (
        ("models", models),
        ("coverage", coverage),
        ("historical", seeds),
        ("historical_means", old["models"]),
    ):
        write_csv(out / (key + ".csv"), rows)
    (out / "audit.json").write_bytes(
        (json.dumps(result, indent=2, allow_nan=False) + "\n").encode()
    )
    files_out = [
        "audit.json",
        "models.csv",
        "coverage.csv",
        "historical.csv",
        "historical_means.csv",
    ]
    receipt = dict(
        inputs=PINS,
        outputs={k: hashlib.sha256((out / k).read_bytes()).hexdigest() for k in files_out},
    )
    (out / "receipt.json").write_bytes((json.dumps(receipt, indent=2) + "\n").encode())
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE)
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    print(build(args.root, args.out)["coverage"])
