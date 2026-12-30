"""Continuous directed edge histories in fixed memory, including simultaneous events.

The per-window host code is only used for equality checks and lookup. It is never passed
as an input to the predictor. A 6-hour window is an I/O unit, not a memory reset.
"""

from __future__ import annotations

import json

import numpy as np
import polars as pl
from census import V3, WINDOW, categories, require, sha

K = 4
AUTH = len(V3["auth"]) + 1
LOGON = len(V3["logon"]) + 1
WIDTH = AUTH + LOGON + 2 + 4
AGE_SCALE = float(np.log1p(86400))


def host_columns(f, host_type):
    return f.with_columns(pl.col("src", "dst").cast(host_type).to_physical().cast(pl.UInt32))


def key32(src, dst):
    return (src.astype(np.uint64) << 48) | (dst.astype(np.uint64) << 32)


class FlowWindow:
    """Use two time bounds and prefix sums, without collapsing equal completions."""

    def __init__(self, f):
        time = f["end"].to_numpy().astype(np.uint64)
        keys = key32(f["src"].to_numpy(), f["dst"].to_numpy()) | time
        order = np.argsort(keys, kind="stable")
        self.keys = keys[order]
        self.sums = []
        for name, typ in [("bytes", np.uint64), ("tcp", np.int64), ("udp", np.int64)]:
            values = f[name].to_numpy()[order]
            prefix = np.empty(len(f) + 1, dtype=typ)
            prefix[0] = 0
            np.cumsum(values, dtype=typ, out=prefix[1:])
            if name == "bytes":
                require(np.all(prefix[1:] >= prefix[:-1]), "Flow total overflow")
            self.sums.append(prefix)

    def lookup(self, src, dst, t):
        pair = key32(src, dst)
        start = pair | np.maximum(0, t.astype(np.int64) - 1800).astype(np.uint64)
        stop = pair | t.astype(np.uint64)
        left = np.searchsorted(self.keys, start)
        right = np.searchsorted(self.keys, stop)
        count = right - left
        size, tcp, udp = [a[right] - a[left] for a in self.sums]
        shares = np.maximum(1, count)
        return np.column_stack((count, size, tcp / shares, udp / shares))


class Reader:
    def __init__(self, scratch, pilot=False):
        self.root = scratch
        self.info = {
            k: json.loads((scratch / k / "inventory.json").read_bytes()) for k in ["auth", "flows"]
        }
        require(all(bool(t["pilot"]) == pilot for t in self.info.values()), "Pilot/full mix")
        self.names = sorted({host for inv in self.info.values() for host in inv["hosts"]})
        require(len(self.names) < 65536, "Host code overflow")
        self.host_type = pl.Enum(self.names)
        self.empty = pl.DataFrame(
            schema={
                "end": pl.UInt32,
                "src": pl.UInt32,
                "dst": pl.UInt32,
                "bytes": pl.UInt64,
                "tcp": pl.UInt8,
                "udp": pl.UInt8,
            }
        )
        self.past = self.empty
        self.next_window = 0

    def parts(self, kind, j):
        for filename, n, digest in self.info[kind]["pieces"].get(str(j), []):
            path = self.root / kind / filename
            require(sha(path) == digest, filename)
            f = pl.read_parquet(path)
            require(len(f) == n, "Missing fragment rows")
            yield host_columns(f, self.host_type)

    def window(self, j):
        require(j == self.next_window, "Unexpected window order")
        self.next_window += 1
        flow = pl.concat(
            [self.past] + [f.select(self.empty.columns) for f in self.parts("flows", j)]
        )
        self.past = flow.filter(pl.col("end") >= (j + 1) * WINDOW - 1800)
        return FlowWindow(flow)

    def normalize(self, f):
        canonical = f.rename(
            {
                "source_host": "src",
                "destination_host": "dst",
                "authentication_type": "auth",
                "logon_type": "logon",
                "event_id": "id",
                "timestamp": "tick",
            }
        )
        canonical = canonical.with_columns(
            categories("auth"),
            categories("logon"),
            (~pl.col("success")).cast(pl.UInt8).alias("fail"),
        )
        return host_columns(canonical, self.host_type)

    def chunks(self, j, limit=65536):
        # Assemble complete time groups even if the underlying parquet files split a second.
        pending = None
        for part in self.parts("auth", j):
            block = part if pending is None else pl.concat([pending, part], rechunk=True)
            tick = block["tick"].to_numpy()
            left = 0
            while left + limit < len(block):
                right = int(np.searchsorted(tick, tick[left + limit - 1], side="right"))
                if right == len(block):
                    break
                yield block.slice(left, right - left)
                left = right
            pending = block.slice(left)
        if pending is not None and len(pending):
            yield pending


def vectorize(f, flow):
    n = len(f)
    x = np.zeros((n, WIDTH), dtype=np.float32)
    x[np.arange(n), f["auth"].to_numpy()] = 1
    x[np.arange(n), AUTH + f["logon"].to_numpy()] = 1
    x[:, -6] = f["fail"].to_numpy()
    x[:, -5] = (f["src"] == f["dst"]).to_numpy()
    x[:, -4:-2] = np.log1p(flow[:, :2].astype(np.float64)) / [5.0, 15.0]
    x[:, -2:] = flow[:, 2:]
    return x


class Encoded:
    def __init__(self, current, tick, index, role, event):
        self.current = current
        self.time = tick
        self.index = index
        self.role = role
        self.event = event

    def gather(self, ids):
        ix = self.index[ids]
        valid = ix >= 0
        safe = np.maximum(ix, 0)
        age = (
            np.log1p(np.maximum(self.time[ids, None, None] - self.time[safe], 0)) / AGE_SCALE
        ).astype(np.float32)
        msg = np.concatenate(
            [self.current[safe], self.role[ids, ..., None], age[..., None]], axis=-1
        )
        msg *= valid[..., None]
        return self.current[ids], msg, valid


class Carry:
    """Stably sort endpoint views and index the preceding four before each timestamp."""

    def __init__(self):
        self.x = np.empty((0, WIDTH), dtype=np.float32)
        self.tick = np.empty(0, dtype=np.int64)
        self.host = np.empty(0, dtype=np.uint32)
        self.role = np.empty(0, dtype=np.int8)
        self.low = np.empty(0, dtype=np.uint64)
        self.ids = np.empty(0, dtype=np.uint32)
        self.meta = np.empty((0, 6), dtype=np.float64)
        self.last = -1

    def encode(self, f, x, flow=None):
        n = len(f)
        t = f["tick"].to_numpy().astype(np.int64)
        require(t[0] > self.last and np.all(t[1:] >= t[:-1]), "Split or reversed second")
        self.last = int(t[-1])
        s = f["src"].to_numpy()
        d = f["dst"].to_numpy()
        remote = np.flatnonzero(s != d).astype(np.int32)
        current = np.concatenate([x, self.x])
        tick = np.concatenate([t, self.tick])
        event = np.concatenate([f["id"].to_numpy(), self.ids])
        # Each self-loop contributes one prior, with role zero. A remote event contributes
        # two endpoint views, one as a source (+1) and one as a destination (-1).
        positions = np.concatenate(
            [np.arange(n, dtype=np.int32), remote, np.arange(n, n + len(self.host), dtype=np.int32)]
        )
        host = np.concatenate([s, d[remote], self.host])
        role = np.concatenate(
            [(s != d).astype(np.int8), np.full(len(remote), -1, np.int8), self.role]
        )
        # The low 14 bits exactly encode category order, flags and signed role.
        # All inputs are nonnegative, with 5 bits each for the two category codes.
        require(AUTH <= 32 and LOGON <= 32 and int(t[-1]) < 2**30, "Packed order overflow")
        values = (f["auth"].to_numpy().astype(np.uint64) << 9) | (
            f["logon"].to_numpy().astype(np.uint64) << 4
        )
        values |= (f["fail"].to_numpy().astype(np.uint64) << 3) | ((s == d).astype(np.uint64) << 2)
        low = np.concatenate([values + (role[:n] + 1).astype(np.uint64), values[remote], self.low])
        cohort = (host.astype(np.uint64) << 30) | tick[positions].astype(np.uint64)
        order = np.argsort((cohort << 14) | low, kind="stable")
        ordered = cohort[order]
        seq = np.arange(len(order), dtype=np.int32)
        sorted_hosts = host[order]
        host_start = np.maximum.accumulate(
            np.where(np.r_[True, sorted_hosts[1:] != sorted_hosts[:-1]], seq, 0)
        )
        group_start = np.maximum.accumulate(
            np.where(np.r_[True, ordered[1:] != ordered[:-1]], seq, 0)
        )
        first = np.maximum(host_start, group_start - K)
        # Align the output to source + non-self destination query order.
        query = np.empty_like(seq)
        query[order] = seq
        query = query[: n + len(remote)]
        positions_out = np.full((len(query), K), -1, dtype=np.int32)
        roles_out = np.zeros((len(query), K), dtype=np.int8)
        for k in range(K):
            p = first[query] + k
            take = p < group_start[query]
            location = order[p[take]]
            positions_out[take, k] = positions[location]
            roles_out[take, k] = role[location]
        ix = np.repeat(positions_out[:n, None, :], 2, axis=1)
        roles = np.repeat(roles_out[:n, None, :], 2, axis=1)
        ix[remote, 1] = positions_out[n:]
        roles[remote, 1] = roles_out[n:]
        selected = np.ones(len(order), dtype=bool)
        selected[:-K] = sorted_hosts[:-K] != sorted_hosts[K:]
        keep = order[selected]
        self.host = host[keep]
        self.low = low[keep]
        self.role = role[keep]
        retained = positions[keep]
        self.x = current[retained]
        self.tick = tick[retained]
        self.ids = event[retained]
        bundle = Encoded(current, tick, ix, roles, event)
        if flow is not None:
            require(len(self.meta) + n == len(event), "Inconsistent evidence capture")
            bundle.meta = np.concatenate((np.column_stack((s, d, flow)), self.meta))
            self.meta = bundle.meta[retained]
        return bundle
