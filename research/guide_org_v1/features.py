"""First observed alert and label-free, strictly prior incident-entity messages."""

from __future__ import annotations

import hashlib
from collections import deque
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
import pandas as pd
import polars as pl

KEY = ["OrgId", "IncidentId"]
OBS = [
    *KEY,
    "AlertId",
    "Timestamp",
    "Category",
    "EntityType",
    "DeviceId",
    "AccountSid",
    "DetectorId",
]
LABEL = [*KEY, "IncidentGrade"]
REL = (("DeviceId", ["machine", "device"]), ("AccountSid", ["user", "account"]))
EMPTY = ["", "na", "n/a", "nan", "null", "none", "unknown", "-"]


@lru_cache(maxsize=10000)
def split_for(org: str) -> str:
    digest = hashlib.sha256(("GUIDE:v1:" + org).encode("utf-8")).digest()
    bucket = int.from_bytes(digest[:8], "big") % 100
    return "train" if bucket < 70 else "validation" if bucket < 85 else "test"


@lru_cache(maxsize=30000)
def feature_index(value: str, width: int) -> int:
    return int.from_bytes(hashlib.blake2s(value.encode(), digest_size=4).digest(), "big") % width


@dataclass
class Observations:
    x: np.ndarray
    h: np.ndarray
    mask: np.ndarray
    meta: pd.DataFrame
    audit: dict


def clean(cols):
    return [pl.col(c).fill_null("").str.strip_chars().alias(c) for c in cols]


def build(data: pl.DataFrame) -> Observations:
    if set(data.columns) != set(OBS):
        raise ValueError("build accepts exactly the nine observation fields, never labels")
    data = data.with_columns(clean(OBS)).with_columns(
        pl.col("Timestamp")
        .str.to_datetime(format="%+", time_zone="UTC", strict=False)
        .dt.epoch("s")
        .alias("sec"),
        pl.col("EntityType").str.to_lowercase().alias("type"),
    )
    orgs = data["OrgId"].unique().to_list()
    train = data.filter(pl.col("OrgId").is_in([o for o in orgs if o and split_for(o) == "train"]))
    sentinels = {}
    for field, kinds in REL:
        others = train.filter(~pl.col("type").is_in(kinds))
        freq = (
            others.filter(~pl.col(field).str.to_lowercase().is_in(EMPTY))
            .group_by(field)
            .len()
            .sort(["len", field], descending=[True, False])
            .head(1)
        )
        sentinels[field] = (
            freq[field][0] if len(freq) and 2 * freq["len"][0] >= len(others) else None
        )
    valid = data.filter(
        pl.col("sec").is_not_null()
        & pl.all_horizontal([pl.col(c) != "" for c in [*KEY, "AlertId"]])
    )
    if not len(valid):
        raise ValueError("no valid incident observations in source")
    first = valid.join(valid.group_by(KEY).agg(pl.col("sec").min()), on=[*KEY, "sec"], how="semi")
    first = first.join(
        first.group_by(KEY).agg(pl.col("AlertId").min()), on=[*KEY, "AlertId"], how="semi"
    )

    def links(field, kinds):
        usable = pl.col("type").is_in(kinds) & ~pl.col(field).str.to_lowercase().is_in(EMPTY)
        if sentinels[field] is not None:
            usable = usable & (pl.col(field) != sentinels[field])
        return pl.col(field).filter(usable).unique().sort()

    agg = (
        first.group_by(KEY)
        .agg(
            pl.col("sec").first(),
            pl.len().alias("n"),
            *(
                pl.col(c).filter(pl.col(c) != "").unique().sort()
                for c in ("Category", "DetectorId", "EntityType")
            ),
            *(links(*relation) for relation in REL),
        )
        .sort(["OrgId", "sec", "IncidentId"])
    )
    cells = list(agg.select("DeviceId", "AccountSid").iter_rows())
    x = np.zeros((len(agg), 116), dtype=np.float32)
    lateral = np.zeros(len(agg), bool)
    for i, (n, cats, dets, types) in enumerate(
        agg.select("n", "Category", "DetectorId", "EntityType").iter_rows()
    ):
        for offset, width, values in ((0, 24, cats), (24, 64, dets), (88, 24, types)):
            for v in values:
                x[i, offset + feature_index(v, width)] = 1.0
        x[i, 112:] = np.log1p((n, len(types), len(cells[i][0]), len(cells[i][1])))
        lateral[i] = any("".join(v.lower().split()) == "lateralmovement" for v in cats)
    org = agg["OrgId"].to_numpy()
    times = agg["sec"].to_numpy()
    h = np.zeros((len(x), 2, x.shape[1]), dtype=np.float32)
    mask = np.zeros((len(x), 2), dtype=bool)
    start = 0
    previous_org = None
    while start < len(x):
        site = org[start]
        now = int(times[start])
        if site != previous_org:
            history = ({}, {})
            previous_org = site
        end = start + 1
        while end < len(x) and org[end] == site and times[end] == now:
            end += 1
        for i in range(start, end):
            for rel, ids in enumerate(cells[i]):
                prior = {
                    j
                    for token in ids
                    for j in history[rel].get(token, ())
                    if now - int(times[j]) <= 86400
                }
                if prior:
                    mask[i, rel] = True
                    if len(prior) == 1:
                        h[i, rel] = x[next(iter(prior))]
                    else:
                        idx = np.array(sorted(prior), dtype=np.intp)
                        weights = np.exp((times[idx] - now) / 21600.0)
                        h[i, rel] = (weights / weights.sum()) @ x[idx]
        for i in range(start, end):
            for rel, ids in enumerate(cells[i]):
                for token in ids:
                    if token not in history[rel]:
                        history[rel][token] = deque(maxlen=4)
                    history[rel][token].append(i)
        start = end
    meta = pd.DataFrame(
        dict(
            org=org,
            incident=agg["IncidentId"].to_list(),
            decision_time=times,
            split=[split_for(o) for o in org],
            lateral=lateral,
        )
    )
    return Observations(
        x,
        h,
        mask,
        meta,
        dict(
            source_rows=len(data),
            valid_observation_rows=len(valid),
            selected_alert_bucket_evidence_rows=len(first),
            observed_incidents=len(meta),
            training_nonapplicable_identifiers=sentinels,
        ),
    )


def targets(data: pl.DataFrame, meta: pd.DataFrame) -> np.ndarray:
    if set(data.columns) != set(LABEL):
        raise ValueError("targets accepts only keys and grade")
    grouped = (
        data.with_columns(clean(LABEL))
        .filter(pl.col("IncidentGrade") != "")
        .group_by(KEY)
        .agg(pl.col("IncidentGrade").n_unique().alias("k"), pl.col("IncidentGrade").first())
    )
    key = pl.DataFrame(
        {"OrgId": meta.org.tolist(), "IncidentId": meta.incident.tolist()},
        schema={"OrgId": pl.String, "IncidentId": pl.String},
    )
    return (
        key.with_row_index("i")
        .join(grouped, on=KEY, how="left")
        .sort("i")
        .select(
            pl.when((pl.col("k") == 1) & (pl.col("IncidentGrade") == "TruePositive"))
            .then(1)
            .when(
                (pl.col("k") == 1)
                & pl.col("IncidentGrade").is_in(["FalsePositive", "BenignPositive"])
            )
            .then(0)
            .otherwise(-1)
            .cast(pl.Int8)
        )
        .to_series()
        .to_numpy()
    )
