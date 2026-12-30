"""Frozen LANL readout on all fourteen pinned Unraveled authentication exports."""

import argparse
import csv
import gzip
import io
import json
import os
import platform
import sys
from collections import Counter
from pathlib import Path
from statistics import mean

for key in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "POLARS_MAX_THREADS"):
    os.environ[key] = "2"
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
import numpy as np  # noqa: E402
import polars as pl  # noqa: E402
import torch  # noqa: E402

from research.atlas_public import score as public  # noqa: E402
from research.atlas_unraveled import normalize as norm  # noqa: E402

check = norm.check
net = public.net
PANELS = (
    "all",
    "previous_10",
    "added_4",
    "explicit_distinct",
    "local",
    "unresolved",
    "unequal_tokens",
    "explicit_distinct_success",
    "explicit_distinct_failure",
    "SSH",
    "Windows",
)


def inputs(design):
    fixed = public.FROZEN
    manifest = fixed / "receipt.json"
    pins = {
        manifest: design["training_receipt"],
        Path(net.__file__): "9e333ef85bdb47e0684dc95ec8cbfc7796c385af38dfca828d9316cfcd5cfcef",
        Path(public.__file__): "eb239de5b0c4ad833ee391720bb5e9466db06f35fed8158490634843cde5213f",
        public.UNR
        / "events.parquet": "5bec762f94655882d71b2da0d901f9a0ea67307c7236f80133d8787ca47f6c43",
        public.HERE
        / "ranks.json.gz": "3c29a791f67e1eb4aac87de48f560662abf6afb073f2478894b677c91394b73c",
    }
    for path, value in pins.items():
        check(net.sha(path) == value, f"Changed input {path.name}")
    receipt = json.loads(manifest.read_bytes())
    for name in ["validation.parquet", *(fit + ".npz" for fit in design["fits"])]:
        path = fixed / name
        check(net.sha(path) == receipt["outputs"][name], f"Changed fit {name}")
        pins[path] = receipt["outputs"][name]
    validation = pl.read_parquet(fixed / "validation.parquet")
    rules = {}
    for key in design["fits"]:
        rule = receipt["models"][key]["rule"]
        values = validation[key].to_numpy()
        threshold = rule["threshold"]
        check(
            len(values) == 100052
            and rule["threshold_semantics"] == "inclusive"
            and np.partition(values, -100)[-100] == threshold
            and np.sum(values >= threshold) == 100,
            "Frozen threshold",
        )
        rules[key] = rule
    vocab, models = public.load_models(receipt)
    check(list(models) == design["fits"], "Fit inventory")
    return vocab, models, rules, {p.relative_to(ROOT).as_posix(): v for p, v in pins.items()}


def predict(events, vocab, models, flow_columns=4):
    check(tuple(events.columns) == net.FIELDS, "Passive fields only")
    check(flow_columns in (0, 4), "Expected zero or four empty flow channels")
    enc = net.encode(events, vocab)
    history = enc.index
    check(np.all((history < 0) | (enc.time[history] < enc.time[:, None, None])), "Noncausal memory")
    if flow_columns:
        enc.current = np.column_stack((enc.current, np.zeros((len(events), 4), dtype=np.float32)))
    ids = np.arange(len(events))
    scores = {key: net.predict(model, enc, ids) for key, model in models.items()}
    if flow_columns:
        reference = public.predict_stream(events, 0, vocab, models)
        for key, values in scores.items():
            check(np.array_equal(values, reference[key]), "Score mismatch")
    return scores


def score_clocks(clocks, vocab, models, *, flow_columns=4):
    """In-memory replay for separate comparisons. The caller supplies trained models."""
    frames = []
    for name, items in clocks.items():
        if not items:
            continue
        frame = pl.DataFrame(items).select(*net.FIELDS, "label", "scope", "from_address")
        # Labels, source resolution, capture and canonical fingerprints stay outside prediction.
        scores = predict(frame.select(net.FIELDS), vocab, models, flow_columns=flow_columns)
        scored = frame.select("scope", "from_address", "success", "label").with_columns(
            pl.lit(name).alias("cohort"), *(pl.Series(k, s) for k, s in scores.items())
        )
        frames.append(scored)
    return pl.concat(frames)


def classify(clocks, vocab, models, rules):
    old = pl.read_parquet(public.UNR / "events.parquet")
    ranks = json.loads(gzip.decompress((public.HERE / "ranks.json.gz").read_bytes()))
    for name, items in clocks.items():
        if name not in norm.ADDED:
            frame = pl.DataFrame(items)
            previous = old.filter(pl.col("cohort") == name)
            cols = [*net.FIELDS, "label"]
            check(frame.select(cols).equals(previous.select(cols)), f"Prior row mismatch {name}")
    scored = score_clocks(clocks, vocab, models)
    earlier = scored.filter(~pl.col("cohort").is_in(sorted(norm.ADDED)))
    check(len(earlier) == len(old) == 1992 and earlier["label"].sum() == 27, "Previous scope")
    for key in models:
        _, bits = public.metrics(earlier["label"].to_numpy(), earlier[key].to_numpy(), rules[key])
        check(bits == ranks["unraveled-" + key], f"Prior rank mismatch {key}")
    return scored


def metrics(y, s, threshold, *, semantics="inclusive"):
    check(s.shape == y.shape and np.isfinite(s).all() and np.isin(y, [0, 1]).all(), "Scores")
    check(semantics in ("inclusive", "strict") and 0 <= threshold <= 1, "Threshold rule")
    n, p = len(y), int(y.sum())
    flagged = s >= threshold if semantics == "inclusive" else s > threshold
    hits = int(y[flagged].sum())
    alerts = int(flagged.sum())
    ap = auc = first = last = None
    if p:
        best = s[y == 1].max()
        first = 1 + int(np.sum(s > best))
        last = int(np.sum(s >= best))
    if 0 < p < n:
        order = np.argsort(-s, kind="stable")
        ends = np.r_[np.diff(s[order]) != 0, True]
        tp = np.cumsum(y[order])[ends]
        rank = 1 + np.flatnonzero(ends)
        fp = rank - tp
        tagged = np.diff(tp, prepend=0)
        other = np.diff(fp, prepend=0)
        ap = float(np.sum(tagged * tp / rank) / p)
        auc = float(np.sum(tagged * ((n - p) - fp + 0.5 * other)) / (p * (n - p)))
    return dict(
        events=n,
        tags=p,
        ap=ap,
        auc=auc,
        alerts=alerts,
        hits=hits,
        unmatched=alerts - hits,
        misses=p - hits,
        best_first=first,
        best_last=last,
    )


def panels(frame, names):
    distinct = pl.col("scope") == "explicit_distinct"
    added = pl.col("cohort").is_in(sorted(norm.ADDED))
    yield "all", frame
    yield "previous_10", frame.filter(~added)
    yield "added_4", frame.filter(added)
    for k in ("explicit_distinct", "local", "unresolved"):
        yield k, frame.filter(pl.col("scope") == k)
    yield "unequal_tokens", frame.filter(pl.col("scope") != "local")
    yield "explicit_distinct_success", frame.filter(distinct & pl.col("success"))
    yield "explicit_distinct_failure", frame.filter(distinct & ~pl.col("success"))
    for os_name in ("SSH", "Windows"):
        yield os_name, frame.filter(pl.col("cohort").str.starts_with(os_name))
    for name in names:
        yield name, frame.filter(pl.col("cohort") == name)


def compare_fits(clocks, vocab, models, rules, *, flow_columns=4):
    """Other fits only. Return a table in memory, without touching the frozen study."""
    check(models.keys() == rules.keys() and models, "Each model needs a threshold rule")
    scored = score_clocks(clocks, vocab, models, flow_columns=flow_columns)
    rows = []
    for scope, part in panels(scored, clocks):
        y = part["label"].to_numpy()
        for fit, rule in rules.items():
            threshold = float(rule["threshold"])
            semantics = rule["threshold_semantics"]
            values = metrics(y, part[fit].to_numpy(), threshold, semantics=semantics)
            rows.append(
                dict(
                    scope=scope,
                    fit=fit,
                    threshold=threshold,
                    threshold_semantics=semantics,
                    **values,
                )
            )
    return rows


def results(frame, design, rules):
    ledger = []
    cols = ["cohort", "scope", "from_address", "success", "label", *design["fits"]]
    for values, count in sorted(Counter(frame.select(cols).iter_rows()).items()):
        ledger.append(dict(count=count, **dict(zip(cols, values, strict=True))))
    runs = []
    summaries = []
    for scope, part in panels(frame, design["cohorts"]):
        y = part["label"].to_numpy()
        panel = dict(scope=scope, events=len(y), tags=int(y.sum()), fits=[])
        for fit in design["fits"]:
            threshold = rules[fit]["threshold"]
            row = metrics(y, part[fit].to_numpy(), threshold)
            runs.append(dict(scope=scope, fit=fit, threshold=threshold, **row))
            panel["fits"].append(dict(fit=fit, **row))
        for variant in ("auth", "joint"):
            group = [r for r in panel["fits"] if r["fit"].startswith(variant + "-")]
            panel[variant] = {
                key: mean(r[key] for r in group) if group[0][key] is not None else None
                for key in ("ap", "auc", "alerts", "hits", "unmatched", "misses")
            }
        summaries.append(panel)
    check(
        [s["scope"] for s in summaries] == design["panels"] + design["cohorts"], "Evaluation panels"
    )
    return ledger, runs, summaries


def table(path, rows):
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    raw = stream.getvalue().encode()
    path.write_bytes(gzip.compress(raw, mtime=0) if path.suffix == ".gz" else raw)


def dump(path, data):
    path.write_bytes((json.dumps(data, indent=2, allow_nan=False) + "\n").encode())


def run(directory, out):
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    design = norm.plan()
    files, cohorts, clocks = norm.load(directory)
    vocab, models, rules, pins = inputs(design)
    frame = classify(clocks, vocab, models, rules)
    ledger, runs, summary = results(frame, design, rules)
    counts = (
        frame.group_by("cohort", "scope", "success")
        .agg(pl.len().alias("events"), pl.col("label").sum().alias("tags"))
        .sort("cohort", "scope", "success")
    )
    tables = {
        "files.csv": files,
        "cohorts.csv": cohorts,
        "counts.csv": counts.to_dicts(),
        "runs.csv": runs,
        "scores.csv.gz": ledger,
    }
    out.mkdir(parents=True, exist_ok=True)
    for name, rows in tables.items():
        table(out / name, rows)
    dump(out / "summary.json", summary)
    dump(
        out / "receipt.json",
        dict(
            protocol=norm.LOCK,
            sources=norm.fetch.SOURCES,
            adapter=norm.ADAPTER,
            mapping=norm.MAPPING,
            inputs=pins,
            python=platform.python_version(),
            numpy=np.__version__,
            torch=str(torch.__version__),
            polars=pl.__version__,
            outputs={k: net.sha(out / k) for k in (*tables, "summary.json")},
        ),
    )
    for panel in summary[: len(PANELS)]:
        print(panel["scope"], panel["events"], panel["tags"], panel["auth"], panel["joint"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=HERE / "results")
    args = parser.parse_args()
    run(args.directory, args.out)
