"""Read only two specific publisher Parquet footers, never a traffic or command record."""

import argparse
import hashlib
import io
import json
from pathlib import Path

import httpx
import pyarrow.parquet as pq

BASE = "https://datasets.uwf.edu/data/"
FILES = [
    "UWF-ZeekData22/parquet/2022-02-06%20-%202022-02-13/"
    "part-00000-df678a79-4a73-452b-8e72-d624b2732f17-c000.snappy.parquet",
    "UWF-HostData25/parquet/2025-07-20%20-%202025-07-27/"
    "part-00000-e6381e49-69e1-4918-ad00-b66cbed702ea-c000.snappy.parquet",
]


def footer(client, path):
    url = BASE + path

    def take(selector, cap):
        with client.stream(
            "GET", url, headers={"Range": "bytes=" + selector, "Accept-Encoding": "identity"}
        ) as reply:
            if reply.status_code != 206 or not reply.headers.get("Content-Range"):
                raise ValueError("publisher range unsupported")
            data = bytearray()
            for block in reply.iter_bytes(chunk_size=65536):
                data.extend(block)
                if len(data) > cap:
                    raise ValueError("Parquet metadata range beyond cap")
            return bytes(data), reply.headers["Content-Range"]

    tail, where = take("-8", 8)
    length = int(where.rsplit("/", 1)[-1])
    if tail[4:] != b"PAR1" or where != f"bytes {length - 8}-{length - 1}/{length}":
        raise ValueError("invalid footer")
    n = int.from_bytes(tail[:4], "little")
    if not 0 < n <= 1024**2:
        raise ValueError("unbounded footer")
    selector = f"{length - 8 - n}-{length - 9}"
    blob, where = take(selector, n)
    if where != f"bytes {selector}/{length}" or len(blob) != n:
        raise ValueError("truncated footer")
    meta = pq.read_metadata(io.BytesIO(b"PAR1" + blob + tail))
    return {
        "url": url,
        "parquet_bytes": length,
        "rows_in_file": meta.num_rows,
        "bytes_requested": len(blob) + 8,
        "footer_sha256": hashlib.sha256(blob + tail).hexdigest(),
        "leaf_columns": meta.schema.names,
        "row_data_accessed": False,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("output", type=Path)
    out = p.parse_args().output
    if out.exists():
        p.error("use a fresh path")
    with httpx.Client(timeout=15) as client:
        rows = [footer(client, f) for f in FILES]
    with out.open("x", encoding="utf-8") as dest:
        json.dump(rows, dest, indent=2)
        dest.write("\n")
    print([(f["rows_in_file"], f["leaf_columns"]) for f in rows])
