"""Reduce the frozen score ledger to zero-inclusive paired review results."""

import argparse
import base64
import csv
import gzip
import hashlib
import io
import json
import os
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

for key in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[key] = "1"
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

import numpy as np  # noqa: E402

from latmove_tgn.datasets import authchain  # noqa: E402
from research.atlas_decoder import decoder  # noqa: E402

METHODS = ("linkage_tgn", "linkage", "closed_types_gap", "gap", "peak")
CONTRASTS = [("linkage_tgn", m) for m in METHODS[1:]] + [("linkage", "closed_types_gap")]
SEEDS = ("42", "43", "44")
VERSIONS = ("v1", "v2")
DENSITIES = ("full", "sparse")
DESIGN = "5814443b9aab96e33c3b7494fe6e5a09616b8e43064bedd0b2f3d6126dca264b"


def check(condition, message):
    if not condition:
        raise ValueError(message)


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def draw_seed(version, suffix):
    key = f"atlas-replication/v1/{version}/{suffix}".encode()
    return int.from_bytes(hashlib.sha256(key).digest(), "big")


def cohorts(version, draw, offset):
    seed = draw_seed(version, f"{draw['draw']}/future")
    check(str(seed) == draw["generator"], "Generator seed")
    count, fraction = (4000, 0.25) if version == "v1" else (6000, 0.40)
    spec = authchain.AuthChainSpec(seed=seed, benign_events=count, benign_chain_fraction=fraction)
    events = authchain.generate_authchain(spec)
    check(authchain.render_digest(events) == draw["csv_sha256"], "Generated data changed")
    full = dict(enumerate([e for e in events if e.timestamp >= 147600], offset))
    keep = draw["keep"].values()
    sparse = {i: e for i, e in full.items() if e.path_id is None or e.path_id in keep}
    return {"full": full, "sparse": sparse}


class Pool(decoder.Inventory):
    def describe(self, path, nodes):
        super().describe(path, nodes)
        self.ties[path] = self.ties[path], decoder.digest(path)


def ranked(pool, score, fits):
    values = pool.matrix(score)
    keys = {}
    for p in pool.paths:
        x = values[p]
        same = x["same_types"] == 1
        closed = same and x["log_type_extensions"] == 0
        keys[p] = dict(
            gap=pool.gap[p],
            peak=-x["peak_risk"],
            closed_types_gap=(not closed, not same, pool.gap[p]),
            **{k: -decoder.margin(fit, x) for k, fit in fits.items()},
        )
    return {k: sorted(pool.paths, key=lambda p, k=k: keys[p][k]) for k in METHODS}


def per_queue(ranking, truth):
    first = ranking[:20]
    read = []
    used = 0
    for p in ranking:
        if used + len(p) > 80:
            break
        read.append(p)
        used += len(p)
    values = {}
    for budget, paths in [(20, first), (80, read)]:
        values.update(
            {
                "hits" + str(budget): len(set(paths) & truth),
                "reviews" + str(budget): len(paths),
                "steps" + str(budget): sum(map(len, paths)),
            }
        )
    return values


def reduce_stream(version, j, density, stream, stored, fits):
    pool = Pool(
        {
            i: decoder.Observation(
                e.timestamp,
                e.source_host,
                e.destination_host,
                e.authentication_type,
                e.logon_type,
                "",
            )
            for i, e in stream.items()
        }
    )
    duplicates = sum(n - 1 for n in Counter(h for h, _ in pool.ties.values()).values())
    check(
        duplicates == stored["duplicates"]
        and decoder.digest(tuple(stream)) == stored["ids"]
        and len(stream) == stored["events"]
        and len(pool.paths) == stored["candidates"],
        "Cohort mismatch",
    )
    truth = defaultdict(list)
    for i, e in stream.items():
        if e.path_id:
            truth[e.path_id].append(i)
    refs = {tuple(p) for p in truth.values()}
    check(len(refs) == (120 if density == "full" else 4), "Reference count")
    generated = refs.intersection(pool.paths)
    for seed in SEEDS:
        fit = fits[seed]
        data = stored["seeds"][seed]
        risk = np.frombuffer(base64.b64decode(data["scores"]), dtype="<f4")
        check(np.all((risk >= 0) & (risk <= 1)), "TGN score range")
        scores = dict(zip(stream, risk.tolist(), strict=True))
        orders = ranked(pool, scores, fit["models"])
        check({m: decoder.digest(v) for m, v in orders.items()} == data["orders"], "Queue drift")
        rule = fit["rule"]
        inclusive = rule["threshold_semantics"] == "inclusive"
        cut = rule["threshold"]
        alerts = {i for i, s in scores.items() if s > cut or (inclusive and s == cut)}
        row = dict(
            fixture=version,
            draw=j,
            density=density,
            seed=seed,
            events=len(stream),
            positives=sum(map(len, refs)),
            references=len(refs),
            proposals=len(pool.paths),
            generated=len(generated),
            duplicates=duplicates,
            alerts=len(alerts),
            tp=len(alerts & set().union(*refs)),
            detected=sum(bool(alerts.intersection(p)) for p in refs),
            complete=sum(alerts.issuperset(p) for p in refs),
            ceiling20=min(20, len(generated)),
            any_alert_ceiling20=min(20, sum(bool(alerts.intersection(p)) for p in generated)),
            all_alert_ceiling20=min(20, sum(alerts.issuperset(p) for p in generated)),
            uniform20=min(20, len(pool.paths)) * len(generated) / len(pool.paths),
        )
        for name in METHODS:
            values = per_queue(orders[name], refs)
            row.update({name + "_" + k: value for k, value in values.items()})
        yield row


def coverage(version, density, group):
    means = [
        "events",
        "positives",
        "references",
        "proposals",
        "generated",
        "duplicates",
        "alerts",
        "tp",
        "detected",
        "complete",
        "ceiling20",
        "any_alert_ceiling20",
        "all_alert_ceiling20",
        "uniform20",
    ]
    return dict(
        fixture=version,
        density=density,
        draws=50,
        fits=150,
        **{k: sum(r[k] for r in group) / len(group) for k in means},
        min_proposals=min(r["proposals"] for r in group),
        max_proposals=max(r["proposals"] for r in group),
        no_detected=sum(not r["detected"] for r in group),
        no_complete=sum(not r["complete"] for r in group),
    )


def summarize(version, density, group, resample):
    check(
        [(r["draw"], r["seed"]) for r in group] == [(j, s) for j in range(1, 51) for s in SEEDS],
        "Pairing or fit count mismatch",
    )
    tables = defaultdict(list)
    tables["coverage"].append(coverage(version, density, group))
    for budget in (20, 80):
        results = {}
        meta = dict(fixture=version, density=density, budget=budget, draws=50)
        for name in METHODS:
            col = name + "_hits" + str(budget)
            hits = np.array([r[col] for r in group], dtype=np.int64)
            draws = hits.reshape(50, 3).sum(axis=1)
            results[name] = draws
            ci = np.sort(resample @ draws)[[499, 19499]] / 150
            tables["means"].append(
                dict(
                    **meta,
                    method=name,
                    mean=float(hits.mean()),
                    lower=float(ci[0]),
                    upper=float(ci[1]),
                    reviews=sum(r[name + "_reviews" + str(budget)] for r in group) / 150,
                    steps=sum(r[name + "_steps" + str(budget)] for r in group) / 150,
                    recall=float(hits.mean()) / group[0]["references"],
                    zero_fits=int((hits == 0).sum()),
                    any_hit=float((hits > 0).mean()),
                    zero_draws=int((draws == 0).sum()),
                )
            )
        for left, right in CONTRASTS:
            delta = results[left] - results[right]
            ci = np.sort(resample @ delta)[[499, 19499]] / 150
            tables["paired"].append(
                dict(
                    **meta,
                    left=left,
                    right=right,
                    delta=float(delta.sum() / 150),
                    lower=float(ci[0]),
                    upper=float(ci[1]),
                    wins=int((delta > 0).sum()),
                    ties=int((delta == 0).sum()),
                    losses=int((delta < 0).sum()),
                )
            )
    return tables


def run(out):
    path = out / "ledger.json.gz"
    ledger = json.loads(gzip.decompress(path.read_bytes()))
    definition = ledger["definition"]
    check(
        sha(HERE / "PROTOCOL.md") == DESIGN == definition["protocol"]
        and sha(HERE / "replay.py") == definition["replay"]
        and sha(Path(authchain.__file__)) == definition["generator"]
        and sha(Path(decoder.__file__)) == definition["decoder"],
        "Changed source",
    )
    tables = defaultdict(list)
    for fixture in VERSIONS:
        history = definition["histories"][fixture]
        draws = ledger["draws"][fixture]
        check([d["draw"] for d in draws] == list(range(1, 51)), "Not a complete ledger")
        groups = defaultdict(list)
        for draw in draws:
            streams = cohorts(fixture, draw, history["offset"])
            for density in DENSITIES:
                cells = list(
                    reduce_stream(
                        fixture,
                        draw["draw"],
                        density,
                        streams[density],
                        draw[density],
                        history["fits"],
                    )
                )
                groups[density].extend(cells)
                tables["fits"].extend(cells)
            if not draw["draw"] % 10:
                print(fixture, draw["draw"], "draws summarized", flush=True)
        rng = random.Random(draw_seed(fixture, "bootstrap"))
        resample = np.zeros((20000, 50), dtype=np.int64)
        for i in range(20000):
            resample[i] = np.bincount([rng.randrange(50) for _ in range(50)], minlength=50)
        for density in DENSITIES:
            for k, v in summarize(fixture, density, groups[density], resample).items():
                tables[k].extend(v)
    for key, rows in tables.items():
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        (out / (key + ".csv")).write_bytes(buf.getvalue().encode())
    receipt = dict(
        protocol=DESIGN,
        sources={p.name: sha(p) for p in (HERE / "replay.py", Path(__file__))},
        outputs={p.name: sha(p) for p in [path, *(out / (k + ".csv") for k in tables)]},
    )
    (out / "receipt.json").write_bytes(
        (json.dumps(receipt, sort_keys=True, indent=2) + "\n").encode()
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=HERE / "results")
    run(parser.parse_args().folder)
