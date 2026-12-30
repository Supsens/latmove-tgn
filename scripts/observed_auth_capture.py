"""Record and verify benign authenticated transactions on fixed loopback application services."""
from __future__ import annotations

import argparse
import collections
import ctypes
import concurrent.futures
import hashlib
import hmac
import http.client
import json
import random
import sys
import secrets
import threading
import time
import uuid
from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SERVICES = ("intake", "catalog", "pricing", "billing", "orders", "inventory", "reports", "fulfillment")
ROUTES = tuple((SERVICES[i], SERVICES[(i + 1) % 8], SERVICES[(i + 3) % 8]) for i in range(8))
CONFIRM_ROUTES = tuple((SERVICES[i], SERVICES[(i + 2) % 8], SERVICES[(i + 5) % 8]) for i in range(8))
REGISTERED_ROUTES = {"primary": ROUTES, "slow": ROUTES, "confirm": CONFIRM_ROUTES}
EVENT_FIELDS = {"block_id", "event_id", "timestamp_ns", "source_host", "destination_host", "principal", "outcome", "authentication_type"}
OUTPUT = Path("delivery/observed-edition/evidence/capture")
FILES = ("passive.jsonl", "receipts.jsonl", "metadata.json")


if sys.platform == "win32":
    _filetime = ctypes.WinDLL("kernel32").GetSystemTimePreciseAsFileTime
    _filetime.argtypes = [ctypes.POINTER(ctypes.c_uint64)]
    _filetime.restype = None

    def utc_ns():
        ticks = ctypes.c_uint64()
        _filetime(ctypes.byref(ticks))
        return (ticks.value - 116444736000000000) * 100
else:
    utc_ns = time.time_ns


def dump(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(directory):
    """Check both inventories without consulting scores or inferred endpoint-time matches."""
    manifest = json.loads((directory / "manifest.json").read_text())
    if {name: digest(directory / name) for name in FILES} != manifest["sha256"]:
        raise ValueError("artifact digest mismatch")
    metadata = json.loads((directory / "metadata.json").read_text())
    pace = metadata.get("pace", "primary")
    route_set = metadata.get("route_set", pace)
    if "route_set" in metadata and (pace not in ("primary", "slow") or route_set not in ("primary", "confirm")):
        raise ValueError("unregistered crossed route configuration")
    routes = REGISTERED_ROUTES.get(route_set)
    if routes is None or metadata.get("routes") != [list(route) for route in routes]:
        raise ValueError("unregistered route configuration")
    events, receipts = ([json.loads(line) for line in (directory / name).read_text().splitlines()] for name in FILES[:2])
    indexed = {event["event_id"]: event for event in events}
    receipt_ids = [r["event_id"] for r in receipts]
    if len(indexed) != len(events) or len(set(receipt_ids)) != len(receipts) or set(indexed) != set(receipt_ids):
        raise ValueError("unmatched or duplicate event/receipt ID")
    if len({r["request_id"] for r in receipts}) != len(receipts):
        raise ValueError("duplicate request")
    transactions = collections.defaultdict(list)
    previous_ns = 0
    for event in events:
        if set(event) != EVENT_FIELDS or event["timestamp_ns"] <= previous_ns:
            raise ValueError("invalid passive schema or non-increasing native clock")
        previous_ns = event["timestamp_ns"]
    for r in receipts:
        e = indexed[r["event_id"]]
        if any(e[k] != r[k] for k in ("block_id", "source_host", "destination_host", "principal")):
            raise ValueError("endpoint/principal mismatch")
        if r["status"] not in (200, 403) or (r["status"] == 200) != (e["outcome"] == "success"):
            raise ValueError("authentication outcome mismatch")
        if not r["started_ns"] <= e["timestamp_ns"] <= r["completed_ns"]:
            raise ValueError("invalid completion time")
        transactions[(r["block_id"], r["transaction_id"])].append(r)
    pairs = []
    for (block, _), rows in transactions.items():
        rows.sort(key=lambda r: r["ordinal"])
        if [r["ordinal"] for r in rows] == [0] and rows[0]["operation"] == "single":
            continue
        if [r["ordinal"] for r in rows] != [0, 1] or any(r["operation"] != "business" or r["status"] != 200 for r in rows):
            raise ValueError("incomplete business transaction")
        first, second = rows
        if (first["source_host"], first["destination_host"], second["destination_host"]) not in routes or first["destination_host"] != second["source_host"]:
            raise ValueError("unregistered business route")
        route_index = routes.index((first["source_host"], first["destination_host"], second["destination_host"]))
        expected_principal = first["principal"] if route_index % 2 == 0 else "svc-" + first["destination_host"]
        if second["principal"] != expected_principal:
            raise ValueError("incorrect downstream principal")
        if not indexed[first["event_id"]]["timestamp_ns"] <= second["started_ns"] <= second["completed_ns"] <= first["completed_ns"]:
            raise ValueError("journal causality mismatch")
        pairs.append({"block_id": block, "first_event_id": first["event_id"], "second_event_id": second["event_id"]})
    blocks = metadata["blocks"]
    if len({b["block_id"] for b in blocks}) != len(blocks) or {e["block_id"] for e in events} != {b["block_id"] for b in blocks}:
        raise ValueError("block inventory mismatch")
    if any(after["start_ns"] - before["end_ns"] < 30_000_000 for before, after in zip(blocks, blocks[1:])):
        raise ValueError("invalid inter-block gap")
    for b in blocks:
        ev = [e for e in events if e["block_id"] == b["block_id"]]
        if len(ev) != 2 * b["workflows"] + b["singles"] or sum(p["block_id"] == b["block_id"] for p in pairs) != b["workflows"]:
            raise ValueError("block coverage mismatch")
        if not b["start_ns"] <= ev[0]["timestamp_ns"] <= ev[-1]["timestamp_ns"] <= b["end_ns"]:
            raise ValueError("block clock mismatch")
    return pairs


def capture(directory, block_count=12, seed=None, pace="primary", route_set=None):
    timing = {
        "primary": (20261128, (.001, .003), (.006, .014)),
        "slow": (20261129, (.020, .040), (.5, 2.5)),
        "confirm": (20261130, (.010, .020), (.12, .65)),
    }
    if route_set is not None and (pace not in ("primary", "slow") or route_set not in ("primary", "confirm")):
        raise ValueError("unregistered crossed route configuration")
    routes = REGISTERED_ROUTES[pace if route_set is None else route_set]
    default_seed, arrivals, relay_delay = timing[pace]
    if seed is None:
        seed = default_seed
    directory.mkdir(parents=True, exist_ok=True)
    if any(directory.iterdir()):
        raise ValueError("capture requires an empty output directory")
    rng = random.Random(seed)
    addresses, keys, blocks = {}, {}, []
    lock = threading.Lock()
    with ExitStack() as stack:
        passive, journal = (stack.enter_context((directory / name).open("x", encoding="utf8")) for name in FILES[:2])

        def call(src, dst, principal, block, tx, ordinal, operation, denied=False):
            req = uuid.uuid4().hex
            payload = dump([src, dst, principal, block, tx, ordinal, operation, req, utc_ns()]).encode()
            signature = hmac.digest(keys[src] if not denied else b"invalid", payload, "sha256").hex()
            started = utc_ns()
            connection = http.client.HTTPConnection("127.0.0.1", addresses[dst], timeout=10)
            try:
                connection.request("POST", "/business", payload, {"X-Signature": signature})
                response = connection.getresponse()
                eid = json.loads(response.read())["event_id"]
                completed = utc_ns()
                if response.status != (403 if denied else 200):
                    raise ValueError("unexpected business response")
                row = dict(block_id=block, request_id=req, transaction_id=tx, ordinal=ordinal, operation=operation,
                           source_host=src, destination_host=dst, principal=principal, event_id=eid, status=response.status,
                           started_ns=started, completed_ns=completed)
                with lock:
                    journal.write(dump(row) + "\n")
            finally:
                connection.close()

        def handler(service):
            class Endpoint(BaseHTTPRequestHandler):
                def log_message(self, *args):
                    pass

                def do_POST(self):
                    try:
                        size = int(self.headers.get("Content-Length", "0"))
                        if not 0 < size <= 2048:
                            raise ValueError
                        payload = self.rfile.read(size)
                        src, dst, principal, block, tx, ordinal, operation, _, issued = json.loads(payload)
                        if (src not in keys or not isinstance(issued, int)
                                or not all(isinstance(v, str) for v in (dst, principal, tx, operation))):
                            raise ValueError
                    except (TypeError, ValueError):
                        self.send_error(400)
                        return
                    ok = (dst == service and self.path == "/business" and 0 <= utc_ns() - issued < 10_000_000_000
                          and hmac.compare_digest(hmac.digest(keys[src], payload, "sha256").hex(), self.headers.get("X-Signature", "")))
                    eid = uuid.uuid4().hex
                    with lock:
                        event = dict(block_id=block, event_id=eid, timestamp_ns=utc_ns(), source_host=src,
                                     destination_host=service, principal=principal, outcome="success" if ok else "failure",
                                     authentication_type="HMAC-SHA256")
                        passive.write(dump(event) + "\n")
                    if ok and operation == "business" and ordinal == 0:
                        route = next(r for r in routes if r[:2] == (src, service))
                        next_principal = principal if routes.index(route) % 2 == 0 else "svc-" + service
                        time.sleep(relay_delay[0] + int(tx[-2:], 16) / 255 * (relay_delay[1] - relay_delay[0]))
                        call(service, route[2], next_principal, block, tx, 1, operation)
                    self.send_response(200 if ok else 403)
                    self.end_headers()
                    self.wfile.write(dump({"event_id": eid}).encode())
            return Endpoint

        for service in SERVICES:
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler(service))
            addresses[service] = server.server_port
            thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .02}, daemon=True)
            thread.start()
            stack.callback(server.server_close)
            stack.callback(server.shutdown)
        for block in range(block_count):
            keys.update({s: secrets.token_bytes(32) for s in SERVICES})
            start = utc_ns()
            jobs = [(i % 8, "business", False) for i in range(32)] + [(i % 8, "single", i % 11 == 0) for i in range(64)]
            rng.shuffle(jobs)
            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                futures = []
                for i, operation, denied in jobs:
                    src, dst, end = routes[i]
                    if operation == "single" and rng.randrange(2):
                        src, dst = dst, end
                    futures.append(pool.submit(call, src, dst, "employee-" + str(rng.randrange(4)), block,
                                               uuid.uuid4().hex, 0, operation, denied))
                    time.sleep(rng.uniform(*arrivals))
                for future in futures:
                    future.result()
            blocks.append(dict(block_id=block, start_ns=start, end_ns=utc_ns(), workflows=32, singles=64))
            if block + 1 < block_count:
                time.sleep(.03)
    metadata = dict(seed=seed, blocks=blocks, routes=routes, pace=pace, submission_interval_s=arrivals,
                    relay_delay_s=relay_delay, protocol="Loopback controlled application authentication; disjoint block state, minimum 30 ms inter-block pause; real UTC wall clock in nanoseconds. All blocks held for evaluation. Up to eight in-flight transactions, paced submissions with relay processing delays as specified. Per-block signing keys, 10-second request validity. Independent calls use the same services and employee pool.")
    if route_set is not None:
        metadata["route_set"] = route_set
    (directory / FILES[2]).write_text(dump(metadata) + "\n")
    (directory / "manifest.json").write_text(dump({"sha256": {name: digest(directory / name) for name in FILES}}) + "\n")
    return verify(directory)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("capture", "verify"))
    parser.add_argument("--directory", type=Path)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--pace", choices=tuple(REGISTERED_ROUTES), default="primary")
    args = parser.parse_args()
    if args.directory is None:
        args.directory = OUTPUT if args.pace == "primary" else OUTPUT.with_name("capture-" + args.pace)
    pairs = capture(args.directory, seed=args.seed, pace=args.pace) if args.mode == "capture" else verify(args.directory)
    print(dump({"verified_pairs": len(pairs)}))
