"""Official LANL token acquisition and resumable downloads."""

import hashlib
import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

import httpx

TOKEN_ENDPOINT = "https://csr.lanl.gov/data-fence/token"
DATA_ORIGIN = "https://csr.lanl.gov"
DEFAULT_USAGE = (
    "Academic research prototype for temporal graph neural network "
    "lateral-movement detection"
)
APPROVED_FILES = ("auth.txt.gz", "redteam.txt.gz")
CONTENT_RANGE = re.compile(r"bytes (\d+)-(\d+)/(\d+)")


@dataclass(frozen=True, slots=True)
class DownloadReceipt:
    filename: str
    bytes_written: int
    sha256: str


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
    token = response.text.strip().strip("/")
    if not token or "/" in token or "\\" in token:
        raise ValueError("LANL returned an invalid download token")
    return {
        filename: f"{DATA_ORIGIN}/data-fence/{token}/cyber1/{filename}"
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
