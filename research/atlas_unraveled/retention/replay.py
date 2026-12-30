"""Extend the earlier ten-file write schedules to the three additional clocks."""

import argparse
import gzip
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
# Load the transfer module first to set CPU limits before importing the neural libraries.
from research.atlas_unraveled import score as transfer  # noqa: E402, I001
from research.atlas_external_history import replay as h  # noqa: E402

SITE = "unraveled"
PLAN = "28947127756c4b063f98030b055f4c3bf1dd5c48485a4ec5ec912c58284cec01"
np, pl, check, sha = h.np, h.pl, h.check, h.net.sha


def schedules(i, draw, tags):
    if i < len(h.CLOCKS[SITE]):
        yield from h.selectors(SITE, i, draw, tags)
        return
    # A clock with zero tags uses the same all-position permutation for every arm.
    n = len(tags)
    check(not tags.any(), "Additional clock unexpectedly has tags")
    blind = h.permutation(n, f"atlas-external-history/{SITE}/{i}/{draw}/all")
    for rate in h.RATES:
        mask = h.sample(n, blind, h.quota(n, rate))
        yield rate, dict.fromkeys(h.ARMS, mask)


def prefix(rows, columns):
    strings = sorted([[str(r[k]) for k in columns.split()] for r in rows])
    return h.digest(json.dumps(strings, separators=(",", ":")).encode())


def replay(directory, out):
    h.torch.set_num_threads(2)
    h.torch.use_deterministic_algorithms(True)
    check(sha(HERE / "design.json") == PLAN, "Protocol")
    plan = json.loads((HERE / "design.json").read_bytes())
    check(sha(h.__file__) == plan["history_replay"], "Original sampler")
    check(
        list(h.RATES) == plan["rates"]
        and list(h.SEEDS) == plan["seeds"]
        and list(h.DRAWS) == plan["draws"],
        "Original arms",
    )
    saved = transfer.HERE / "results"
    check(sha(saved / "receipt.json") == plan["transfer_receipt"], "Full-scope receipt")
    source = json.loads((saved / "receipt.json").read_bytes())
    for file, digest in source["outputs"].items():
        check(sha(saved / file) == digest, "Full-scope evidence")
    _, _, items = transfer.norm.load(directory)
    design = transfer.norm.plan()
    vocab, trained, rules, inputs = transfer.inputs(design)
    check(inputs == source["inputs"], "Frozen inputs")
    direct = transfer.classify(items, vocab, trained, rules)
    # Confirm every cohort, scope, label and six-score tuple including multiplicities.
    expected = transfer.results(direct, design, rules)[0]
    check(pl.DataFrame(expected).equals(pl.read_csv(saved / "scores.csv.gz")), "Full scores")
    models = {s: trained[f"auth-{s}"] for s in h.SEEDS}
    cuts = {s: rules[f"auth-{s}"]["threshold"] for s in h.SEEDS}
    frames = [pl.DataFrame(items[name]) for name in plan["order"]]
    targets = [f["label"].to_numpy().astype(bool) for f in frames]
    check(
        [len(f) for f in frames] == plan["events"]
        and [int(t.sum()) for t in targets] == plan["tags"],
        "Host populations",
    )
    streams = [(f.select(h.net.FIELDS), 0) for f in frames]
    clocks = [h.Clock(f, 0, vocab) for f, _ in streams]
    y = np.concatenate(targets)
    baseline = [h.predict(models, c.full, c.ids) for c in clocks]
    full, disabled = (h.join([b[j] for b in baseline]) for j in (0, 1))
    for s in h.SEEDS:
        reference = np.concatenate(
            [
                direct.filter(pl.col("cohort") == name)[f"auth-{s}"].to_numpy()
                for name in plan["order"]
            ]
        )
        check(np.array_equal(full[s], reference), "Full-history baseline")
    ledger = {"labels": h.pack(y), "runs": {}}
    rows = []
    schedule = []

    def save(arm, rate, draw, predictions, control):
        for s in h.SEEDS:
            current = predictions[s]
            row, data = h.record(y, current, full[s], cuts[s])
            row["disabled_sha256"] = h.digest(control[s].astype("<f4").tobytes())
            row["prefix_sha256"] = h.digest(current[:1992].astype("<f4").tobytes())
            ledger["runs"][f"{s}/{arm}/{rate}/{draw}"] = data
            rows.append(dict(site=SITE, seed=s, arm=arm, rate=rate, draw=draw, **row))

    save("full", 100, 0, full, disabled)
    save("disabled", 0, 0, disabled, disabled)
    for draw in h.DRAWS:
        masks = [dict(schedules(i, draw, t)) for i, t in enumerate(targets)]
        for rate in h.RATES:
            for arm in h.ARMS:
                scores, off = [], []
                for i, (clock, tags) in enumerate(zip(clocks, targets, strict=True)):
                    mask = masks[i][rate][arm]
                    schedule.append(
                        dict(
                            site=SITE,
                            clock=i,
                            arm=arm,
                            rate=rate,
                            draw=draw,
                            warm=0,
                            targets=len(tags),
                            tags=int(tags.sum()),
                            writes=int(mask.sum()),
                            tag_writes=int((mask & tags).sum()),
                            mask_sha256=h.digest(np.packbits(mask).tobytes()),
                        )
                    )
                    current, control = h.predict(models, clock.encode(mask), clock.ids)
                    for s in h.SEEDS:
                        check(np.array_equal(control[s], baseline[i][1][s]), "Disabled control")
                    scores.append(current)
                    off.append(control)
                save(arm, rate, draw, h.join(scores), h.join(off))
    check(
        prefix(rows, "seed arm rate draw prefix_sha256") == plan["prior_score_prefixes"],
        "Earlier scores",
    )
    check(
        prefix((r for r in schedule if r["clock"] < 9), "clock arm rate draw mask_sha256")
        == plan["prior_schedule_prefixes"],
        "Earlier sampler",
    )
    out.mkdir(exist_ok=True, parents=True)
    summary = h.summarize(rows)
    h.write_csv(out / "runs.csv", rows)
    h.write_csv(out / "schedule.csv", schedule)
    h.write_json(out / "summary.json", summary)
    h.write_csv(out / "patterns.csv", h.current_patterns(SITE, streams, y, disabled))
    raw = json.dumps(ledger, sort_keys=True, separators=(",", ":")).encode()
    (out / "ledger.json.gz").write_bytes(gzip.compress(raw, mtime=0))
    files = ["runs.csv", "schedule.csv", "summary.json", "patterns.csv", "ledger.json.gz"]
    h.write_json(
        out / "receipt.json",
        dict(
            protocol=PLAN,
            thresholds=cuts,
            outputs={k: sha(out / k) for k in files},
        ),
    )
    for r in summary:
        print(r["arm"], r["rate"], r["ap"], r["alerts"], r["hits"], r.get("aboveMatched"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=HERE / "results")
    args = parser.parse_args()
    replay(args.directory, args.out)
