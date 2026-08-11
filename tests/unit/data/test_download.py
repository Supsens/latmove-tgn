from pathlib import Path

import httpx
import pytest

from latmove_tgn.data.download import (
    DEFAULT_USAGE,
    download_parallel_resumable,
    download_resumable,
    institutional_mirror_urls,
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


def test_current_two_segment_token_path_is_accepted(respx_mock) -> None:
    respx_mock.get("https://csr.lanl.gov/data-fence/token").mock(
        return_value=httpx.Response(200, text="scope-2026/token_value-123=")
    )
    urls = request_download_urls("researcher@example.test", DEFAULT_USAGE)
    assert urls["auth.txt.gz"] == (
        "https://csr.lanl.gov/data-fence/"
        "scope-2026/token_value-123=/cyber1/auth.txt.gz"
    )


def test_institutional_mirror_urls_are_limited_to_approved_files() -> None:
    assert institutional_mirror_urls() == {
        "auth.txt.gz": "https://lanl.ma.ic.ac.uk/data/cyber1/auth.txt.gz",
        "redteam.txt.gz": "https://lanl.ma.ic.ac.uk/data/cyber1/redteam.txt.gz",
    }


@pytest.mark.parametrize("token", ("../secret", "scope//token", "scope/token?x=1"))
def test_unsafe_token_paths_are_rejected(token: str, respx_mock) -> None:
    respx_mock.get("https://csr.lanl.gov/data-fence/token").mock(
        return_value=httpx.Response(200, text=token)
    )
    with pytest.raises(ValueError, match="invalid download token"):
        request_download_urls("researcher@example.test", DEFAULT_USAGE)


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


def test_parallel_download_assembles_existing_prefix_and_validated_ranges(
    tmp_path: Path, respx_mock
) -> None:
    destination = tmp_path / "auth.txt.gz"
    partial = destination.with_suffix(destination.suffix + ".part")
    partial.write_bytes(b"ab")
    url = "https://example.test/auth"
    respx_mock.get(url, headers={"Range": "bytes=0-0"}).mock(
        return_value=httpx.Response(
            206,
            headers={"Content-Range": "bytes 0-0/12"},
            content=b"a",
        )
    )
    respx_mock.get(url, headers={"Range": "bytes=2-6"}).mock(
        return_value=httpx.Response(
            206,
            headers={"Content-Range": "bytes 2-6/12"},
            content=b"cdefg",
        )
    )
    respx_mock.get(url, headers={"Range": "bytes=7-11"}).mock(
        return_value=httpx.Response(
            206,
            headers={"Content-Range": "bytes 7-11/12"},
            content=b"hijkl",
        )
    )
    receipt = download_parallel_resumable(url, destination, 1, connections=2)
    assert destination.read_bytes() == b"abcdefghijkl"
    assert receipt.bytes_written == 12
    assert len(receipt.sha256) == 64
    assert not partial.exists()
    assert not list(tmp_path.glob("*.segment-*.part"))


def test_parallel_download_can_bound_range_chunk_size(tmp_path: Path, respx_mock) -> None:
    destination = tmp_path / "auth.txt.gz"
    url = "https://example.test/auth"
    respx_mock.get(url, headers={"Range": "bytes=0-0"}).mock(
        return_value=httpx.Response(
            206,
            headers={"Content-Range": "bytes 0-0/8"},
            content=b"a",
        )
    )
    for start, end, payload in (
        (0, 2, b"abc"),
        (3, 5, b"def"),
        (6, 7, b"gh"),
    ):
        respx_mock.get(url, headers={"Range": f"bytes={start}-{end}"}).mock(
            return_value=httpx.Response(
                206,
                headers={"Content-Range": f"bytes {start}-{end}/8"},
                content=payload,
            )
        )

    download_parallel_resumable(
        url,
        destination,
        1,
        connections=2,
        chunk_size_bytes=3,
    )

    assert destination.read_bytes() == b"abcdefgh"


def test_parallel_range_retries_transient_transport_failure(
    tmp_path: Path,
    respx_mock,
) -> None:
    destination = tmp_path / "auth.txt.gz"
    url = "https://example.test/auth"
    respx_mock.get(url, headers={"Range": "bytes=0-0"}).mock(
        return_value=httpx.Response(
            206,
            headers={"Content-Range": "bytes 0-0/6"},
            content=b"a",
        )
    )
    retrying = respx_mock.get(url, headers={"Range": "bytes=0-2"}).mock(
        side_effect=[
            httpx.ConnectTimeout("temporary TLS handshake timeout"),
            httpx.Response(
                206,
                headers={"Content-Range": "bytes 0-2/6"},
                content=b"abc",
            ),
        ]
    )
    respx_mock.get(url, headers={"Range": "bytes=3-5"}).mock(
        return_value=httpx.Response(
            206,
            headers={"Content-Range": "bytes 3-5/6"},
            content=b"def",
        )
    )

    download_parallel_resumable(
        url,
        destination,
        1,
        connections=2,
        chunk_size_bytes=3,
    )

    assert retrying.call_count == 2
    assert destination.read_bytes() == b"abcdef"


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
