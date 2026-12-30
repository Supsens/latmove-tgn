"""Independent arithmetic from saved evidence. No PyTorch, NumPy or checkpoint loader."""

import argparse
import base64
import csv
import gzip
import hashlib
import io
import json
import math
import random
import struct
from pathlib import Path

HERE = Path(__file__).resolve().parent
LEDGER = HERE.parent / "atlas_novelty/results/ledger.json.gz"
PIN = "7f5ac916c9678ed4693ce4e357f4bd9dc7686165940848a472b73c1bf276333d"
KEY = "edge_encoder.projection.0.weight"
SINGLE = struct.Struct("<f")


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def f32(value):
    return SINGLE.unpack(SINGLE.pack(value))[0]


def floats(encoded, count):
    return struct.unpack(f"<{count}f", base64.b64decode(encoded, validate=True))


def draws(seed):
    """Seed the stdlib MT19937 directly from the 32-bit initialization recurrence."""
    state = [seed]
    for i in range(1, 624):
        last = state[-1]
        state.append((1812433253 * (last ^ (last >> 30)) + i) & 0xFFFFFFFF)
    rng = random.Random(0)
    rng.setstate((3, (*state, 624), None))
    while True:
        yield (rng.getrandbits(32) & 0xFFFFFF) / 2**24


def layers():
    for key, width, height in (
        ("edge_encoder.projection.0", 11, 32),
        ("edge_encoder.projection.2", 32, 32),
        ("time_encoder.linear", 1, 32),
        ("predictor.0", 160, 32),
        ("predictor.2", 32, 1),
        ("message_projection.0", 128, 32),
    ):
        yield key + ".weight", width, width * height
        yield key + ".bias", width, height
    for kind, count in (("weight", 96 * 32), ("bias", 96)):
        for suffix in ("ih", "hh"):
            yield f"memory_updater.{kind}_{suffix}", 32, count


def initial(seed):
    stream = draws(seed)
    split, once = {}, {}
    for k, w, n in layers():
        b = f32(1 / math.sqrt(w))
        uniforms = [next(stream) for _ in range(n)]
        split[k] = tuple(f32(f32(u * 2 * b) - b) for u in uniforms)
        # Centering first represents the exact affine result before binary32 rounding.
        once[k] = tuple(f32((u - 0.5) * (2 * b)) for u in uniforms)
    return dict(split=split, once=once)


def fingerprint(params):
    digest = hashlib.sha256()
    for k, x in sorted(params.items()):
        digest.update(k.encode())
        digest.update(struct.pack(f"<{len(x)}f", *x))
    return digest.hexdigest()


def difference(x, y):
    d = [abs(a - b) for a, b in zip(x, y, strict=True)]
    check(all(math.isfinite(v) for v in d), "Nonfinite values")
    return sum(v != 0 for v in d), max(d)


def cutoff(values, rule):
    n = len(values)
    check(n == rule["validation_event_count"] and all(0 <= s <= 1 for s in values), "Scores")
    target = n * 50_000 // 1_000_000
    t = sorted(values, reverse=True)[target - 1]
    inclusive = sum(v >= t for v in values) <= target
    flags = [v > t or (inclusive and v == t) for v in values]
    check(
        rule["threshold"] == t
        and rule["threshold_semantics"] == ("inclusive" if inclusive else "strict"),
        "Threshold",
    )
    check(
        sum(flags) == rule["achieved_alert_count"] and target == rule["target_alert_count"], "Rule"
    )
    return flags


def fixture_check(ledger, version, reference):
    rows = list(csv.DictReader(io.StringIO(ledger["csv"][version])))
    ids = []
    for start, end in ((0, 115200), (115200, 147600)):
        retained = [(i, r) for i, r in enumerate(rows) if start <= int(r["timestamp"]) < end]
        check(all(r["source_host"] != r["destination_host"] for _, r in retained), "Self-loop")
        ids.append(sha("".join(f"{i}\n" for i, _ in retained).encode()))
    check(
        reference["ids"] == ids and reference["mean"][8] == 0 and reference["std"][8] == 1,
        "Unexpected feature scaling or order",
    )


def table(rows):
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue().encode()


def report(evidence):
    source = LEDGER.read_bytes()
    check(PIN == sha(source) == evidence["source"], "Novelty ledger changed")
    check(sha((HERE / "probe.py").read_bytes()) == evidence["code"], "Probe changed")
    ledger = json.loads(gzip.decompress(source))
    target = {(r["fixture"], r["seed"]): r for r in ledger["stability"]["archive"]}
    fresh = {
        (v, s): r["TGN"] for r in ledger["fits"] for v, arm, _, s in [r["key"]] if arm == "full"
    }
    check(len(evidence["frozen"]) == len(target) == 6, "Six archive comparisons required")
    seeded = {s: initial(s) for s in (42, 43, 44)}
    rows = []
    for item, k in zip(evidence["frozen"], target, strict=True):
        v, s = k
        check((item["fixture"], item["seed"]) == k, "Case order")
        archived = target[k]
        original = fresh[k]
        fixture_check(ledger, v, archived)
        files = archived["files"]
        check(
            len(files) == 4 and {x["checkpoint"] for x in files.values()} == {item["checkpoint"]},
            "Archived checkpoint digest",
        )
        weights = {key: floats(item["parameters"][key], n) for key, _, n in layers()}
        check(fingerprint(weights) == archived["weights"] != original["weights_sha256"], "Weights")
        init = seeded[s]
        for method, params in init.items():
            check(fingerprint(params) == item["initial"][method], "Rounding simulation")
        check(item["initial"]["native"] == item["initial"]["split"], "Native initializer changed")
        column = weights[KEY][8::11]
        split_count, worst = difference(column, init["split"][KEY][8::11])
        once_count, _ = difference(column, init["once"][KEY][8::11])
        check(len(column) == 32 and split_count > 0 and once_count == 0, "Unexpected column")
        changed_initial = sum(
            difference(x, init["split"][key])[0] for key, x in init["once"].items()
        )
        check(sum(len(x) for x in weights.values()) == 17153, "Parameter count")
        saved, rebuilt = (floats(item[j], 165 * 32) for j in ("saved", "rebuilt"))
        changed, largest = difference(saved, rebuilt)
        hosts = sum(saved[i : i + 32] != rebuilt[i : i + 32] for i in range(0, len(saved), 32))
        scores = floats(item["scores"], len(original["validation"]))
        flags = cutoff(scores, item["cut"])
        a = archived["rule"]["threshold"]
        b = item["cut"]["threshold"]
        rows.append(
            dict(
                fixture=v,
                seed=s,
                split_different_of_32=split_count,
                once_different_of_32=once_count,
                max_column_error=worst,
                changed_initial_of_17153=changed_initial,
                memory_different_of_5280=changed,
                hosts_different_of_165=hosts,
                max_memory_error=largest,
                saved_threshold=a,
                rebuilt_threshold=b,
                absolute_shift=abs(a - b),
                saved_rule=archived["rule"]["threshold_semantics"],
                rebuilt_rule=item["cut"]["threshold_semantics"],
                saved_alerts=archived["rule"]["achieved_alert_count"],
                rebuilt_alerts=sum(flags),
            )
        )
    controls = []
    expected = [("v1", "native", i, 1) for i in (1, 2, 3)] + [
        ("v1", "once", 1, 10),
        ("v2", "native", 1, 1),
        ("v2", "once", 1, 1),
    ]
    by_fixture = {}
    for item, case in zip(evidence["fits"], expected, strict=True):
        v, r, t, n = case
        check(
            (item["fixture"], item["rounding"], item["threads"], item["epochs"]) == case
            and item["seed"] == 42
            and len(item["losses"]) == n,
            "Wrong CPU control",
        )
        model = seeded[42]["once" if r == "once" else "split"]
        check(item["initial"] == fingerprint(model), "Wrong starting weights")
        check(floats(item["column"], 32) == model[KEY][8::11], "Column updated")
        old, new = target[v, 42], fresh[v, 42]
        loss = item["losses"][0]
        if r == "native":
            check(loss == new["losses"][0], "Fresh epoch mismatch")
            check(by_fixture.setdefault(v, item["weights"]) == item["weights"], "Thread effect")
        orig, alt, overlap = None, None, None
        if n == 10:
            check(item["weights"] not in {old["weights"], new["weights_sha256"]}, "Full recovery")
            scores = floats(item["scores"], len(new["validation"]))
            orig = cutoff(new["validation"], new["rule"])
            alt = cutoff(scores, item["cut"])
            overlap = sum(a and b for a, b in zip(orig, alt, strict=True))
        controls.append(
            dict(
                fixture=v,
                seed=42,
                threads=t,
                epochs=n,
                rounding=r,
                first_loss=loss,
                archive_first_loss=old["losses"][0],
                abs_difference=abs(loss - old["losses"][0]),
                weights=item["weights"],
                native_cutoff=new["rule"]["threshold"] if n == 10 else None,
                once_cutoff=item["cut"]["threshold"] if n == 10 else None,
                native_alerts=None if orig is None else sum(orig),
                once_alerts=None if alt is None else sum(alt),
                common_alerts=overlap,
            )
        )
    return {"summary.csv": table(rows), "controls.csv": table(controls)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, help="Rebuild tables from a fresh probe")
    parser.add_argument("--out", type=Path, help="Write a new result directory")
    args = parser.parse_args()
    root = HERE / "results"
    blob = (args.evidence or root / "evidence.json.gz").read_bytes()
    files = {"evidence.json.gz": blob, **report(json.loads(gzip.decompress(blob)))}
    files["SHA256SUMS"] = "".join(f"{sha(v)}  {k}\n" for k, v in files.items()).encode()
    if args.out:
        args.out.mkdir(parents=True, exist_ok=False)
        for k, v in files.items():
            (args.out / k).write_bytes(v)
    else:
        for k, v in files.items():
            check((root / k).read_bytes() == v, f"Saved {k} differs")
    print(
        "Verified 6 archived parameter hashes, 3 seeded initializers, "
        "6 memory comparisons and 6 CPU controls."
    )


if __name__ == "__main__":
    main()
