"""ASGI application factory for the research-results service."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from latmove_tgn.api.repository import ArtifactRepository
from latmove_tgn.api.routes import create_router


def create_app(
    run_root: Path = Path("artifacts/runs"),
    results_dir: Path = Path("results"),
) -> FastAPI:
    app = FastAPI(title="Temporal Lateral-Movement Research API", version="1.0.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
        allow_methods=["GET"],
        allow_headers=["*"],
    )

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(create_router(ArtifactRepository(run_root, results_dir)))
    return app


app = create_app()

