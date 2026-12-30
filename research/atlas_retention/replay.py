"""Fixed-fit LANL history write deletions on the already enriched archive."""

import argparse
import base64
import csv
import gzip
import hashlib
import io
import json
import os
import platform
import random
import sys
from bisect import bisect_left
from itertools import islice
from pathlib import Path
from statistics import mean
from zipfile import ZipFile

for variable in (
    "OMP_NUM_THREADS",
    "MKL_NUM_THREADS",
    "POLARS_MAX_THREADS",
    "OPENBLAS_NUM_THREADS",
):
    os.environ[variable] = "2"

import numpy as np  # noqa: E402
import polars as pl  # noqa: E402
import torch  # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from results_final_delivery.supervised_temporal_shadow import network as net  # noqa: E402

PACKAGE = ROOT / "artifacts/portable/flow-20261115-v3/dataset/portable-flow-inputs.bin"
FROZEN = ROOT / "research/atlas_joint/results"
LOCK = "7a16f2fde78237a48de879fed2077e7587deca51ec8ee1742552a474446ec099"
START = 200650
TOTAL = 450700
PERIOD = 28800


def check(ok, detail):
    if not ok:
        raise ValueError(detail)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def pack(mask):
    return base64.b64encode(np.packbits(mask).tobytes()).decode("ascii")


def score_bytes(scores):
    return scores.astype("<f4").tobytes()


def read_inputs():
    design = HERE / "design.json"
    check(net.sha(design) == LOCK, "Changed design")
    plan = json.loads(design.read_bytes())
    manifest = FROZEN / "receipt.json"
    pins = {
        PACKAGE: plan["package_sha256"],
        manifest: plan["fit_manifest_sha256"],
        Path(net.__file__): "9e333ef85bdb47e0684dc95ec8cbfc7796c385af38dfca828d9316cfcd5cfcef",
    }
    for path, expected in pins.items():
        check(net.sha(path) == expected, f"Changed file {path.name}")
    fit = json.loads(manifest.read_bytes())
    names = ["validation.parquet", "test.parquet", *(f"auth-{s}.npz" for s in plan["seeds"])]
    for name in names:
        expected = fit["outputs"][name]
        check(net.sha(FROZEN / name) == expected, f"Changed artifact {name}")
        pins[FROZEN / name] = expected
    frames = []
    with ZipFile(PACKAGE) as source:
        for split, n, p in plan["splits"]:
            data = source.read(f"dataset/{split}.parquet")
            check(digest(data) == fit["partitions"][split], f"Changed partition {split}")
            frame = pl.read_parquet(io.BytesIO(data), columns=["event_id", *net.FIELDS, "label"])
            frame = frame.sort("timestamp", "event_id")
            check(
                len(frame) == n
                and not any(frame.null_count().row(0))
                and frame["label"].is_in([0, 1]).all()
                and frame["label"].sum() == p,
                "Population mismatch",
            )
            if frames:
                check(frames[-1]["timestamp"][-1] < frame["timestamp"][0], "Tied partition")
            frames.append(frame)
    observations = pl.concat(frames)
    check(observations["event_id"].n_unique() == TOTAL == len(observations), "Event identities")
    vocab = net.Vocabulary(tuple(fit["auth"]), tuple(fit["logon"]))
    check(vocab == net.Vocabulary.fit(frames[0].select(net.FIELDS)), "Vocabulary")
    val, test = (pl.read_parquet(FROZEN / f"{s}.parquet") for s in ("validation", "test"))
    keys = ["event_id", "timestamp", "label"]
    for actual, scored in zip(frames[1:], (val, test), strict=True):
        check(actual.select(keys).equals(scored.select(keys)), "Archived score alignment")
    models, thresholds, originals = {}, {}, {}
    for seed in plan["seeds"]:
        key = f"auth-{seed}"
        model = net.TemporalNet(vocab.width + 4)
        with np.load(FROZEN / f"{key}.npz", allow_pickle=False) as z:
            model.load_state_dict({k: torch.from_numpy(z[k]) for k in z.files}, strict=True)
        models[seed] = model.eval()
        rule = fit["models"][key]["rule"]
        values = val[key].to_numpy()
        threshold = rule["threshold"]
        check(
            rule["threshold_semantics"] == "inclusive"
            and np.partition(values, -100)[-100] == threshold
            and np.sum(values >= threshold) == 100,
            "Frozen cutoff",
        )
        thresholds[seed] = threshold
        originals[seed] = test[key].to_numpy()
    paths = {path.relative_to(ROOT).as_posix(): h for path, h in pins.items()}
    return plan, observations, vocab, models, thresholds, originals, paths


def draw_indices(pool, count, key):
    check(count <= len(pool), "Insufficient deletion support")
    selected = random.Random("atlas-retention/" + key).sample(range(len(pool)), count)
    return pool[selected]


def schemes(plan, frame, y):
    """Only this retrospective intervention and the outcome audit consume annotations."""
    pattern = (
        (frame["source_host"] != frame["destination_host"])
        & (frame["authentication_type"].str.strip_chars().str.to_lowercase() == "ntlm")
        & (frame["logon_type"].str.strip_chars().str.to_lowercase() == "network")
        & frame["success"]
    ).to_numpy()
    check(pattern[y].all(), "Tag pattern changed")
    times = frame["timestamp"].to_numpy()
    intervals = times // PERIOD
    source_overlap = np.zeros(len(frame), bool)
    dest_overlap = source_overlap.copy()
    inventory = []
    strata = []
    masks = {(arm, 0): np.zeros(len(frame), bool) for arm in plan["fixed_arms"]}
    for arm in plan["placebos"]:
        for draw in range(1, plan["draws"] + 1):
            masks[arm, draw] = np.zeros(len(frame), bool)
    start = 0
    for split, count, p in plan["splits"]:
        end = start + count
        indices = np.arange(start, end)
        section = frame[start:end]
        tagged_frame = section.filter(pl.col("label") == 1)
        hosts = {}
        for column, overlap in (
            ("source_host", source_overlap),
            ("destination_host", dest_overlap),
        ):
            seen = tagged_frame[column].unique().to_list()
            overlap[start:end] = section[column].is_in(seen).to_numpy()
            hosts[column] = len(seen)
        controls = indices[~y[indices]]
        same = controls[pattern[controls]]
        tagged = indices[y[indices]]
        for group, pool in (("tagged", tagged), ("untagged", controls), ("same_class", same)):
            inventory.append(
                dict(
                    split=split,
                    group=group,
                    rows=len(pool),
                    source_overlap=int(source_overlap[pool].sum()),
                    destination_overlap=int(dest_overlap[pool].sum()),
                    tagged_sources=hosts["source_host"],
                    tagged_destinations=hosts["destination_host"],
                )
            )
        for arm, active in plan["fixed_arms"].items():
            if split in active:
                masks[arm, 0][tagged] = True
        for draw in range(1, plan["draws"] + 1):
            selected = draw_indices(controls, p, f"uniform/{draw}/{split}/all")
            masks["uniform", draw][selected] = True
        for shift in np.unique(intervals[start:end]):
            lo = max(start, int(np.searchsorted(intervals, shift)))
            hi = min(end, int(np.searchsorted(intervals, shift, side="right")))
            k = int(y[lo:hi].sum())
            pool = same[intervals[same] == shift]
            strata.append([split, int(shift), lo, hi, k, len(pool)])
            for draw in range(1, plan["draws"] + 1):
                selected = draw_indices(pool, k, f"matched/{draw}/{split}/{shift}")
                masks["matched", draw][selected] = True
        start = end
    audit = []
    for (arm, draw), mask in masks.items():
        start = 0
        for split, n, p in plan["splits"]:
            selected = np.flatnonzero(mask[start : start + n]) + start
            if arm in plan["placebos"]:
                check(len(selected) == p and not y[selected].any(), "Deletion volume")
            audit.append(
                dict(
                    arm=arm,
                    draw=draw,
                    split=split,
                    deleted=len(selected),
                    tagged=int(y[selected].sum()),
                    same_class=int(pattern[selected].sum()),
                    source_overlap=int(source_overlap[selected].sum()),
                    destination_overlap=int(dest_overlap[selected].sum()),
                    mask_sha256=digest(np.packbits(mask[start : start + n]).tobytes()),
                )
            )
            start += n
    proof = dict(
        labels=pack(y),
        pattern=pack(pattern),
        sources=pack(source_overlap),
        destinations=pack(dest_overlap),
        strata=strata,
    )
    return masks, inventory, audit, proof


def candidate_lists(events, full, vocab, union, start):
    """Collect the newest earlier incidences for every possibly affected query.

    Stop once four messages survive even the union of all deletion masks.
    The remaining suffix can never enter a retained four-slot neighborhood.
    """
    check(tuple(events.columns) == net.FIELDS, "Only passive fields")
    check(union.dtype == bool and len(events) == len(union), "Union mask")
    prior = full.index[start:]
    affected = np.flatnonzero(((prior >= 0) & union[prior]).any(axis=(1, 2))) + start
    src, dst = (events[name].to_list() for name in net.FIELDS[1:3])
    needed = {host: [] for i in affected for host in (src[i], dst[i])}
    au = full.current[:, : len(vocab.auth) + 1].argmax(axis=1)
    lo = full.current[:, len(vocab.auth) + 1 : vocab.width - 2].argmax(axis=1)
    failed, loop = full.current[:, vocab.width - 2 : vocab.width].astype(bool).T
    for i, (a, b) in enumerate(zip(src, dst, strict=True)):
        if a not in needed and b not in needed:
            continue
        key = (int(full.time[i]), int(au[i]), int(lo[i]), bool(failed[i]), bool(loop[i]))
        if a in needed:
            needed[a].append((*key, 0 if loop[i] else 1, i))
        if not loop[i] and b in needed:
            needed[b].append((*key, -1, i))
    for messages in needed.values():
        messages.sort()
    queries = {}
    for i in affected:
        sides = []
        for host in (src[i], dst[i]):
            messages = needed[host]
            # Prefix shorter than every equal-second key, so ties never enter.
            stop = bisect_left(messages, (int(full.time[i]),))
            stable = 0
            options = []
            for pos in range(stop - 1, -1, -1):
                direction, row = messages[pos][-2:]
                options.append((row, direction))
                stable += int(not union[row])
                if stable == net.K:
                    break
            sides.append(options)
        queries[int(i)] = sides
    return queries


def rebuild(full, queries, deleted, start):
    index = full.index.copy()
    roles = full.role.copy()
    for target, sides in queries.items():
        for side, options in enumerate(sides):
            selected = list(islice((r for r in options if not deleted[r[0]]), net.K))
            index[target, side] = -1
            roles[target, side] = 0
            for k, (row, role) in enumerate(reversed(selected)):
                index[target, side, k], roles[target, side, k] = row, role
    priors = index[start:]
    check(
        np.all(
            (priors < 0) | (~deleted[priors] & (full.time[priors] < full.time[start:, None, None]))
        ),
        "Noncausal or suppressed history",
    )
    expected = ((full.index[start:] >= 0) & deleted[full.index[start:]]).any(axis=2)
    changed = (priors != full.index[start:]).any(axis=2)
    check(np.array_equal(expected, changed), "Unexpected affected neighborhoods")
    check(np.array_equal(roles[start:][~changed], full.role[start:][~changed]), "Changed roles")
    return net.Encoded(full.current, full.time, index, roles), changed


@torch.inference_mode()
def predict(enc, models, ids):
    scores = {seed: [] for seed in models}
    for start in range(0, len(ids), 512):
        tensors = net.tensors(enc, ids[start : start + 512])
        for seed, model in models.items():
            scores[seed].append(torch.sigmoid(model(*tensors)).numpy())
    return {seed: np.concatenate(parts) for seed, parts in scores.items()}


def context(priors, changed, y, start):
    tags = (priors >= 0) & y[priors]
    active = tags.any(axis=2)
    rows = []
    for population, include in (("tagged", y[start:]), ("untagged", ~y[start:])):
        slots = priors[include]
        sources, destinations = active[include].T
        rows.append(
            dict(
                population=population,
                targets=len(slots),
                source_slots=int((slots[:, 0] >= 0).sum()),
                destination_slots=int((slots[:, 1] >= 0).sum()),
                source_tag_slots=int(tags[include, 0].sum()),
                destination_tag_slots=int(tags[include, 1].sum()),
                prior_source=int(sources.sum()),
                prior_destination=int(destinations.sum()),
                prior_both=int((sources & destinations).sum()),
                prior_any=int((sources | destinations).sum()),
                prior_pretest=int((tags[include] & (slots < start)).any(axis=(1, 2)).sum()),
                prior_test=int((tags[include] & (slots >= start)).any(axis=(1, 2)).sum()),
                changed_source=int(changed[include, 0].sum()),
                changed_destination=int(changed[include, 1].sum()),
                changed_any=int(changed[include].any(axis=1).sum()),
            )
        )
    return rows


def ranking(scores):
    check(np.isfinite(scores).all(), "Nonfinite score")
    order = np.argsort(-scores, kind="stable")
    changes = np.diff(scores[order]) != 0
    ends = np.r_[changes, True]
    starts = np.r_[True, changes]
    first = np.empty(len(order), np.int32)
    last = np.empty_like(first)
    sizes = np.flatnonzero(ends) - np.flatnonzero(starts) + 1
    first[order] = np.repeat(np.flatnonzero(starts) + 1, sizes)
    last[order] = np.repeat(np.flatnonzero(ends) + 1, sizes)
    return first, last


def age_diagnostic(arm, enc, y):
    """Exploratory after the primary analysis, without changing any intervention."""
    tagged = np.flatnonzero(y[START:]) + START
    for side, endpoint in enumerate(("source", "destination")):
        prior = enc.index[tagged, side]
        age = enc.time[tagged, None] - enc.time[prior]
        observed = age[(prior >= 0) & y[prior]]
        yield dict(
            arm=arm,
            endpoint=endpoint,
            messages=len(observed),
            min_seconds=int(observed.min()) if len(observed) else "",
            median_seconds=float(np.median(observed)) if len(observed) else "",
            max_seconds=int(observed.max()) if len(observed) else "",
        )


def measures(y, scores, base, baseline_last, threshold):
    first, last = ranking(scores)
    alerts = scores >= threshold
    before = base >= threshold
    positions = last[y]
    ap = np.mean(np.searchsorted(np.sort(positions), positions, side="right") / positions)
    result = dict(
        ap=float(ap),
        median_tag_last=float(np.median(positions)),
        alerts=int(alerts.sum()),
        hits=int(alerts[y].sum()),
        unmatched=int(alerts[~y].sum()),
        scores_sha256=digest(score_bytes(scores)),
    )
    for name, include in (("tag", y), ("other", ~y)):
        for key, mask in (
            ("higher", scores > base),
            ("lower", scores < base),
            ("better", last < baseline_last),
            ("worse", last > baseline_last),
            ("gained", alerts & ~before),
            ("lost", before & ~alerts),
        ):
            result[f"{name}_{key}"] = int((mask & include).sum())
    bounds = [[int(i), int(first[i]), int(last[i]), int(alerts[i])] for i in np.flatnonzero(y)]
    return result, bounds


def summarize(plan, rows):
    summary = []
    arms = [*plan["fixed_arms"], *plan["placebos"]]
    for arm in arms:
        for seed in [*plan["seeds"], "mean"]:
            subset = [r for r in rows if r["arm"] == arm and (seed == "mean" or r["seed"] == seed)]
            values = [r["ap"] for r in subset]
            baseline = [
                r["ap"]
                for r in rows
                if r["arm"] == "full" and (seed == "mean" or r["seed"] == seed)
            ]
            entry = dict(
                arm=arm,
                seed=seed,
                runs=len(subset),
                ap=mean(values),
                ap_min=min(values),
                ap_max=max(values),
                delta_full=mean(values) - mean(baseline),
            )
            for k in (
                "hits",
                "unmatched",
                "alerts",
                "tag_gained",
                "tag_lost",
                "other_gained",
                "other_lost",
            ):
                entry[k] = mean(r[k] for r in subset)
            summary.append(entry)
    return summary


def write_table(path, rows):
    text = io.StringIO()
    writer = csv.DictWriter(text, fieldnames=rows[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    raw = text.getvalue().encode()
    path.write_bytes(gzip.compress(raw, mtime=0) if path.suffix == ".gz" else raw)


def dump(path, payload):
    path.write_bytes((json.dumps(payload, indent=2, allow_nan=False) + "\n").encode())


def replay(out):
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    plan, frame, vocab, models, thresholds, originals, inputs = read_inputs()
    y = frame["label"].to_numpy().astype(bool)
    masks, support, schedule, ledger = schemes(plan, frame, y)
    events = frame.select(net.FIELDS)
    del frame
    full = net.encode(events, vocab)
    full.current = np.column_stack((full.current, np.zeros((TOTAL, 4), np.float32)))
    union = np.logical_or.reduce(list(masks.values()))
    queries = candidate_lists(events, full, vocab, union, START)
    ledger["queries"] = {
        str(i - START): [[j for j, _ in side] for side in sides] for i, sides in queries.items()
    }
    ledger["ages"] = {
        str(i - START): {
            str(j): int(full.time[i] - full.time[j]) for side in sides for j, _ in side if y[j]
        }
        for i, sides in queries.items()
        if y[i]
    }
    # Permit a compact causal audit even without observing endpoint identifiers.
    # The unaffected rows have no tagged prior in either pool by construction.
    ledger["clock"] = pack(np.r_[True, np.diff(full.time) != 0])
    untouched = np.ones(TOTAL - START, bool)
    untouched[np.array(list(queries), dtype=int) - START] = False
    ledger["untouched"] = {}
    for population, include in (("tagged", y[START:]), ("untagged", ~y[START:])):
        prior = full.index[START:][untouched & include]
        check(not ((prior >= 0) & y[prior]).any(), "Undisclosed prior tag")
        counts = (prior >= 0).sum(axis=2)
        ledger["untouched"][population] = np.bincount(
            5 * counts[:, 0] + counts[:, 1], minlength=25
        ).tolist()
    ledger["baseline"] = {
        seed: base64.b64encode(score_bytes(values)).decode("ascii")
        for seed, values in originals.items()
    }
    ledger["patches"] = {}
    ids = np.arange(START, TOTAL)
    baseline_last = {seed: ranking(s)[1] for seed, s in originals.items()}
    runs, history, tags, ages = [], [], [], []
    print(f"{len(queries)} test rows touched by at least one schedule", flush=True)
    for (arm, draw), mask in masks.items():
        enc, changed = rebuild(full, queries, mask, START)
        impacted = changed.any(axis=1)
        for counts in context(enc.index[START:], changed, y, START):
            history.append(dict(arm=arm, draw=draw, **counts))
        if draw == 0:
            ages.extend(age_diagnostic(arm, enc, y))
        scores = predict(enc, models, ids)
        metrics = []
        for seed, values in scores.items():
            original = originals[seed]
            check(np.array_equal(values[~impacted], original[~impacted]), "Nonlocal score change")
            check(arm != "full" or np.array_equal(values, original), "Archived score mismatch")
            key = f"{arm}/{draw}/{seed}"
            ledger["patches"][key] = [
                [int(i), float(values[i])] for i in np.flatnonzero(values != original)
            ]
            result, bounds = measures(
                y[START:], values, original, baseline_last[seed], thresholds[seed]
            )
            runs.append(dict(arm=arm, draw=draw, seed=seed, **result))
            metrics.append(round(result["ap"], 9))
            for tag, (_, first, last, flag) in enumerate(bounds, 1):
                tags.append(
                    dict(arm=arm, draw=draw, seed=seed, tag=tag, first=first, last=last, flag=flag)
                )
        print(arm, draw, int(impacted.sum()), metrics, flush=True)
        del enc, scores
    out.mkdir(parents=True, exist_ok=True)
    tables = {
        "support.csv": support,
        "schedule.csv": schedule,
        "history.csv": history,
        "runs.csv": runs,
        "tags.csv.gz": tags,
        "ages.csv": ages,
    }
    for name, rows in tables.items():
        write_table(out / name, rows)
    dump(out / "summary.json", summarize(plan, runs))
    raw = json.dumps(ledger, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    (out / "ledger.json.gz").write_bytes(gzip.compress(raw, compresslevel=6, mtime=0))
    receipt = dict(
        design=LOCK,
        inputs=inputs,
        thresholds=thresholds,
        python=platform.python_version(),
        torch=str(torch.__version__),
        numpy=np.__version__,
        polars=pl.__version__,
        outputs={name: net.sha(out / name) for name in (*tables, "summary.json", "ledger.json.gz")},
    )
    dump(out / "receipt.json", receipt)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE / "results")
    replay(parser.parse_args().out)
