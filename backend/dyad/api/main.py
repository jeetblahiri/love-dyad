"""FastAPI application."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from dyad.api.routers import analysis, entities, experiments, runs
from dyad.db.base import create_all
from dyad.settings import get_settings

logging.basicConfig(level=get_settings().log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    create_all()
    from dyad.jobs import get_manager

    n = get_manager().recover_interrupted()
    if n:
        logging.getLogger("dyad.api").warning("%d run(s) marked interrupted after restart (resumable)", n)
    yield
    get_manager().shutdown()


app = FastAPI(title="Project DYAD API", version="0.1.0", lifespan=lifespan,
              description="Research platform for longitudinal attachment-conditioned dyadic dynamics in LLM agents.")
app.add_middleware(CORSMiddleware, allow_origins=get_settings().cors_origins.split(","), allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])
for r in (experiments.router, runs.router, entities.router, analysis.router):
    app.include_router(r, prefix="/api")


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
