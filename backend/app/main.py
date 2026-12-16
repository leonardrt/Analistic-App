"""
Entrada principal de la API — Analistic-App backend.

Monta los routers, inicializa el scheduler y gestiona el ciclo de vida.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.alerts import router as alerts_router
from app.api.auth import router as auth_router
from app.api.games import router as games_router
from app.api.health import router as health_router
from app.api.players import router as players_router
from app.api.predictions import router as predictions_router
from app.api.rankings import router as rankings_router
from app.api.validation import router as validation_router
from app.config import settings
from app.scheduler import start_scheduler, stop_scheduler

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(
        "Analistic-App iniciando | demo=%s | season=%d",
        settings.demo_mode,
        settings.nba_current_season,
    )
    start_scheduler()
    yield
    stop_scheduler()
    logger.info("Analistic-App detenida")


app = FastAPI(
    title="Analistic-App API",
    description=(
        "Análisis estadístico de partidos NBA. "
        "Las probabilidades son estimaciones sujetas a error; "
        "no constituyen garantía de resultado."
    ),
    version="0.1.0",
    lifespan=lifespan,
)

# CORS — ajustar origins en producción
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:3001"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router)
app.include_router(auth_router)
app.include_router(games_router)
app.include_router(predictions_router)
app.include_router(rankings_router)
app.include_router(validation_router)
app.include_router(alerts_router)
app.include_router(players_router)
