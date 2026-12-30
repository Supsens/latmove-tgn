"""Check complete-horizon counts, boundaries, source coverage and annotation topology offline."""

import argparse
import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLAN = "26eaf7caba5b5efa02bb3d0829c620b27c5fa52938abd3219434bd68562f131e"
WINDOWS = {
    "fit": (0, 115200),
    "calibration": (115200, 147600),
    "early": (147600, 2592000),
    "tail": (2592000, 2**32),
}
COUNTS = ("rows", "remote", "failures", "auth_oov", "logon_oov")
DAY = 86400


def check(ok, name):
    if not ok:
        raise ValueError("Horizon evidence mismatch in " + name)


def valid_digest(value):
    return (
        isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)
    )


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path):
    raw = path.read_bytes()
    return json.loads(gzip.decompress(raw) if path.suffix == ".gz" else raw)


def tag_topology(tags):
    # Relabel endpoint codes in the order of first appearance among tags only.
    names = {}
    rows = []
    for row in tags:
        s = names.setdefault(row["src"], len(names))
        d = names.setdefault(row["dst"], len(names))
        rows.append([row["id"], row["tick"], s, d])
    return hashlib.sha256(json.dumps(rows, separators=(",", ":")).encode()).hexdigest()


def tag_inventory(info, design):
    tags = info["tags"]
    check(
        all(
            set(r) == {"id", "tick", "src", "dst"} and all(type(v) is int for v in r.values())
            for r in tags
        ),
        "annotation schema",
    )
    ids = [r["id"] for r in tags]
    ambiguous = info["ambiguous_ids"]
    check(ids == sorted(set(ids)) == info["unambiguous_ids"] and len(ids) == 700, "tag ordinals")
    check(
        len(ambiguous) == len(set(ambiguous)) == 2 and not set(ambiguous).intersection(ids),
        "ambiguous ordinals",
    )
    check(all(0 <= i < 215755807 for i in ids + ambiguous), "tag horizon")
    check([r["tick"] for r in tags] == sorted(r["tick"] for r in tags), "tag chronology")
    check(
        all(
            147600 <= r["tick"] < 2592000
            and r["src"] != r["dst"]
            and all(0 <= r[k] < info["hosts"] for k in ("src", "dst"))
            for r in tags
        ),
        "tag direction or window",
    )
    check(
        len({r["src"] for r in tags}) == 4 and len({r["dst"] for r in tags}) == 295, "tag endpoints"
    )
    check(
        tag_topology(tags) == design["tag_topology"], "reference ordinals, timestamps and topology"
    )
    check(info["unmapped_keys"] == 14 and info["reference_checked"] == 450700, "reference overlap")
    check(info["annotations"] == design["known_tags"], "annotation inventory")
    check(info["annotations"]["keys"] == len(ids) + 1 + info["unmapped_keys"], "key conservation")


def totals(parts, tags, lo, hi):
    result = {k: sum(row[k] for row in parts) for k in COUNTS}
    result.update(
        first_id=parts[0]["first_id"] if parts else None,
        first_tick=parts[0]["first_tick"] if parts else None,
        last_tick=parts[-1]["last_tick"] if parts else None,
        tags=sum(lo <= r["tick"] < hi for r in tags),
    )
    return result


def coverage(info, hist):
    check(set(info["coverage"]) == set(hist) == set(WINDOWS), "source windows")
    for w in WINDOWS:
        counts = info["windows"][w]
        observed = info["coverage"][w]
        check(set(observed) == {"sources", "remote_sources", "tag_sources"}, "coverage fields")
        frequencies = Counter()
        for n, r, h in hist[w]:
            check(
                all(type(k) is int for k in (n, r, h)) and 0 <= r <= n and n > 0 and h > 0,
                "histogram",
            )
            check((n, r) not in frequencies, "duplicate frequency")
            frequencies[n, r] = h
        check(
            sum(n * h for n, r, h in hist[w]) == counts["rows"]
            and sum(r * h for n, r, h in hist[w]) == counts["remote"]
            and sum(frequencies.values()) == observed["sources"] <= info["hosts"]
            and sum(h for n, r, h in hist[w] if r) == observed["remote_sources"],
            "source counts",
        )
        sources = sorted({r["src"] for r in info["tags"]})
        check([s["src"] for s in observed["tag_sources"]] == sources, "source coverage codes")
        for source in observed["tag_sources"]:
            check(set(source) == {"src", "rows", "remote"}, "source details")
            n, r = source["rows"], source["remote"]
            check(0 <= r <= n, "source event counts")
            if n:
                frequencies[n, r] -= 1
                check(frequencies[n, r] >= 0, "tag source multiplicity")
            if w == "early":
                check(r >= sum(t["src"] == source["src"] for t in info["tags"]), "source tags")


def timeline(info, pieces, hist):
    cursor = 0
    previous = -1
    labels = iter(info["tags"])
    current = next(labels, None)
    for i, row in enumerate(pieces):
        check(
            set(row)
            == {
                "first_id",
                "first_tick",
                "last_tick",
                "day",
                "window",
                "file",
                "bytes",
                "sha256",
                *COUNTS,
            },
            "file schema",
        )
        check(
            row["file"] == f"events-{i:05d}.parquet"
            and row["bytes"] > 0
            and valid_digest(row["sha256"]),
            "piece identity",
        )
        check(
            all(type(row[k]) is int and 0 <= row[k] <= row["rows"] for k in COUNTS), "piece counts"
        )
        n, a, b = row["rows"], row["first_tick"], row["last_tick"]
        check(n > 0 and row["first_id"] == cursor and previous <= a <= b, "piece order")
        check(row["day"] == a // DAY == b // DAY, "piece day")
        lo, hi = WINDOWS[row["window"]]
        check(lo <= a <= b < hi, "piece boundary")
        present = 0
        while current is not None and current["id"] < cursor + n:
            check(current["id"] >= cursor and a <= current["tick"] <= b, "tag placement")
            present += 1
            current = next(labels, None)
        check(present <= row["remote"], "remote tags")
        cursor += n
        previous = b
    check(
        current is None and cursor == info["rows"] and previous == info["last_tick"], "horizon size"
    )
    check(
        pieces[0]["first_tick"] == info["first_tick"] and info["last_raw_tick"] >= previous,
        "physical boundaries",
    )
    check(
        info["rows"] <= info["raw_rows"] <= info["raw_bytes"] and 0 < info["hosts"] <= 65536,
        "source size",
    )
    days = info["days"]
    check(
        len(days) == 1 + previous // DAY
        and len(info["counts"]) == len(info["remote"]) == len(days),
        "last day included",
    )
    for d, observed in enumerate(days):
        cuts = [p for p in pieces if p["day"] == d]
        row = totals(cuts, info["tags"], d * DAY, (d + 1) * DAY)
        check(observed == dict(day=d, **row), "day totals")
        check(info["counts"][d] == row["rows"] and info["remote"][d] == row["remote"], "day series")
    check(set(info["windows"]) == set(WINDOWS), "window names")
    for w, (a, b) in WINDOWS.items():
        cuts = [p for p in pieces if p["window"] == w]
        check(info["windows"][w] == totals(cuts, info["tags"], a, b), "split totals")
    check(
        not info["windows"]["fit"]["auth_oov"] and not info["windows"]["fit"]["logon_oov"],
        "training vocabulary",
    )
    coverage(info, hist)


def verify(folder=HERE / "results"):
    receipt = read(folder / "receipt.json")
    check(
        all(valid_digest(receipt[k]) for k in ("extractor", "publisher", "private_inventory")),
        "private evidence digests",
    )
    check(sha(HERE / "design.json") == PLAN == receipt["protocol"], "design")
    spec = read(HERE / "design.json")
    check(
        set(receipt["outputs"]) == {"inventory.json", "pieces.json.gz", "frequencies.json.gz"},
        "evidence files",
    )
    for file, digest in receipt["outputs"].items():
        check(sha(folder / file) == digest, file)
    info = read(folder / "inventory.json")
    check(info["pilot"] == 0 and info["vocab_complete"] is True, "pilot status")
    check(
        info["protocol"] == PLAN
        and info["sha256"] == spec["auth"]
        and info["redteam_sha256"] == spec["redteam"],
        "source hashes",
    )
    check(1 <= info["auth_count"] < 256 and 1 <= info["logon_count"] < 256, "category codes")
    check(
        all(valid_digest(info[k]) for k in ("codes_sha256", "names_sha256", "frequencies_sha256")),
        "private dictionary digests",
    )
    check(
        info["frequencies_sha256"] == receipt["outputs"]["frequencies.json.gz"], "source histogram"
    )
    counts = info["counts"]
    check(
        [sum(counts[i:j]) for i, j in [(0, 14), (14, 21), (21, 30)]] == spec["known_30_day_counts"],
        "30-day population",
    )
    check(info["last_tick"] >= 57 * DAY and info["windows"]["tail"]["rows"] > 0, "tail missing")
    tag_inventory(info, spec)
    timeline(info, read(folder / "pieces.json.gz"), read(folder / "frequencies.json.gz"))
    return info


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=HERE / "results")
    info = verify(parser.parse_args().folder)
    print(
        "Verified",
        len(info["days"]),
        "zero-based day bins,",
        info["rows"],
        "LogOn rows,",
        sum(info["remote"]),
        "nonself and 700 exact tags.",
    )
