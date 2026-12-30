"""Run Tracepoint, a local, offline-first analyst console, at http://127.0.0.1:8025."""

from __future__ import annotations

import argparse
import re
import asyncio
import hashlib
import json
import os
import socket
import sys
import webbrowser
from http.client import HTTPConnection
from http.client import HTTPException as ClientHTTPError
from ipaddress import ip_address
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.responses import FileResponse, JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from scripts.ops_ingest import create_ingest_router
from scripts.ops_store import create_ops_router
from scripts.windows_export import windows_router

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "demo" / "ops-console"
DEFAULT_DB = ROOT / "runtime" / "tracepoint" / "operations.sqlite"
SEED = ROOT / "demo" / "ops-data" / "seed.json"
BUNDLE = ROOT / "artifacts" / "windows-trained-prototype" / "bundle"
LEGACY = ROOT / "runtime" / "analyst" / "reviews.sqlite"
STUDY = ROOT / "delivery" / "continuity-edition" / "Tracepoint-Study.html"
OBSERVED_STUDY = ROOT / "delivery" / "observed-edition" / "Tracepoint-Paths.html"
JOURNAL_STUDY = ROOT / "delivery" / "journal" / "Tracepoint-Paths.html"
ATLAS_STUDY = ROOT / "delivery" / "atlas" / "Tracepoint-Atlas.html"
STUDY_CSP = re.compile(r'<meta http-equiv="Content-Security-Policy" content="([^"]+)">')
PORT = 8025  # Coexists with the previous-generation research workbench on 8024.
# Digest of the canonical seed generated from the verified LANL parquet and flags.
_SEED_SHA = "8599d3cd0b626aa87d7a8d18869dd88ced84f5b967d8e1de7520dcc403b89948"
_CSP = ("default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; font-src 'self'; connect-src 'self'; "
        "frame-ancestors 'none'; base-uri 'none'; form-action 'self'")


def verify_shipped_evidence(path: Path) -> None:
    payload = json.loads(path.read_text(encoding="utf-8"))
    canonical = json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    if hashlib.sha256(canonical.encode("ascii")).hexdigest() != _SEED_SHA:
        raise ValueError("Shipped replay fingerprint mismatch. Restore or regenerate the "
                         "verified seed with python -m scripts.prepare_ops_replay.")


def journal_id(path: Path) -> str:
    location = os.path.normcase(os.fspath(path.resolve())).encode("utf-8")
    return hashlib.sha256(b"tracepoint/journal/v1:" + location).hexdigest()


def atlas_available() -> bool:
    """Older workstations and private pilots must work without the research file."""
    try:
        with ATLAS_STUDY.open(encoding="utf-8") as stream:
            return STUDY_CSP.search(stream.read(8192)) is not None
    except (OSError, UnicodeError):
        return False


def create_app(*, db_path: Path = DEFAULT_DB, seed_path: Path = SEED,
               bundle_path: Path = BUNDLE, pilot_dir: Path | None = None,
               pilot_consent: bool = False) -> FastAPI:
    """Build an operations-only API; a custom DB never imports the user's journal."""
    if (pilot_dir is None) != (not pilot_consent):
        raise ValueError("Pilot requires a private directory and explicit opt in to sanitized input")
    app = FastAPI(title="Tracepoint", docs_url=None, redoc_url=None, openapi_url=None)
    pilot = pilot_dir is not None
    if pilot:
        from scripts.tracepoint_pilot import PilotSpool, pilot_directory

        if db_path != DEFAULT_DB:
            raise ValueError("Use a dedicated pilot directory, not --db or --review-db")
        private = PilotSpool(pilot_directory(pilot_dir, ROOT.resolve()))
        db_path = private.db
        app.include_router(private.router())
        app.include_router(create_ops_router(db_path, seed=None))
    else:
        if seed_path.resolve() == SEED.resolve():
            verify_shipped_evidence(seed_path)
        legacy = LEGACY if db_path.resolve() == DEFAULT_DB.resolve() and LEGACY.is_file() else None
        app.include_router(create_ops_router(db_path, seed_path, legacy_db=legacy))
        app.include_router(create_ingest_router(db_path, bundle_path))
        app.include_router(windows_router(db_path))

    @app.middleware("http")
    async def local_boundaries(request: Request, call_next):
        if pilot:
            try:
                local = request.client is not None and ip_address(request.client.host).is_loopback
            except ValueError:
                local = False
            if not local or request.headers.get("sec-fetch-site") == "cross-site":
                return JSONResponse({"detail": "Pilot requires a loopback peer."}, 403)
        origin = request.headers.get("origin")
        # Reject cross-site requests early; each write route also requires a local peer
        # and an explicit matching Origin, including for non-browser integrations.
        if request.method not in ("GET", "HEAD", "OPTIONS") and (
            (origin is not None and origin != str(request.base_url).rstrip("/"))
            or request.headers.get("sec-fetch-site") == "cross-site"
        ):
            return JSONResponse({"detail": "Only same-origin local writes are accepted."}, 403)
        response = await call_next(request)
        response.headers.update({"X-Content-Type-Options": "nosniff",
                                 "Content-Security-Policy": response.headers.get("Content-Security-Policy", _CSP),
                                 "Referrer-Policy": "no-referrer",
                                 "Cache-Control": "no-store"})
        return response

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.get("/")
    def index():
        if not pilot and atlas_available():
            html = (UI / "index.html").read_text(encoding="utf-8")
            return HTMLResponse(html.replace("<html ", '<html data-atlas="available" ', 1))
        return FileResponse(UI / "index.html", media_type="text/html")

    if not pilot:
        def study_page(path):
            if not path.is_file():
                raise HTTPException(404, "Archived study unavailable")
            html = path.read_text(encoding="utf-8")
            match = STUDY_CSP.search(html)
            from fastapi.responses import HTMLResponse

            html = path.read_text(encoding="utf-8")
            match = re.search(r'<meta http-equiv="Content-Security-Policy" content="([^"]+)">', html)
            if match is None:
                raise HTTPException(503, "Study build is incomplete")
            return HTMLResponse(html, headers={"Content-Security-Policy":
                                match.group(1) + "; frame-ancestors 'none'"})

        @app.get("/research/continuity")
        def continuity_study():
            return study_page(STUDY)

        @app.get("/research/observed")
        def observed_study():
            return study_page(JOURNAL_STUDY if JOURNAL_STUDY.is_file() else OBSERVED_STUDY)

        @app.get("/research/atlas")
        def atlas_study():
            return study_page(ATLAS_STUDY)

    @app.get("/api/ops/example-log")
    def example_log():
        """Only the bundled sanitized demonstration input, never a runtime journal."""
        if pilot:
            raise HTTPException(404, "The demo example is not part of the pilot")
        return FileResponse(ROOT / "demo/ops-data/recorded-example.jsonl",
                            media_type="application/x-ndjson", filename="recorded-example.jsonl")

    # No directory mount: research exports, raw seed, journals and frontend tests are private.
    @app.get("/assets/{name}")
    def asset(name: str):
        media = {".css": "text/css", ".mjs": "text/javascript", ".js": "text/javascript",
                 ".svg": "image/svg+xml", ".woff2": "font/woff2", ".ico": "image/x-icon"}
        path = (UI / name).resolve()
        if path.parent != UI.resolve() or path.suffix not in media or not path.is_file():
            raise HTTPException(404, "Asset not found")
        return FileResponse(path, media_type=media[path.suffix])

    @app.get("/api/ops/health")
    def health():
        if pilot:
            return {"service": "tracepoint", "status": "ready", "mode": "pilot",
                    "journal_id": journal_id(db_path)}
        return {"service": "tracepoint", "status": "ready", "journal_id": journal_id(db_path)}

    return app


def _existing_instance(port: int, expected_db: Path, *, pilot: bool = False) -> bool:
    connection = HTTPConnection("127.0.0.1", port, timeout=2)
    try:
        # Local only, no system proxies and no following redirects from a different service.
        connection.request("GET", "/api/ops/health")
        with connection.getresponse() as result:
            if result.status != 200:
                return False
            receipt = json.loads(result.read(512))
            return (receipt.get("service") == "tracepoint"
                    and (receipt.get("mode") == "pilot") == pilot
                    and receipt.get("journal_id") == journal_id(expected_db))
    except (OSError, ClientHTTPError, ValueError, AttributeError):
        return False
    finally:
        connection.close()


async def serve(port: int, db: Path, open_browser: bool, *, pilot_dir: Path | None = None,
                pilot_consent: bool = False, atlas: bool = False) -> int:
    url = f"http://127.0.0.1:{port}/"
    if atlas:
        if pilot_dir is not None:
            raise ValueError("Atlas is unavailable in private pilot mode.")
        if not atlas_available():
            raise ValueError("Atlas is missing or incomplete. Extract the full Atlas package.")
        url += "research/atlas"
                pilot_consent: bool = False) -> int:
    url = f"http://127.0.0.1:{port}/"
    pilot = pilot_dir is not None
    journal = db
    if pilot:
        from scripts.tracepoint_pilot import pilot_directory

        journal = pilot_directory(pilot_dir, ROOT.resolve()) / "operations.sqlite"
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        try:
            listener.bind(("127.0.0.1", port))
        except OSError:
            if _existing_instance(port, journal, pilot=pilot):
                print(f"Tracepoint is already running at {url}", flush=True)
                if open_browser:
                    webbrowser.open(url)
                return 0
            print(f"Cannot use port {port}. Choose another with --port PORT.", file=sys.stderr)
            return 1
        app = create_app(db_path=db, pilot_dir=pilot_dir, pilot_consent=pilot_consent)
        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1",
                                               port=port, proxy_headers=False, access_log=False,
                                               timeout_graceful_shutdown=5))

        async def when_ready():
            while not server.started:
                await asyncio.sleep(0.1)
            mode = "pilot" if pilot else "demo"
            print(f"Tracepoint ({mode}): {url}  |  Journal: {journal.resolve()}", flush=True)
            if open_browser:
                await asyncio.to_thread(webbrowser.open, url)

        announce = asyncio.create_task(when_ready())
        try:
            await server.serve(sockets=[listener])
        finally:
            announce.cancel()
        return 0 if server.started else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--db", "--review-db", type=Path, default=DEFAULT_DB,
                        help="Use an independent operations journal (no legacy import).")
    parser.add_argument("--no-browser", action="store_true", help="Do not open a browser window.")
    parser.add_argument("--atlas", action="store_true", help="Open Atlas in the demo workspace.")
    parser.add_argument("--pilot-dir", type=Path,
                        help="Absolute, approved private local directory for passive spool intake.")
    parser.add_argument("--accept-sanitized-input", action="store_true",
                        help="Opt in to using only authorized and pseudonymized auth JSONL.")
    parser.add_argument("--legacy-auth-shadow-replay", metavar="SEGMENT.JSONL",
                        help="Replay one finalized pilot segment with the legacy model, then exit.")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    if bool(args.pilot_dir) != args.accept_sanitized_input:
        parser.error("Pilot requires both --pilot-dir and --accept-sanitized-input")
    if args.atlas and args.pilot_dir is not None:
        parser.error("Atlas is unavailable in private pilot mode.")
    if os.environ.get("TRACEPOINT_REQUIRE_PILOT") == "1" and args.pilot_dir is None:
        parser.error("This launcher only opens an explicitly opted-in pilot workspace")
    if args.legacy_auth_shadow_replay is not None:
        if args.pilot_dir is None or args.db != DEFAULT_DB:
            parser.error("Shadow replay requires an explicitly opted-in pilot folder (no --db)")
        from scripts.tracepoint_pilot import legacy_shadow_replay, pilot_directory

        try:
            private = pilot_directory(args.pilot_dir, ROOT.resolve())
            summary = legacy_shadow_replay(private, args.legacy_auth_shadow_replay, BUNDLE)
        except ValueError as exc:
            parser.exit(1, str(exc) + "\n")
        except (OSError, ImportError, RuntimeError):
            parser.exit(1, "Legacy shadow replay unavailable; check the local source and pinned model.\n")
        print(json.dumps(summary, indent=2, allow_nan=False))
        return 0
    try:
        return asyncio.run(serve(args.port, args.db, not args.no_browser,
                                 pilot_dir=args.pilot_dir,
                                 pilot_consent=args.accept_sanitized_input, atlas=args.atlas))
                                 pilot_consent=args.accept_sanitized_input))
    except (OSError, ValueError) as exc:
        parser.exit(1, str(exc) + "\n")
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
