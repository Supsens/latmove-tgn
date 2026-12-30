"""Reconcile PicoDomain's pinned workbook and passive logs. No downloads or model."""

import argparse
import csv
import io
import json
import math
import sys
from datetime import UTC, datetime, timedelta
from itertools import product
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "scripts"))
import blind_pico_adapter as pico  # noqa: E402

WIDTHS = (0, 15, 30, 60, 120)
PRIMARY = 60
DAY = datetime(2019, 7, 20, tzinfo=UTC)


def report():
    """Read just the clock and workstation columns. Check the adapter transcription."""
    with ZipFile(pico.DATA / "redlog.xlsx") as book:
        strings = ElementTree.fromstring(book.read("xl/sharedStrings.xml"))

        def columns(sheet):
            root = ElementTree.fromstring(book.read(f"xl/worksheets/sheet{sheet}.xml"))
            cells = {}
            for cell in root.findall(".//{*}c"):
                name, value = cell.get("r"), cell.findtext("{*}v")
                if name[0] in "AB" and value is not None:
                    if cell.get("t") == "s":
                        value = "".join(strings[int(value)].itertext())
                    cells[name] = value.strip()
            return cells

        activity, machines = columns(1), columns(2)
    workstations = {
        v.casefold(): machines["B" + k[1:]]
        for k, v in machines.items()
        if k.startswith("A") and k != "A1"
    }
    if activity["A1"] != "Timestamp (UTC)":
        raise ValueError("Unexpected clock convention")
    hops = pico.references()[0]["hops"]
    for h in hops:
        first, last = map(int, h["red_activity_rows"].split("-"))
        for i, host, second in [
            (first, h["source_host"], h["start"] + PRIMARY),
            (last, h["destination_host"], h["end"] - PRIMARY),
        ]:
            serial = next(
                float(activity[f"A{j}"])
                for j in range(i, 1, -1)
                if f"A{j}" in activity and float(activity[f"A{j}"]) >= 1
            )
            date = datetime(1899, 12, 30, tzinfo=UTC) + timedelta(days=serial)
            actual = int(date.timestamp()) + round(float(activity[f"A{i}"]) * 86400)
            ip = workstations[activity[f"B{i}"].casefold()]
            if (date, actual, ip) != (DAY, second, host):
                raise ValueError(f"Workbook discrepancy at Red Activity row {i}")
        h["start"] += PRIMARY
        h["end"] -= PRIMARY
    return hops


def capture(sensor):
    for kind in ("ntlm", "kerberos") if sensor == "ntlm" else ("conn",):
        for raw in pico.raw(kind):
            e = pico.as_transport(raw) if sensor == "tcp" else pico.as_auth(kind, raw)
            if not e or not e["success"]:
                continue
            if kind == "kerberos":
                raise ValueError("Unexpected Kerberos success in frozen NTLM cohort")
            stamp = datetime.fromisoformat(raw["ts"].replace("Z", "+00:00"))
            start_us = int(stamp.timestamp()) * 1_000_000 + stamp.microsecond
            elapsed_us = round(raw["duration"] * 1_000_000) if sensor == "tcp" else ""
            yield (
                e["timestamp"],
                e["source_host"],
                e["destination_host"],
                raw["uid"],
                start_us,
                elapsed_us,
            )


def build():
    pico.check_inputs()
    streams = {s: sorted(capture(s)) for s in ("ntlm", "tcp")}
    hops = report()
    hosts = [h["source_host"] for h in hops] + [hops[-1]["destination_host"]]
    inventories = {s: {x for _, a, b, *_ in rows for x in (a, b)} for s, rows in streams.items()}
    hosts.extend(sorted(set.union(*inventories.values()) - set(hosts)))
    aliases = {host: chr(65 + i) for i, host in enumerate(hosts)}
    windows = [
        dict(
            hop=i,
            source=aliases[h["source_host"]],
            destination=aliases[h["destination_host"]],
            action_utc=h["action_utc"],
            callback_utc=h["callback_utc"],
            duration_s=h["end"] - h["start"],
            report_rows=h["red_activity_rows"],
        )
        for i, h in enumerate(hops, 1)
    ]
    summary = dict(
        dataset="PicoDomain",
        date_utc=DAY.date().isoformat(),
        primary_padding_s=PRIMARY,
        streams={s: dict(rows=len(v), hosts=len(inventories[s])) for s, v in streams.items()},
        windows=windows,
        sensitivity=[],
    )
    ledger, ids = io.StringIO(), {}
    writer = csv.writer(ledger, lineterminator="\n")
    writer.writerow(
        [
            "window",
            "sensor",
            "connection",
            "source",
            "destination",
            "start_offset_us",
            "duration_us",
            "offset_s",
        ]
    )
    for width in WIDTHS:
        result = {"padding_s": width}
        for sensor, stream in streams.items():
            selections, matches = [], []
            for w, h in zip(windows, hops, strict=True):
                pool = [r for r in stream if h["start"] - width <= r[0] <= h["end"] + width]
                selections.append(pool)
                offsets = [
                    r[0] - h["start"]
                    for r in pool
                    if r[1:3] == (h["source_host"], h["destination_host"])
                ]
                matches.append(len(offsets))
                if width == PRIMARY:
                    w[sensor + "_offsets_s"] = offsets
                if width == max(WIDTHS):
                    for t, src, dst, uid, start, duration in pool:
                        cid = ids.setdefault(uid, f"C{len(ids) + 1:02}")
                        writer.writerow(
                            [
                                w["hop"],
                                sensor,
                                cid,
                                aliases[src],
                                aliases[dst],
                                start - h["start"] * 1_000_000,
                                duration,
                                t - h["start"],
                            ]
                        )
            continuous = sum(
                a[2] == b[1] and b[2] == c[1] and len({a[1], b[1], c[1], c[2]}) == 4
                for a, b, c in product(*selections)
            )
            result[sensor] = dict(
                matches=matches,
                all_rows=list(map(len, selections)),
                covered_hops=sum(n > 0 for n in matches),
                compatible_triples=math.prod(matches),
                continuous_triples=continuous,
            )
        summary["sensitivity"].append(result)
    return {"ledger.csv": ledger.getvalue(), "summary.json": json.dumps(summary, indent=2) + "\n"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Replace the adjacent generated files")
    args = parser.parse_args()
    for name, content in build().items():
        path = HERE / name
        if args.write:
            path.write_bytes(content.encode())
        elif path.read_bytes() != content.encode():
            raise ValueError(f"Reconstruction differs from {path}")
        print(f"{'Wrote' if args.write else 'Reproduced'} {name}")
