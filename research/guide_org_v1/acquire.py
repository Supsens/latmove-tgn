"""Acquire the fixed physical-order prefix of Microsoft's public GUIDE training CSV.

Online (only the pinned, official training file):
    uv tool run --with six --with pyarrow==25.0.1 --with stream-unzip \
      --from kaggle==2.2.5 python research/guide_org_v1/acquire.py

Offline (verified local copy, or small fixtures with --rows):
    python research/guide_org_v1/acquire.py --input PATH/TO/GUIDE_Train.csv
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import sys
import tempfile
import time
from datetime import UTC, datetime
from itertools import chain
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

OWNER = "Microsoft"
SLUG = "microsoft-security-incident-prediction"
VERSION = 2
PUBLISHED_FILE = "GUIDE_Train.csv"
DATASET_URI = f"https://www.kaggle.com/datasets/{OWNER}/{SLUG}/versions/{VERSION}"
SAMPLE_ROWS = 1_000_000
READ_CHUNK = 1 << 20
ROW_GROUP_SIZE = 50_000
FIELDS = frozenset({
    "OrgId", "IncidentId", "AlertId", "Timestamp", "Category", "EntityType",
    "DeviceId", "AccountSid", "DetectorId", "IncidentGrade",
})


class IntakeError(Exception):
    """An intake error whose message contains no source data or secrets."""


class ChunkStream(io.RawIOBase):
    """Bridge a byte-chunk iterator to BufferedReader without staging the CSV."""

    def __init__(self, chunks):
        super().__init__()
        self.chunks = iter(chunks)
        self.pending = memoryview(b"")

    def readable(self):
        return True

    def readinto(self, target):
        while not self.pending:
            self.pending = memoryview(next(self.chunks, b""))
            if not self.pending:
                return 0
        length = min(len(self.pending), len(target))
        target[:length] = self.pending[:length]
        self.pending = self.pending[length:]
        return length


def sample_csv(stream, output: Path, limit: int) -> dict:
    prefix_digest = hashlib.sha256()
    prefix_size = 0

    def decoded_lines():
        nonlocal prefix_size
        for raw in stream:
            prefix_digest.update(raw)
            prefix_size += len(raw)
            yield raw.decode("utf-8-sig" if prefix_size == len(raw) else "utf-8")

    reader = csv.reader(decoded_lines(), strict=True)
    header = next(reader, None)
    if not header or not FIELDS.issubset(header) or len(set(header)) != len(header):
        raise IntakeError("training CSV header has missing or duplicate column names")
    selected = [(i, name) for i, name in enumerate(header) if name in FIELDS]
    schema = pa.schema([(name, pa.string()) for _, name in selected])
    indexes = [i for i, _ in selected]
    count = 0
    with pq.ParquetWriter(output, schema, compression="zstd") as writer:
        while count < limit:
            columns = [[] for _ in indexes]
            for _ in range(min(ROW_GROUP_SIZE, limit - count)):
                row = next(reader, None)
                if row is None:
                    raise IntakeError(f"expected {limit} data rows; received {count}")
                count += 1
                if len(row) != len(header):
                    raise IntakeError(f"wrong column count at CSV data ordinal {count}")
                for index, destination in zip(indexes, columns, strict=True):
                    destination.append(row[index])
            writer.write_batch(pa.record_batch(columns, schema=schema))
            if limit == SAMPLE_ROWS and count % 100_000 == 0:
                print(f"Retained {count:,}/{limit:,} CSV data rows", file=sys.stderr, flush=True)
    with output.open("rb") as result:
        parquet_hash = hashlib.file_digest(result, "sha256").hexdigest()
    return {
        "row_count": count,
        "first_row_ordinal": 1,
        "last_row_ordinal": count,
        "sampling": (
            "first CSV data records in file order; header excluded; no row or label filters"
        ),
        "source_csv_columns": header,
        "parquet_columns": [{"name": field.name, "type": "string"} for field in schema],
        "empty_field_policy": "preserve empty strings",
        "csv_prefix_sha256": prefix_digest.hexdigest(),
        "csv_prefix_bytes": prefix_size,
        "csv_prefix_digest_scope": (
            "original uncompressed CSV bytes: header through last sampled record inclusive"
        ),
        "parquet_sha256": parquet_hash,
    }


def download_official(output: Path, limit: int) -> dict:
    import requests
    from kaggle.api.kaggle_api_extended import ApiDownloadDatasetRequest, KaggleApi

    api = KaggleApi()
    api.authenticate()
    files = api.dataset_list_files(f"{OWNER}/{SLUG}/{VERSION}").files
    source_file = next((item for item in files if item.name == PUBLISHED_FILE), None)
    if source_file is None:
        raise IntakeError("official pinned dataset version does not list the training CSV")
    request = ApiDownloadDatasetRequest()
    request.owner_slug = OWNER
    request.dataset_slug = SLUG
    request.dataset_version_number = VERSION
    request.file_name = PUBLISHED_FILE

    def get_response(client):
        for attempt in range(4):
            try:
                return client.datasets.dataset_api_client.download_dataset(request)
            except requests.ConnectionError:
                if attempt == 3:
                    raise
                time.sleep(0.5 * 2**attempt)

    reported_size = getattr(source_file, "total_bytes", None)
    with (
        api.build_kaggle_client() as client,
        get_response(client) as response,
    ):
        response.raise_for_status()
        if (
            response.headers.get("Content-Type", "").startswith("text/csv")
            and reported_size
            and response.headers.get("Content-Length") != str(reported_size)
        ):
            raise IntakeError("training file size does not match pinned dataset metadata")
        chunks = response.iter_content(chunk_size=READ_CHUNK)
        initial = next(chunks, b"")
        chunks = chain((initial,), chunks)
        if initial.startswith(b"PK\x03\x04"):
            from stream_unzip import stream_unzip

            for filename, _, member in stream_unzip(chunks):
                if filename != PUBLISHED_FILE.encode("ascii"):
                    raise IntakeError("unexpected archive member from single-file endpoint")
                with io.BufferedReader(ChunkStream(member), READ_CHUNK) as stream:
                    metadata = sample_csv(stream, output, limit)
                break
            else:
                raise IntakeError("single-file download archive had no training member")
            transport = "zip member over HTTPS"
        else:
            with io.BufferedReader(ChunkStream(chunks), READ_CHUNK) as stream:
                metadata = sample_csv(stream, output, limit)
            transport = "raw CSV over HTTPS"
    return metadata | {
        "source_kind": "official Kaggle public dataset file",
        "source_uri": DATASET_URI,
        "source_file": PUBLISHED_FILE,
        "dataset_version": VERSION,
        "transport": transport,
        "publisher_reported_file_bytes": reported_size,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input", type=Path, help="offline copy named GUIDE_Train.csv; origin is not assumed"
    )
    parser.add_argument("--out-dir", type=Path, default=Path(".build/guide-org-v1"))
    parser.add_argument(
        "--rows", type=int, default=SAMPLE_ROWS,
        help="fixture override; remote intake always uses 1,000,000",
    )
    args = parser.parse_args()
    if args.rows < 1 or (args.input is None and args.rows != SAMPLE_ROWS):
        parser.error("row count must be positive; the official remote sample is fixed at 1,000,000")
    if args.input is not None and args.input.name != PUBLISHED_FILE:
        parser.error(f"offline source must be named {PUBLISHED_FILE}")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    parquet = args.out_dir / "input.parquet"
    source = args.out_dir / "source.json"
    if parquet.exists() or source.exists():
        parser.error("input.parquet or source.json already exists; choose a fresh --out-dir")
    try:
        with tempfile.TemporaryDirectory(prefix=".intake-", dir=args.out_dir) as scratch:
            staged_parquet = Path(scratch) / parquet.name
            staged_source = Path(scratch) / source.name
            if args.input is None:
                metadata = download_official(staged_parquet, args.rows)
            else:
                with args.input.open("rb", buffering=READ_CHUNK) as stream:
                    metadata = sample_csv(stream, staged_parquet, args.rows)
                metadata |= {
                    "source_kind": "caller-provided local file (official provenance not verified)",
                    "source_uri": None,
                    "source_file": args.input.name,
                    "dataset_version": None,
                    "transport": "local CSV",
                }
            metadata["acquired_utc"] = datetime.now(UTC).isoformat()
            staged_source.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
            os.link(staged_source, source)
            try:
                os.link(staged_parquet, parquet)
            except OSError:
                source.unlink()
                raise
    except IntakeError as error:
        parser.exit(1, f"GUIDE intake failed: {error}\n")
    except Exception as error:
        # SDK exceptions may include credential-bearing or signed request URLs.
        status = getattr(getattr(error, "response", None), "status_code", None)
        detail = f"; HTTP {status}" if isinstance(status, int) else ""
        parser.exit(1, f"GUIDE intake failed: {type(error).__name__}{detail}\n")
    print(f"Wrote {metadata['row_count']:,} CSV data rows to {parquet}")


if __name__ == "__main__":
    sys.exit(main())
