"""Standard-library audit of the mixed-stream decoder. Does not import scoring code."""

import argparse
import csv
import gzip
import hashlib
import io
import json
import math
from collections import defaultdict
from itertools import pairwise
from pathlib import Path

HERE = Path(__file__).resolve().parent
RAW = {
    "v1": "60a71ed526c4fafc9f4b1690375ee52301151a2643094a7e777e60fab77e6c08",
    "v2": "17f6c6355a931d1433556d12bc667c11959c1e8e384a147f9a8e9c24cf1a8825",
}
# Original atlas_families TGN checkpoint digests and operating points.
ARCHIVE = {
    "v1": {
        "42": (
            "741ea7b47f26fe4cb04b2ee136f053fecc2ebc87d486445d6a53bd5d0ef331b9",
            0.7770463228225708,
        ),
        "43": (
            "1dc30d72df415cf7b618f490d6dd0816750eeb49eed64597f0450ab80dbaa55f",
            0.5377907752990723,
        ),
        "44": (
            "caff6cba478ef221e8193cf073fdd1035563032b86b38d1ae422e2d9ea4c46c4",
            0.5375877618789673,
        ),
    },
    "v2": {
        "42": (
            "3fc985325ebfe694a0ca79b73d3ffa9806005e50449b3a8795d60fb23a75309d",
            0.6852703094482422,
        ),
        "43": (
            "6b736227d0ca6bef15fddd7df64de36c6ecd38b840e5ad5c184b4d3274f7b703",
            0.5266047120094299,
        ),
        "44": (
            "8d6c62bc1845026532b1b18ad9e545172b5a9c269219f24b78e2ae3afbce3c4b",
            0.7010163068771362,
        ),
    },
}
COLS = (
    "log_gap",
    "log_relay_competition",
    "log_extensions",
    "same_types",
    "log_type_extensions",
    "same_account",
    "log_account_extensions",
    "peak_risk",
    "mean_log_risk",
)
VARIANTS = {
    "structural": COLS[:3],
    "linkage": COLS[:5],
    "linkage_tgn": COLS[:5] + COLS[7:],
    "account": COLS[:7],
    "account_tgn": COLS,
}


def check(ok, cause):
    if not ok:
        raise ValueError(cause)


def sha(payload):
    return hashlib.sha256(payload).hexdigest()


def digest(data):
    return sha(json.dumps(data, separators=(",", ":")).encode())


def close(x, y):
    return math.isclose(float(x), float(y), rel_tol=1e-11, abs_tol=1e-12)


def row_matches(row, expected):
    check(set(row) == set(expected), "Incorrect table schema")
    for k, v in expected.items():
        if isinstance(v, float):
            check(close(row[k], v), f"{k} differs from {v}")
        else:
            check(row[k] == ("" if v is None else str(v)), f"{k} differs from {v}")


class Sample:
    def __init__(self, indexed):
        self.data = indexed
        self.t = {i: int(e["timestamp"]) for i, e in indexed.items()}
        self.src = {i: e["source_host"] for i, e in indexed.items()}
        self.dst = {i: e["destination_host"] for i, e in indexed.items()}
        self.kind = {i: (e["authentication_type"], e["logon_type"]) for i, e in indexed.items()}
        self.user = {i: e["source_user"] for i, e in indexed.items()}
        check(all(self.user.values()), "Expected known account aliases")
        check(list(self.t.values()) == sorted(self.t.values()), "Nonchronological rows")
        touch = defaultdict(list)
        for i in indexed:
            touch[self.src[i]].append(i)
            touch[self.dst[i]].append(i)
        self.touch = touch
        # Extend incoming prefixes in time order, independently of the forward DFS.
        pending = defaultdict(list)
        self.base, self.tie = {}, {}
        for i, end in self.t.items():
            x, y = self.src[i], self.dst[i]
            check(x != y, "Self-loop")
            pending[y].append((i,))
            for p in pending[x]:
                if len(p) >= 5 or not 0 < end - self.t[p[-1]] <= 1800:
                    continue
                if any(y == self.src[j] for j in p):
                    continue
                chain = (*p, i)
                pending[y].append(chain)
                self.base[chain] = self.linkage(chain)
                self.tie[chain] = digest(
                    [[self.t[j], self.src[j], self.dst[j], *self.kind[j]] for j in chain]
                )
        check(len(set(self.tie.values())) == len(self.tie), "Tie hash collision")
        reference = defaultdict(list)
        for i, e in indexed.items():
            if e["path_id"]:
                reference[e["path_id"]].append(i)
                check(int(e["path_order"]) == len(reference[e["path_id"]]), "Path order")
        self.refs = {tuple(v): k for k, v in reference.items()}
        check(set(self.refs) <= set(self.base), "Incomplete proposal set")

    def short(self, p):
        return len(p) in (2, 3) and all(self.data[i]["success"] == "1" for i in p)

    def linkage(self, p):
        neighbors = [(a, b) for a, b in pairwise(p)]
        n = len(neighbors)
        gaps = math.fsum(math.log1p(self.t[b] - self.t[a]) for a, b in neighbors) / n
        crowd = (
            math.fsum(
                math.log1p(sum(self.t[a] < self.t[k] < self.t[b] for k in self.touch[self.dst[a]]))
                for a, b in neighbors
            )
            / n
        )
        first, last = p[0], p[-1]
        v, w = self.src[first], self.dst[last]
        nodes = {v, *(self.dst[i] for i in p)}
        extensions = [
            (i, first)
            for i in self.touch[v]
            if self.dst[i] == v
            and self.src[i] not in nodes
            and 0 < self.t[first] - self.t[i] <= 1800
        ] + [
            (last, j)
            for j in self.touch[w]
            if self.src[j] == w
            and self.dst[j] not in nodes
            and 0 < self.t[j] - self.t[last] <= 1800
        ]
        x = [gaps, crowd, math.log1p(len(extensions))]
        for attr in (self.kind, self.user):
            x.append(sum(attr[a] == attr[b] for a, b in neighbors) / n)
            x.append(math.log1p(sum(attr[a] == attr[b] for a, b in extensions)))
        return x

    def matrix(self, scores):
        by_id = dict(zip(self.data, scores, strict=True))
        check(all(0 <= x <= 1 for x in scores), "Invalid TGN risk")
        logs = {i: math.log(max(x, 1e-12)) for i, x in by_id.items()}
        return {
            p: dict(
                zip(
                    COLS,
                    [*x, max(by_id[i] for i in p), math.fsum(logs[i] for i in p) / len(p)],
                    strict=True,
                )
            )
            for p, x in self.base.items()
        }


def fit_check(models, matrix, truth):
    """Check the first-order equations of each convex, balanced logistic objective."""
    residual = 0
    n = len(matrix)
    check(set(models) == set(VARIANTS), "Unexpected fit")
    for name, model in models.items():
        fields = VARIANTS[name]
        terms = model["terms"]
        check(set(terms) == set(fields), "Incorrect ablation")
        for k in fields:
            mu = math.fsum(x[k] for x in matrix.values()) / n
            sd = math.sqrt(math.fsum((x[k] - mu) ** 2 for x in matrix.values()) / n)
            check(close(terms[k]["mean"], mu) and close(terms[k]["scale"], sd), "Scaling")
        grad = [0.0, *(terms[k]["weight"] for k in fields)]
        weights = [model["intercept"], *grad[1:]]
        for p, x in matrix.items():
            z = [1.0, *((x[k] - terms[k]["mean"]) / terms[k]["scale"] for k in fields)]
            s = math.fsum(a * b for a, b in zip(z, weights, strict=True))
            y = int(p in truth)
            err = (1 / (1 + math.exp(-s)) - y) * n / (2 * (len(truth) if y else n - len(truth)))
            for j, value in enumerate(z):
                grad[j] += value * err
        residual = max(residual, *map(abs, grad))
    check(residual < 1e-4, f"Unexpected fit gradient {residual}")
    return residual


def explain(model, x):
    effects = {
        k: p["weight"] * ((x[k] - p["mean"]) / p["scale"]) for k, p in model["terms"].items()
    }
    return model["intercept"] + math.fsum(effects.values()), effects


def orderings(sample, matrix, models):
    priorities = defaultdict(dict)
    for p, x in matrix.items():
        gap = (sample.t[p[-1]] - sample.t[p[0]]) / (len(p) - 1)
        priorities["gap"][p] = gap
        priorities["peak"][p] = -x["peak_risk"]
        priorities["geometric"][p] = -x["mean_log_risk"]
        priorities["types_gap"][p] = (x["same_types"] != 1, gap)
        priorities["account_gap"][p] = (x["same_account"] != 1, gap)
        tier = 2 if x["same_types"] < 1 else int(x["log_type_extensions"] > 0)
        priorities["closed_types_gap"][p] = (tier, gap)
        for name, model in models.items():
            priorities[name][p] = -explain(model, x)[0]
    return {
        name: sorted(matrix, key=lambda p, q=q: (q[p], sample.tie[p]))
        for name, q in priorities.items()
    }


def event_counts(fixture, seed, val, test, fit):
    saved, threshold = ARCHIVE[fixture][seed]
    check(fit["checkpoint"] == saved, "Checkpoint identity")
    values = sorted(fit["validation"], reverse=True)
    capacity = len(values) // 20
    boundary = values[capacity - 1]
    inclusive = values[capacity] < boundary
    used = sum(s >= boundary if inclusive else s > boundary for s in values)
    check(
        fit["rule"]
        == dict(
            configured_budget_per_million=50000,
            validation_event_count=len(values),
            target_alert_count=capacity,
            achieved_alert_count=used,
            achieved_validation_alerts_per_million=used * 1_000_000.0 / len(values),
            threshold=threshold,
            threshold_semantics="inclusive" if inclusive else "strict",
        ),
        "Frozen rule mismatch",
    )
    check(
        fit["replayed_cutoff"] == boundary
        and abs(boundary - threshold) <= 2e-6
        and 0 <= fit["memory_error"] <= 2e-6,
        "Recomputed cutoff or memory outside tolerance",
    )
    decisions = {
        i
        for i, x in zip(test.data, fit["scores"], strict=True)
        if (x >= threshold if inclusive else x > threshold)
    }
    positives = {i for i, e in test.data.items() if e["is_malicious"] == "1"}
    tp = len(positives & decisions)
    return dict(
        fixture=fixture,
        seed=seed,
        events=len(test.data),
        positives=len(positives),
        validation=len(val.data),
        validation_candidates=len(val.base),
        validation_references=len(val.refs),
        threshold=threshold,
        inclusive=inclusive,
        replayed_cutoff=boundary,
        memory_error=fit["memory_error"],
        val_admitted=used,
        val_at_saved=sum(x >= threshold if inclusive else x > threshold for x in values),
        alerts=len(decisions),
        tp=tp,
        event_f1=2 * tp / (len(positives) + len(decisions)),
        event_fpr=len(decisions - positives) / (len(test.data) - len(positives)),
        detected=sum(any(i in decisions for i in p) for p in test.refs),
        complete_alerts=sum(all(i in decisions for i in p) for p in test.refs),
    ), decisions


def check_events(test, view):
    aliases = {}
    check(len(test.data) == len(view), "Viewer events")
    for i, e in test.data.items():
        aliases.setdefault(test.user[i], f"P{len(aliases) + 1:03d}")
        check(
            view[str(i)]
            == dict(
                id=e["event_id"],
                time=test.t[i],
                protocol=test.kind[i][0],
                logon=test.kind[i][1],
                principal=aliases[test.user[i]],
                success=e["success"] == "1",
                pathId=e["path_id"] or None,
                step=int(e["path_order"]) if e["path_order"] else None,
                **{"from": test.src[i], "to": test.dst[i]},
            ),
            "Viewer event or annotation",
        )


def check_view(test, matrix, fit, orders, view):
    model = fit["models"]["linkage_tgn"]
    check(
        view["intercept"] == model["intercept"]
        and view["scores"] == dict(zip(map(str, test.data), fit["scores"], strict=True))
        and view["candidates"] == len(matrix)
        and view["threshold"] == fit["rule"]["threshold"]
        and view["inclusive"] == (fit["rule"]["threshold_semantics"] == "inclusive"),
        "Viewer cohort or decision rule differs",
    )
    check(
        view["queues"] == {k: [list(p) for p in q[:20]] for k, q in orders.items()},
        "Viewer top twenty",
    )
    ranks = {k: {p: i for i, p in enumerate(q, 1)} for k, q in orders.items()}
    check(
        {r["id"] for r in view["references"]} == set(test.refs.values())
        and len(view["references"]) == 120,
        "Viewer reference set",
    )
    for ref in view["references"]:
        p = tuple(ref["events"])
        margin, effects = explain(model, matrix[p])
        inputs = {k: matrix[p][k] for k in VARIANTS["linkage_tgn"]}
        check(
            ref["id"] == test.refs[p]
            and ref["family"] == test.data[p[0]]["technique"]
            and ref["short"] == test.short(p)
            and ref["ranks"] == {k: r[p] for k, r in ranks.items()}
            and ref["inputs"] == inputs
            and ref["contributions"] == effects
            and ref["margin"] == margin,
            "Viewer rank or explanation differs",
        )


def audit_queue(paths, truth):
    n = len(paths)
    top = paths[:20]
    matches = set(top) & truth
    lengths = [len(p) for p in paths[:41]]
    stop = next(k for k in range(1, 42) if sum(lengths[:k]) > 80)
    read = paths[: stop - 1]
    return dict(
        candidates=n,
        references=len(truth),
        generated=len(set(paths) & truth),
        expected=20 * len(truth) / n,
        reviewed=20,
        positions=sum(lengths[:20]),
        distinct_events=len(set().union(*top)),
        exact=len(matches),
        recall=len(matches) / len(truth),
        precision=len(matches) / 20,
        reviewed80=len(read),
        positions80=sum(map(len, read)),
        exact80=len(set(read) & truth),
    ), matches


def reasons(test, top, decisions):
    hits = set(top) & set(test.refs)
    unflagged = sum(not decisions.intersection(p) for p in hits)
    single = [
        p for p in top if p not in hits and len({test.data[i]["scenario_id"] for i in p}) == 1
    ]
    pieces = [p for p in single if test.data[p[0]]["path_id"]]
    for p in pieces:
        check(
            any(p == q[k : k + len(p)] for q in test.refs for k in range(len(q) - len(p) + 1)),
            "Expected a proper contiguous subpath",
        )
    return dict(
        exact_with_alert=len(hits) - unflagged,
        exact_unalerted=unflagged,
        fragment=len(pieces),
        one_background=len(single) - len(pieces),
        mixed=len(top) - len(hits) - len(single),
    )


def verify(out):
    names = ("events", "queues", "summary", "coefficients", "diagnostics")
    receipt = json.loads((out / "receipt.json").read_bytes())
    files = {s + ".csv" for s in names} | {"ledger.json.gz", "view.json"}
    check(set(receipt["outputs"]) == files, "Report inventory")
    for filename in files:
        check(sha((out / filename).read_bytes()) == receipt["outputs"][filename], filename)
    ledger = json.loads(gzip.decompress((out / "ledger.json.gz").read_bytes()))
    browser = json.loads((out / "view.json").read_bytes())
    check(browser["primary"] == "linkage_tgn" and browser["reviews"] == 20, "Viewer policy")
    check(browser["features"] == list(COLS), "Viewer feature order")
    tables = {}
    keys = ("fixture", "seed", "scope", "method")
    for name in names:
        rows = list(csv.DictReader((out / (name + ".csv")).read_text().splitlines()))
        tables[name] = {tuple(r[k] for k in keys if k in r): r for r in rows}
        check(len(tables[name]) == len(rows), "Duplicate report row")

    def row(name, **values):
        key = tuple(values[k] for k in keys if k in values)
        row_matches(tables[name].pop(key), values)

    max_grad = 0
    summary = defaultdict(dict)
    for fixture, pin in RAW.items():
        run = ledger[fixture]
        check(sha(run["csv"].encode()) == pin, "Simulation changed")
        events = list(csv.DictReader(io.StringIO(run["csv"])))
        split = next(i for i, e in enumerate(events) if int(e["timestamp"]) >= 147600)
        start = next(i for i, e in enumerate(events) if int(e["timestamp"]) >= 115200)
        val = Sample(dict(enumerate(events[start:split], start)))
        test = Sample(dict(enumerate(events[split:], split)))
        held = {e["technique"] for e in events[split:] if e["path_id"]}
        check(
            held == {"DCOM", "PassTheHash", "WMI", "SSH"}
            and not held.intersection(e["technique"] for e in events[:split])
            and len(val.refs) == 60
            and len(test.refs) == 120,
            "Reference isolation",
        )
        view = browser["fixtures"][fixture]
        check_events(test, view["events"])
        check(set(run["fits"]) == set(ARCHIVE[fixture]), "Unexpected fits")
        for seed, fit in run["fits"].items():
            pair = dict(fixture=fixture, seed=seed)
            estimates = fit["models"]
            max_grad = max(max_grad, fit_check(estimates, val.matrix(fit["validation"]), val.refs))
            for method, model in estimates.items():
                row(
                    "coefficients",
                    **pair,
                    method=method,
                    intercept=model["intercept"],
                    **{k: model["terms"].get(k, {}).get("weight") for k in COLS},
                )
            observations, decisions = event_counts(fixture, seed, val, test, fit)
            row("events", **observations)
            matrix = test.matrix(fit["scores"])
            orders = orderings(test, matrix, estimates)
            check(fit["orders"] == {k: digest(q) for k, q in orders.items()}, "Order digest")
            check_view(test, matrix, fit, orders, view["runs"][seed])
            for method, paths in orders.items():
                row("diagnostics", **pair, method=method, **reasons(test, paths[:20], decisions))
                for scope in ("all", "short"):
                    pool = [p for p in paths if scope == "all" or test.short(p)]
                    truth = {p for p in test.refs if scope == "all" or test.short(p)}
                    obs, hits = audit_queue(pool, truth)
                    row("queues", **pair, scope=scope, method=method, **obs)
                    summary[fixture, scope, method][seed] = obs, hits
    for (fixture, scope, method), cells in summary.items():
        example = cells["42"][0]
        hits = [s for _, s in cells.values()]
        row(
            "summary",
            fixture=fixture,
            scope=scope,
            method=method,
            candidates=example["candidates"],
            references=example["references"],
            expected=example["expected"],
            **{"seed" + seed: len(h) for seed, (_, h) in cells.items()},
            distinct=len(set.union(*hits)),
            every_seed=len(set.intersection(*hits)),
            positions=sum(r["positions"] for r, _ in cells.values()),
            **{"edge80_seed" + seed: r["exact80"] for seed, (r, _) in cells.items()},
        )
    check(not any(tables.values()), "Extra rows")
    print(f"Verified 30 fits, 132 queues, 720 viewer references. Max gradient {max_grad:.3g}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=HERE / "results")
    verify(parser.parse_args().folder)
