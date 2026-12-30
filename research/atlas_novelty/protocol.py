"""Immutable fixture, covariate masks and row identities. Standard library only."""

import csv
import hashlib
import io
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
PINS = {
    "v1": ("authchain", "60a71ed526c4fafc9f4b1690375ee52301151a2643094a7e777e60fab77e6c08"),
    "v2": ("authchain-v2", "17f6c6355a931d1433556d12bc667c11959c1e8e384a147f9a8e9c24cf1a8825"),
}
FOLDS = ("Kerberos", "NTLM", "Negotiate")
ARMS = ("full", "withheld", "volume")
SEEDS = (42, 43, 44)
MODELS = ("TGN", "XGBoost")
TRAIN, TEST, END = (hour * 3600 for hour in (32, 41, 48))
BUDGET = 50_000


def check(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def jobs():
    for arm in ARMS:
        for fold in ("all",) if arm == "full" else FOLDS:
            for seed in SEEDS:
                for fixture in PINS:
                    yield fixture, arm, fold, seed


@dataclass(frozen=True)
class Row:
    i: int
    time: int
    src: str
    dst: str
    auth: str
    logon: str
    success: bool
    label: int
    family: str
    path: str
    step: int

    @property
    def covariates(self):
        return self.i, self.time, self.auth, self.logon

    def target(self, fold):
        return self.auth == fold and self.logon == "Network"


def read(fixture, raw):
    check(sha(raw) == PINS[fixture][1], "Fixture hash mismatch")
    data = list(csv.DictReader(io.StringIO(raw.decode("utf-8"), newline="")))
    keys = [(int(r["timestamp"]), r["event_id"]) for r in data]
    check(keys == sorted(keys) and len({k[1] for k in keys}) == len(data), "Invalid event order")
    check(0 <= keys[0][0] < keys[-1][0] < END, "Invalid horizon")
    return tuple(
        Row(
            i,
            int(r["timestamp"]),
            r["source_host"],
            r["destination_host"],
            r["authentication_type"],
            r["logon_type"],
            bool(int(r["success"])),
            int(r["is_malicious"]),
            r["technique"],
            r["path_id"],
            int(r["path_order"] or 0),
        )
        for i, r in enumerate(data)
    )


def removals(fixture, arm, fold, development):
    """Only ordered IDs, hours and category values enter either deletion mask."""
    check(arm in ARMS and (fold == "all" if arm == "full" else fold in FOLDS), "Invalid arm")
    if arm == "full":
        return set()
    network, paired = defaultdict(list), defaultdict(list)
    for i, time, auth, logon in development:
        check(time < TEST, "Test row passed to mask")
        if logon == "Network":
            network[time // 3600].append(i)
            if auth == fold:
                paired[time // 3600].append(i)
    if arm == "withheld":
        return {i for ids in paired.values() for i in ids}

    def priority(i):
        return sha(f"atlas-volume-v1:{fixture}:{i}".encode())

    removed = set()
    for hour, ids in paired.items():
        removed.update(sorted(network[hour], key=priority)[: len(ids)])
    return removed


def partitions(rows, fixture, arm, fold):
    dropped = removals(fixture, arm, fold, (r.covariates for r in rows if r.time < TEST))
    train = tuple(r for r in rows if r.time < TRAIN and r.i not in dropped)
    valid = tuple(r for r in rows if TRAIN <= r.time < TEST and r.i not in dropped)
    test = tuple(r for r in rows if r.time >= TEST)
    for part in (train, valid):
        if fold != "all":
            check(any(r.target(fold) for r in part) == (arm != "withheld"), "Pair support")
    for name in ("auth", "logon"):
        check(
            {getattr(r, name) for r in rows} == {getattr(r, name) for r in train}, "Lost category"
        )
    return train, valid, test


def id_hash(ids):
    return sha("".join(f"{i}\n" for i in ids).encode())
