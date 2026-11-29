"""Materialize first-alert descriptions; cross-check against the frozen GUIDE feature builder."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import numpy as np
import polars as pl

from research.guide_org_v1 import features as old
from research.guide_org_v1.run import CACHE, ROOT, fresh, sha

WORK = ROOT / ".build" / "guide-kev-v1"
BASELINE = ROOT / "results_final_delivery" / "guide_org_v1"
SOURCE = CACHE / "input.parquet"
SOURCE_HASH = "4b984289651506682d97748bb0269857729e38a620efc47ee05b32863fcf0314"


def make(data):
    if set(data.columns) != set(old.OBS):
        raise ValueError("Only the original nine non-grade observation columns are accepted")
    reference = old.build(data)
    sent = reference.audit["training_nonapplicable_identifiers"]
    raw = (
        data.with_columns(old.clean(old.OBS))
        .with_columns(
            pl.col("Timestamp")
            .str.to_datetime(format="%+", time_zone="UTC", strict=False)
            .dt.epoch("s")
            .alias("sec"),
            pl.col("EntityType").str.to_lowercase().alias("type"),
        )
        .filter(
            pl.col("sec").is_not_null()
            & pl.all_horizontal(pl.col(c) != "" for c in [*old.KEY, "AlertId"])
        )
    )
    first = raw.join(
        raw.group_by(old.KEY).agg(pl.col("sec").min()), on=[*old.KEY, "sec"], how="semi"
    )
    first = first.join(
        first.group_by(old.KEY).agg(pl.col("AlertId").min()), on=[*old.KEY, "AlertId"], how="semi"
    )
    counts = []
    for field, kinds in old.REL:
        valid = pl.col("type").is_in(kinds) & ~pl.col(field).str.to_lowercase().is_in(old.EMPTY)
        if sent[field] is not None:
            valid = valid & (pl.col(field) != sent[field])
        counts.append(pl.col(field).filter(valid).n_unique())
    grouped = (
        first.group_by(old.KEY)
        .agg(
            pl.col("sec").first(),
            pl.len().alias("n"),
            *(
                pl.col(c).filter(pl.col(c) != "").unique().sort()
                for c in ("Category", "DetectorId", "EntityType")
            ),
            *counts,
        )
        .sort(["OrgId", "sec", "IncidentId"])
    )
    m = pl.from_pandas(reference.meta)
    for a, b in (("org", "OrgId"), ("incident", "IncidentId"), ("decision_time", "sec")):
        if not m[a].equals(grouped[b], check_names=False):
            raise ValueError("first-alert incident keys/times differ from baseline")
    sigs = []
    lookup = {}
    texts = []
    records = []
    hashed = []
    for n, cats, dets, types, devices, accounts in grouped.select(
        "n", "Category", "DetectorId", "EntityType", "DeviceId", "AccountSid"
    ).iter_rows():
        key = (tuple(cats), tuple(dets), tuple(types), n, devices, accounts)
        if key not in lookup:
            if any(not re.fullmatch(r"[A-Za-z0-9]+", v) for v in [*cats, *types]) or any(
                not v.isascii() or not v.isdecimal() for v in dets
            ):
                raise ValueError("unexpected field character in fixed provider schema")
            text = (
                f"Alert category: {', '.join(cats) or 'none'}"
                f"\nDetector code: {', '.join(dets) or 'none'}"
                f"\nEvidence types: {', '.join(types) or 'none'}"
                f"\nEvidence rows: {n}\nDistinct types: {len(types)}"
                f"\nLinked devices: {devices}\nLinked accounts: {accounts}"
            )
            x = np.zeros(116, dtype=np.float32)
            numeric = {}
            for prefix, offset, width, vals in (
                ("category", 0, 24, cats),
                ("detector", 24, 64, dets),
                ("type", 88, 24, types),
            ):
                for v in vals:
                    x[offset + old.feature_index(v, width)] = 1.0
                    numeric[f"{prefix}:{v}"] = 1.0
            logs = np.log1p((n, len(types), devices, accounts))
            x[112:] = logs
            numeric.update(zip(("rows", "types", "devices", "accounts"), logs, strict=True))
            lookup[key] = len(texts)
            texts.append(text)
            records.append(numeric)
            hashed.append(x)
        sigs.append(lookup[key])
    sigs = np.asarray(sigs, dtype=np.int32)
    if len(set(texts)) != len(texts) or not np.array_equal(np.stack(hashed)[sigs], reference.x):
        raise ValueError("exact evidence/counts do not reproduce baseline hashes")
    return (
        m.with_columns(pl.Series("signature", sigs)),
        pl.DataFrame({"signature": np.arange(len(texts)), "state": texts}),
        records,
    )


def prepare(work):
    fresh(work)
    if sha(SOURCE) != SOURCE_HASH:
        raise ValueError("GUIDE input changed")
    meta, states, records = make(pl.read_parquet(SOURCE, columns=old.OBS))
    meta.write_parquet(work / "observations.parquet")
    states.write_parquet(work / "states.parquet")
    (work / "controls.json").write_text(
        json.dumps(records, separators=(",", ":")), encoding="utf-8"
    )
    receipt = {
        p: sha(work / p) for p in ("observations.parquet", "states.parquet", "controls.json")
    }
    receipt.update(input_sha256=SOURCE_HASH, unique_prompts=len(states), observations=len(meta))
    (work / "prepare.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print(
        f"Prepared {len(states):,} unique label-free descriptions for {len(meta):,} incidents.",
        flush=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, default=WORK)
    prepare(parser.parse_args().work.resolve())
