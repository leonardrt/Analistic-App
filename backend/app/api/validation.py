"""
Endpoints de validación del modelo.

GET /api/v1/validation/accuracy
  → Métricas de precisión histórica del modelo ELO sobre partidos resueltos.
  → Incluye accuracy, Brier score, desglose por confianza y calibración.

Propósito:
  - Transparencia: mostrar qué tan bien predice el modelo en datos reales.
  - Detectar degradación del modelo al acumular más partidos.
  - No contiene información de apuestas; solo estadísticas del predictor.
"""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.engine.validation import AccuracyStats, accuracy_stats

router = APIRouter(prefix="/api/v1", tags=["validation"])


# ─────────────────────────────────────────────────────────────────────────────
# Schemas de respuesta
# ─────────────────────────────────────────────────────────────────────────────


class ConfidenceBandOut(BaseModel):
    total: int
    correct: int
    accuracy: float | None
    mean_brier: float | None


class CalibrationBucketOut(BaseModel):
    bucket: str
    predicted_avg: float
    actual_win_rate: float
    n: int


class AccuracyStatsOut(BaseModel):
    season: int | None
    total_resolved: int
    correct_predictions: int
    accuracy: float | None
    mean_brier: float | None
    brier_reference: dict[str, float]   # referencias interpretativas
    by_confidence: dict[str, ConfidenceBandOut]
    calibration: list[CalibrationBucketOut]
    generated_at: datetime
    is_demo: bool


# ─────────────────────────────────────────────────────────────────────────────
# Endpoint
# ─────────────────────────────────────────────────────────────────────────────

_BRIER_REFERENCE = {
    "perfect": 0.0,
    "coin_flip": 0.25,
    "always_60pct": 0.24,  # predecir siempre 0.60 con 60% tasa real ≈ 0.24
}


@router.get("/validation/accuracy", response_model=AccuracyStatsOut)
def get_accuracy(
    season: int | None = Query(None, description="Temporada NBA (ej. 2026 = 2026-27). Omitir para todas."),
    db: Session = Depends(get_db),
):
    """
    Precisión histórica del modelo ELO.

    Calcula sobre todos los partidos finalizados que tienen pronóstico registrado.
    Requiere al menos 1 partido resuelto; devuelve ceros si no hay datos aún.
    """
    effective_season = season if season is not None else settings.nba_current_season
    stats: AccuracyStats = accuracy_stats(db, season=effective_season if season is not None else None)

    return AccuracyStatsOut(
        season=stats.season,
        total_resolved=stats.total_resolved,
        correct_predictions=stats.correct_predictions,
        accuracy=stats.accuracy,
        mean_brier=stats.mean_brier,
        brier_reference=_BRIER_REFERENCE,
        by_confidence={
            level: ConfidenceBandOut(
                total=band.total,
                correct=band.correct,
                accuracy=band.accuracy,
                mean_brier=band.mean_brier,
            )
            for level, band in stats.by_confidence.items()
        },
        calibration=[
            CalibrationBucketOut(
                bucket=b.bucket,
                predicted_avg=b.predicted_avg,
                actual_win_rate=b.actual_win_rate,
                n=b.n,
            )
            for b in stats.calibration
        ],
        generated_at=datetime.now(timezone.utc),
        is_demo=settings.demo_mode,
    )
