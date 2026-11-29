"""
Validación temporal del modelo ELO.

Calcula estadísticas de precisión sobre predicciones ya resueltas
(partidos finalizados con brier_score calculado).

Métricas:
  - accuracy        : % de veces el modelo predijo al ganador correcto
  - mean_brier      : promedio de (p − resultado)²  [0=perfecto, 0.25=coin-flip]
  - by_confidence   : accuracy y brier por nivel de confianza (high/medium/low)
  - calibration     : win rate real vs probabilidad predicha por bucket

Uso:
    from app.engine.validation import accuracy_stats
    stats = accuracy_stats(db, season=2026)
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from sqlalchemy.orm import Session, joinedload

from app.models.prediction import Prediction

logger = logging.getLogger(__name__)

# Buckets de calibración: (límite inferior, límite superior]
_CALIBRATION_BUCKETS = [
    (0.50, 0.55),
    (0.55, 0.60),
    (0.60, 0.65),
    (0.65, 0.70),
    (0.70, 0.75),
    (0.75, 1.01),
]


@dataclass
class CalibrationBucket:
    bucket: str           # "0.50-0.55"
    predicted_avg: float  # Probabilidad media predicha en este bucket
    actual_win_rate: float  # % de veces que el equipo favorito ganó
    n: int                # Cantidad de predicciones en el bucket


@dataclass
class ConfidenceBand:
    total: int
    correct: int
    accuracy: float | None
    mean_brier: float | None


@dataclass
class AccuracyStats:
    season: int | None
    total_resolved: int           # Predicciones con resultado conocido
    correct_predictions: int
    accuracy: float | None        # correct / total_resolved
    mean_brier: float | None      # Promedio brier score (menor = mejor)
    by_confidence: dict[str, ConfidenceBand] = field(default_factory=dict)
    calibration: list[CalibrationBucket] = field(default_factory=list)


def accuracy_stats(db: Session, season: int | None = None) -> AccuracyStats:
    """
    Calcula estadísticas de precisión para predicciones resueltas.

    Args:
        db: Session de SQLAlchemy.
        season: Filtrar por temporada (None = todas las temporadas).

    Returns:
        AccuracyStats con métricas de precisión y calibración.
    """
    query = (
        db.query(Prediction)
        .join(Prediction.game)
        .options(joinedload(Prediction.game))
        .filter(
            Prediction.brier_score.is_not(None),
            Prediction.home_win_prob.is_not(None),
        )
    )

    if season is not None:
        from app.models.game import Game
        query = query.filter(Game.season == season)

    predictions = query.all()

    if not predictions:
        return AccuracyStats(
            season=season,
            total_resolved=0,
            correct_predictions=0,
            accuracy=None,
            mean_brier=None,
        )

    # ── Métricas globales ─────────────────────────────────────────────────
    correct = 0
    brier_sum = 0.0
    conf_bands: dict[str, list[Prediction]] = {
        "high": [], "medium": [], "low": []
    }
    # Calibración: guardamos (home_win_prob, home_won)
    calib_data: list[tuple[float, bool]] = []

    for pred in predictions:
        game = pred.game
        if game.home_score is None or game.away_score is None:
            continue

        home_won = game.home_score > game.away_score
        predicted_home = pred.home_win_prob > 0.5

        if predicted_home == home_won:
            correct += 1

        brier_sum += pred.brier_score

        if pred.confidence in conf_bands:
            conf_bands[pred.confidence].append(pred)

        # Solo predicciones que favorecen al local (p > 0.5) para calibración
        # Incluimos ambas direcciones: si p < 0.5, usamos 1-p con perspectiva visitante
        effective_prob = pred.home_win_prob if pred.home_win_prob >= 0.5 else (1.0 - pred.home_win_prob)
        effective_won = home_won if pred.home_win_prob >= 0.5 else (not home_won)
        calib_data.append((effective_prob, effective_won))

    total = len(predictions)
    accuracy = round(correct / total, 4) if total > 0 else None
    mean_brier = round(brier_sum / total, 4) if total > 0 else None

    # ── Por nivel de confianza ────────────────────────────────────────────
    by_confidence: dict[str, ConfidenceBand] = {}
    for level, preds in conf_bands.items():
        if not preds:
            by_confidence[level] = ConfidenceBand(
                total=0, correct=0, accuracy=None, mean_brier=None
            )
            continue

        c_correct = 0
        c_brier = 0.0
        for p in preds:
            g = p.game
            if g.home_score is None or g.away_score is None:
                continue
            if (p.home_win_prob > 0.5) == (g.home_score > g.away_score):
                c_correct += 1
            c_brier += p.brier_score

        c_total = len(preds)
        by_confidence[level] = ConfidenceBand(
            total=c_total,
            correct=c_correct,
            accuracy=round(c_correct / c_total, 4) if c_total > 0 else None,
            mean_brier=round(c_brier / c_total, 4) if c_total > 0 else None,
        )

    # ── Calibración ───────────────────────────────────────────────────────
    calibration: list[CalibrationBucket] = []
    for lo, hi in _CALIBRATION_BUCKETS:
        bucket_points = [(p, w) for p, w in calib_data if lo <= p < hi]
        if not bucket_points:
            continue
        avg_prob = sum(p for p, _ in bucket_points) / len(bucket_points)
        win_rate = sum(1 for _, w in bucket_points if w) / len(bucket_points)
        label = f"{lo:.2f}-{min(hi, 1.0):.2f}"
        calibration.append(
            CalibrationBucket(
                bucket=label,
                predicted_avg=round(avg_prob, 4),
                actual_win_rate=round(win_rate, 4),
                n=len(bucket_points),
            )
        )

    return AccuracyStats(
        season=season,
        total_resolved=total,
        correct_predictions=correct,
        accuracy=accuracy,
        mean_brier=mean_brier,
        by_confidence=by_confidence,
        calibration=calibration,
    )
