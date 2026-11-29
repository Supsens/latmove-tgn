"""Authenticated ingestion and read-only, resumable decision publication."""

import asyncio
import hmac
import json

from fastapi import APIRouter, Header, HTTPException, Query, Request
from fastapi.responses import StreamingResponse

from latmove_tgn.api.live_schemas import LiveEvent
from latmove_tgn.streaming.engine import IngestError


def live_router(engine, write_token: str, read_token: str):
    router = APIRouter(prefix="/live")

    def authenticate(value, expected):
        if value is None or not hmac.compare_digest(value, f"Bearer {expected}"):
            raise HTTPException(401, "invalid bearer token", headers={"WWW-Authenticate": "Bearer"})

    @router.post("/events", status_code=202)
    def ingest(event: LiveEvent, authorization: str | None = Header(default=None)):
        authenticate(authorization, write_token)
        try:
            return engine.ingest(event)
        except IngestError as error:
            raise HTTPException(error.status, str(error)) from error

    @router.get("/health")
    def health(authorization: str | None = Header(default=None)):
        authenticate(authorization, read_token)
        return engine.health()

    @router.get("/decisions")
    def decisions(after: int = Query(default=0, ge=0),
                  limit: int = Query(default=200, ge=1, le=1000),
                  alerts_only: bool = False, authorization: str | None = Header(default=None)):
        authenticate(authorization, read_token)
        return engine.decisions(after, limit, alerts_only)

    @router.get("/stream")
    async def stream(request: Request, after: int = Query(default=0, ge=0),
                     last_event_id: str | None = Header(default=None),
                     authorization: str | None = Header(default=None)):
        authenticate(authorization, read_token)
        try:
            cursor = int(last_event_id) if last_event_id is not None else after
            if not 0 <= cursor <= engine.health()["processing_sequence"]:
                raise ValueError
        except ValueError as error:
            raise HTTPException(409, "cursor outside this journal; check state epoch") from error

        async def publish():
            nonlocal cursor
            idle = 0
            yield "retry: 1000\n\n"
            while not await request.is_disconnected():
                rows = await asyncio.to_thread(engine.decisions, cursor)
                for row in rows:
                    cursor = row["processing_sequence"]
                    yield f"id: {cursor}\nevent: decision\ndata: {json.dumps(row)}\n\n"
                if rows:
                    idle = 0
                    continue
                idle += 1
                if idle >= 20:
                    yield ": heartbeat\n\n"
                    idle = 0
                await asyncio.sleep(.5)

        return StreamingResponse(publish(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    return router
