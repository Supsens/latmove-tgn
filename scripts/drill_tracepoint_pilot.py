"""Burst-check passive Tracepoint intake using generated records and a private temporary folder."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from http.client import HTTPConnection, HTTPException
import json
from pathlib import Path
import platform
import socket
import subprocess
import sys
import tempfile
import time


@contextmanager
def _service(python: Path, folder: Path, pilot: Path, port: int):
    started = time.perf_counter()
    proc = subprocess.Popen([str(python), "-B", "-m", "scripts.tracepoint", "--pilot-dir", str(pilot),
                             "--accept-sanitized-input", "--no-browser", "--port", str(port)],
                            cwd=folder, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        _until(proc, port, "health", lambda body: body.get("mode") == "pilot", timeout=30)
        yield proc, time.perf_counter() - started
    finally:
        # A Windows venv Python can be a redirector with a second interpreter child.
        # Stop only this task's child tree, deliberately without graceful checkpointing.
        if proc.poll() is None and sys.platform == "win32":
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        elif proc.poll() is None:
            proc.terminate()
        proc.wait(15)


def _get(port, endpoint):
    conn = HTTPConnection("127.0.0.1", port, timeout=2)
    try:
        conn.request("GET", "/api/ops/" + endpoint)
        with conn.getresponse() as reply:
            if reply.status != 200:
                raise RuntimeError(f"Pilot endpoint {endpoint} returned HTTP {reply.status}")
            return json.load(reply)
    finally:
        conn.close()


def _until(proc, port, endpoint, done, *, timeout):
    deadline = time.perf_counter() + timeout
    while time.perf_counter() < deadline:
        if proc.poll() is not None:
            raise RuntimeError("Pilot process stopped during burst drill")
        try:
            body = _get(port, endpoint)
        except (OSError, HTTPException):
            pass
        else:
            if done(body):
                return body
        time.sleep(.08)
    raise TimeoutError(f"Pilot burst drill timed out waiting for {endpoint}")


def _run(python: Path, app: Path, count: int) -> dict:
    if not 1024 <= count <= 25_000:
        raise ValueError("Expected 1024 to 25000 generated observations")
    with tempfile.TemporaryDirectory(prefix="tracepoint-pilot-burst-") as temporary:
        pilot = Path(temporary)
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        with _service(python, app, pilot, port) as (proc, startup):
            first = int(time.time()) - count // 10 - 60
            stage = pilot / "spool" / "burst-0001.jsonl.part"
            with stage.open("x", encoding="utf-8") as handle:
                for i in range(count):
                    host = 0 if i < 3 else i % 10
                    row = {"event_id": f"drill-{i:05d}", "timestamp": first + i // 10,
                           "source": f"H-{host:02d}", "destination": f"H-{(host + 1) % 10:02d}",
                           "account": "U-01", "protocol": "Kerberos",
                           "outcome": "failure" if i < 3 else "success"}
                    handle.write(json.dumps(row) + "\n")
            published = time.perf_counter()
            stage.rename(stage.with_suffix(""))
            partial = _until(proc, port, "readiness",
                             lambda body: (0 < body["source"]["delivered"] < count
                                           and body["source"]["pending_files"] >= 1),
                             timeout=15)
            first_ms = (time.perf_counter() - published) * 1000
            assert partial["source"]["pending_files"] >= 1
        with _service(python, app, pilot, port) as (proc, restart):
            final = _until(proc, port, "readiness",
                           lambda body: body["source"]["rows_seen"] == count, timeout=120)
            elapsed = time.perf_counter() - published
            workspace = _get(port, "workspace")
            source = final["source"]
            assert source["delivered"] == count
            assert all(source[key] == 0 for key in ("duplicates", "rejects", "conflicts", "blocked_files"))
            assert workspace["summary"]["events"] == count and workspace["summary"]["hosts"] == 10
            assert workspace["summary"]["alerts"] == 1
            return {"status": "verified", "kind": "generated-single-file burst, not a paced field drill",
                    "os": platform.platform(), "hosts": 10, "input_rows": count,
                    "delivered": count, "eligible_delivery_fraction": 1, "rule_leads": 1,
                    "source_reconciled_fraction": 1, "rows_seen_before_restart": partial["source"]["rows_seen"],
                    "observed_first_checkpoint_ms": round(first_ms, 2),
                    "startup_ms": round(startup * 1000, 2), "restart_ms": round(restart * 1000, 2),
                    "publication_to_complete_seconds_with_restart": round(elapsed, 3),
                    "end_to_end_average_rows_per_second": round(count / elapsed, 2),
                    "queue_pending_before_restart": partial["source"]["pending_files"],
                    "not_measured": ["paced 30-minute load", "latency percentiles", "OS full-disk fault",
                                     "real source reliability", "trained live detector efficacy"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--python", type=Path, default=Path(sys.executable))
    parser.add_argument("--events", type=int, default=18_000)
    parser.add_argument("--receipt", type=Path)
    args = parser.parse_args()
    evidence = _run(args.python.resolve(), args.app.resolve(), args.events)
    rendered = json.dumps(evidence, indent=2, sort_keys=True) + "\n"
    if args.receipt:
        with args.receipt.open("x", encoding="utf-8") as out:
            out.write(rendered)
    print(rendered, end="")
