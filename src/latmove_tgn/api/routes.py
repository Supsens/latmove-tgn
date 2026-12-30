"""FastAPI routes backed only by immutable artifacts."""

import json
from collections.abc import Iterator

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse

from latmove_tgn.api.repository import ArtifactRepository, ScenarioRepository
from latmove_tgn.api.schemas import (
    EventRecord,
    PathRecord,
    RiskTrail,
    RunInfo,
    RunSummary,
    ScenarioRunInfo,
)
from latmove_tgn.training.device import cuda_device_name, resolve_torch_device

DEFAULT_EVENT_LIMIT = 2_000
MAX_EVENT_LIMIT = 5_000


def create_router(repository: ArtifactRepository) -> APIRouter:
    router = APIRouter()

    @router.get("/api/v1/runtime")
    def runtime() -> dict[str, object]:
        device = resolve_torch_device("auto")
        return {
            "cuda_available": device.type == "cuda",
            "device": str(device),
            "cuda_device_name": cuda_device_name(),
        }

    @router.get("/api/v1/runs", response_model=list[RunInfo])
    def list_runs() -> list[RunInfo]:
        return repository.list_runs()

    @router.get("/api/v1/runs/{run_id}/summary", response_model=RunSummary)
    def run_summary(run_id: str) -> RunSummary:
        try:
            return repository.summary(run_id)
        except FileNotFoundError as error:
            raise HTTPException(status_code=404, detail="run not found") from error

    @router.get("/api/v1/runs/{run_id}/events", response_model=list[EventRecord])
    def run_events(
        run_id: str,
        from_seconds: int | None = Query(default=None, ge=0),
        to_seconds: int | None = Query(default=None, ge=0),
        alerts_only: bool = Query(
            default=False,
            description="Return only thresholded alerts after the time filters.",
        ),
        limit: int = Query(
            default=DEFAULT_EVENT_LIMIT,
            ge=1,
            le=MAX_EVENT_LIMIT,
            description=(
                "Maximum deterministic rows returned after half-open time and "
                "alert filters (default 2000, maximum 5000)."
            ),
        ),
    ) -> list[EventRecord]:
        if from_seconds is not None and to_seconds is not None and from_seconds >= to_seconds:
            raise HTTPException(status_code=400, detail="from_seconds must be before to_seconds")
        try:
            return repository.events(
                run_id,
                from_seconds,
                to_seconds,
                alerts_only=alerts_only,
                limit=limit,
            )
        except FileNotFoundError as error:
            raise HTTPException(status_code=404, detail="run not found") from error

    @router.get("/api/v1/runs/{run_id}/stream")
    def run_stream(
        run_id: str,
        alerts_only: bool = Query(default=False),
        limit: int = Query(default=500, ge=1, le=MAX_EVENT_LIMIT),
    ) -> StreamingResponse:
        """Server-sent events of saved scores in chronological order."""

        try:
            events = repository.events(
                run_id,
                None,
                None,
                alerts_only=alerts_only,
                limit=limit,
            )
        except FileNotFoundError as error:
            raise HTTPException(status_code=404, detail="run not found") from error

        def generate() -> Iterator[str]:
            for event in events:
                yield f"data: {event.model_dump_json()}\n\n"
            yield f"event: done\ndata: {json.dumps({'complete': True, 'count': len(events)})}\n\n"

        return StreamingResponse(
            generate(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    @router.get("/api/v1/runs/{run_id}/paths", response_model=list[PathRecord])
    def run_paths(run_id: str) -> list[PathRecord]:
        try:
            return repository.paths(run_id)
        except FileNotFoundError as error:
            raise HTTPException(status_code=404, detail="run not found") from error

    @router.get("/api/v1/results/comparison", response_model=list[dict[str, str]])
    def comparison() -> list[dict[str, str]]:
        try:
            return repository.comparison()
        except FileNotFoundError as error:
            raise HTTPException(status_code=404, detail="results not built") from error

    return router


def create_scenario_router(repository: ScenarioRepository) -> APIRouter:
    """Read-only routes over held-out-technique scenario artifacts."""

    router = APIRouter()

    @router.get("/api/v1/scenario/runs", response_model=list[ScenarioRunInfo])
    def scenario_runs() -> list[ScenarioRunInfo]:
        return repository.list_runs()

    @router.get("/api/v1/scenario/runs/{run_id}/result")
    def scenario_result(run_id: str) -> dict[str, object]:
        try:
            return repository.result(run_id)
        except FileNotFoundError as error:
            raise HTTPException(status_code=404, detail="run not found") from error

    @router.get(
        "/api/v1/scenario/runs/{run_id}/risk-trail", response_model=RiskTrail
    )
    def scenario_risk_trail(run_id: str) -> RiskTrail:
        try:
            return repository.risk_trail(run_id)
        except FileNotFoundError as error:
            raise HTTPException(
                status_code=404, detail="risk trail not available"
            ) from error

    @router.get("/api/v1/scenario/summary")
    def scenario_summary(name: str = Query(default="metrics.csv")) -> list[dict[str, str]]:
        try:
            return repository.summary(name)
        except FileNotFoundError as error:
            raise HTTPException(status_code=404, detail="summary not built") from error
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    return router
