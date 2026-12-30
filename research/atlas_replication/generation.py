"""Portable reimplementation of the fixed AuthChain simulation for input verification."""

import hashlib
import random
from itertools import pairwise
from typing import NamedTuple

ORIGINAL = {
    "v1": (2026, "60a71ed526c4fafc9f4b1690375ee52301151a2643094a7e777e60fab77e6c08"),
    "v2": (2027, "17f6c6355a931d1433556d12bc667c11959c1e8e384a147f9a8e9c24cf1a8825"),
}
LABELS = (
    "RDP",
    "SMB",
    "WinRM",
    "PsExec",
    "ScheduledTask",
    "ServiceInstall",
    "WMI",
    "DCOM",
    "PassTheHash",
    "SSH",
)
TYPES = (
    ("Kerberos", "Network"),
    ("NTLM", "Network"),
    ("Negotiate", "Service"),
    ("Kerberos", "Batch"),
    ("NTLM", "RemoteInteractive"),
    ("Negotiate", "Network"),
    ("Kerberos", "Interactive"),
)
WORKSTATIONS = [f"WS-{i:03d}" for i in range(1, 121)]
SERVERS = [f"SRV-{i:02d}" for i in range(1, 41)]
CENTRAL = SERVERS + [f"DC-{i:02d}" for i in range(1, 6)]
HOSTS = WORKSTATIONS + CENTRAL


class Row(NamedTuple):
    event_id: str
    scenario_id: str
    technique: str
    timestamp: int
    source_user: str
    source_host: str
    destination_host: str
    authentication_type: str
    logon_type: str
    success: int
    is_malicious: int
    path_id: str
    path_order: str


def hash_bytes(data):
    return hashlib.sha256(data).hexdigest()


def generate(version, seed):
    r = random.Random(seed)
    rows = []

    def add(scenario, t, name, u, v, kind, success, label="benign", path="", step=""):
        rows.append(
            Row(
                f"ac-{len(rows) + 1:07d}",
                scenario,
                label,
                t,
                name + "@corp.example",
                u,
                v,
                *kind,
                int(success),
                int(bool(path)),
                path,
                step,
            )
        )

    for group, label in enumerate(LABELS):
        kind = TYPES[(4, 1, 0, 1, 3, 2, 0, 0, 1, 5)[group]]
        for j in range(30):
            if group >= 6:
                t = r.randint(148600, 168800)
            elif j % 3 == 2:
                t = r.randint(115200, 143600)
            else:
                t = r.randint(1000, 111200)
            length = r.randint(2, 5)
            a, b = r.choice(WORKSTATIONS), r.choice(SERVERS)
            interior = r.sample([h for h in HOSTS if h != a and h != b], length - 1)
            user = f"admin{r.randint(1, 12):02d}"
            for k, (u, v) in enumerate(pairwise([a, *interior, b]), 1):
                t += r.randint(20, 240)
                add(
                    f"{label.lower()}-s{j:04d}",
                    t,
                    user,
                    u,
                    v,
                    kind,
                    k < length or r.random() < 0.8,
                    label,
                    f"{label.lower()}-p{j:04d}",
                    str(k),
                )
    n, chains = (4000, 333) if version == "v1" else (6000, 800)
    total = len(rows) + n
    for j in range(chains):
        t = r.randint(500, 168800)
        length = r.randint(2, 4)
        first = r.choice(WORKSTATIONS)
        sequence = [first, *r.sample([h for h in HOSTS if h != first], length - 1)]
        user = f"user{r.randint(1, 80):03d}"
        kind = r.choice(TYPES)
        for u, v in pairwise(sequence):
            t += r.randint(20, 300)
            add(f"benign-s{j:05d}", t, user, u, v, kind, True)
    for j in range(total - len(rows)):
        t = r.randint(500, 172300)
        u, v = r.choice(WORKSTATIONS), r.choice(CENTRAL)
        kind = r.choice(TYPES)
        add(f"benign-e{j:05d}", t, f"user{r.randint(1, 80):03d}", u, v, kind, r.random() > 0.1)
    rows.sort(key=lambda e: (e.timestamp, e.event_id))
    text = ",".join(Row._fields) + "\n" + "".join(",".join(map(str, e)) + "\n" for e in rows)
    return rows, hash_bytes(text.encode())


def seed_for(version, suffix):
    return int(hash_bytes(f"atlas-replication/v1/{version}/{suffix}".encode()), 16)


def reproduce(version, number, offset):
    seed = seed_for(version, f"{number}/future")
    generated, digest = generate(version, seed)
    future = [r for r in generated if r.timestamp >= 147600]
    full = dict(enumerate(future, offset))
    chosen = {}
    for label in LABELS[-4:]:
        names = sorted({e.path_id for e in future if e.technique == label})
        if len(names) != 30:
            raise ValueError("Expected thirty references per family")
        index = random.Random(seed_for(version, f"{number}/keep/{label}")).randrange(30)
        chosen[label] = names[index]
    sparse = {
        i: e for i, e in full.items() if not e.is_malicious or chosen[e.technique] == e.path_id
    }
    return dict(generator=str(seed), csv_sha256=digest, keep=chosen), full, sparse
