"""Join reference labels only after checking the saved mixed-stream ranking digests."""

import csv
import io
from collections import defaultdict

from research.atlas_decoder import decoder

SLOTS, POSITION_LIMIT = 20, 80


def check(ok, message):
    if not ok:
        raise ValueError(message)


def make_inventory(rows):
    return decoder.Inventory(
        {
            i: decoder.Observation(
                int(e["timestamp"]),
                e["source_host"],
                e["destination_host"],
                e["authentication_type"],
                e["logon_type"],
                e["source_user"],
            )
            for i, e in rows.items()
        }
    )


def facts(rows):
    refs = defaultdict(list)
    aliases = {}
    events = {}
    for i, e in rows.items():
        label = e["path_id"]
        if label:
            refs[label].append(i)
            check(int(e["path_order"]) == len(refs[label]), "Nonchronological reference")
        principal = aliases.setdefault(e["source_user"], f"P{len(aliases) + 1:03d}")
        events[i] = dict(
            id=e["event_id"],
            time=int(e["timestamp"]),
            protocol=e["authentication_type"],
            logon=e["logon_type"],
            principal=principal,
            success=e["success"] == "1",
            pathId=label or None,
            step=int(e["path_order"]) if label else None,
            **{"from": e["source_host"], "to": e["destination_host"]},
        )
    return events, {tuple(v): k for k, v in refs.items()}


def positions(paths):
    return sum(map(len, paths))


def prefix(paths):
    used = 0
    for j, path in enumerate(paths):
        if used + len(path) > POSITION_LIMIT:
            return paths[:j]
        used += len(path)
    return paths


def evaluate(meta, paths, truth):
    selected = paths[:SLOTS]
    budget = prefix(paths)
    generated = len(set(paths).intersection(truth))
    exact = set(selected).intersection(truth)
    return (
        dict(
            **meta,
            candidates=len(paths),
            references=len(truth),
            generated=generated,
            expected=len(selected) * generated / len(paths),
            reviewed=len(selected),
            positions=positions(selected),
            distinct_events=len({j for p in selected for j in p}),
            exact=len(exact),
            recall=len(exact) / len(truth),
            precision=len(exact) / len(selected),
            reviewed80=len(budget),
            positions80=positions(budget),
            exact80=len(set(budget).intersection(truth)),
        ),
        exact,
    )


def diagnose(pair, method, top, truth, alerts, test):
    """Exploratory accounting for selected all-length proposals, after the first replay."""
    fragments = {
        p[i:j]
        for p in truth
        for i in range(len(p))
        for j in range(i + 2, len(p) + 1)
        if j - i < len(p)
    }
    counts = dict(exact_with_alert=0, exact_unalerted=0, fragment=0, one_background=0, mixed=0)
    for p in top:
        if p in truth:
            key = "exact_with_alert" if alerts.intersection(p) else "exact_unalerted"
        elif p in fragments:
            key = "fragment"
        elif len({test[i]["scenario_id"] for i in p}) == 1:
            check(all(not test[i]["path_id"] for i in p), "Unexpected same-incident nonmatch")
            key = "one_background"
        else:
            key = "mixed"
        counts[key] += 1
    return dict(**pair, method=method, **counts)


def build(ledger):
    rows = defaultdict(list)
    totals = defaultdict(list)
    view = dict(primary="linkage_tgn", reviews=SLOTS, features=decoder.FEATURES, fixtures={})
    for fixture, src in ledger.items():
        raw = dict(enumerate(csv.DictReader(io.StringIO(src["csv"]))))
        val = {i: r for i, r in raw.items() if 115200 <= int(r["timestamp"]) < 147600}
        test = {i: r for i, r in raw.items() if int(r["timestamp"]) >= 147600}
        inventory = make_inventory(test)
        validation = make_inventory(val)
        events, truth = facts(test)
        check(len(truth) == 120 and set(truth) <= set(inventory.paths), "Missing reference")
        runs = {}
        view["fixtures"][fixture] = dict(events=events, runs=runs)

        def short(p, event_map=events):
            return len(p) <= 3 and all(event_map[i]["success"] for i in p)

        for seed, fit in src["fits"].items():
            pair = dict(fixture=fixture, seed=seed)
            scores = dict(zip(test, fit["scores"], strict=True))
            features = inventory.matrix(scores)
            models = fit["models"]
            rankings = inventory.rank(features, models)
            check(
                {k: decoder.digest(v) for k, v in rankings.items()} == fit["orders"],
                "Queue changed before evaluation",
            )
            rule = fit["rule"]
            threshold = rule["threshold"]
            inclusive = rule["threshold_semantics"] == "inclusive"
            alerts = {
                i for i, s in scores.items() if s > threshold or (inclusive and s == threshold)
            }
            positives = {i for p in truth for i in p}
            tp = len(alerts & positives)
            event_row = dict(
                **pair,
                events=len(test),
                positives=len(positives),
                validation=len(val),
                validation_candidates=len(validation.paths),
                validation_references=len(facts(val)[1]),
                threshold=threshold,
                inclusive=inclusive,
                replayed_cutoff=fit["replayed_cutoff"],
                memory_error=fit["memory_error"],
                val_admitted=rule["achieved_alert_count"],
                val_at_saved=sum(
                    s > threshold or (inclusive and s == threshold) for s in fit["validation"]
                ),
                alerts=len(alerts),
                tp=tp,
                event_f1=2 * tp / (len(alerts) + len(positives)),
                event_fpr=(len(alerts) - tp) / (len(test) - len(positives)),
                detected=sum(bool(alerts.intersection(p)) for p in truth),
                complete_alerts=sum(alerts.issuperset(p) for p in truth),
            )
            rows["events"].append(event_row)
            for method, model in models.items():
                rows["coefficients"].append(
                    dict(
                        **pair,
                        method=method,
                        intercept=model["intercept"],
                        **{f: model["terms"].get(f, {}).get("weight") for f in decoder.FEATURES},
                    )
                )
            review = {}
            for scope in ("all", "short"):
                refs = {p: v for p, v in truth.items() if scope == "all" or short(p)}
                for method, order in rankings.items():
                    pool = order if scope == "all" else [p for p in order if short(p)]
                    row, hits = evaluate(dict(**pair, scope=scope, method=method), pool, refs)
                    rows["queues"].append(row)
                    totals[fixture, scope, method].append((row, hits))
                    if scope == "all":
                        review[method] = pool[:SLOTS]
                        rows["diagnostics"].append(
                            diagnose(pair, method, review[method], truth, alerts, test)
                        )
            ranks = {
                k: {p: i for i, p in enumerate(v, 1) if p in truth} for k, v in rankings.items()
            }
            primary = models["linkage_tgn"]
            details = []
            for p, label in sorted(truth.items(), key=lambda item: item[1]):
                details.append(
                    dict(
                        id=label,
                        family=test[p[0]]["technique"],
                        events=p,
                        short=short(p),
                        ranks={k: r[p] for k, r in ranks.items()},
                        margin=decoder.margin(primary, features[p]),
                        inputs={k: features[p][k] for k in primary["terms"]},
                        contributions=decoder.contributions(primary, features[p]),
                    )
                )
            runs[seed] = dict(
                threshold=threshold,
                inclusive=inclusive,
                scores=scores,
                candidates=len(features),
                intercept=primary["intercept"],
                queues=review,
                references=details,
            )
    for (fixture, scope, method), cells in totals.items():
        hits = [h for _, h in cells]
        rows["summary"].append(
            dict(
                fixture=fixture,
                scope=scope,
                method=method,
                candidates=cells[0][0]["candidates"],
                references=cells[0][0]["references"],
                expected=cells[0][0]["expected"],
                **{f"seed{r['seed']}": r["exact"] for r, _ in cells},
                distinct=len(set.union(*hits)),
                every_seed=len(set.intersection(*hits)),
                positions=sum(r["positions"] for r, _ in cells),
                **{f"edge80_seed{r['seed']}": r["exact80"] for r, _ in cells},
            )
        )
    return rows, view
