"""Export the tagged age-crossing inputs and frozen auth-only models using stdlib."""

import argparse
import ast
import base64
import gzip
import hashlib
import io
import json
import struct
from pathlib import Path
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
PINS = {
    "atlas_joint/joint.json": "3f915a0fb50db762536dc51b6d3f6034f4b7231d478841f611241c0b65ba25d1",
    "atlas_joint/results/receipt.json": (
        "6ca8fc9747879c310fe77b095b654a13db372b3950776b5819738329068c5b29"
    ),
    "atlas_retention/mechanism/inputs.json.gz": (
        "419d68d8069402b67b41215b613b2944e259863f51d728174f7ffc86db689c95"
    ),
}


def check(ok, name):
    if not ok:
        raise ValueError(f"Browser input mismatch in {name}")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def array(data):
    check(data[:8] == b"\x93NUMPY\x01\x00", "array format")
    end = 10 + int.from_bytes(data[8:10], "little")
    meta = ast.literal_eval(data[10:end].decode("ascii"))
    check(meta["descr"] == "<f4" and not meta["fortran_order"], "float32")
    shape = meta["shape"]
    values = [v for (v,) in struct.iter_unpack("<f", data[end:])]
    if len(shape) == 1:
        check(len(values) == shape[0], "bias dimension")
        return values
    rows, width = shape
    check(len(values) == rows * width, "matrix dimensions")
    return [values[i : i + width] for i in range(0, len(values), width)]


def build():
    sources = []
    for name, expected in PINS.items():
        data = (HERE.parent / name).read_bytes()
        check(sha(data) == expected, name)
        sources.append(json.loads(gzip.decompress(data) if name.endswith(".gz") else data))
    joint, manifest, inputs = sources
    check(all(joint[k] == manifest[k] for k in ("auth", "logon")), "vocabulary")

    def fields(event):
        values = []
        for field in ("auth", "logon"):
            word = event[field].strip().casefold()
            values.append(1 + joint[field].index(word) if word in joint[field] else 0)
        return [*values, int(not event["success"]), int(event["source"] == event["destination"])]

    cases = sorted((c for c in joint["cases"] if c["tagged"]), key=lambda c: int(c["id"]))
    check(len(cases) == len({c["id"] for c in cases}) == len(inputs["targets"]) == 50, "tag count")
    targets = []
    identities = {}
    for case, query in zip(cases, inputs["targets"], strict=True):
        current = joint["events"][case["id"]]
        check(fields(current) == query["current"], "current record")
        row = query["target"] + 200650
        check(identities.setdefault(row, case["id"]) == case["id"], "tag mapping")
        for side, entries in enumerate(case["history"]):
            check(len(entries) == 4, "history size")
            for record, slot in zip(entries, query["full"][side], strict=True):
                prior = joint["events"][record["id"]]
                age = current["time"] - prior["time"]
                check(
                    age > 0 and slot[1:] == [record["role"], age, *fields(prior)], "history mapping"
                )
                check(
                    identities.setdefault(slot[0], record["id"]) == record["id"], "prior identity"
                )
        targets.append(dict(id=case["id"], **query))
    check(len(set(identities.values())) == len(identities), "one-to-one event mapping")

    models = {}
    for seed in ("42", "43", "44"):
        original = manifest["models"]["auth-" + seed]
        data = base64.b64decode(inputs["weights"][seed], validate=True)
        check(sha(data) == original["sha256"], "auth-only fit")
        check(original["rule"]["threshold_semantics"] == "inclusive", "cutoff")
        with ZipFile(io.BytesIO(data)) as archive:
            weights = {k.removesuffix(".npy"): array(archive.read(k)) for k in archive.namelist()}
        models[seed] = dict(weights=weights, threshold=original["rule"]["threshold"], sha=sha(data))
    return dict(targets=targets, models=models, checksums=PINS)


def encoded():
    return json.dumps(build(), separators=(",", ":"), allow_nan=False).encode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE / "mechanism/browser.json")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    blob = encoded()
    if args.check:
        check(args.out.read_bytes() == blob, "browser export")
    else:
        args.out.write_bytes(blob)
    print(f"Checked 50 target IDs, 400 original messages and 3 models. Browser SHA-256 {sha(blob)}")
