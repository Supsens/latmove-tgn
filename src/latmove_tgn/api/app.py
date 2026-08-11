"""ASGI application factory for the research-results service."""

import os
from collections.abc import Sequence
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from latmove_tgn.api.repository import ArtifactRepository
from latmove_tgn.api.routes import create_router


def create_app(
    run_root: Path = Path("artifacts/runs"),
    results_dir: Path = Path("results"),
    dashboard_origins: Sequence[str] | None = None,
) -> FastAPI:
    origins = tuple(dashboard_origins or _dashboard_origins_from_environment())
    repository = ArtifactRepository(run_root, results_dir)
    app = FastAPI(title="Temporal Lateral-Movement Research API", version="1.0.0")
    app.state.repository = repository
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(origins),
        allow_methods=["GET"],
        allow_headers=["*"],
    )

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(create_router(repository))
    return app


def _dashboard_origins_from_environment() -> tuple[str, ...]:
    configured = os.environ.get("LATMOVE_TGN_DASHBOARD_ORIGINS")
    if configured:
        origins = tuple(
            origin.strip() for origin in configured.split(",") if origin.strip()
        )
        if origins:
            return origins
    return ("http://localhost:3000", "http://127.0.0.1:3000")
