"""Post hoc paired age-channel crossings, separate from the locked deletion study."""

import argparse
import base64
import gzip
import json
import sys
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from research.atlas_retention import replay as r  # noqa: E402

net, np, torch = r.net, r.np, r.torch
SCOPES = ("both", "source", "destination")
PRIMARY = HERE / "results"


def oracle(events, vocab, encodings, dropped, targets):
    """For each tagged query, independently encode its retained incident prefix."""
    src, dst = (events[name].to_list() for name in net.FIELDS[1:3])
    history = {host: [] for i in targets for host in (src[i], dst[i])}
    for row, (a, b) in enumerate(zip(src, dst, strict=True)):
        if a in history:
            history[a].append(row)
        if b in history and a != b:
            history[b].append(row)
    for i in targets:
        incidence = sorted(set(history[src[i]]).union(history[dst[i]]))
        prior = [p for p in incidence if encodings[0].time[p] < encodings[0].time[i]]
        for omit, enc in enumerate(encodings):
            keep = np.array([p for p in prior if not omit or not dropped[p]] + [i], int)
            direct = net.encode(events[keep], vocab)
            rows = direct.index[-1]
            actual = np.where(rows >= 0, keep[rows], -1)
            r.check(np.array_equal(actual, enc.index[i]), "Direct filtered history")
            r.check(np.array_equal(direct.role[-1], enc.role[i]), "Direct filtered roles")


def evidence(targets, full, omit, vocab):
    def current(i):
        x = full.current[i]
        split = len(vocab.auth) + 1
        return [
            int(x[:split].argmax()),
            int(x[split : vocab.width - 2].argmax()),
            int(x[vocab.width - 2]),
            int(x[vocab.width - 1]),
        ]

    def sides(enc, i):
        result = []
        for side in (0, 1):
            records = []
            for slot, row in enumerate(enc.index[i, side]):
                if row >= 0:
                    records.append(
                        [
                            int(row),
                            int(enc.role[i, side, slot]),
                            int(enc.time[i] - enc.time[row]),
                            *current(row),
                        ]
                    )
            result.append(records)
        return result

    return [
        dict(target=int(i - r.START), current=current(i), full=sides(full, i), omit=sides(omit, i))
        for i in targets
    ]


def swap_ages(base, donor, scope):
    x, messages, valid = base
    other_x, donor_messages, present = donor
    r.check(torch.equal(x, other_x), "Current fields changed")
    use = valid & present
    if scope != "both":
        use[:, 1 if scope == "source" else 0, :] = False
    modified = messages.clone()
    modified[..., -1] = torch.where(use, donor_messages[..., -1], messages[..., -1])
    r.check(torch.equal(modified[..., :-1], messages[..., :-1]), "Non-age swap")
    return x, modified, valid


def allocations(a, b, c, d):
    age = ((b - a) + (d - c)) / 2
    other = ((c - a) + (d - b)) / 2
    interaction = d - c - b + a
    r.check(abs((d - a) - (age + other)) < 1e-10, "Incomplete allocation")
    return age, other, interaction


@torch.inference_mode()
def crossings(targets, full, omit, models, originals, patches):
    """Preserve the original 512-row inference batch shapes and tag positions."""
    relative = targets - r.START
    rank = {int(t): number for number, t in enumerate(relative, 1)}
    rows = []
    for batch in np.unique(relative // 512):
        start = int(batch) * 512
        ids = np.arange(r.START + start, min(r.START + start + 512, r.TOTAL))
        a, b = net.tensors(full, ids), net.tensors(omit, ids)
        selected = [int(i - r.START) for i in ids if int(i - r.START) in rank]
        for scope in SCOPES:
            combinations = (a, swap_ages(a, b, scope), swap_ages(b, a, scope), b)
            for seed, model in models.items():
                logits = [model(*tensors) for tensors in combinations]
                scores = [torch.sigmoid(v) for v in logits]
                for i in selected:
                    row = dict(seed=seed, scope=scope, tag=rank[i])
                    for unit, outputs in (("score", scores), ("logit", logits)):
                        vals = [float(array[i - start]) for array in outputs]
                        for key, value in zip(
                            (
                                "full",
                                "age_only",
                                "other_only",
                                "omit",
                                "age",
                                "other",
                                "interaction",
                            ),
                            [*vals, *allocations(*vals)],
                            strict=True,
                        ):
                            row[f"{unit}_{key}"] = value
                    r.check(row["score_full"] == originals[seed][i], "Original endpoint drift")
                    expected = patches[seed].get(i, originals[seed][i])
                    r.check(row["score_omit"] == expected, "Omitted endpoint drift")
                    rows.append(row)
    return sorted(rows, key=lambda row: (row["seed"], row["scope"], row["tag"]))


def summarize(rows, thresholds):
    summaries = []
    for seed in thresholds:
        for scope in SCOPES:
            group = [row for row in rows if row["seed"] == seed and row["scope"] == scope]
            r.check([row["tag"] for row in group] == list(range(1, 51)), "Tag inventory")
            summary = dict(seed=seed, scope=scope)
            for key in ("full", "age_only", "other_only", "omit"):
                summary[f"hits_{key}"] = sum(
                    row[f"score_{key}"] >= thresholds[seed] for row in group
                )
            for unit in ("score", "logit"):
                for name in (
                    "full",
                    "age_only",
                    "other_only",
                    "omit",
                    "age",
                    "other",
                    "interaction",
                ):
                    key = f"{unit}_{name}"
                    summary[key] = mean(row[key] for row in group)
                summary[unit + "_delta"] = summary[unit + "_omit"] - summary[unit + "_full"]
            summaries.append(summary)
    return summaries


def run(out):
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    primary = json.loads((PRIMARY / "receipt.json").read_bytes())
    r.check(primary["design"] == r.LOCK, "Primary protocol")
    path = PRIMARY / "ledger.json.gz"
    r.check(net.sha(path) == primary["outputs"][path.name], "Primary ledger")
    source = json.loads(gzip.decompress(path.read_bytes()))
    plan, frame, vocab, models, thresholds, originals, _ = r.read_inputs()
    patches = {seed: dict(source["patches"][f"test_only/0/{seed}"]) for seed in plan["seeds"]}
    del source
    events = frame.select(net.FIELDS)
    mask = frame["label"].to_numpy().astype(bool)
    mask[: r.START] = False
    targets = np.flatnonzero(mask)
    r.check(len(targets) == 50, "Tagged queue")
    full = net.encode(events, vocab)
    full.current = np.column_stack((full.current, np.zeros((r.TOTAL, 4), np.float32)))
    candidates = r.candidate_lists(events, full, vocab, mask, r.START)
    omit, _ = r.rebuild(full, candidates, mask, r.START)
    oracle(events, vocab, (full, omit), mask, targets)
    records = evidence(targets, full, omit, vocab)
    rows = crossings(targets, full, omit, models, originals, patches)
    summaries = summarize(rows, thresholds)
    proof = dict(
        targets=records,
        weights={
            seed: base64.b64encode((r.FROZEN / f"auth-{seed}.npz").read_bytes()).decode("ascii")
            for seed in models
        },
    )
    out.mkdir(parents=True, exist_ok=True)
    r.write_table(out / "contrasts.csv", rows)
    r.write_table(out / "summary.csv", summaries)
    raw = json.dumps(proof, sort_keys=True, separators=(",", ":")).encode()
    (out / "inputs.json.gz").write_bytes(gzip.compress(raw, mtime=0))
    r.dump(
        out / "receipt.json",
        dict(
            scope="Exploratory, after the primary scores were inspected. Tagged targets only.",
            primary_ledger=primary["outputs"]["ledger.json.gz"],
            outputs={
                name: net.sha(out / name)
                for name in ("inputs.json.gz", "contrasts.csv", "summary.csv")
            },
        ),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE / "mechanism")
    run(parser.parse_args().out)
