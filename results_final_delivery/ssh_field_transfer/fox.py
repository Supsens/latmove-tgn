"""Fixed AIT-LDS v2.1 fox testbed SSH/line-label diagnostic, aggregate output only."""

import argparse
import datetime as dt
import hashlib
import json
import zipfile
from collections import Counter
from pathlib import Path

import httpx
import numpy as np
import polars as pl
from sklearn.metrics import average_precision_score

from results_final_delivery.ssh_field_transfer.site import RemoteZip, member_kind, parse
from scripts.frozen_shadow_models import ranks, score_frame

URL = "https://zenodo.org/api/records/19483937/files/fox_no-pcaps.zip/content"
START, END = (int(dt.datetime(2022, 1, day, tzinfo=dt.UTC).timestamp()) for day in (15, 20))


def match(raw, truth):
    lines = raw.splitlines()
    ids = set()
    for entry in truth.splitlines():
        obj = json.loads(entry)
        n = obj["line"]
        if (
            type(n) is not int
            or not 1 <= n <= len(lines)
            or n in ids
            or not isinstance(obj["labels"], list)
            or not obj["labels"]
        ):
            raise ValueError("unrecognized or misindexed line labels")
        ids.add(n)
    events = []
    counts = {"all_lines": len(lines), "labeled_all_lines": len(ids), "eligible": 0}
    for n, entry in enumerate(lines, 1):
        result = parse(entry.decode("utf-8", errors="replace"), year=2022)
        if result and START <= result[0] < END:
            events.append((*result, n in ids))
            counts["eligible"] += 1
    return events, counts


def probe():
    with httpx.Client(timeout=25) as client:
        remote = RemoteZip("x", client)
        remote.length, remote.url = 688586900, URL
        with zipfile.ZipFile(remote) as archive:
            names = {i.filename: i for i in archive.infolist() if member_kind(i.filename) == "auth"}
            eligible = sorted(
                n
                for n in names
                if n.startswith("gather/") and "labels/" + n.removeprefix("gather/") in names
            )
            events, member_hashes = [], []
            counts = Counter()
            for name in eligible:
                lab = "labels/" + name.removeprefix("gather/")
                if (
                    name.endswith(".gz")
                    or max(names[p].file_size for p in (name, lab)) > 2 * 1024**2
                ):
                    raise ValueError("unsupported or oversized annotated file")
                raw, truth = (archive.read(p) for p in (name, lab))
                rows, stats = match(raw, truth)
                events.extend(rows)
                counts.update(stats)
                member_hashes.append(
                    {
                        k: hashlib.sha256(v).hexdigest()
                        for k, v in (
                            ("name_sha256", name.encode()),
                            ("log_sha256", raw),
                            ("label_sha256", truth),
                        )
                    }
                )
    events.sort(key=lambda e: e[0])
    flags_count, metrics = {}, None
    targets = np.array([e[-1] for e in events], dtype=bool)
    if events:
        aliases = {}
        frame = pl.DataFrame(
            [
                (
                    t,
                    str(aliases.setdefault(s, len(aliases))),
                    str(aliases.setdefault(d, len(aliases))),
                    "SSH",
                    "Network",
                    ok,
                )
                for t, s, d, ok, _ in events
            ],
            schema=[
                "timestamp",
                "source_host",
                "destination_host",
                "authentication_type",
                "logon_type",
                "success",
            ],
            orient="row",
        )
        scores, flags = score_frame(frame)
        flags_count = {k: int(f.sum()) for k, f in flags.items()}
        if 0 < targets.sum() < len(events):
            aps = {k: float(average_precision_score(targets, v)) for k, v in scores.items()}
            order = ranks(aps)
            metrics = {
                k: {
                    "average_precision": aps[k],
                    "rank": order[k],
                    "tp": int((f & targets).sum()),
                    "fp": int((f & ~targets).sum()),
                    "fn": int((~f & targets).sum()),
                    "tn": int((~f & ~targets).sum()),
                }
                for k, f in flags.items()
            }
    return {
        "dataset": "AIT-LDS v2.1 fox; instrumented testbed, simulated activity",
        "source": "https://zenodo.org/records/19483937",
        "zip_bytes": remote.length,
        "range_bytes": remote.bytes_read,
        "auth_log_files": sum(k.startswith("gather/") for k in names),
        "paired_auth_log_files": len(eligible),
        "counts": dict(counts),
        "scored": len(events),
        "positives": int(targets.sum()),
        "member_hashes": member_hashes,
        "threshold_flags": flags_count,
        "classification_metrics": metrics,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    out = parser.parse_args().output
    if out.exists() or not out.parent.is_dir():
        parser.error("use a fresh file in an existing directory")
    result = probe()
    with out.open("x", encoding="utf-8") as target:
        json.dump(result, target, indent=2)
        target.write("\n")
    print("fox:", result["scored"], "SSH events,", result["positives"], "publisher positives")
