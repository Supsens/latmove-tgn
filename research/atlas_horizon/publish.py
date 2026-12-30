"""Export only the audited full-horizon aggregates, anonymous counts and tag coordinates."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path

if __package__:
    from . import verify
else:
    import verify

HERE = Path(__file__).resolve().parent
PUBLIC_FIELDS = (
    "protocol",
    "pilot",
    "sha256",
    "redteam_sha256",
    "rows",
    "raw_rows",
    "raw_bytes",
    "first_tick",
    "last_tick",
    "last_raw_tick",
    "hosts",
    "names_sha256",
    "frequencies_sha256",
    "vocab_complete",
    "reference_checked",
    "days",
    "counts",
    "remote",
    "windows",
    "coverage",
    "annotations",
    "tags",
    "unambiguous_ids",
    "ambiguous_ids",
    "unmapped_keys",
)


def save(path, value):
    if path.suffix == ".gz":
        raw = gzip.compress(
            json.dumps(value, sort_keys=True, separators=(",", ":")).encode(), mtime=0
        )
    else:
        raw = (json.dumps(value, sort_keys=True, indent=2) + "\n").encode()
    with path.open("xb") as f:
        f.write(raw)


def project(private):
    codes = [private["auth"], private["logon"]]
    for values in codes:
        verify.check(
            values == sorted(set(values)) and all(s == s.strip().lower() for s in values),
            "canonical category order",
        )
    return {
        **{k: private[k] for k in PUBLIC_FIELDS},
        "auth_count": len(codes[0]),
        "logon_count": len(codes[1]),
        "codes_sha256": hashlib.sha256(
            json.dumps(codes, separators=(",", ":")).encode()
        ).hexdigest(),
    }


def publish(scratch, out):
    verify.check(not out.exists(), "fresh evidence directory required")
    sha = verify.sha
    source = scratch / "inventory.json"
    verify.check(
        verify.read(scratch / "commit.json")["inventory_sha256"] == sha(source), "private inventory"
    )
    private = verify.read(source)
    verify.check(private["pilot"] == 0 and private["vocab_complete"], "pilot cannot be published")
    verify.check(private["protocol"] == sha(HERE / "design.json") == verify.PLAN, "design")
    verify.check(private["names_sha256"] == sha(scratch / "names.json"), "host dictionary")
    histogram = scratch / "frequencies.json.gz"
    verify.check(private["frequencies_sha256"] == sha(histogram), "counts digest")
    info = project(private)
    pieces = private["pieces"]
    verify.tag_inventory(info, verify.read(HERE / "design.json"))
    verify.timeline(info, pieces, verify.read(histogram))
    for p in pieces:
        file = scratch / p["file"]
        verify.check(file.stat().st_size == p["bytes"] and sha(file) == p["sha256"], p["file"])
    out.mkdir(parents=True)
    save(out / "inventory.json", info)
    save(out / "pieces.json.gz", pieces)
    with (out / histogram.name).open("xb") as f:
        f.write(histogram.read_bytes())
    save(
        out / "receipt.json",
        dict(
            protocol=verify.PLAN,
            extractor=private["extractor_sha256"],
            publisher=sha(HERE / "publish.py"),
            private_inventory=sha(source),
            outputs={
                name: sha(out / name)
                for name in ("inventory.json", "pieces.json.gz", "frequencies.json.gz")
            },
        ),
    )
    verify.verify(out)
    print(
        "Verified full-horizon evidence",
        info["rows"],
        "LogOn events and",
        sum(info["remote"]),
        "nonself.",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scratch", type=Path)
    parser.add_argument("--out", type=Path, default=HERE / "results")
    args = parser.parse_args()
    publish(args.scratch, args.out)
