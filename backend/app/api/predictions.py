"""
Endpoints de pronósticos.

GET /api/v1/games/{game_id}/prediction
  → Calcula (o recupera) el pronóstico más reciente para un partido.
  → Incluye cuotas e indicador de valor si están disponibles.

Reglas:
  - No inventar probabilidades. Si data_quality == "insufficient", lo indica.
  - Las probabilidades calculadas con datos de demo se marcan claramente.
  - No mostrar más decimales de los que el modelo justifica (2 decimales = %).
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from app.core.deps import get_optional_user
from app.database import get_db
from app.engine.predictor import predict_game
from app.models.game import Game
from app.models.odds import Odds
from app.models.prediction import Prediction
from app.models.user import User
from app.schemas.prediction import (
    DATA_QUALITY_LABELS,
    OddsSnapshot,
    PredictionOut,
    RecentPredictionOut,
    ValueIndicator,
)

router = APIRouter(prefix="/api/v1", tags=["predictions"])
logger = logging.getLogger(__name__)


@router.get("/games/{game_id}/prediction", response_model=PredictionOut)
def get_prediction(
    game_id: int,
    db: Session = Depends(get_db),
    current_user: User | None = Depends(get_optional_user),
):
    """
    Devuelve el pronóstico más reciente para un partido.
    Si no existe, lo calcula en el momento.
    """
    game = db.get(Game, game_id)
    if not game:
        raise HTTPException(status_code=404, detail=f"Partido {game_id} no encontrado")

    # Reutilizar pronóstico existente si está vigente
    latest_pred = (
        db.query(Prediction)
        .filter_by(game_id=game_id)
        .order_by(Prediction.issued_at.desc())
        .first()
    )

    if not latest_pred:
        try:
            pred = predict_game(game_id, db)
            db.commit()
            db.refresh(pred)
            latest_pred = pred
        except Exception as exc:
            logger.exception("Error calculando pronóstico para partido %d", game_id)
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    # Cuotas más recientes
    odds_records = (
        db.query(Odds)
        .filter_by(game_id=game_id, market="h2h")
        .order_by(Odds.observed_at.desc())
        .limit(10)
        .all()
    )

    odds_out = [
        OddsSnapshot(
            bookmaker=o.bookmaker,
            home_odds=o.home_odds,
            away_odds=o.away_odds,
            observed_at=o.observed_at,
        )
        for o in odds_records
    ]

    # Value indicators son premium — usuarios free/anónimos reciben lista vacía
    is_premium = current_user is not None and current_user.is_premium()
    value_indicators = _compute_value(latest_pred, odds_records) if is_premium else []
    key_factors = _extract_key_factors(latest_pred)

    return PredictionOut(
        id=latest_pred.id,
        game_id=game_id,
        model_version=latest_pred.model_version,
        home_win_prob=_pct(latest_pred.home_win_prob),
        away_win_prob=_pct(latest_pred.away_win_prob),
        confidence=latest_pred.confidence,
        data_quality=latest_pred.data_quality,
        data_quality_label=DATA_QUALITY_LABELS.get(latest_pred.data_quality, ""),
        is_demo=latest_pred.is_demo,
        issued_at=latest_pred.issued_at,
        key_factors=key_factors,
        latest_odds=odds_out,
        value_indicators=value_indicators,
        brier_score=latest_pred.brier_score,
    )


@router.get("/predictions/recent", response_model=list[RecentPredictionOut])
def get_recent_predictions(
    limit: int = Query(10, ge=1, le=50),
    sport: str = Query("nba"),
    db: Session = Depends(get_db),
):
    """
    Devuelve las últimas N predicciones resueltas (brier_score NOT NULL).
    Solo incluye predicciones emitidas antes del inicio del partido
    (issued_at < game.scheduled_at).
    Lectura pura — no crea ni sobreescribe predicciones.
    """
    rows = (
        db.query(Prediction)
        .options(
            joinedload(Prediction.game).joinedload(Game.home_team),
            joinedload(Prediction.game).joinedload(Game.away_team),
        )
        .join(Game, Prediction.game_id == Game.id)
        .filter(
            Prediction.brier_score.isnot(None),
            Prediction.issued_at < Game.scheduled_at,
            Game.sport == sport,
        )
        .order_by(Prediction.issued_at.desc())
        .limit(limit)
        .all()
    )
    return [RecentPredictionOut.model_validate(p) for p in rows]


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────


def _pct(prob: float | None) -> float | None:
    """Redondea probabilidad a 4 decimales (ej. 0.6234)."""
    return round(prob, 4) if prob is not None else None


def _compute_value(
    pred: Prediction, odds_records: list[Odds]
) -> list[ValueIndicator]:
    """
    Calcula el indicador de valor esperado por cuota.
    Solo cuando pred tiene probabilidades válidas.

    Fórmula (apuesta simple sin opción de devolución):
      EV_home = p_home × cuota_home − 1
    """
    if pred.home_win_prob is None:
        return []

    result = []
    seen = set()
    for o in odds_records:
        if o.bookmaker in seen:
            continue
        seen.add(o.bookmaker)

        ev_home = None
        ev_away = None
        fair_home = None
        fair_away = None

        if o.home_odds:
            ev_home = round(pred.home_win_prob * o.home_odds - 1, 4)
            fair_home = round(1.0 / pred.home_win_prob, 2) if pred.home_win_prob > 0 else None

        if o.away_odds and pred.away_win_prob:
            ev_away = round(pred.away_win_prob * o.away_odds - 1, 4)
            fair_away = round(1.0 / pred.away_win_prob, 2) if pred.away_win_prob > 0 else None

        result.append(
            ValueIndicator(
                bookmaker=o.bookmaker,
                home_ev=ev_home,
                away_ev=ev_away,
                home_fair_odds=fair_home,
                away_fair_odds=fair_away,
            )
        )
    return result


def _extract_key_factors(pred: Prediction) -> dict[str, Any] | None:
    if not pred.features_snapshot:
        return None
    fs = pred.features_snapshot
    factors: dict[str, Any] = {
        "elo_diff": round(fs.get("elo_diff", 0), 1),
        "home_elo": round(fs.get("home_elo", 1500), 1),
        "away_elo": round(fs.get("away_elo", 1500), 1),
    }
    if fs.get("home_rest_days") is not None:
        factors["home_rest_days"] = fs["home_rest_days"]
    if fs.get("away_rest_days") is not None:
        factors["away_rest_days"] = fs["away_rest_days"]
    return factors
