"""Multi-connection download of LANL flows.txt.gz (HTTP Range)."""

from __future__ import annotations

import hashlib
import json
import math
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

URL = "https://lanl.ma.ic.ac.uk/data/cyber1/flows.txt.gz"
EXPECTED_SIZE = 1_083_479_100
PART_SIZE = 8 * 1024 * 1024  # 8 MiB — more connections against a slow mirror
WORKERS = 24
TIMEOUT = 120

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
DEST = RAW / "flows.txt.gz"
PART_DIR = RAW / "flows.parts"
RECEIPT = RAW / "download_receipt.json"


def fetch_range(start: int, end: int, dest: Path) -> tuple[int, int, Path]:
    expect = end - start + 1
    if dest.exists() and dest.stat().st_size == expect:
        return start, end, dest
    last_err: Exception | None = None
    for attempt in range(1, 6):
        tmp = dest.with_suffix(".tmp")
        try:
            req = urllib.request.Request(
                URL,
                headers={
                    "Range": f"bytes={start}-{end}",
                    "User-Agent": "MajorProject-downloader/1.0",
                },
            )
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp, tmp.open("wb") as out:
                while True:
                    chunk = resp.read(1024 * 256)
                    if not chunk:
                        break
                    out.write(chunk)
            got = tmp.stat().st_size
            if got != expect:
                raise RuntimeError(f"range {start}-{end}: got {got}, expected {expect}")
            tmp.replace(dest)
            return start, end, dest
        except Exception as exc:
            last_err = exc
            tmp.unlink(missing_ok=True)
            time.sleep(min(2 ** attempt, 16))
    raise RuntimeError(f"range {start}-{end} failed after retries: {last_err}")


def assemble(parts: list[Path], total: int) -> None:
    tmp = DEST.with_suffix(".gz.assembling")
    with tmp.open("wb") as out:
        for p in parts:
            with p.open("rb") as inp:
                while True:
                    chunk = inp.read(1024 * 1024)
                    if not chunk:
                        break
                    out.write(chunk)
    if tmp.stat().st_size != total:
        raise RuntimeError(f"assembled size {tmp.stat().st_size} != {total}")
    tmp.replace(DEST)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def update_receipt(size: int, digest: str) -> None:
    data = {"dataset": "LANL Comprehensive, Multi-Source Cyber-Security Events", "files": []}
    if RECEIPT.exists():
        data = json.loads(RECEIPT.read_text(encoding="utf-8"))
    files = [f for f in data.get("files", []) if f.get("filename") != "flows.txt.gz"]
    files.append({"bytes_written": size, "filename": "flows.txt.gz", "sha256": digest})
    data["files"] = files
    data["source"] = "mirror"
    data["source_page"] = "https://lanl.ma.ic.ac.uk/data/cyber1/"
    RECEIPT.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    RAW.mkdir(parents=True, exist_ok=True)
    PART_DIR.mkdir(parents=True, exist_ok=True)
    leftover = RAW / "flows.txt.gz.part"
    leftover.unlink(missing_ok=True)

    n_parts = math.ceil(EXPECTED_SIZE / PART_SIZE)
    ranges: list[tuple[int, int, Path]] = []
    for i in range(n_parts):
        start = i * PART_SIZE
        end = min(start + PART_SIZE, EXPECTED_SIZE) - 1
        ranges.append((start, end, PART_DIR / f"part-{i:04d}.bin"))

    already = sum(
        1
        for _, _, p in ranges
        if p.exists() and p.stat().st_size > 0
    )
    print(f"parts={n_parts} workers={WORKERS} already={already}", flush=True)
    t0 = time.time()
    done = 0
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futs = [pool.submit(fetch_range, s, e, p) for s, e, p in ranges]
        for fut in as_completed(futs):
            fut.result()
            done += 1
            if done % 8 == 0 or done == n_parts:
                elapsed = max(time.time() - t0, 1e-6)
                bytes_done = min(done * PART_SIZE, EXPECTED_SIZE)
                mbps = (bytes_done / elapsed) / (1024 * 1024)
                print(f"{done}/{n_parts}  ~{mbps:.2f} MiB/s", flush=True)

    ordered = [p for _, _, p in ranges]
    print("assembling...", flush=True)
    assemble(ordered, EXPECTED_SIZE)
    digest = sha256_file(DEST)
    update_receipt(EXPECTED_SIZE, digest)
    print(f"ok {DEST} sha256={digest}", flush=True)
    for p in ordered:
        p.unlink(missing_ok=True)
    PART_DIR.rmdir()
    return 0


if __name__ == "__main__":
    sys.exit(main())
