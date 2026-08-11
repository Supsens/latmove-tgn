from pathlib import Path

import httpx
import pytest

from latmove_tgn.data.download import (
    DEFAULT_USAGE,
    download_resumable,
    request_download_urls,
)


def test_token_request_builds_only_approved_file_urls(respx_mock) -> None:
    route = respx_mock.get("https://csr.lanl.gov/data-fence/token").mock(
        return_value=httpx.Response(200, text="token-123")
    )
    urls = request_download_urls("researcher@example.test", DEFAULT_USAGE)
    assert route.called
    request = route.calls[0].request
    assert request.url.params["email"] == "researcher@example.test"
    assert request.url.params["usage"] == DEFAULT_USAGE
    assert urls == {
        "auth.txt.gz": (
            "https://csr.lanl.gov/data-fence/token-123/cyber1/auth.txt.gz"
        ),
        "redteam.txt.gz": (
            "https://csr.lanl.gov/data-fence/token-123/cyber1/redteam.txt.gz"
        ),
    }


def test_resume_uses_existing_partial_length(tmp_path: Path, respx_mock) -> None:
    destination = tmp_path / "auth.txt.gz"
    destination.with_suffix(destination.suffix + ".part").write_bytes(b"abc")
    route = respx_mock.get("https://example.test/auth").mock(
        return_value=httpx.Response(
            206,
            headers={"Content-Range": "bytes 3-5/6"},
            content=b"def",
        )
    )
    receipt = download_resumable(
        "https://example.test/auth",
        destination,
        minimum_free_bytes=1,
    )
    assert route.calls[0].request.headers["Range"] == "bytes=3-"
    assert receipt.bytes_written == 6
    assert len(receipt.sha256) == 64
    assert destination.read_bytes() == b"abcdef"
    assert not destination.with_suffix(destination.suffix + ".part").exists()


def test_incomplete_response_keeps_partial_file(tmp_path: Path, respx_mock) -> None:
    destination = tmp_path / "auth.txt.gz"
    respx_mock.get("https://example.test/auth").mock(
        return_value=httpx.Response(
            206,
            headers={"Content-Range": "bytes 0-5/10"},
            content=b"abcdef",
        )
    )
    with pytest.raises(ValueError, match="incomplete"):
        download_resumable("https://example.test/auth", destination, 1)
    assert destination.with_suffix(destination.suffix + ".part").exists()
    assert not destination.exists()


def test_insufficient_space_fails_before_http(tmp_path: Path, respx_mock) -> None:
    route = respx_mock.get("https://example.test/auth").mock(
        return_value=httpx.Response(200, content=b"data")
    )
    with pytest.raises(OSError, match="free disk"):
        download_resumable(
            "https://example.test/auth",
            tmp_path / "auth.txt.gz",
            minimum_free_bytes=10**18,
        )
    assert not route.called
