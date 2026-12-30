"""Pure-Python paired analysis of mixed-stream and target-only predictions."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import pairwise
from statistics import fmean, median

from audit import (
    average_precision,
    batches,
    decisions,
    feature_check,
    fixture_check,
    mask_check,
    references,
)
from protocol import ARMS, FOLDS, MODELS, PINS, SEEDS, check, jobs, partitions, read, sha


def ratio(n, d):
    return n / d if d else None


def exposure(target):
    """Split by preceding pair events. Ties never increment one another's counters."""
    bands = {label: [] for label in ("0", "1-9", "10-49", "50+")}
    prior = 0
    for block in batches(target):
        name = "0" if not prior else "1-9" if prior < 10 else "10-49" if prior < 50 else "50+"
        bands[name].extend(block)
        prior += len(block)
    return bands


def support(fixture, fold, arm, parts):
    train, validation, test = parts
    target = [r for r in test if r.target(fold)]
    first = target[0].time
    first_pos = min(r.time for r in target if r.label)
    result = dict(fixture=fixture, fold=fold, arm=arm)
    for name, part in zip(("train", "validation", "test"), parts, strict=True):
        pair = [r for r in part if r.target(fold)]
        result.update(
            {
                name + "_n": len(part),
                name + "_pos": sum(r.label for r in part),
                name + "_auth": sum(r.auth == fold for r in part),
                name + "_network": sum(r.logon == "Network" for r in part),
                name + "_pair": len(pair),
                name + "_pair_pos": sum(r.label for r in pair),
            }
        )
    hosts = {h for r in train for h in (r.src, r.dst)}
    for name, part in (("validation", validation), ("test", test)):
        result[name + "_auth_oov"] = len({r.auth for r in part} - {r.auth for r in train})
        result[name + "_logon_oov"] = len({r.logon for r in part} - {r.logon for r in train})
        result[name + "_host_oov"] = len({h for r in part for h in (r.src, r.dst)} - hosts)
    result.update(
        paths=len(references(target)),
        first_s=first,
        first_pos_s=first_pos,
        first_batch_n=sum(r.time == first for r in target),
        first_batch_pos=sum(r.label for r in target if r.time == first),
        prior_to_first_pos=sum(r.time < first_pos for r in target),
    )
    return result


def events(rows, flagged):
    tp = sum(r.label for r in rows if r.i in flagged)
    fp = sum(r.i in flagged for r in rows) - tp
    fn = sum(r.label for r in rows) - tp
    return dict(tp=tp, fp=fp, fn=fn, tn=len(rows) - tp - fp - fn)


def rates(stats):
    tp, fp, fn, tn = (stats[k] for k in ("tp", "fp", "fn", "tn"))
    n = tp + fp + fn + tn
    return dict(
        events=n,
        positive=tp + fn,
        prevalence=ratio(tp + fn, n),
        alerts=tp + fp,
        precision=ratio(tp, tp + fp),
        recall=ratio(tp, tp + fn),
        f1=ratio(2 * tp, 2 * tp + fp + fn),
        fpr=ratio(fp, tn + fp),
        alerts_per_million=ratio((tp + fp) * 1_000_000, n),
    )


@dataclass
class Cell:
    seed: int
    counts: dict
    delays: dict
    ap: float
    positives: set
    negatives: set


def evaluate(rows, seed, scores, flagged, predictions):
    truth = references(rows)
    touched = {i for path in predictions for i in path}
    linked = {p for path in predictions for p in pairwise(path)}
    counts = dict(
        **events(rows, flagged),
        references=len(truth),
        any_hit=0,
        first=0,
        within300=0,
        touch=0,
        adjacent=0,
        all_alerted=0,
        exact=0,
    )
    delays = {}
    for name, path in truth.items():
        seq = tuple(r.i for r in path)
        times = [r.time for r in path if r.i in flagged]
        if times:
            delay = min(times) - path[0].time
            delays[seed, name] = delay
            counts["any_hit"] += 1
            counts["within300"] += delay <= 300
        counts["first"] += seq[0] in flagged
        counts["touch"] += bool(touched.intersection(seq))
        counts["adjacent"] += any(p in linked for p in pairwise(seq))
        counts["all_alerted"] += len(times) == len(seq)
        counts["exact"] += seq in predictions
    check(
        counts["exact"] <= counts["adjacent"] <= counts["touch"] <= counts["any_hit"],
        "Invalid reconstruction counts",
    )
    check(counts["exact"] <= counts["all_alerted"] <= counts["any_hit"], "Invalid ceiling")
    return Cell(
        seed,
        counts,
        delays,
        average_precision(rows, scores),
        {(seed, r.i) for r in rows if r.i in flagged and r.label},
        {(seed, r.i) for r in rows if r.i in flagged and not r.label},
    )


def aggregate(cells):
    counts = Counter()
    delays = {}
    for item in cells:
        counts.update(item.counts)
        check(delays.keys().isdisjoint(item.delays), "Repeated path in pooled fold")
        delays.update(item.delays)
    return dict(
        **counts,
        **rates(counts),
        mean_ap=fmean(c.ap for c in cells),
        hit_rate=ratio(counts["any_hit"], counts["references"]),
        delay_n=len(delays),
        median_delay_s=median(delays.values()) if delays else None,
    )


def compare(new, base):
    """Match on the same event or reference ID and model seed, within each fixture."""
    result = {}
    for attr, label in (("positives", "tp"), ("negatives", "fp"), ("delays", "hits")):
        a, b = ({i for c in group for i in getattr(c, attr)} for group in (new, base))
        result[label + "_both"] = len(a & b)
        result[label + "_gained"] = len(a - b)
        result[label + "_lost"] = len(b - a)
    overall = aggregate(new), aggregate(base)
    for field in ("f1", "fpr", "mean_ap", "hit_rate"):
        result["delta_" + field] = overall[0][field] - overall[1][field]
    for field in ("f1", "mean_ap"):
        by_seed = [
            aggregate([c for c in new if c.seed == s])[field]
            - aggregate([c for c in base if c.seed == s])[field]
            for s in SEEDS
        ]
        result["min_seed_delta_" + field] = min(by_seed)
        result["max_seed_delta_" + field] = max(by_seed)
    return result


def analyze(ledger):
    runs = {tuple(fit["key"]): fit for fit in ledger["fits"]}
    check(len(ledger["fits"]) == len(runs) and set(runs) == set(jobs()), "Fit coverage")
    records = defaultdict(list)
    groups = defaultdict(list)
    bands = defaultdict(Counter)
    for fixture in PINS:
        rows = read(fixture, ledger["csv"][fixture].encode())
        full = partitions(rows, fixture, "full", "all")
        fixture_check(full)
        inventory = {("full", "all"): full}
        for fold in FOLDS:
            for arm in ("withheld", "volume"):
                inventory[arm, fold] = partitions(rows, fixture, arm, fold)
            mask_check(full, inventory["withheld", fold], inventory["volume", fold], fold)
            for arm in ARMS:
                parts = full if arm == "full" else inventory[arm, fold]
                records["support"].append(support(fixture, fold, arm, parts))
        for (arm, fold), parts in inventory.items():
            test = parts[2]
            design = runs[fixture, arm, fold, SEEDS[0]]["design"]
            feature_check(parts, design)
            for seed in SEEDS:
                fit = runs[fixture, arm, fold, seed]
                check(fit["design"] == design, "Seed-dependent inputs")
                for model in MODELS:
                    result = fit[model]
                    scores, flagged, paths = decisions(result, parts, model)
                    threshold = result["rule"]["threshold"]
                    records["rules"].append(
                        dict(
                            fixture=fixture,
                            arm=arm,
                            fold=fold,
                            model=model,
                            seed=seed,
                            **result["rule"],
                            validation_boundary_n=result["validation"].count(threshold),
                            test_boundary_n=result["test"].count(threshold),
                            test_alerts=len(flagged),
                            emitted_paths=len(paths),
                            test_score_sha256=sha(
                                "".join(f"{s.hex()}\n" for s in result["test"]).encode()
                            ),
                            **{
                                target.lower() + "_network_max": max(
                                    scores[r.i] for r in test if r.target(target)
                                )
                                for target in FOLDS
                            },
                        )
                    )
                    groups[fixture, "mixed", fold, arm, model].append(
                        evaluate(test, seed, scores, flagged, paths)
                    )
                    for target in FOLDS if arm == "full" else (fold,):
                        selected = [r for r in test if r.target(target)]
                        cell = evaluate(selected, seed, scores, flagged, paths)
                        groups[fixture, "target", target, arm, model].append(cell)
                        groups[fixture, "pooled", "all", arm, model].append(cell)
                        for band, subset in exposure(selected).items():
                            bands[fixture, target, arm, model, band].update(events(subset, flagged))
    for (fixture, scope, fold, arm, model), cells in sorted(groups.items()):
        keys = dict(fixture=fixture, scope=scope, fold=fold, arm=arm, model=model)
        hits = Counter(name for cell in cells for _, name in cell.delays)
        summary = aggregate(cells)
        unique = summary["references"] // len(SEEDS)
        check(
            len(hits) <= unique and max(hits.values(), default=0) <= len(SEEDS),
            "Invalid reference multiplicity",
        )
        records["summary"].append(
            dict(
                **keys,
                **summary,
                distinct_references=unique,
                hit_at_least_one_seed=len(hits),
                hit_every_seed=sum(n == len(SEEDS) for n in hits.values()),
            )
        )
        for seed in SEEDS:
            single = [c for c in cells if c.seed == seed]
            check(len(single) == (3 if scope == "pooled" else 1), "Incorrect summary grouping")
            records["seeds"].append(dict(**keys, seed=seed, **aggregate(single)))
        if scope != "mixed" and arm == "withheld":
            for base in ("full", "volume"):
                paired = groups[fixture, scope, fold, base, model]
                records["paired"].append(dict(**keys, versus=base, **compare(cells, paired)))
    for (fixture, fold, arm, model, band), counts in bands.items():
        records["exposure"].append(
            dict(
                fixture=fixture,
                fold=fold,
                arm=arm,
                model=model,
                prior_pair=band,
                **counts,
                **rates(counts),
            )
        )
    return records
