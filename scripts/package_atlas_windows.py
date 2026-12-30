"""Build the relocatable Windows Atlas workstation and optionally test the extracted copy."""

import argparse
import hashlib
import json
import socket
import subprocess
import tempfile
import time
from http.client import HTTPConnection
from pathlib import Path
from zipfile import ZipFile

from scripts.build_offline_tracepoint import build
from scripts.package_journal_prototype import files as journal_files

ROOT = Path(__file__).resolve().parents[1]
ATLAS = "delivery/atlas/Tracepoint-Atlas.html"
DEFAULT = ROOT / "delivery/atlas/Tracepoint-Atlas-Windows.zip"
WHEELS = ROOT / ".build/tracepoint-offline-wheels-v1"


def files(work):
    """Keep the standard workstation and journal inventory. Add only the viewer and launcher."""
    viewer = ROOT / ATLAS
    with viewer.open(encoding="utf8") as stream:
        head = stream.read(8192)
    if '<meta http-equiv="Content-Security-Policy" content="' not in head:
        raise ValueError("Build the standalone Atlas viewer first.")
    launcher = work / "OPEN-ATLAS.cmd"
    launcher.write_text(
        '@echo off\nsetlocal\ncd /d "%~dp0"\ncall OPEN-TRACEPOINT.cmd --atlas %*\n'
        "exit /b %errorlevel%\n",
        encoding="ascii",
        newline="\r\n",
    )
    yield launcher.name, launcher
    yield ATLAS, viewer
    yield from journal_files()


def package(output=DEFAULT, deps=WHEELS):
    with tempfile.TemporaryDirectory() as tmp:
        build(deps, output, extra_files=files(Path(tmp)))


def check(ok, error):
    if not ok:
        raise ValueError(error)


def verify(archive):
    """Check inventory, then use an isolated temporary database and a free loopback port."""
    with tempfile.TemporaryDirectory(prefix="Atlas test ") as tmp:
        root = Path(tmp)
        with ZipFile(archive) as z:
            hashes = json.loads(z.read("RELEASE-MANIFEST.json"))["sha256"]
            check(len(hashes) + 1 == len(z.infolist()), "Unexpected release members")
            check(
                set(z.namelist()) == set(hashes) | {"RELEASE-MANIFEST.json"}, "Inventory mismatch"
            )
            for name, digest in hashes.items():
                check((root / name).resolve().is_relative_to(root), "Invalid archive path")
                with z.open(name) as f:
                    check(hashlib.file_digest(f, "sha256").hexdigest() == digest, name)
            z.extractall(root)
        check(not (root / "runtime").exists(), "Unexpected runtime data")
        launcher = ["cmd.exe", "/d", "/c", "OPEN-ATLAS.cmd"]
        usage = subprocess.check_output([*launcher, "--help"], cwd=root, timeout=60)
        check(b"--atlas" in usage, "Launcher did not reach the embedded application")
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        database = root / "qa.sqlite"
        args = ["--no-browser", "--db", database.name, "--port", str(port)]
        # Keep the Python process handle for reliable shutdown. Reopening via
        # the batch launcher below must recognize the matching live workspace.
        cmd = [root / "engine/python.exe", "-B", "-m", "scripts.tracepoint", "--atlas", *args]
        server = subprocess.Popen(
            cmd,
            cwd=root,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )

        def fetch(route):
            client = HTTPConnection("127.0.0.1", port, timeout=10)
            try:
                client.request("GET", route)
                with client.getresponse() as response:
                    check(response.status == 200, f"{route} returned {response.status}")
                    return response.read(), response.headers
            finally:
                client.close()

        try:
            deadline = time.monotonic() + 60
            while True:
                if server.poll() is not None:
                    raise RuntimeError(server.communicate()[0].decode(errors="replace"))
                try:
                    status = json.loads(fetch("/api/ops/health")[0])
                    check(status["service"] == "tracepoint", "Unexpected service")
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError("Embedded server did not start") from None
                    time.sleep(0.25)
            output = subprocess.check_output(
                [*launcher, *args], cwd=root, timeout=60, stdin=subprocess.DEVNULL
            )
            check(b"/research/atlas" in output, "Launcher opened the wrong destination")
            html, headers = fetch("/research/atlas")
            check(html == (root / ATLAS).read_text(encoding="utf8").encode(), "Viewer bytes differ")
            csp = headers["Content-Security-Policy"]
            check("frame-ancestors 'none'" in csp and "sha256-" in csp, "Missing Atlas CSP")
            check(b'data-atlas="available"' in fetch("/")[0], "Atlas link unavailable")
            check(b"/research/atlas" in fetch("/assets/views.mjs")[0], "Missing UI link")
            for path in ("/research/observed", "/research/continuity"):
                fetch(path)
            workspace = json.loads(fetch("/api/ops/workspace")[0])
            check(workspace["summary"]["alerts"] == 7 and database.is_file(), "Demo did not load")
            check(not (root / "runtime").exists(), "Unexpected default journal")
        finally:
            server.terminate()
            server.communicate(timeout=20)
        print(f"Verified {len(hashes):,} release files, launcher, Atlas, prior viewers and demo.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT)
    parser.add_argument("--deps", type=Path, default=WHEELS)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(
        "--verify", action="store_true", help="Test the extracted package after building"
    )
    modes.add_argument("--verify-only", action="store_true", help="Test an existing --out archive")
    args = parser.parse_args()
    if not args.verify_only:
        package(args.out, args.deps)
    if args.verify or args.verify_only:
        verify(args.out)
