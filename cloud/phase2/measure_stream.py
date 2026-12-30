"""Cloud-only paced HTTP/SSE load and trained-state restart measurement."""

import argparse
import json
import os
import platform
import secrets
import sqlite3
import subprocess
import threading
import time
from pathlib import Path

import httpx
import numpy as np
import psutil
import torch

from latmove_tgn.api.live_schemas import LiveEvent
from latmove_tgn.streaming.bundle import InferenceBundle
from latmove_tgn.streaming.engine import StreamEngine
from latmove_tgn.training.cloud_guard import require_cloud


def quantiles(values):
    if not values:
        return {"count": 0, "p50": None, "p95": None, "p99": None, "max": None}
    return {"count": len(values), **{name: float(np.percentile(values, p))
            for name, p in (("p50", 50), ("p95", 95), ("p99", 99))}, "max": max(values)}


def measure(bundle: Path, output: Path, seconds: int, rate: int):
    require_cloud()
    if seconds < 1 or not 1 <= rate <= 100:
        raise ValueError("positive duration and rate 1..100 required")
    output.mkdir(parents=True, exist_ok=False)
    write_token, read_token = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    database = output / "stream.sqlite"
    environment = {**os.environ, "LATMOVE_BUNDLE": str(bundle),
                   "LATMOVE_JOURNAL": str(database), "LATMOVE_ENVIRONMENT": "cloud-load-session01",
                   "LATMOVE_WRITE_TOKEN": write_token, "LATMOVE_READ_TOKEN": read_token,
                   "LATMOVE_MODE": "demonstration", "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}
    url = "http://127.0.0.1:8015"
    read_headers, write_headers = ({"Authorization": f"Bearer {token}"}
                                  for token in (read_token, write_token))
    client = httpx.Client(timeout=15)
    service_log = (output / "service.log").open("w")
    service = None
    observations, samples, stream_errors = {}, [], []
    lock = threading.Lock()
    stop = threading.Event()

    def start_service():
        nonlocal service
        started = time.perf_counter()
        service = subprocess.Popen([
            os.sys.executable, "-m", "uvicorn", "latmove_tgn.api.live_app:create_app", "--factory",
            "--host", "127.0.0.1", "--port", "8015", "--workers", "1"],
            env=environment, stdout=service_log, stderr=subprocess.STDOUT)
        for _ in range(100):
            if service.poll() is not None:
                raise RuntimeError("serving process exited before readiness")
            try:
                health = client.get(url + "/live/health", headers=read_headers)
                if health.status_code == 200 and health.json()["ready"]:
                    return (time.perf_counter() - started) * 1000
            except httpx.HTTPError:
                pass
            time.sleep(.1)
        raise RuntimeError("readiness timeout")

    def stop_service():
        if service is not None and service.poll() is None:
            service.terminate()
            try:
                service.wait(timeout=20)
            except subprocess.TimeoutExpired:
                service.kill()
                service.wait()

    def receive():
        cursor = 0
        with httpx.Client(timeout=httpx.Timeout(15, read=15)) as receiver:
            while not stop.is_set():
                try:
                    with receiver.stream("GET", url + "/live/stream", headers={
                            **read_headers, "Last-Event-ID": str(cursor)}) as response:
                        response.raise_for_status()
                        for line in response.iter_lines():
                            if stop.is_set():
                                return
                            if line.startswith("data: "):
                                row = json.loads(line[6:])
                                cursor = row["processing_sequence"]
                                row["sse_received_us"] = time.time_ns() // 1000
                                with lock:
                                    observations.setdefault(row["event_id"], row)
                except httpx.HTTPError as error:
                    if not stop.is_set():
                        stream_errors.append(type(error).__name__)
                        stop.wait(.5)

    def monitor():
        process = psutil.Process(service.pid)
        with httpx.Client(timeout=15) as watcher:
            while not stop.wait(1):
                try:
                    health = watcher.get(url + "/live/health", headers=read_headers).json()
                    samples.append({"time": time.time(), "rss_bytes": process.memory_info().rss,
                                    "backlog": health["counts"].get("pending", 0),
                                    "scored": health["counts"].get("scored", 0),
                                    "ready": health["ready"]})
                except (httpx.HTTPError, psutil.Error) as error:
                    stream_errors.append(f"monitor:{type(error).__name__}")

    receiver_thread = monitor_thread = None
    try:
        initial_ready_ms = start_service()
        before = client.get(url + "/live/health", headers=read_headers).json()
        receiver_thread = threading.Thread(target=receive, daemon=True)
        monitor_thread = threading.Thread(target=monitor, daemon=True)
        receiver_thread.start()
        monitor_thread.start()
        start = time.perf_counter()
        post_ms, schedule_lag_ms = [], []
        count = seconds * rate
        first_event = None
        for index in range(count):
            target = start + index / rate
            time.sleep(max(0, target - time.perf_counter()))
            schedule_lag_ms.append(max(0, time.perf_counter() - target) * 1000)
            event = LiveEvent(
                environment_id="cloud-load-session01", producer_id="load-generator-v1",
                external_event_id=f"load-{index:08}", event_time_us=time.time_ns() // 1000,
                timestamp_resolution_us=1, clock_provenance="cloud-instance-UTC",
                source_host=f"load-host-{index % 32}",
                destination_host=f"load-host-{(index + 1) % 32}",
                user="load-user", authentication_type="SSH", logon_type="RemoteInteractive",
                outcome="failure" if index % 20 == 0 else "success",
                connector_version="paced-http-load-v1", original_event_ref=f"load:{index}")
            if first_event is None:
                first_event = event
            sent = time.perf_counter()
            response = client.post(url + "/live/events", json=event.model_dump(),
                                   headers=write_headers)
            post_ms.append((time.perf_counter() - sent) * 1000)
            if response.status_code != 202 or response.json()["status"] != "pending":
                raise RuntimeError(f"unexpected ingest result at {index}: {response.text}")
            if index and index % (rate * 60) == 0:
                print(f"accepted={index} elapsed={time.perf_counter() - start:.1f}s", flush=True)
        send_seconds = time.perf_counter() - start
        for _ in range(60):
            with lock:
                received_count = len(observations)
            if received_count == count:
                break
            time.sleep(.5)
        after = client.get(url + "/live/health", headers=read_headers).json()
        duplicate = client.post(url + "/live/events", json=first_event.model_dump(),
                                headers=write_headers).json()
        stop.set()
        stop_service()
        receiver_thread.join(timeout=20)
        monitor_thread.join(timeout=20)
        rows = list(observations.values())
        (output / "decisions.json").write_text(json.dumps(rows))
        (output / "monitor.json").write_text(json.dumps(samples))
        reference_db = output / "reference.sqlite"
        with sqlite3.connect(database) as source, sqlite3.connect(reference_db) as target:
            source.backup(target)
        moment = [time.time()]
        next_event = first_event.model_copy(update={"external_event_id": "after-restart",
                                                   "event_time_us": int(moment[0] * 1_000_000)})
        reference = StreamEngine(reference_db, InferenceBundle(bundle),
                                 "cloud-load-session01", mode="demonstration",
                                 clock=lambda: moment[0])
        reference.ingest(next_event)
        moment[0] += 3
        reference.process_ready()
        expected = reference.decisions(after["processing_sequence"])[0]["anomaly_score"]
        reference.close()
        restart_ms = start_service()
        restored = client.get(url + "/live/health", headers=read_headers).json()
        response = client.post(url + "/live/events", json=next_event.model_dump(),
                               headers=write_headers)
        response.raise_for_status()
        last = []
        for _ in range(60):
            last = client.get(url + f"/live/decisions?after={after['processing_sequence']}",
                              headers=read_headers).json()
            if last:
                break
            time.sleep(.1)
        if not last:
            raise RuntimeError("post-restart event was not scored")
        error = abs(expected - last[0]["anomaly_score"])
        warmed = [row for row in rows if not row["warm_up"]]
        delivery = [(row["sse_received_us"] - row["received_time_us"]) / 1000 for row in warmed]
        scoring = [row["scoring_latency_ms"] for row in warmed]
        samples_after_warmup = [s for s in samples if s["scored"] >= 1000]
        half = len(samples_after_warmup) // 2
        early = samples_after_warmup[:half]
        late = samples_after_warmup[half:]
        backlog_first = float(np.mean([s["backlog"] for s in early])) if early else None
        backlog_second = float(np.mean([s["backlog"] for s in late])) if late else None
        gates = {"all_events_scored": len(rows) == count == after["counts"].get("scored"),
                 "no_final_backlog": after["counts"].get("pending", 0) == 0,
                 "duplicate_no_transition": bool(duplicate.get("duplicate")),
                 "restart_epoch_and_count": restored["state_epoch"] == before["state_epoch"]
                     and restored["processing_sequence"] == count,
                 "restart_numerical_parity": error <= 1e-6,
                 "p95_scoring_250ms": bool(scoring) and np.percentile(scoring, 95) <= 250,
                 "p95_receive_to_sse_5s": bool(delivery) and np.percentile(delivery, 95) <= 5000,
                 "paced_load_kept_up": send_seconds <= seconds * 1.01,
                 "backlog_not_growing": backlog_second is not None and
                     backlog_second <= backlog_first + rate}
        receipt = {"scope": "generated authentication load, trained bundle, cloud instance",
                   "full_30_minute_target": seconds >= 1800 and rate == 10,
                   "duration_seconds": seconds, "rate": rate, "events": count,
                   "send_elapsed_seconds": send_seconds,
                   "gates": {k: bool(v) for k, v in gates.items()},
                   "status": "passed" if all(gates.values()) else "targets-missed",
                   "model": before["model_name"], "bundle_hash": before["bundle_hash"],
                   "warm_events_measured": len(warmed), "scoring_ms": quantiles(scoring),
                   "receive_to_sse_ms": quantiles(delivery), "http_post_ms": quantiles(post_ms),
                   "source_to_receive_ms": quantiles([
                       (r["received_time_us"] - r["event_time_us"]) / 1000 for r in rows]),
                   "schedule_lag_ms": quantiles(schedule_lag_ms),
                   "peak_rss_bytes": max((s["rss_bytes"] for s in samples), default=0),
                   "mean_backlog_first_half": backlog_first,
                   "mean_backlog_second_half": backlog_second,
                   "initial_ready_ms": initial_ready_ms, "restart_ready_ms": restart_ms,
                   "restart_score_absolute_error": error, "stream_errors": stream_errors,
                   "environment": {"platform": platform.platform(),
                                   "python": platform.python_version(),
                                   "torch": torch.__version__, "logical_cpus": psutil.cpu_count(),
                                   "memory_bytes": psutil.virtual_memory().total},
                   "limitations": ["SSE client receipt measured; browser rendering delay excluded.",
                                   "This is generated load, not a detection efficacy evaluation."]}
        (output / "receipt.json").write_text(json.dumps(receipt, indent=2))
        return receipt
    finally:
        stop.set()
        stop_service()
        client.close()
        service_log.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--seconds", type=int, default=1800)
    parser.add_argument("--rate", type=int, default=10)
    args = parser.parse_args()
    measure(args.bundle, args.output, args.seconds, args.rate)
