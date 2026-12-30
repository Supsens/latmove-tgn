"""File input and frozen forward pass following demo/atlas/temporal.mjs."""

import hashlib
import json
import math
import re
import stat
import struct
from collections import defaultdict, deque
from itertools import groupby
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONTINUOUS = HERE.parent / "atlas_continuous/results/examples.json"
MODEL_HASH = "02686dcbe291193cf910e07f24bb2c9d72b7555a4ccfe5f84270690ba0a1b095"
MAX_INPUT = 2 * 1024 * 1024
MAX_ROWS = 2048
MASKS = ("score", "noSource", "noDestination", "noFlow")
SINGLE = struct.Struct("<f")


class Invalid(ValueError):
    """Messages contain no user-controlled field values."""


def require(ok, reason):
    if not ok:
        raise Invalid(reason)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_file(path, limit):
    require(stat.S_ISREG(path.lstat().st_mode), "Use a regular local file.")
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    require(len(data) <= limit, f"File exceeds {limit:,} bytes.")
    return data


def load_model(name="sampled", continuous=CONTINUOUS):
    raw = read_file(HERE / "model.json", 256 * 1024)
    require(sha(raw) == MODEL_HASH, "Bundled model digest mismatch.")
    model = json.loads(raw)
    if name == "sampled":
        return model
    require(name == "continuous", "Unknown model.")
    require(continuous.is_file(), "Continuous model unavailable. Use the sampled model.")
    raw = read_file(continuous, 8 * 1024 * 1024)
    try:
        extra = json.loads(raw)
        if extra["sampleHash"] != model["sampleHash"]:
            raise Invalid("Continuous model refers to a different vocabulary release.")
        validate_extra(extra, model["weights"])
    except (TypeError, KeyError, ValueError, RecursionError, OverflowError, AttributeError):
        raise Invalid("Invalid continuous model or incompatible sample hash.") from None
    for key in ("weights", "sha", "threshold", "inclusive"):
        model[key] = extra[key]
    model["continuousHash"] = sha(raw)
    return model


def validate_extra(extra, template):
    def check_array(v, shape):
        if isinstance(shape, list):
            require(isinstance(v, list) and len(v) == len(shape), "Shape mismatch.")
            for x, s in zip(v, shape, strict=True):
                check_array(x, s)
        else:
            require(type(v) in (int, float) and abs(v) < 1000, "Invalid weight.")

    require(re.fullmatch("[0-9a-f]{64}", extra["sha"]), "Invalid digest.")
    require(type(extra["inclusive"]) is bool, "Invalid operator.")
    x = extra["threshold"]
    require(type(x) in (int, float) and 0 <= x <= 1, "Invalid threshold.")
    require(extra["weights"].keys() == template.keys(), "Invalid layers.")
    for name, shape in template.items():
        check_array(extra["weights"][name], shape)


def decision(model, score):
    return score > model["threshold"] or (model["inclusive"] and score == model["threshold"])


def unique_object(pairs):
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ValueError("Duplicate key")
    return record


def whole(x, maximum):
    return type(x) in (int, float) and 0 <= x <= maximum and x == int(x)


def parse(data):
    require(len(data) <= MAX_INPUT, "Input exceeds 2 MiB.")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise Invalid("Input must be UTF-8 JSON Lines.") from None
    rows = []
    for line in text.split("\n"):
        if not line.strip():
            continue
        i = len(rows) + 1
        require(i <= MAX_ROWS, "Use at most 2,048 nonblank records.")
        where = f"Record {i} - "
        try:
            r = json.loads(line, object_pairs_hook=unique_object)
        except (ValueError, RecursionError):
            raise Invalid(where + "invalid JSON or duplicate field.") from None
        require(
            isinstance(r, dict) and r.get("kind") in ("auth", "flow"), where + "use auth or flow."
        )
        auth = r["kind"] == "auth"
        fields = {"time", "auth", "logon", "success"} if auth else {"end", "protocol", "bytes"}
        require(
            set(r) == fields | {"source", "destination", "kind"}, where + "check the exact fields."
        )
        for key in ("source", "destination", *(("auth", "logon") if auth else ("protocol",))):
            value = r[key]
            require(
                isinstance(value, str) and re.fullmatch(r"[ -~]{1,80}", value) and value.strip(),
                where + f"{key} must contain 1 to 80 printable ASCII characters and be nonblank.",
            )
        key = "time" if auth else "end"
        require(
            whole(r[key], 2**53 - 1), where + "use nonnegative whole seconds in the safe range."
        )
        r[key] = int(r[key])
        if auth:
            require(type(r["success"]) is bool, where + "success must be true or false.")
        else:
            require(whole(r["bytes"], 10**12), where + "invalid byte count.")
            r["bytes"] = int(r["bytes"])
        rows.append(dict(r, id=f"local-{i:04d}", t=r[key]))
    require(any(r["kind"] == "auth" for r in rows), "Include at least one authentication event.")
    return sorted(rows, key=lambda r: r["t"])


def single(value):
    return SINGLE.unpack(SINGLE.pack(value))[0]


class Network:
    def __init__(self, model):
        self.weights = model["weights"]
        self.codes = {
            key: {name: i for i, name in enumerate(model[key], 1)} for key in ("auth", "logon")
        }

    def indices(self, event):
        return tuple(v.get(event[k].strip().lower(), 0) for k, v in self.codes.items())

    def features(self, event):
        auth, logon = self.indices(event)
        x = [0.0] * 31
        x[auth] = x[14 + logon] = 1.0
        x[25] = float(not event["success"])
        x[26] = float(event["source"] == event["destination"])
        x[-4:] = [
            single(v)
            for v in (
                math.log1p(event["count"]) / 5,
                math.log1p(event["bytes"]) / 15,
                event["tcp"],
                event["udp"],
            )
        ]
        return x

    def layer(self, x, name, relu=True):
        result = []
        for row, z in zip(
            self.weights[name + ".weight"], self.weights[name + ".bias"], strict=True
        ):
            for value, weight in zip(x, row, strict=True):
                z += value * weight
            result.append(single(max(0.0, z) if relu else z))
        return result

    def head(self, current, source, destination):
        hidden = self.layer(current + source + destination, "head.0")
        logit = self.layer(hidden, "head.2", False)[0]
        try:
            return 1.0 / (1.0 + math.exp(-logit))
        except OverflowError:
            # JavaScript returns positive infinity for the same exponent.
            return 0.0

    def scores(self, event, history, events):
        """Calculate all masks, sharing identical endpoint pools across interventions."""
        current = self.features(event)
        empty = [0.0] * 32
        pools = []
        for side in history:
            require(len(side) <= 4, "Too many history records.")
            pair = [empty.copy(), empty.copy()]
            for previous in side:
                past = events[previous["id"]]
                age = event["time"] - past["time"]
                require(age > 0, "Future information in a history slot.")
                extra = [previous["role"], single(math.log1p(age) / math.log1p(86400))]
                vec = self.features(past)
                for pool, base in zip(pair, (vec, vec[:-4] + [0.0] * 4), strict=True):
                    msg = self.layer(self.layer(base + extra, "message.0"), "message.2")
                    for j, val in enumerate(msg):
                        pool[j] = single(pool[j] + val / 4)
            pools.append(pair)
        (left, no_left_flow), (right, no_right_flow) = pools
        return dict(
            score=self.head(current, left, right),
            noSource=self.head(current, empty, right),
            noDestination=self.head(current, left, empty),
            noFlow=self.head(current[:-4] + [0.0] * 4, no_left_flow, no_right_flow),
        )


def replay(rows, model):
    """All records at t see the same prefix. Stable input order is the final tie-break."""
    net = Network(model)
    events = {}
    history = defaultdict(lambda: deque(maxlen=4))
    flows = defaultdict(deque)
    for clock, group in groupby(rows, key=lambda row: row["t"]):
        pending = defaultdict(list)
        completions = []
        for row in group:
            src, dst = row["source"], row["destination"]
            if row["kind"] == "flow":
                completions.append(row)
                continue
            matching = flows[src, dst]
            while matching and matching[0]["end"] < clock - 1800:
                matching.popleft()
            protocols = [f["protocol"].strip().lower() for f in matching]
            n = len(matching)
            e = dict(
                row,
                count=n,
                bytes=sum(f["bytes"] for f in matching),
                tcp=sum(p in ("tcp", "6") for p in protocols) / max(n, 1),
                udp=sum(p in ("udp", "17") for p in protocols) / max(n, 1),
                recentFlows=[f["id"] for f in list(matching)[-8:]],
            )
            e["history"] = [list(history[src]), list(history[dst])]
            e.update(net.scores(e, e["history"], events))
            e["alert"] = decision(model, e["score"])
            events[e["id"]] = e
            loop = src == dst
            for host, role in [(src, 0)] if loop else [(src, 1), (dst, -1)]:
                key = (*net.indices(e), not e["success"], loop, role)
                pending[host].append((key, {"id": e["id"], "role": role}))
        for host, batch in pending.items():
            history[host].extend(item for _, item in sorted(batch, key=lambda pair: pair[0]))
        for row in completions:
            flows[row["source"], row["destination"]].append(row)
    return events
