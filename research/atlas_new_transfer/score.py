"""External event replay for the original and continuous-history LANL fits."""

import argparse
import gzip
import json
import platform
import sys
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from research.atlas_continuous import verify as continuous  # noqa: E402
from research.atlas_new_transfer import verify  # noqa: E402
from research.atlas_unraveled import score as full  # noqa: E402

public = full.public
net, np, pl, torch, check = full.net, full.np, full.pl, full.torch, full.check
PLAN = "7468b4fee25194686e9affbe918a193e05ba071bbefaf404dae6032a17cc7252"
DEFAULT_CENSUS = HERE.parent / "atlas_continuous" / "results"


def plan():
    check(net.sha(HERE / "design.json") == PLAN, "Study design changed")
    design = json.loads((HERE / "design.json").read_bytes())
    for name, digest in design["pins"].items():
        check(net.sha(ROOT / name) == digest, "Pinned input changed " + name)
    return design


def prior():
    """Check the normalized transfer inputs, old decisions and previous full ledger."""
    p = json.loads((public.HERE / "receipt.json").read_bytes())
    for path in (
        *(public.SYN / f"{part}.parquet" for part in ("train", "validation", "test")),
        public.SYN / "manifest.json",
        public.RBA / "events.parquet",
        public.RBA / "labels.parquet",
        public.RBA / "receipt.json",
    ):
        check(net.sha(path) == p["inputs"][path.relative_to(ROOT).as_posix()], path.name)
    archive = public.HERE / "ranks.json.gz"
    check(net.sha(archive) == p["outputs"][archive.name], "Original ranks")
    saved = full.HERE / "results"
    prior_unr = json.loads((saved / "receipt.json").read_bytes())
    for name, digest in prior_unr["outputs"].items():
        check(net.sha(saved / name) == digest, "Full transfer output " + name)
    vocab, frozen, rules, pins = full.inputs(full.norm.plan())
    check(pins == prior_unr["inputs"], "Original fit hashes")
    return vocab, frozen, rules, json.loads(gzip.decompress(archive.read_bytes()))


def census_rule(rules):
    selected = [r for r in rules if r["name"] == "census"]
    check(len(selected) == 1, "Need one complete-population validation rule")
    r = selected[0]
    n, k = r["n"], r["capacity"]
    a, b = r["above"], r["equal"]
    check(n == 47686891 and k == n // 1000 and 0 <= a < k <= a + b <= n, "Validation counts")
    check([a, b] == r["restoredValidation"], "Restored validation")
    check(r["inclusive"] is (a + b <= k) and 0 <= r["threshold"] <= 1, "Boundary tie")
    return {key: r[key] for key in ("n", "capacity", "above", "equal", "threshold", "inclusive")}


def census(directory, vocab, frozen):
    check((directory / "digests.json").is_file(), "Completed continuous LANL results required")
    continuous.verify(directory)
    record = json.loads((directory / "run.json").read_bytes())
    ledger = json.loads(gzip.decompress((directory / "rank_ledger.json.gz").read_bytes()))
    check(
        record["inputs"]["pilot"] is False
        and record["inputs"]["pins"]["network.py"] == net.sha(net.__file__),
        "Census encoder or scope",
    )
    trained = json.loads((public.FROZEN / "receipt.json").read_bytes())
    models, hashes, rules = {}, {}, {}
    for arm in ("thin", "intact"):
        for key in frozen:
            name = arm + "-" + key
            if arm == "thin":
                model = frozen[key]
                digest = trained["models"][key]["sha256"]
                check(net.sha(public.FROZEN / (key + ".npz")) == digest, "Thin weights")
            else:
                model = net.TemporalNet(vocab.width + 4)
                digest = record["models"][name]["sha"]
                path = directory / (name + ".npz")
                check(net.sha(path) == digest, "Intact weights")
                with np.load(path, allow_pickle=False) as z:
                    params = {}
                    for field in z.files:
                        array = z[field]
                        check(array.dtype == np.float32 and np.isfinite(array).all(), "Weights")
                        params[field] = torch.from_numpy(array)
                    model.load_state_dict(params, strict=True)
            models[name] = model.eval()
            hashes[name] = digest
            rules[name] = census_rule(ledger["models"][name]["rules"])
    return models, hashes, rules


def targets(directory, design):
    for site, streams, y in public.targets():
        expected = design["sites"][site]
        raw = None
        if site == "unraveled":
            _, _, raw = full.norm.load(directory)
            frames = [pl.DataFrame(items) for items in raw.values()]
            streams = [(f.select(net.FIELDS), 0) for f in frames]
            y = np.concatenate([f["label"].to_numpy() for f in frames])
        check(
            (len(streams), sum(skip for _, skip in streams), len(y), int(y.sum()))
            == tuple(expected[k] for k in ("clocks", "warm", "events", "tags"))
            and len(y) == sum(len(f) - skip for f, skip in streams)
            and np.isin(y, [0, 1]).all(),
            "Transfer population " + site,
        )
        yield site, streams, y.astype(bool), raw


def score_clock(frame, warm, vocab, models):
    check(tuple(frame.columns) == net.FIELDS and 0 <= warm < len(frame), "Passive fields only")
    enc = net.encode(frame, vocab)
    if warm:
        check(enc.time[warm - 1] < enc.time[warm], "Warm-up split within tied second")
    check(
        np.all((enc.index < 0) | (enc.time[enc.index] < enc.time[:, None, None])),
        "Noncausal history",
    )
    enc.current = np.column_stack((enc.current, np.zeros((len(frame), 4), dtype=np.float32)))
    ids = np.arange(warm, len(frame))
    return {name: net.predict(model, enc, ids) for name, model in models.items()}


def parity(site, raw, y, scores, rules, archive):
    if site == "unraveled":
        frames = []
        for name, items in raw.items():
            frames.append(
                pl.DataFrame(items)
                .select("scope", "from_address", "success", "label")
                .with_columns(pl.lit(name).alias("cohort"))
            )
        table = pl.concat(frames).with_columns(*(pl.Series(k, scores["thin-" + k]) for k in rules))
        check(np.array_equal(table["label"].to_numpy(), y), "Unraveled target order")
        rows = full.results(table, full.norm.plan(), rules)[0]
        original = pl.read_csv(full.HERE / "results" / "scores.csv.gz")
        check(pl.DataFrame(rows).equals(original), "Full Unraveled scores, labels or frequencies")
    evidence = {}
    for key, rule in rules.items():
        s = scores["thin-" + key]
        metrics, bits = public.metrics(y, s, rule)
        if site != "unraveled":
            check(bits == archive[site + "-" + key], "Original rank/tie/decision mismatch")
        evidence[key] = dict(
            scores_sha256=full.norm.fetch.sha(s.astype("<f4").tobytes()),
            ranks_sha256=full.norm.fetch.sha(
                json.dumps(bits, sort_keys=True, separators=(",", ":")).encode()
            ),
            ap=metrics["ap"],
            alerts=metrics["alerts"],
            hits=metrics["tp"],
        )
    return evidence


def evaluate(site, key, y, s, rule):
    value = rule["threshold"]
    operator = ">=" if rule["inclusive"] else ">"
    above, equal = int((s > value).sum()), int((s == value).sum())
    check(np.all((s >= 0) & (s <= 1)), "Invalid probabilities")
    stats, rank = public.metrics(
        y,
        s,
        dict(threshold=value, threshold_semantics="inclusive" if rule["inclusive"] else "strict"),
    )
    diagnostic = full.metrics(y, s, value, semantics="inclusive" if rule["inclusive"] else "strict")
    check(
        abs(stats["ap"] - diagnostic["ap"]) < 1e-12
        and (stats["tp"], stats["alerts"]) == (diagnostic["hits"], diagnostic["alerts"]),
        "Scoring arithmetic",
    )
    row = dict(
        site=site,
        fit=key,
        events=len(y),
        tags=int(y.sum()),
        threshold=value,
        operator=operator,
        ap=stats["ap"],
        auc=diagnostic["auc"],
        recall=stats["recall"],
        f1=stats["f1"],
        unmatched_rate=stats["fpr"],
        alerts=stats["alerts"],
        hits=stats["tp"],
        unmatched=stats["fp"],
        misses=stats["fn"],
    )
    proof = dict(
        rank=rank,
        above=above,
        equal=equal,
        scores_sha256=full.norm.fetch.sha(s.astype("<f4").tobytes()),
    )
    return row, proof, (s >= value if rule["inclusive"] else s > value)


def evaluate_site(site, y, scores, rules, frozen):
    runs = {}
    masks = {}
    evidence = {"fits": {}, "paired": {}}
    for key, s in scores.items():
        runs[key], evidence["fits"][key], masks[key] = evaluate(site, key, y, s, rules[key])
    paired = []
    for key in frozen:
        thin, intact = "thin-" + key, "intact-" + key
        before, after = masks[thin], masks[intact]
        cells = np.bincount(4 * y + 2 * before + after, minlength=8)
        evidence["paired"][key] = cells.tolist()
        paired.append(
            dict(
                site=site,
                pair=key,
                ap_delta=runs[intact]["ap"] - runs[thin]["ap"],
                auc_delta=runs[intact]["auc"] - runs[thin]["auc"],
                gained_hits=int((y & ~before & after).sum()),
                lost_hits=int((y & before & ~after).sum()),
                gained_unmatched=int((~y & ~before & after).sum()),
                lost_unmatched=int((~y & before & ~after).sum()),
            )
        )
    summary = {}
    for variant in ("auth", "joint"):
        group = [r for r in paired if r["pair"].startswith(variant + "-")]
        changes = [r["ap_delta"] for r in group]
        arms = {}
        for arm in ("thin", "intact"):
            subset = [runs[arm + "-" + r["pair"]] for r in group]
            arms[arm] = {
                field: mean(r[field] for r in subset)
                for field in (
                    "ap",
                    "auc",
                    "recall",
                    "f1",
                    "unmatched_rate",
                    "alerts",
                    "hits",
                    "unmatched",
                    "misses",
                )
            }
        summary[variant] = dict(
            **arms,
            delta_ap=mean(changes),
            min_delta=min(changes),
            max_delta=max(changes),
            higher=sum(d > 0 for d in changes),
            lower=sum(d < 0 for d in changes),
            equal=sum(d == 0 for d in changes),
        )
    return list(runs.values()), paired, evidence, summary


def run(directory, source, out, *, dry=False):
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    design = plan()
    vocab, frozen, archived, archive = prior()
    if dry:
        models = {"thin-" + k: v for k, v in frozen.items()}
    else:
        check(not out.exists(), "Choose a fresh destination")
        models, hashes, rules = census(source, vocab, frozen)
    proof = dict(protocol=PLAN, mode="original-fit parity only", sites={})
    runs, paired, ledger, summary = [], [], {}, {}
    for site, streams, y, raw in targets(directory, design):
        parts = [score_clock(f, warm, vocab, models) for f, warm in streams]
        scores = {k: np.concatenate([part[k] for part in parts]) for k in models}
        proof["sites"][site] = parity(site, raw, y, scores, archived, archive)
        print(site, len(y), int(y.sum()), "original parity passed", flush=True)
        if dry:
            for key, original in proof["sites"][site].items():
                name = "thin-" + key
                rule = dict(threshold=archived[key]["threshold"], inclusive=True)
                row, data, _ = evaluate(site, name, y, scores[name], rule)
                expected = verify.metrics(site, name, data, len(y), int(y.sum()), rule, original)
                verify.compare(row, expected, "original metrics")
        else:
            detail, contrasts, ledger[site], summary[site] = evaluate_site(
                site, y, scores, rules, frozen
            )
            runs.extend(detail)
            paired.extend(contrasts)
        del parts, scores
    check(list(proof["sites"]) == list(design["sites"]), "Target list")
    if dry:
        if out.exists():
            check(proof == json.loads(out.read_bytes()), "Dry replay disagrees with prior proof")
        else:
            full.dump(out, proof)
        return
    verify.parity()
    check(
        proof == json.loads((HERE / "parity.json").read_bytes()), "Original score digest mismatch"
    )
    out.mkdir(parents=True)
    full.table(out / "runs.csv", runs)
    full.table(out / "paired.csv", paired)
    full.dump(out / "summary.json", summary)
    packed = json.dumps(ledger, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    (out / "ledger.json.gz").write_bytes(gzip.compress(packed, mtime=0))
    files = ["runs.csv", "paired.csv", "summary.json", "ledger.json.gz"]
    full.dump(
        out / "receipt.json",
        dict(
            protocol=PLAN,
            parity=net.sha(HERE / "parity.json"),
            continuous=net.sha(source / "digests.json"),
            weights=hashes,
            rules=rules,
            python=platform.python_version(),
            numpy=np.__version__,
            polars=pl.__version__,
            torch=str(torch.__version__),
            outputs={file: net.sha(out / file) for file in files},
        ),
    )
    verify.verify(out, source)
    print("Verified 36 transfer runs and 18 paired comparisons.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--continuous", type=Path, default=DEFAULT_CENSUS)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--parity", action="store_true")
    args = parser.parse_args()
    target = args.out or HERE / ("parity.json" if args.parity else "results")
    run(args.cache, args.continuous, target, dry=args.parity)
