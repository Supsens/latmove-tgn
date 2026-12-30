"""Check the compact PicoDomain audit offline, with the Python standard library."""

import csv
import hashlib
import json
from datetime import datetime
from itertools import product
from pathlib import Path

HERE = Path(__file__).resolve().parent
LEDGER_SHA256 = "7e5c803bff673196d97a6b94743271f205cf93801c85ddf7f3e477626e6a6932"
REPORT = (
    ("19-20", "15:07:24", "15:07:47"),
    ("36-37", "17:11:20", "17:11:42"),
    ("39-40", "17:18:29", "17:18:45"),
)
WIDTHS = (0, 15, 30, 60, 120)
ROUTE = "ABCD"


def check(ok, field):
    if not ok:
        raise ValueError(f"PicoDomain mismatch in {field}")


def verify():
    raw = (HERE / "ledger.csv").read_bytes()
    check(hashlib.sha256(raw).hexdigest() == LEDGER_SHA256, "ledger digest")
    summary = json.loads((HERE / "summary.json").read_bytes())
    check(summary["dataset"] == "PicoDomain" and summary["date_utc"] == "2019-07-20", "scope")
    check(summary["primary_padding_s"] == 60, "primary padding")
    check(
        summary["streams"]
        == {"ntlm": {"rows": 1678, "hosts": 6}, "tcp": {"rows": 3517, "hosts": 7}},
        "capture inventory",
    )
    windows = summary["windows"]
    previous = None
    for i, (w, (cells, t0, t1)) in enumerate(zip(windows, REPORT, strict=True)):
        start, end = (datetime.strptime(t, "%H:%M:%S") for t in (t0, t1))
        check(previous is None or (start - previous).total_seconds() > 2 * max(WIDTHS), "overlap")
        previous = end
        check(
            w["hop"] == i + 1 and (w["source"], w["destination"]) == tuple(ROUTE[i : i + 2]),
            "reference pair",
        )
        check(
            (w["report_rows"], w["action_utc"], w["callback_utc"]) == (cells, t0, t1),
            "operator times",
        )
        check(w["duration_s"] == (end - start).total_seconds(), "callback gap")

    rows = list(csv.DictReader(raw.decode().splitlines()))
    ids = set()
    for r in rows:
        key = r["sensor"], r["connection"]
        check(key not in ids, "duplicate row")
        ids.add(key)
        start = int(r["start_offset_us"])
        if r["sensor"] == "ntlm":
            check(not r["duration_us"], "NTLM duration")
            second = start // 1_000_000
        else:
            check(r["sensor"] == "tcp" and int(r["duration_us"]) >= 0, "TCP duration")
            second = (start + int(r["duration_us"]) + 999_999) // 1_000_000
        check(second == int(r["offset_s"]), "clock rounding")
        w = windows[int(r["window"]) - 1]
        r["padding"] = max(-second, second - w["duration_s"], 0)
        check(r["padding"] <= max(WIDTHS), "outside ledger horizon")
        r["pair"] = r["source"] + r["destination"]

    for width, run in zip(WIDTHS, summary["sensitivity"], strict=True):
        check(run["padding_s"] == width, "sensitivity width")
        for sensor in ("ntlm", "tcp"):
            pools = [
                [
                    r
                    for r in rows
                    if r["sensor"] == sensor
                    and int(r["window"]) == w["hop"]
                    and r["padding"] <= width
                ]
                for w in windows
            ]
            matched = [
                [r for r in pool if r["pair"] == ROUTE[i : i + 2]] for i, pool in enumerate(pools)
            ]
            if width == 60:
                for w, hits in zip(windows, matched, strict=True):
                    check(
                        w[sensor + "_offsets_s"] == sorted(int(r["offset_s"]) for r in hits),
                        "primary matching times",
                    )

            # Enumerate the full Cartesian product, independently of the builder's count formula.
            routes = []
            for a, b, c in product(*pools):
                if a["destination"] == b["source"] and b["destination"] == c["source"]:
                    path = a["source"] + b["source"] + c["pair"]
                    if len(set(path)) == 4:
                        routes.append(path)
            expected = dict(
                matches=list(map(len, matched)),
                all_rows=list(map(len, pools)),
                covered_hops=sum(map(bool, matched)),
                compatible_triples=routes.count(ROUTE),
                continuous_triples=len(routes),
            )
            check(expected == run[sensor], f"{sensor} at {width} s")
    print(f"Verified {len(rows)} PicoDomain rows, three intervals and five widths per stream.")


if __name__ == "__main__":
    verify()
