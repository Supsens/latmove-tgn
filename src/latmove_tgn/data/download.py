"""Official LANL token acquisition and resumable downloads."""

import hashlib
import json
import os
import re
import shutil
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Protocol

import httpx

TOKEN_ENDPOINT = "https://csr.lanl.gov/data-fence/token"
DATA_ORIGIN = "https://csr.lanl.gov"
INSTITUTIONAL_MIRROR_ORIGIN = "https://lanl.ma.ic.ac.uk/data/cyber1"
DEFAULT_USAGE = (
    "Academic research prototype for temporal graph neural network "
    "lateral-movement detection"
)
APPROVED_FILES = ("auth.txt.gz", "redteam.txt.gz")
CONTENT_RANGE = re.compile(r"bytes (\d+)-(\d+)/(\d+)")
TOKEN_PATH = re.compile(r"[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*={0,2}")


@dataclass(frozen=True, slots=True)
class DownloadReceipt:
    filename: str
    bytes_written: int
    sha256: str


@dataclass(frozen=True, slots=True)
class RangePart:
    index: int
    start: int
    end: int
    path: Path


class DigestState(Protocol):
    def update(self, data: bytes) -> object: ...


def request_download_urls(email: str, usage: str = DEFAULT_USAGE) -> dict[str, str]:
    """Request a short-lived official LANL data-fence token."""

    if not email.strip() or "@" not in email:
        raise ValueError("a valid contact email is required by LANL")
    if not usage.strip():
        raise ValueError("LANL download usage must not be empty")
    response = httpx.get(
        TOKEN_ENDPOINT,
        params={"email": email.strip(), "usage": usage.strip()},
        follow_redirects=True,
        timeout=60.0,
    )
    response.raise_for_status()
    token = response.text.strip()
    if TOKEN_PATH.fullmatch(token) is None:
        raise ValueError("LANL returned an invalid download token")
    return {
        filename: f"{DATA_ORIGIN}/data-fence/{token}/cyber1/{filename}"
        for filename in APPROVED_FILES
    }


def institutional_mirror_urls() -> dict[str, str]:
    """Return the direct Imperial College mirror URLs for the LANL release."""

    return {
        filename: f"{INSTITUTIONAL_MIRROR_ORIGIN}/{filename}"
        for filename in APPROVED_FILES
    }


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_resumable(
    url: str,
    destination: Path,
    minimum_free_bytes: int,
) -> DownloadReceipt:
    """Download to a partial file and atomically publish only complete content."""

    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        return DownloadReceipt(destination.name, destination.stat().st_size, _sha256(destination))
    free_bytes = shutil.disk_usage(destination.parent).free
    if free_bytes < minimum_free_bytes:
        raise OSError(
            f"insufficient free disk space: need {minimum_free_bytes}, have {free_bytes}"
        )

    partial = destination.with_suffix(destination.suffix + ".part")
    existing = partial.stat().st_size if partial.exists() else 0
    headers = {"Range": f"bytes={existing}-"} if existing else {}
    expected_total: int | None = None

    with httpx.stream(
        "GET",
        url,
        headers=headers,
        follow_redirects=True,
        timeout=httpx.Timeout(60.0, read=300.0),
    ) as response:
        response.raise_for_status()
        is_partial = response.status_code == httpx.codes.PARTIAL_CONTENT
        if is_partial:
            match = CONTENT_RANGE.fullmatch(response.headers.get("Content-Range", ""))
            if match is None:
                raise ValueError("partial response is missing a valid Content-Range")
            start, _end, total = (int(value) for value in match.groups())
            if start != existing:
                raise ValueError(
                    f"resume offset mismatch: requested {existing}, server returned {start}"
                )
            expected_total = total
        else:
            existing = 0
            content_length = response.headers.get("Content-Length")
            if content_length is not None:
                expected_total = int(content_length)

        mode = "ab" if is_partial and existing > 0 else "wb"
        with partial.open(mode) as handle:
            for chunk in response.iter_bytes(chunk_size=1024 * 1024):
                if chunk:
                    handle.write(chunk)
            handle.flush()
            os.fsync(handle.fileno())

    actual_size = partial.stat().st_size
    if expected_total is not None and actual_size != expected_total:
        raise ValueError(
            f"incomplete download: expected {expected_total} bytes, received {actual_size}"
        )
    digest = _sha256(partial)
    partial.replace(destination)
    return DownloadReceipt(destination.name, actual_size, digest)


def _remote_size(url: str) -> int:
    response = httpx.get(
        url,
        headers={"Range": "bytes=0-0", "Accept-Encoding": "identity"},
        follow_redirects=True,
        timeout=60.0,
    )
    response.raise_for_status()
    match = CONTENT_RANGE.fullmatch(response.headers.get("Content-Range", ""))
    if response.status_code != httpx.codes.PARTIAL_CONTENT or match is None:
        raise ValueError("server does not provide a valid byte-range response")
    start, end, total = (int(value) for value in match.groups())
    if start != 0 or end != 0 or len(response.content) != 1 or total <= 1:
        raise ValueError("server returned an invalid byte-range size probe")
    return total


def _download_range_once(url: str, part: RangePart, total: int) -> None:
    expected_size = part.end - part.start + 1
    existing = part.path.stat().st_size if part.path.exists() else 0
    if existing > expected_size:
        raise ValueError(f"range part {part.index} is larger than expected")
    if existing == expected_size:
        return
    request_start = part.start + existing
    with httpx.stream(
        "GET",
        url,
        headers={
            "Range": f"bytes={request_start}-{part.end}",
            "Accept-Encoding": "identity",
        },
        follow_redirects=True,
        timeout=httpx.Timeout(60.0, read=300.0),
    ) as response:
        response.raise_for_status()
        match = CONTENT_RANGE.fullmatch(response.headers.get("Content-Range", ""))
        if response.status_code != httpx.codes.PARTIAL_CONTENT or match is None:
            raise ValueError(f"range part {part.index} has no valid Content-Range")
        start, end, response_total = (int(value) for value in match.groups())
        if (start, end, response_total) != (request_start, part.end, total):
            raise ValueError(f"range part {part.index} response does not match request")
        mode = "ab" if existing else "wb"
        with part.path.open(mode) as handle:
            try:
                for chunk in response.iter_bytes(chunk_size=1024 * 1024):
                    if chunk:
                        handle.write(chunk)
            finally:
                handle.flush()
                os.fsync(handle.fileno())
    if part.path.stat().st_size != expected_size:
        raise ValueError(f"range part {part.index} is incomplete")


def _download_range(url: str, part: RangePart, total: int) -> None:
    attempts = 5
    for attempt in range(attempts):
        try:
            _download_range_once(url, part, total)
            return
        except httpx.TransportError:
            if attempt == attempts - 1:
                raise
            time.sleep(min(2**attempt, 8))


def _copy_with_digest(
    source: Path, target: BinaryIO, digest: DigestState
) -> int:
    written = 0
    with source.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            target.write(chunk)
            digest.update(chunk)
            written += len(chunk)
    return written


def download_parallel_resumable(
    url: str,
    destination: Path,
    minimum_free_bytes: int,
    connections: int = 8,
    chunk_size_bytes: int | None = None,
    progress: Callable[[int, int], None] | None = None,
) -> DownloadReceipt:
    """Resume a large official file through independently validated ranges."""

    if connections < 2:
        raise ValueError("parallel download requires at least two connections")
    if chunk_size_bytes is not None and chunk_size_bytes <= 0:
        raise ValueError("chunk_size_bytes must be positive")
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        return DownloadReceipt(destination.name, destination.stat().st_size, _sha256(destination))
    total = _remote_size(url)
    partial = destination.with_suffix(destination.suffix + ".part")
    prefix_size = partial.stat().st_size if partial.exists() else 0
    if prefix_size > total:
        raise ValueError("existing partial prefix is larger than the remote file")
    required_space = max(minimum_free_bytes, 2 * (total - prefix_size))
    free_bytes = shutil.disk_usage(destination.parent).free
    if free_bytes < required_space:
        raise OSError(
            f"insufficient free disk space: need {required_space}, have {free_bytes}"
        )
    if prefix_size == total:
        digest = _sha256(partial)
        partial.replace(destination)
        return DownloadReceipt(destination.name, total, digest)

    remaining = total - prefix_size
    part_size = chunk_size_bytes or (remaining + connections - 1) // connections
    parts = tuple(
        RangePart(
            index=index,
            start=prefix_size + index * part_size,
            end=min(total - 1, prefix_size + (index + 1) * part_size - 1),
            path=destination.with_name(f"{destination.name}.segment-{index:03d}.part"),
        )
        for index in range((remaining + part_size - 1) // part_size)
        if prefix_size + index * part_size < total
    )
    parts_manifest = destination.with_name(f"{destination.name}.parts.json")
    manifest_data = {
        "remote_size": total,
        "prefix_size": prefix_size,
        "part_size": part_size,
        "part_count": len(parts),
    }
    if parts_manifest.exists():
        existing_manifest = json.loads(parts_manifest.read_text(encoding="utf-8"))
        if existing_manifest != manifest_data:
            raise ValueError("existing range-part manifest does not match this download")
    else:
        existing_parts = tuple(destination.parent.glob(f"{destination.name}.segment-*.part"))
        if existing_parts:
            raise ValueError("range parts exist without a resume manifest")
        temporary_manifest = parts_manifest.with_suffix(parts_manifest.suffix + ".tmp")
        temporary_manifest.write_text(
            json.dumps(manifest_data, indent=2, sort_keys=True),
            encoding="utf-8",
        )
        temporary_manifest.replace(parts_manifest)

    with ThreadPoolExecutor(max_workers=min(connections, len(parts))) as executor:
        futures = {
            executor.submit(_download_range, url, part, total): part
            for part in parts
        }
        for completed, future in enumerate(as_completed(futures), start=1):
            future.result()
            if progress is not None:
                progress(completed, len(parts))

    assembling = destination.with_suffix(destination.suffix + ".assembling")
    digest_state = hashlib.sha256()
    assembled_size = 0
    try:
        with assembling.open("wb") as output:
            if partial.exists():
                assembled_size += _copy_with_digest(partial, output, digest_state)
            for part in parts:
                assembled_size += _copy_with_digest(part.path, output, digest_state)
            output.flush()
            os.fsync(output.fileno())
        if assembled_size != total:
            raise ValueError(
                f"assembled download has {assembled_size} bytes; expected {total}"
            )
        assembling.replace(destination)
    except Exception:
        assembling.unlink(missing_ok=True)
        raise
    partial.unlink(missing_ok=True)
    for part in parts:
        part.path.unlink(missing_ok=True)
    parts_manifest.unlink(missing_ok=True)
    return DownloadReceipt(destination.name, total, digest_state.hexdigest())
