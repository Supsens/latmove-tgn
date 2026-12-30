"""One-command loopback replay through the project's frozen authentication TGN."""

from __future__ import annotations

import argparse
import asyncio
import logging
import uuid
import webbrowser
from contextlib import asynccontextmanager
from pathlib import Path
from time import perf_counter
from typing import Any

import torch
import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from latmove_tgn.api.live_schemas import LiveEvent
from latmove_tgn.streaming.bundle import InferenceBundle
from latmove_tgn.streaming.engine import StreamEngine
from scripts.analyst_queue import create_analyst_router
from scripts.lab_evidence import load_corrected_control
from scripts.mentor_results import FILES, build_reports, csv_text

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "demo" / "computer-lab"
ENVIRONMENT = "computer-lab"


def replay(bundle_path: Path, journal: Path, host_count: int) -> dict[str, Any]:
    """Score a deterministic stream of simulated routine authentication logs."""
    if not 12 <= host_count <= 32:
        raise ValueError("The lab supports 12 to 32 simulated computers")
    bundle = InferenceBundle(bundle_path)
    hosts = [f"PC-{index + 1:02d}" for index in range(host_count)]
    warmup = bundle.manifest.warm_up_events
    count = warmup + host_count * 10
    origin = 1_760_000_000_000_000
    auth_types = tuple(bundle.manifest.authentication_types)
    logon_types = tuple(bundle.manifest.logon_types)
    engine = StreamEngine(journal, bundle, ENVIRONMENT, mode="demonstration", lateness_seconds=0)
    sequence = 0
    timestamp = origin
    try:
        for size in (warmup, host_count * 10):
            for offset in range(0, size, host_count):
                timestamp += 1_000_000
                for index in range(min(size - offset, host_count)):
                    sequence += 1
                    # Local records only. No hostnames here are resolved on the network.
                    step = 1 + (offset // host_count * 3 + index // 4) % (host_count - 1)
                    # Padded external IDs keep canonical order within a timestamp.
                    event = LiveEvent(
                        environment_id=ENVIRONMENT,
                        producer_id="simulated-authentication",
                        external_event_id=f"record-{sequence:05d}",
                        event_time_us=timestamp,
                        timestamp_resolution_us=1_000_000,
                        clock_provenance="deterministic demo clock",
                        source_host=hosts[index],
                        destination_host=hosts[(index + step) % host_count],
                        user=f"demo-account-{index + 1:02d}",
                        authentication_type=(
                            auth_types[index % len(auth_types)] if auth_types else None
                        ),
                        logon_type=logon_types[index % len(logon_types)] if logon_types else None,
                        outcome="failure" if sequence % 13 == 0 else "success",
                        connector_version="local-simulated-auth-v1",
                        original_event_ref=f"demo-auth:{sequence}",
                    )
                    engine.ingest(event)
                engine.process_ready()
        rows = engine.decisions(limit=1000)
        while len(rows) < count:
            more = engine.decisions(after=rows[-1]["processing_sequence"], limit=1000)
            if not more:
                raise RuntimeError("demo did not score every event")
            rows.extend(more)
        if len(rows) != count or engine.health()["counts"].get("scored") != count:
            raise RuntimeError("demo journal contains an unexpected event count")
        return {
            "hosts": hosts,
            "scored": count,
            "warm_up_count": warmup,
            "model": bundle.manifest.model_name,
            "bundle_hash": bundle.bundle_hash,
            "threshold": bundle.manifest.threshold,
            "events": rows,
        }
    finally:
        engine.close()


def create_lab(
    bundle: Path, journal: Path, host_count: int, *, export_dir: Path | None = None,
    review_db: Path | None = None,
) -> FastAPI:
    """Expose a read-only dashboard while the replay is scored in the background."""
    state: dict[str, Any] = {"status": "scoring"}
    evidence: dict[str, Any] = {}
    errors: dict[str, str] = {}

    async def work() -> None:
        try:
            result = await asyncio.to_thread(replay, bundle, journal, host_count)
            state.update(result, status="ready")
        except Exception:
            logging.exception("Computer lab replay failed")
            state.update(status="error")

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        try:
            tables, failures = await asyncio.to_thread(
                build_reports, ROOT, export_dir or ROOT / "results_mentor",
            )
            evidence.update(tables)
            errors.update(failures)
        except OSError:
            logging.exception("Could not write mentor reports")
            errors.update(dict.fromkeys(FILES, "Could not write results; check folder access."))
        task = asyncio.create_task(work())
        try:
            yield
        finally:
            await task

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    local_reviews = review_db or ROOT / "runtime/analyst/reviews.sqlite"
    app.include_router(create_analyst_router(ROOT, local_reviews))

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(ASSETS / "analyst.html", headers={"Cache-Control": "no-store"})

    @app.get("/results")
    def results_screen() -> FileResponse:
        return FileResponse(ASSETS / "results.html", headers={"Cache-Control": "no-store"})

    @app.get("/replay")
    def replay_screen() -> FileResponse:
        return FileResponse(ASSETS / "index.html", headers={"Cache-Control": "no-store"})

    def study_data(study: str) -> dict[str, Any]:
        if study not in FILES:
            raise HTTPException(status_code=404, detail="Unknown study")
        if study not in evidence:
            raise HTTPException(status_code=503, detail=errors.get(study, "Evidence unavailable"))
        return evidence[study]

    @app.get("/api/evidence/{study}")
    def study_evidence(study: str) -> JSONResponse:
        return JSONResponse(study_data(study), headers={"Cache-Control": "no-store"})

    @app.get("/exports/{study}.csv")
    def study_csv(study: str) -> Response:
        content = csv_text(study, study_data(study))
        return Response(content, media_type="text/csv", headers={
            "Content-Disposition": f'attachment; filename="{FILES[study]}"',
            "Cache-Control": "no-store",
        })

    @app.get("/api/recalculate/paired-validation")
    def recalculate_paired() -> JSONResponse:
        start = perf_counter()
        try:
            result = load_corrected_control(ROOT)
            if result.get("verification_mode") != "per_event":
                raise ValueError("The per-event prediction files are unavailable.")
        except (ValueError, KeyError, OSError) as exc:
            message = "Could not verify the saved scores"
            raise HTTPException(status_code=503, detail=message) from exc
        return JSONResponse({
            "verification_mode": result["verification_mode"],
            "seed_count": len(result["seeds"]),
            "unique_validation_events": result["sample_sizes"]["validation_events"],
            "reused_ap": result["means"]["reused_ap"],
            "recomputed_ap": result["means"]["recomputed_ap"],
            "calculation_ms": (perf_counter() - start) * 1000,
        }, headers={"Cache-Control": "no-store"})

    @app.get("/api/demo")
    def data() -> JSONResponse:
        snapshot = dict(state)
        if snapshot["status"] == "ready":
            snapshot["events"] = [event for event in snapshot["events"] if not event["warm_up"]]
        return JSONResponse(snapshot, headers={"Cache-Control": "no-store"})

    app.mount("/assets", StaticFiles(directory=ASSETS), name="assets")
    return app


async def serve(
    port: int, host_count: int, open_browser: bool, review_db: Path | None = None,
) -> int:
    torch.set_num_threads(1)
    bundle = ROOT / "artifacts/windows-trained-prototype/bundle"
    journal = ROOT / ".build/computer-lab" / uuid.uuid4().hex / "lab.sqlite"
    server = uvicorn.Server(uvicorn.Config(
        create_lab(bundle, journal, host_count, review_db=review_db), host="127.0.0.1", port=port,
        access_log=False, timeout_graceful_shutdown=5,
    ))

    async def browser() -> None:
        while not server.started:
            await asyncio.sleep(0.1)
        await asyncio.to_thread(webbrowser.open, f"http://127.0.0.1:{port}/")

    task = asyncio.create_task(browser()) if open_browser else None
    try:
        await server.serve()
    finally:
        if task is not None:
            task.cancel()
    return 0 if server.started else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hosts", type=int, choices=range(12, 33), default=16)
    parser.add_argument("--port", type=int, default=8024)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--review-db", type=Path, help="Use a separate local analyst journal")
    args = parser.parse_args()
    try:
        runner = serve(args.port, args.hosts, not args.no_browser, args.review_db)
        raise SystemExit(asyncio.run(runner))
    except KeyboardInterrupt:
        pass
