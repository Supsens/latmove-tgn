"""Package fit records or independently verify the released ledger using Python 3.11+."""

import argparse
import csv
import gzip
import io
import json
from pathlib import Path

from protocol import HERE, PINS, SEEDS, check, jobs, sha
from tables import analyze

NAMES = ("summary", "seeds", "rules", "support", "paired", "exposure", "stability")
LEDGER = "ledger.json.gz"


def encode(value):
    return json.dumps(value, separators=(",", ":"), allow_nan=False).encode()


def csv_bytes(rows):
    buf = io.StringIO(newline="")
    writer = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    for row in rows:
        # Stable across small floating-point summation differences on portable Python.
        writer.writerow(
            {k: format(x, ".12g") if isinstance(x, float) else x for k, x in row.items()}
        )
    return buf.getvalue().encode()


def stability(ledger):
    history = ledger["stability"]
    fits = {tuple(fit["key"]): fit for fit in ledger["fits"]}
    repeat = history["repeat"]
    check(repeat["key"] == ["v1", "full", "all", 42], "Unexpected repeatability cell")
    fit = fits[tuple(repeat["key"])]
    restored = dict(
        key=fit["key"],
        source=PINS["v1"][1],
        code=ledger["code"],
        design=fit["design"],
        XGBoost=fit["XGBoost"],
        TGN=fit["TGN"],
    )
    check(sha(encode(restored)) == repeat["sha256"], "Repeatability digest mismatch")
    results = []
    check(
        [(a["fixture"], a["seed"]) for a in history["archive"]]
        == [(v, s) for v in PINS for s in SEEDS],
        "Archive coverage",
    )
    for source in history["archive"]:
        v, seed = source["fixture"], source["seed"]
        fit = fits[v, "full", "all", seed]
        design, fresh = fit["design"], fit["TGN"]
        check(
            source["ids"] == design["id_sha256"][:2]
            and source["mean"] == design["mean"]
            and source["std"] == design["std"],
            "Archived development input mismatch",
        )
        check(set(source["files"]) == {"DCOM", "WMI", "PassTheHash", "SSH"}, "Archive family set")
        for name, files in source["files"].items():
            check(files["run"].startswith(f"tgn-s{seed}-hold{name}-b50000-"), "Archive reference")
            for field in ("manifest", "checkpoint"):
                check(len(bytes.fromhex(files[field])) == 32, "Missing source digest")
        results.append(
            dict(
                fixture=v,
                seed=seed,
                archived_families=len(source["files"]),
                same_weights=int(source["weights"] == fresh["weights_sha256"]),
                archive_threshold=source["rule"]["threshold"],
                fresh_threshold=fresh["rule"]["threshold"],
                first_epoch_abs_difference=abs(source["losses"][0] - fresh["losses"][0]),
                final_epoch_abs_difference=abs(source["losses"][-1] - fresh["losses"][-1]),
                cpu_repeat_match=1 if fit["key"] == repeat["key"] else None,
            )
        )
    return results


def reports(ledger):
    tables = analyze(ledger)
    tables["stability"] = stability(ledger)
    return {name + ".csv": csv_bytes(tables[name]) for name in NAMES}


def package(fits, out):
    inputs = {
        v: (HERE.parents[1] / "data/scenarios" / slug / "authchain.csv").read_bytes().decode()
        for v, (slug, _) in PINS.items()
    }
    ledger = dict(csv=inputs, fits=[], stability=json.loads((fits / "stability.json").read_bytes()))
    for key in jobs():
        path = fits / ("-".join(map(str, key)) + ".json.gz")
        fit = json.loads(gzip.decompress(path.read_bytes()))
        check(tuple(fit["key"]) == key and fit.pop("source") == PINS[key[0]][1], "Misfiled fit")
        env = fit.pop("code")
        check(ledger.setdefault("code", env) == env, "Training code or environment changed")
        ledger["fits"].append(fit)
    data = {LEDGER: gzip.compress(encode(ledger), mtime=0), **reports(ledger)}
    out.mkdir(parents=True, exist_ok=False)
    for name, payload in data.items():
        (out / name).write_bytes(payload)
    (out / "SHA256SUMS").write_bytes("".join(f"{sha(b)}  {k}\n" for k, b in data.items()).encode())


def verify(out):
    payloads = {name: (out / name).read_bytes() for name in [LEDGER, *(n + ".csv" for n in NAMES)]}
    expected = "".join(f"{sha(b)}  {k}\n" for k, b in payloads.items())
    check(expected == (out / "SHA256SUMS").read_text(encoding="utf-8"), "Damaged output files")
    ledger = json.loads(gzip.decompress(payloads[LEDGER]))
    for key in ("train.py", "protocol.py", "DESIGN.md"):
        check(
            sha((HERE / key).read_bytes())
            == ledger["code"]["sha256"]["research/atlas_novelty/" + key],
            "Training implementation or design changed",
        )
    for name, rebuilt in reports(ledger).items():
        check(payloads[name] == rebuilt, f"Recomputed table differs: {name}")
    print(
        "Verified two fixture hashes, 14 input histories, 84 decision rules and mixed replays, "
        "path sequences, six archive comparisons, a repeat-fit digest and seven CSV tables."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fits", type=Path, help="Bundle new fit and stability files")
    parser.add_argument("--out", type=Path, default=HERE / "results", help="Report directory")
    args = parser.parse_args()
    if args.fits:
        package(args.fits, args.out)
    verify(args.out)
