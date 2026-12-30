"""Replay archived LANL scores, then link tagged ranks to audited shift prefixes."""

import argparse
import csv
import hashlib
import io
import json
import math
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import polars as pl

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
STUDY = "results_final_delivery/supervised_temporal_shadow_v1/"
OFFLINE = "results_final_delivery/offline/"
AUDIT = "delivery/observed-edition/evidence/lanl/"
PINS = {
    "archive": (
        "artifacts/portable/flow-20261115-v3/dataset/portable-flow-inputs.bin",
        "7ff3e790787144889eb1e8e291fed4ee525e24c04dfc4be9f0fdc7fb84300f08",
    ),
    "predictions": (
        STUDY + "lanl_test.parquet",
        "577ee0e800cab7bd8d9d64d1d84a95abd54babeef1240246a7186764552e27af",
    ),
    "rules": (
        STUDY + "rules.json",
        "0348c7da2db5324db71c245a2eb87966878e56c7d7093ffb78d068288ee3c50b",
    ),
    "reference": (
        "results_final_delivery/supervised_shadow_publication_v1/comparison.csv",
        "2a57d49d794056827b5cdad401ad27a475a60a2d9564ac8c34394e132f564124",
    ),
    "broader": (
        OFFLINE + "fixed_xgb_tgn_rebuilt/test_predictions.parquet",
        "e229e250972636d027e1d03b74cf0df902f155ec788fc94ffb71e8fac5799490",
    ),
    "broader_reference": (
        OFFLINE + "lanl_flow_matched_full.csv",
        "34688c4235a0317789106e436382e1284889122b780792671ff75ae307e4f4e8",
    ),
    "terminals": (
        AUDIT + "terminals.csv",
        "3cf11a56455534775d5f069d185a903ed170b0a4a034b7487256e897a3b6b0be",
    ),
    "intervals": (
        AUDIT + "intervals.csv",
        "c183afbcde9a8ac1d9e3b369314794820481682856bb38b6be5658e8bba0730c",
    ),
}
KEYS = ["event_id", "timestamp", "label"]
FIELDS = ["event_id", "timestamp", "source_host", "destination_host", "source_user", "success"]
MODELS = {"graph": "Supervised TGNN", "history": "History tree", "broad": "Broader tree"}
BUDGETS = [*range(1, 501), 750, 1000]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def partitions(path):
    frames = {}
    last = -1
    with ZipFile(path) as archive:
        for name, n, tags in [
            ("train", 100598, 598),
            ("validation", 100052, 52),
            ("test", 250050, 50),
        ]:
            data = archive.read(f"dataset/{name}.parquet")
            frame = pl.read_parquet(io.BytesIO(data), columns=[*FIELDS, "label"])
            require(
                len(frame) == n
                and frame["label"].is_in([0, 1]).all()
                and frame["label"].sum() == tags
                and frame["event_id"].n_unique() == n
                and not sum(frame.null_count().row(0))
                and frame["timestamp"].is_sorted()
                and frame["timestamp"].min() > last,
                f"Invalid {name} partition",
            )
            frames[name] = frame
            last = frame["timestamp"].max()
    return frames


def align(test, predictions, broader, terminals):
    for frame in [predictions, broader]:
        require(test.select(KEYS).equals(frame.select(KEYS)), "Prediction identity mismatch")
    fields = ["event_id", "timestamp", "source_host", "destination_host"]
    tagged = test.filter(pl.col("label") == 1)
    require(
        tagged.select(fields).equals(terminals.select(fields)),
        "Terminal identity mismatch",
    )
    require(
        terminals["covered"].equals(
            terminals["eligible_terminal"] & (terminals["raw_noncycle"] > 0)
        )
        and terminals["covered"].equals(terminals["nearest_gap_seconds"].is_not_null())
        and terminals["covered"].sum() == 10
        and terminals["sampled_noncycle"].sum() == 0,
        "Inconsistent terminal audit",
    )


def source_lookup(train):
    """Fit exactly once on train tags. No validation or test keys enter this set."""
    return sorted(train.filter(pl.col("label") == 1)["source_host"].unique().to_list())


def source_audit(frames, sources):
    summaries, hosts = [], []
    for split, frame in frames.items():
        admitted = frame.filter(pl.col("source_host").is_in(sources))
        tagged = frame.filter(pl.col("label") == 1)
        summaries.append(
            dict(
                split=split,
                events=len(frame),
                tagged=len(tagged),
                reviews=len(admitted),
                hits=admitted["label"].sum(),
                active_train_sources=admitted["source_host"].n_unique(),
                tagged_sources=tagged["source_host"].n_unique(),
                unseen_tagged_sources=len(set(tagged["source_host"]) - set(sources)),
            )
        )
        for source in sources:
            group = admitted.filter(pl.col("source_host") == source)
            hosts.append(
                dict(split=split, source=source, events=len(group), tagged=group["label"].sum())
            )
    return summaries, hosts


def prefix_audit(cache, intervals, test, terminals, sources):
    """Count the same source-only rule on both inventories for each identical interval."""
    rows, hashes = [], {}
    for iv in intervals.iter_rows(named=True):
        start, stop = iv["shift_start"], iv["last_tag_second"]
        parts = sorted(cache.glob(f"{start}-*.parquet"))
        require(parts, f"No archived prefix fragments for {start}")
        hashes.update({p.name: digest(p) for p in parts})
        full = pl.read_parquet(parts, columns=FIELDS).sort("event_id")
        sample = test.filter(pl.col("timestamp").is_between(start, stop))
        require(
            len(full) == iv["full_logons"]
            and len(sample) == iv["sampled_logons"]
            and full["timestamp"].is_sorted()
            and full["timestamp"].min() == start
            and full["timestamp"].max() == stop
            and full["event_id"].diff().drop_nulls().eq(1).all()
            and sample["label"].sum() == iv["tagged_terminals"],
            f"Prefix inventory mismatch at {start}",
        )
        offsets = sample["event_id"].to_numpy() - full["event_id"][0]
        require(full[offsets].equals(sample.select(FIELDS)), f"Prefix identity mismatch at {start}")
        # Recount eligible earlier events directly from the archived prefix.
        tags = terminals.filter(pl.col("shift_start") == start)
        inbound = full.filter(
            pl.col("success")
            & (pl.col("source_host") != pl.col("destination_host"))
            & pl.col("destination_host").is_in(tags["source_host"].unique().to_list())
        )
        for tag in tags.iter_rows(named=True):
            earlier = inbound.filter(
                (pl.col("destination_host") == tag["source_host"])
                & (pl.col("source_host") != tag["destination_host"])
                & (pl.col("timestamp") < tag["timestamp"])
            )
            nearest = earlier["event_id"][-1] if len(earlier) else None
            gap = tag["timestamp"] - earlier["timestamp"][-1] if len(earlier) else None
            require(
                len(earlier) == tag["raw_noncycle"]
                and nearest == tag["latest_predecessor_event_id"]
                and gap == tag["nearest_gap_seconds"],
                "Predecessor reconciliation failed",
            )
        admitted = pl.col("source_host").is_in(sources)
        hits = sample.filter(admitted)["label"].sum()
        require(hits == len(tags), "Source control misses an archived terminal")
        rows.append(
            dict(
                shift_start=start,
                last_second=stop,
                sample_events=len(sample),
                sample_reviews=sample.filter(admitted).height,
                full_events=len(full),
                full_reviews=full.filter(admitted).height,
                linked_tags=hits,
            )
        )
    return rows, hashes


def tie_keys(ids):
    # Original LogOn ordinal as an unpadded decimal string. Scores have priority.
    return np.array([hashlib.sha256(str(i).encode("ascii")).digest() for i in ids], dtype="S32")


def ranking(scores, keys, labels):
    """Compute AP at complete score groups, and 1-based ranks with a common digest tie key."""
    require(np.isfinite(scores).all() and np.all((scores >= 0) & (scores <= 1)), "Invalid score")
    order = np.lexsort((keys, -scores))
    ranks = np.empty_like(order)
    ranks[order] = np.arange(1, len(order) + 1)
    ordered = scores[order]
    ends = np.flatnonzero(np.r_[ordered[:-1] != ordered[1:], True]) + 1
    starts = np.r_[1, ends[:-1] + 1]
    sizes = ends - starts + 1
    hits = np.cumsum(labels[order])[ends - 1]
    ap = float(np.dot(np.diff(hits, prepend=0), hits / ends) / labels.sum())
    return dict(
        order=order, ranks=ranks, first=np.repeat(starts, sizes), last=np.repeat(ends, sizes), ap=ap
    )


def counts(prefix, first, last, k):
    """Sharp minimum and maximum over all choices in a tied group at the boundary."""
    fixed = int(prefix[first - 1])
    inside = int(prefix[last]) - fixed
    return (
        int(prefix[k]),
        fixed + max(0, inside - (last - k)),
        fixed + min(inside, k - first + 1),
    )


def at_budget(rank, k):
    first, last = int(rank["first"][k - 1]), int(rank["last"][k - 1])
    hits, low, high = counts(rank["tagged"], first, last, k)
    covered, cmin, cmax = counts(rank["covered"], first, last, k)
    return dict(hits=hits, min=low, max=high, covered=covered, coveredMin=cmin, coveredMax=cmax)


def verify_frozen(scores, rank, y, cutoff, how, ap, reviews, hits):
    require(how in ("strict", "inclusive"), "Unknown cutoff semantics")
    selected = scores >= cutoff if how == "inclusive" else scores > cutoff
    require(
        math.isclose(rank["ap"], ap, rel_tol=1e-12)
        and np.array_equal(selected, rank["ranks"] <= reviews)
        and y[selected].sum() == hits,
        "Frozen results differ from archive",
    )
    return dict(ap=rank["ap"], frozenReviews=reviews, frozenHits=hits)


def replay(paths, test, predictions, broader, terminals, sources):
    y = test["label"].to_numpy()
    tagged = np.flatnonzero(y)
    covered = np.zeros(len(y), dtype=int)
    covered[tagged] = terminals["covered"].to_numpy()
    keys = tie_keys(test["event_id"])
    rules = json.loads(paths["rules"].read_bytes())
    ref = pl.read_csv(paths["reference"]).filter(pl.col("cohort") == "lanl_test")
    wide = (
        pl.read_csv(paths["broader_reference"])
        .filter(pl.col("model") == "xgboost_supervised")
        .row(0, named=True)
    )
    scores = dict(
        graph=predictions["graph"],
        history=predictions["xgb_history"],
        broad=broader["xgboost_score"],
        source=test["source_host"].is_in(sources).cast(pl.Float64),
    )
    ranks, models = {}, {}
    for model, column in scores.items():
        values = column.to_numpy()
        rank = ranking(values, keys, y)
        for name, indicator in [("tagged", y), ("covered", covered)]:
            rank[name] = np.r_[0, np.cumsum(indicator[rank["order"]])]
        ranks[model] = rank
        if model == "source":
            continue
        if model == "broad":
            frozen = verify_frozen(
                values,
                rank,
                y,
                wide["threshold"],
                wide["threshold_rule"],
                wide["test_AP"],
                wide["test_alerts"],
                wide["tp"],
            )
        else:
            rule = rules[column.name]
            row = ref.filter(pl.col("arm") == column.name).row(0, named=True)
            frozen = verify_frozen(
                values,
                rank,
                y,
                rule["threshold"],
                rule["threshold_semantics"],
                row["average_precision"],
                row["alerts"],
                row["matches"],
            )
        models[model] = {"name": MODELS[model], **frozen}
    tags, ledger = [], []
    for pos, tag in zip(tagged, terminals.iter_rows(named=True), strict=True):
        item = dict(
            id=str(tag["event_id"]),
            day=tag["timestamp"] // 86400,
            covered=tag["covered"],
            source=tag["source_host"],
            destination=tag["destination_host"],
            gapSeconds=tag["nearest_gap_seconds"],
            shiftStart=tag["shift_start"],
            previousId=str(tag["latest_predecessor_event_id"]) if tag["covered"] else None,
        )
        details = {}
        for model, rank in ranks.items():
            r = int(rank["ranks"][pos])
            item[model if model != "source" else "sourceRank"] = r
            details[model + "_first"] = int(rank["first"][r - 1])
            details[model + "_last"] = int(rank["last"][r - 1])
        tags.append(item)
        ledger.append({**item, "timestamp": tag["timestamp"], **details})
    points, budgets, overlaps = [], [], []
    for k in BUDGETS:
        point = {"k": k}
        for model, rank in ranks.items():
            result = at_budget(rank, k)
            point[model] = result
            budgets.append(
                dict(
                    k=k,
                    model=model,
                    **result,
                    first=int(rank["first"][k - 1]),
                    last=int(rank["last"][k - 1]),
                )
            )
        graph = ranks["graph"]["ranks"][tagged] <= k
        for model in ("history", "broad"):
            other = ranks[model]["ranks"][tagged] <= k
            intersection = (ranks[model]["ranks"][ranks["graph"]["order"][:k]] <= k).sum()
            pair = dict(
                both=int((graph & other).sum()),
                graphOnly=int((graph & ~other).sum()),
                otherOnly=int((~graph & other).sum()),
                neither=int((~graph & ~other).sum()),
                sharedReviews=int(intersection),
            )
            point["graph_" + model] = pair
            overlaps.append(dict(k=k, comparator=model, **pair))
        points.append(point)
    # Link the graph top 1,000 to other ranks without listing untagged event IDs.
    common = [
        dict(
            graph=i,
            history=int(ranks["history"]["ranks"][pos]),
            broad=int(ranks["broad"]["ranks"][pos]),
        )
        for i, pos in enumerate(ranks["graph"]["order"][: max(BUDGETS)], 1)
    ]
    # An unsplit validation cutoff can leave a current-only arm with no reviews.
    # Report the entire highest group instead of interpreting a random order within it.
    current = []
    for model in ("neural_no_graph", "logistic", "xgb_current"):
        values = predictions[model].to_numpy()
        rank = ranking(values, keys, y)
        rule = rules[model]
        row = ref.filter(pl.col("arm") == model).row(0, named=True)
        frozen = verify_frozen(
            values,
            rank,
            y,
            rule["threshold"],
            rule["threshold_semantics"],
            row["average_precision"],
            row["alerts"],
            row["matches"],
        )
        top = values == values.max()
        current.append(
            dict(model=model, **frozen, top_size=int(top.sum()), top_tags=int(y[top].sum()))
        )
    return models, tags, ledger, points, budgets, overlaps, ranks["source"]["ap"], common, current


def build(root, out):
    paths = {name: root / path for name, (path, _) in PINS.items()}
    for name, path in paths.items():
        require(digest(path) == PINS[name][1], f"Changed input: {name}")
    frames = partitions(paths["archive"])
    sources = source_lookup(frames["train"])
    test = frames["test"]
    pred, broad = pl.read_parquet(paths["predictions"]), pl.read_parquet(paths["broader"])
    terminals = pl.read_csv(paths["terminals"])
    align(test, pred, broad, terminals)
    source_rows, hosts = source_audit(frames, sources)
    prefixes, hashes = prefix_audit(
        root / ".build/observed-lanl-shifts",
        pl.read_csv(paths["intervals"]),
        test,
        terminals,
        sources,
    )
    models, tags, ledger, points, budgets, overlaps, ap, common, current = replay(
        paths, test, pred, broad, terminals, sources
    )
    _, validation, holdout = source_rows
    control = dict(
        trainSources=len(sources),
        validationReviews=validation["reviews"],
        validationHits=validation["hits"],
        testReviews=holdout["reviews"],
        testHits=holdout["hits"],
        testSources=holdout["active_train_sources"],
        unseenTaggedSources=holdout["unseen_tagged_sources"],
        ap=ap,
        sampledPrefixReviews=sum(p["sample_reviews"] for p in prefixes),
        sampledPrefixEvents=sum(p["sample_events"] for p in prefixes),
        fullPrefixReviews=sum(p["full_reviews"] for p in prefixes),
        fullPrefixEvents=sum(p["full_events"] for p in prefixes),
    )
    data = dict(
        events=len(test),
        positives=len(tags),
        covered=sum(t["covered"] for t in tags),
        models=models,
        sourceControl=control,
        tags=tags,
        points=points,
    )
    out.mkdir(parents=True, exist_ok=True)
    files = {
        "budget.csv": budgets,
        "overlap.csv": overlaps,
        "tagged_ranks.csv": ledger,
        "source_control.csv": source_rows,
        "source_hosts.csv": hosts,
        "prefix_workload.csv": prefixes,
        "common_ranks.csv": common,
        "current_only.csv": current,
    }
    for filename, rows in files.items():
        write_csv(out / filename, rows)
    (out / "budget.json").write_bytes(
        json.dumps(data, separators=(",", ":"), allow_nan=False).encode()
    )
    receipt = dict(
        inputs=dict(PINS),
        prefix_fragments=hashes,
        outputs={name: digest(out / name) for name in [*files, "budget.json"]},
    )
    (out / "receipt.json").write_bytes(
        (json.dumps(receipt, sort_keys=True, indent=2) + "\n").encode()
    )
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--out", type=Path, default=HERE)
    args = parser.parse_args()
    result = build(args.root, args.out)
    print(result["models"], result["sourceControl"])
