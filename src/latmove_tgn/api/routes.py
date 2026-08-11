"""FastAPI routes backed only by immutable artifacts."""

from fastapi import APIRouter, HTTPException, Query

from latmove_tgn.api.repository import ArtifactRepository
from latmove_tgn.api.schemas import EventRecord, PathRecord, RunInfo, RunSummary


def create_router(repository: ArtifactRepository) -> APIRouter:
    router = APIRouter()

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
    ) -> list[EventRecord]:
        if from_seconds is not None and to_seconds is not None and from_seconds >= to_seconds:
            raise HTTPException(status_code=400, detail="from_seconds must be before to_seconds")
        try:
            return repository.events(run_id, from_seconds, to_seconds)
        except FileNotFoundError as error:
            raise HTTPException(status_code=404, detail="run not found") from error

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

