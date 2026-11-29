"""HTTP controls for the live lateral-movement demo."""

import json
from collections.abc import Iterator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from latmove_tgn.demo.engine import ENGINE


def create_demo_router() -> APIRouter:
    router = APIRouter()

    @router.post("/api/v1/demo/reset")
    def reset() -> dict[str, object]:
        return ENGINE.reset()

    @router.post("/api/v1/demo/attack")
    def attack() -> dict[str, object]:
        return ENGINE.launch_attack()

    @router.post("/api/v1/demo/tick")
    def tick() -> dict[str, object]:
        event = ENGINE.tick()
        snapshot = ENGINE.snapshot()
        snapshot["latest"] = event.as_dict() if event else None
        return snapshot

    @router.get("/api/v1/demo/state")
    def state() -> dict[str, object]:
        return ENGINE.snapshot()

    @router.get("/api/v1/demo/stream")
    def stream() -> StreamingResponse:
        def generate() -> Iterator[str]:
            yield f"data: {json.dumps(ENGINE.snapshot())}\n\n"

        return StreamingResponse(
            generate(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "Connection": "keep-alive"},
        )

    return router
