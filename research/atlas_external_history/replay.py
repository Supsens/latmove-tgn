"""Replay fixed test rows under controlled history sampling on three public corpora."""

import argparse
import base64
import csv
import gzip
import hashlib
import json
import platform
import random
import sys
from pathlib import Path
from statistics import mean

import numpy as np
import polars as pl
import torch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from research.atlas_public import score as public  # noqa: E402

net = public.net
PUBLIC = ROOT / "research/atlas_public"
MANIFEST = "2765a4295e1f5fb3decd20dcf2db5cf81ed2fda5e8c5ab62c1741775e614faba"
SEEDS = (42, 43, 44)
RATES = (1, 10)
DRAWS = range(1, 9)
ARMS = ("tagged", "matched", "uniform")
# Fixed aggregate design quantities per archived clock: (scored rows, tags, warm-up).
CLOCKS = {
    "synthetic": [(90000, 42300, 90000)],
    "unraveled": [
        (140, 0, 0),
        (191, 0, 0),
        (205, 0, 0),
        (123, 0, 0),
        (144, 0, 0),
        (77, 0, 0),
        (96, 0, 0),
        (107, 3, 0),
        (909, 24, 0),
    ],
    "rba": [(200001, 3, 0)],
}


def check(condition, detail):
    if not condition:
        raise ValueError(detail)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def write_json(path, data):
    path.write_bytes((json.dumps(data, indent=2, allow_nan=False) + "\n").encode())


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def inputs():
    manifest = PUBLIC / "receipt.json"
    check(net.sha(manifest) == MANIFEST, "Public transfer manifest changed")
    public_files = json.loads(manifest.read_bytes())
    required = [public.SYN / (k + ".parquet") for k in ("train", "validation", "test")] + [
        public.UNR / "events.parquet",
        public.RBA / "events.parquet",
        public.RBA / "labels.parquet",
        public.FROZEN / "receipt.json",
        public.FROZEN / "validation.parquet",
        *(public.FROZEN / f"auth-{seed}.npz" for seed in SEEDS),
    ]
    pins = {manifest: MANIFEST, PUBLIC / "ranks.json.gz": public_files["outputs"]["ranks.json.gz"]}
    for path in required:
        pins[path] = public_files["inputs"][path.relative_to(ROOT).as_posix()]
    for path, expected in pins.items():
        check(net.sha(path) == expected, f"Input changed: {path}")
    archived = json.loads(gzip.decompress((PUBLIC / "ranks.json.gz").read_bytes()))
    fitted = json.loads((public.FROZEN / "receipt.json").read_bytes())
    vocab = net.Vocabulary(tuple(fitted["auth"]), tuple(fitted["logon"]))
    validation = pl.read_parquet(public.FROZEN / "validation.parquet")
    models, thresholds = {}, {}
    for seed in SEEDS:
        key = f"auth-{seed}"
        model = net.TemporalNet(vocab.width + 4)
        with np.load(public.FROZEN / f"{key}.npz", allow_pickle=False) as weights:
            model.load_state_dict({k: torch.from_numpy(weights[k]) for k in weights.files})
        models[seed] = model.eval()
        rule = fitted["models"][key]["rule"]
        val = validation[key].to_numpy()
        thresholds[seed] = rule["threshold"]
        check(
            len(val) == 100052
            and rule["threshold_semantics"] == "inclusive"
            and np.partition(val, -100)[-100] == thresholds[seed]
            and np.sum(val >= thresholds[seed]) == 100,
            f"Frozen validation cutoff {seed}",
        )
    pins.update({Path(p): net.sha(p) for p in (public.__file__, net.__file__)})
    return (
        vocab,
        models,
        thresholds,
        archived,
        {path.relative_to(ROOT).as_posix(): value for path, value in pins.items()},
    )


def quota(n, rate):
    return (n * rate + 50) // 100


def permutation(n, key):
    indices = list(range(n))
    random.Random(key).shuffle(indices)
    return np.asarray(indices, dtype=np.int32)


def sample(n, order, k):
    mask = np.zeros(n, dtype=bool)
    mask[order[:k]] = True
    return mask


def selectors(site, clock, draw, labels):
    """The blind schedules are fixed before observing the sequence of outcomes."""
    n, p, _ = CLOCKS[site][clock]
    prefix = f"atlas-external-history/{site}/{clock}/{draw}/"
    blind = permutation(n, prefix + "all")
    others = permutation(n - p, prefix + "others") if p else blind
    for rate in RATES:
        take = quota(n - p, rate)
        matched = sample(n, blind, p + take)
        uniform = sample(n, blind, quota(n, rate))
        # Consume one schedule bit per non-tag, in arrival order. No look-ahead
        # to the locations of subsequent labels or the lengths of their gaps.
        tagged = labels.copy()
        tagged[~labels] = sample(n - p, others, take)
        check(tagged.sum() == matched.sum(), "Mismatched volume")
        yield rate, {"tagged": tagged, "matched": matched, "uniform": uniform}


class Clock:
    """A reusable incidence index for strictly earlier retained endpoint messages."""

    def __init__(self, events, warm, vocab):
        check(tuple(events.columns) == net.FIELDS, "Only passive fields may be scored")
        n = len(events)
        self.ids = np.arange(warm, n)
        self.warm = warm
        reference = net.encode(events, vocab)
        self.time = reference.time
        self.x = np.column_stack((reference.current, np.zeros((n, 4), dtype=np.float32)))
        check(not warm or self.time[warm] > self.time[warm - 1], "Tied warm-up boundary")

        # Assign opaque endpoints integer keys solely to group their incidences.
        hosts = {}
        keys = np.empty((n, 2), dtype=np.int64)
        for side, field in enumerate(("source_host", "destination_host")):
            keys[:, side] = [hosts.setdefault(h, len(hosts)) for h in events[field].to_list()]
        base = keys * (n + 1)
        bucket = np.cumsum(np.r_[True, np.diff(self.time) > 0])
        time_key = base + bucket[:, None]
        split = len(vocab.auth) + 1
        auth = self.x[:, :split].argmax(axis=1)
        logon = self.x[:, split : vocab.width - 2].argmax(axis=1)
        fail, loop = self.x[:, vocab.width - 2 : vocab.width].astype(bool).T
        directed = np.flatnonzero(~loop)
        row = np.r_[np.arange(n), directed]
        role = np.r_[~loop, -np.ones(len(directed), dtype=np.int8)].astype(np.int8)
        incident = np.r_[time_key[:, 0], time_key[directed, 1]]
        # Within an earlier tied second, the cap uses encoded content then role.
        order = np.lexsort((row, role, loop[row], fail[row], logon[row], auth[row], incident))
        self.row, self.role = row[order], role[order]
        sorted_keys = incident[order]
        self.first = np.searchsorted(sorted_keys, base[warm:], side="left")
        self.stop = np.searchsorted(sorted_keys, time_key[warm:], side="left")
        self.full = self.encode(np.ones(n - warm, dtype=bool))
        for field in ("index", "role"):
            check(
                np.array_equal(getattr(self.full, field)[warm:], getattr(reference, field)[warm:]),
                f"Disagreement with original history {field}",
            )

    def encode(self, mask):
        """Apply the write mask only after the current tied second has been read."""
        check(mask.dtype == bool and mask.shape == self.ids.shape, "Invalid history mask")
        write = np.r_[np.ones(self.warm, dtype=bool), mask]
        eligible = write[self.row]
        counts = np.r_[0, np.cumsum(eligible)]
        # Prefix counts at the host boundary and just before this second.
        stop = counts[self.stop]
        begin = np.maximum(counts[self.first], stop - net.K)
        positions = begin[..., None] + np.arange(net.K)
        positions[positions >= stop[..., None]] = -1
        index = np.full((len(write), 2, net.K), -1, dtype=np.int32)
        role = np.zeros(index.shape, dtype=np.int8)
        index[self.warm :] = np.r_[self.row[eligible], -1][positions]
        role[self.warm :] = np.r_[self.role[eligible], np.int8(0)][positions]
        prior = index[self.warm :]
        check(
            np.all(
                (prior < 0) | (write[prior] & (self.time[prior] < self.time[self.ids, None, None]))
            ),
            "Noncausal or unwritten message",
        )
        return net.Encoded(self.x, self.time, index, role)


@torch.inference_mode()
def predict(models, enc, ids):
    """Run both the ordinary and graph-disabled forward passes on every batch."""
    scores = {seed: [] for seed in SEEDS}
    disabled = {seed: [] for seed in SEEDS}
    for start in range(0, len(ids), 512):
        batch = net.tensors(enc, ids[start : start + 512])
        for seed, model in models.items():
            scores[seed].append(torch.sigmoid(model(*batch)).numpy())
            model.graph = False
            try:
                disabled[seed].append(torch.sigmoid(model(*batch)).numpy())
            finally:
                model.graph = True
    return tuple(
        {seed: np.concatenate(parts).astype(np.float64) for seed, parts in result.items()}
        for result in (scores, disabled)
    )


def join(parts):
    return {seed: np.concatenate([p[seed] for p in parts]) for seed in SEEDS}


def pack(mask):
    return base64.b64encode(np.packbits(mask).tobytes()).decode("ascii")


def record(y, scores, full, threshold):
    check(
        scores.shape == y.shape == full.shape and np.isfinite(scores).all(),
        "Invalid score array",
    )
    order = np.argsort(-scores, kind="stable")
    end = np.r_[np.diff(scores[order]) != 0, True]
    ranks = np.flatnonzero(end) + 1
    counts = np.cumsum(y[order])[end]
    ap = np.sum(np.diff(counts, prepend=0) * counts / ranks) / y.sum()
    original, flags = full >= threshold, scores >= threshold
    delta = scores - full
    large = np.abs(delta) >= 0.01
    # Disjoint shift bins: equal, small drop, large drop, small rise, large rise.
    change = np.select((delta < 0, delta > 0), (1, 3), default=0) + large
    cells = 5 * (4 * y + 2 * original + flags) + change
    paired = np.bincount(cells, minlength=40)
    evidence = {
        "rank": {"labels": pack(y[order]), "ends": pack(end), "flags": pack(flags[order])},
        "paired": paired.tolist(),
    }
    row = dict(
        ap=float(ap),
        alerts=int(flags.sum()),
        hits=int(np.sum(y & flags)),
        gained=int(np.sum(~original & flags)),
        lost=int(np.sum(original & ~flags)),
        changed=int(np.count_nonzero(delta)),
        large=int(large.sum()),
        tags_lower=int(np.sum(y & (delta < 0))),
        tags_higher=int(np.sum(y & (delta > 0))),
        tags_large=int(np.sum(y & large)),
        scores_sha256=digest(scores.astype("<f4").tobytes()),
    )
    return row, evidence


def current_patterns(site, streams, y, disabled):
    """Summarize current observations after scoring, with no host or time fields."""
    fields = ["authentication_type", "logon_type", "success", "self_loop"]
    table = pl.concat([frame[warm:] for frame, warm in streams]).with_columns(
        self_loop=pl.col("source_host") == pl.col("destination_host"),
        label=pl.Series(y),
    )
    for seed, scores in disabled.items():
        _, group = np.unique(-scores, return_inverse=True)
        name = f"tier_{seed}"
        fields.append(name)
        table = table.with_columns(pl.Series(name, group + 1))
    groups = table.group_by(fields).agg(pl.len().alias("rows"), pl.sum("label").alias("tags"))
    return [dict(site=site, **row) for row in groups.sort(fields).to_dicts()]


def rare_ranks(rows, seed, arm, rate, draw, scores, y, encoded):
    """Diagnose the three RBA ranks and a repeated source after predictions are fixed."""
    tags = np.flatnonzero(y)
    for number, i in enumerate(tags, 1):
        prior = encoded.index[i, 0] if arm != "disabled" else np.array([], dtype=int)
        slots = prior[prior >= 0]
        check(len(slots) <= 1 and y[slots].all(), "Unexpected earlier RBA source history")
        rows.append(
            dict(
                seed=seed,
                arm=arm,
                rate=rate,
                draw=draw,
                tag=number,
                first=int(np.sum(scores > scores[i])) + 1,
                last=int(np.sum(scores >= scores[i])),
                prior_tag=int(np.searchsorted(tags, slots[0])) + 1 if len(slots) else 0,
                gap=int(encoded.time[i] - encoded.time[slots[0]]) if len(slots) else 0,
            )
        )


def summarize(rows):
    by_key = {(r["seed"], r["arm"], r["rate"], r["draw"]): r for r in rows}
    reports = []
    for arm, rate in [
        ("full", 100),
        ("disabled", 0),
        *((a, r) for r in RATES for a in ARMS),
    ]:
        records = [r for r in rows if r["arm"] == arm and r["rate"] == rate]
        ap = [r["ap"] for r in records]
        diff = [r["ap"] - by_key[r["seed"], "full", 100, 0]["ap"] for r in records]
        summary = dict(
            arm=arm,
            rate=rate,
            runs=len(records),
            ap=mean(ap),
            minAP=min(ap),
            maxAP=max(ap),
            deltaFull=mean(diff),
            aboveFull=sum(d > 0 for d in diff),
            belowFull=sum(d < 0 for d in diff),
        )
        for k in ("alerts", "hits", "changed", "large", "tags_lower", "tags_higher", "tags_large"):
            summary[k] = mean(r[k] for r in records)
        if arm == "tagged":
            paired = [
                r["ap"] - by_key[r["seed"], "matched", rate, r["draw"]]["ap"] for r in records
            ]
            summary.update(
                deltaMatched=mean(paired),
                minDeltaMatched=min(paired),
                maxDeltaMatched=max(paired),
                aboveMatched=sum(d > 0 for d in paired),
                belowMatched=sum(d < 0 for d in paired),
            )
        reports.append(summary)
    return reports


def study(site, streams, labels, vocab, models, thresholds, archive, schedule, rare, patterns):
    check(np.isin(labels, [0, 1]).all(), "Expected binary reference labels")
    y = labels.astype(bool)
    rows = []
    clocks, targets = [], []
    ledger = {"labels": pack(y), "runs": {}}
    offset = 0
    for (frame, skip), (n, p, warm) in zip(streams, CLOCKS[site], strict=True):
        tags = y[offset : offset + n]
        check(len(frame) == n + warm and skip == warm and tags.sum() == p, "Clock mismatch")
        clocks.append(Clock(frame, skip, vocab))
        targets.append(tags)
        offset += n
    check(offset == len(y), "Target count")
    baseline = [predict(models, c.full, c.ids) for c in clocks]
    full, disabled = (join([part[i] for part in baseline]) for i in (0, 1))
    original = join([public.predict_stream(f, skip, vocab, models) for f, skip in streams])
    for seed in SEEDS:
        check(np.array_equal(full[seed], original[seed]), "Original score mismatch")
    patterns.extend(current_patterns(site, streams, y, disabled))

    def save(scores, arm, rate, draw, off, encoded):
        for seed in SEEDS:
            row, evidence = record(y, scores[seed], full[seed], thresholds[seed])
            row["disabled_sha256"] = digest(off[seed].astype("<f4").tobytes())
            if arm == "full":
                check(evidence["rank"] == archive[f"{site}-auth-{seed}"], "Archived rank mismatch")
            if site == "rba":
                rare_ranks(rare, seed, arm, rate, draw, scores[seed], y, encoded)
            key = f"{seed}/{arm}/{rate}/{draw}"
            ledger["runs"][key] = evidence
            rows.append(dict(site=site, seed=seed, arm=arm, rate=rate, draw=draw, **row))

    save(full, "full", 100, 0, disabled, clocks[0].full)
    save(disabled, "disabled", 0, 0, disabled, clocks[0].full)
    for draw in DRAWS:
        plans = [dict(selectors(site, i, draw, t)) for i, t in enumerate(targets)]
        for rate in RATES:
            for arm in ARMS:
                parts, controls = [], []
                for i, (c, tags, plan) in enumerate(zip(clocks, targets, plans, strict=True)):
                    mask = plan[rate][arm]
                    schedule.append(
                        dict(
                            site=site,
                            clock=i,
                            arm=arm,
                            rate=rate,
                            draw=draw,
                            warm=c.warm,
                            targets=len(tags),
                            tags=int(tags.sum()),
                            writes=int(mask.sum()),
                            tag_writes=int(np.sum(mask & tags)),
                            mask_sha256=digest(np.packbits(mask).tobytes()),
                        )
                    )
                    encoded = c.encode(mask)
                    scored, off = predict(models, encoded, c.ids)
                    for seed in SEEDS:
                        check(
                            np.array_equal(off[seed], baseline[i][1][seed]),
                            "Disabled scores changed",
                        )
                    parts.append(scored)
                    controls.append(off)
                save(join(parts), arm, rate, draw, join(controls), encoded)
        print(f"{site} draw {draw} complete", flush=True)
    summary = {
        "site": site,
        "target": public.SITES[site][3],
        "events": len(y),
        "tags": int(y.sum()),
        "warm": sum(c.warm for c in clocks),
        "clocks": len(clocks),
        "arms": summarize(rows),
    }
    print(site, [(a["arm"], a["rate"], a["ap"]) for a in summary["arms"]], flush=True)
    return rows, ledger, summary


def replay(out):
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    vocab, models, thresholds, archive, pins = inputs()
    ledger, rows, schedule, summaries = {}, [], [], []
    rare, patterns = [], []
    for site, streams, labels in public.targets():
        result, ledger[site], summary = study(
            site, streams, labels, vocab, models, thresholds, archive, schedule, rare, patterns
        )
        rows.extend(result)
        summaries.append(summary)
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / "runs.csv", rows)
    write_csv(out / "schedule.csv", schedule)
    write_csv(out / "patterns.csv", patterns)
    write_csv(out / "rba_tags.csv", rare)
    write_json(out / "summary.json", {"sites": summaries})
    raw = json.dumps(ledger, separators=(",", ":"), sort_keys=True).encode()
    (out / "ledger.json.gz").write_bytes(gzip.compress(raw, compresslevel=6, mtime=0))
    names = (
        "summary.json",
        "runs.csv",
        "schedule.csv",
        "patterns.csv",
        "rba_tags.csv",
        "ledger.json.gz",
    )
    receipt = dict(
        python=platform.python_version(),
        numpy=np.__version__,
        torch=str(torch.__version__),
        polars=pl.__version__,
        thresholds=thresholds,
        inputs=pins,
        outputs={name: net.sha(out / name) for name in names},
    )
    write_json(out / "receipt.json", receipt)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE / "results")
    replay(parser.parse_args().out)
