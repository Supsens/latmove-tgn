"""ASGI application factory for the research-results service."""

import os
from collections.abc import Sequence
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from latmove_tgn.api.repository import ArtifactRepository, ScenarioRepository
from latmove_tgn.api.routes import create_router, create_scenario_router
from latmove_tgn.api.hybrid_routes import create_hybrid_router
from latmove_tgn.demo.api import create_demo_router


def create_app(
    run_root: Path = Path("artifacts/runs"),
    results_dir: Path = Path("results"),
    dashboard_origins: Sequence[str] | None = None,
    scenario_run_root: Path = Path("artifacts/scenario-runs"),
    scenario_results_dir: Path = Path("results/scenario"),
    hybrid_run_root: Path | None = None,
) -> FastAPI:
    origins = tuple(dashboard_origins or _dashboard_origins_from_environment())
    repository = ArtifactRepository(run_root, results_dir)
    scenario_repository = ScenarioRepository(scenario_run_root, scenario_results_dir)
    app = FastAPI(title="Temporal Lateral-Movement Research API", version="1.0.0")
    app.state.repository = repository
    app.state.scenario_repository = scenario_repository
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(origins),
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(create_router(repository))
    app.include_router(create_scenario_router(scenario_repository))
    app.include_router(create_demo_router())
    app.include_router(create_hybrid_router(hybrid_run_root or Path(os.getenv('STAR_TGN_RESULTS','artifacts/star-v3'))))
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
