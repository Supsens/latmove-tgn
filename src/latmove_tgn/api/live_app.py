"""Start with uvicorn latmove_tgn.api.live_app:create_app --factory --workers 1."""

import asyncio
import contextlib
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from latmove_tgn.api.live_routes import live_router
from latmove_tgn.streaming.bundle import InferenceBundle
from latmove_tgn.streaming.engine import StreamEngine


def create_app(*, engine=None, write_token=None, read_token=None):
    write_token = write_token or os.environ.get("LATMOVE_WRITE_TOKEN")
    read_token = read_token or os.environ.get("LATMOVE_READ_TOKEN")
    if not write_token or not read_token or write_token == read_token:
        raise ValueError("distinct LATMOVE_WRITE_TOKEN and LATMOVE_READ_TOKEN are required")
    if engine is None:
        engine = StreamEngine(
            Path(os.environ["LATMOVE_JOURNAL"]),
            InferenceBundle(Path(os.environ["LATMOVE_BUNDLE"])),
            os.environ["LATMOVE_ENVIRONMENT"],
            lateness_seconds=float(os.environ.get("LATMOVE_LATENESS_SECONDS", "2")),
            mode=os.environ.get("LATMOVE_MODE", "live"))

    @asynccontextmanager
    async def lifespan(app):
        async def work():
            while True:
                try:
                    await asyncio.to_thread(engine.process_ready)
                except Exception:
                    logging.getLogger(__name__).exception(
                        "live scoring halted; inspect /live/health")
                    return
                await asyncio.sleep(.1)
        task = asyncio.create_task(work())
        try:
            yield
        finally:
            # Let any in-flight thread finish before closing its SQLite connection.
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
            await asyncio.to_thread(engine.close)

    app = FastAPI(title="LatMove frozen live inference", lifespan=lifespan)
    app.state.engine = engine
    app.add_middleware(CORSMiddleware, allow_origins=os.environ.get(
        "LATMOVE_CORS_ORIGINS", "http://127.0.0.1:3000,http://127.0.0.1:3013").split(","),
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type", "Last-Event-ID"])
    app.include_router(live_router(engine, write_token, read_token))
    return app
