"""
Predictor — orquesta el pipeline de predicción completo.

Pipeline:
  1. Construir features del partido (ELO + descanso + forma + b2b)
  2. Verificar calidad de datos
  3. Calcular probabilidades:
       - lr_v1  si el modelo está entrenado (model_store) — solo NBA
       - elo_v1 en fallback o cuando los datos son insuficientes
       - 3-way  para soccer (home/draw/away via soccer_elo)
  4. Evaluar confianza
  5. Persistir el pronóstico (versioning: nunca se modifica un registro existente)
  6. Retornar resultado

Estrategia de modelos:
  - elo_v1  : baseline ELO puro. Siempre disponible.
  - lr_v1   : logistic regression sobre ELO diff + descanso + forma + b2b.
              Se activa una vez entrenado con `scripts/train_model.py`.
              Solo se reemplaza elo_v1 si el Brier score mejora en CV.
              Solo para NBA.
  - soccer  : ELO binario + descomposición 3-way (home/draw/away).
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.config import settings
from app.engine import elo as elo_engine
from app.engine.features import GameFeatures, build_features
from app.engine import model_store
from app.engine import soccer_elo
from app.engine.sport_config import get_config as get_sport_config
from app.models.game import Game
from app.models.prediction import Prediction

logger = logging.getLogger(__name__)

VERSION_ELO = "elo_v1"
VERSION_LR = "lr_v1"


def predict_game(game_id: int, db: Session) -> Prediction:
    """
    Calcula y persiste el pronóstico para un partido.

    - Si ya existe un pronóstico vigente para este partido,
      lo referencia como anterior y registra el motivo del recálculo.
    - Si la calidad de datos es "insufficient", guarda el registro
      con probabilidades NULL y no emite una conclusión firme.

    Devuelve el nuevo objeto Prediction (ya añadido a la sesión, sin flush).
    """
    features = build_features(game_id, db)
    quality = features.data_quality

    if quality == "insufficient":
        logger.warning(
            "Datos insuficientes para partido %d (home_games=%d, away_games=%d)",
            game_id,
            features.home_games_played,
            features.away_games_played,
        )
        return _save_prediction(
            db,
            game_id=game_id,
            model_version=VERSION_ELO,
            home_win_prob=None,
            draw_prob=None,
            away_win_prob=None,
            confidence=None,
            data_quality="insufficient",
            features=features,
        )

    p_home, version = _compute_probability(features)

    # Soccer: descomponer probabilidad binaria en 3-way
    if features.sport == "soccer":
        p_home_w, p_draw, p_away_w = soccer_elo.three_way_probs(p_home)
        conf = _confidence(p_home_w, quality)
        return _save_prediction(
            db,
            game_id=game_id,
            model_version=version,
            home_win_prob=p_home_w,
            draw_prob=p_draw,
            away_win_prob=p_away_w,
            confidence=conf,
            data_quality=quality,
            features=features,
        )

    p_away = round(1.0 - p_home, 6)
    conf = _confidence(p_home, quality)

    return _save_prediction(
        db,
        game_id=game_id,
        model_version=version,
        home_win_prob=round(p_home, 6),
        draw_prob=None,
        away_win_prob=p_away,
        confidence=conf,
        data_quality=quality,
        features=features,
    )


def update_brier(prediction_id: int, home_won: bool, db: Session) -> None:
    """
    Calcula y guarda el Brier score una vez terminado el partido.
    Para soccer: requiere saber si fue draw además de si ganó el local.
    Se llama desde el job de actualización de resultados.
    """
    pred = db.get(Prediction, prediction_id)
    if pred is None or pred.home_win_prob is None:
        return

    if pred.draw_prob is not None:
        # Soccer 3-way Brier (outcome pasa como string)
        # home_won=None significa empate; home_won=True local; home_won=False visitante
        return  # Se calcula en update_brier_soccer si se implementa

    actual = 1 if home_won else 0
    pred.brier_score = elo_engine.brier_score(pred.home_win_prob, actual)


def update_brier_soccer(
    prediction_id: int, outcome: str, db: Session
) -> None:
    """
    Calcula Brier score para partidos de soccer (3-way).
    outcome: "home" | "draw" | "away"
    """
    pred = db.get(Prediction, prediction_id)
    if pred is None or pred.home_win_prob is None or pred.draw_prob is None:
        return
    pred.brier_score = soccer_elo.brier_score_3way(
        pred.home_win_prob, pred.draw_prob, pred.away_win_prob or 0.0, outcome
    )


# ─────────────────────────────────────────────────────────────────────────────
# Helpers privados
# ─────────────────────────────────────────────────────────────────────────────


def _compute_probability(features: GameFeatures) -> tuple[float, str]:
    """
    Devuelve (p_home_wins, model_version).
    - NBA: usa lr_v1 si está disponible; sino ELO con home_advantage=100.
    - MLB/Soccer/NFL: siempre ELO con parámetros del deporte.
    """
    cfg = get_sport_config(features.sport)

    if features.sport == "nba":
        lr = model_store.load_model()
        if lr is not None:
            try:
                vec = [features.to_lr_vector()]
                prob = float(lr.predict_proba(vec)[0][1])
                return prob, VERSION_LR
            except Exception as exc:
                logger.warning("lr_v1 falló (%s), usando elo_v1 como fallback", exc)

    prob = elo_engine.win_probability(
        features.home_elo, features.away_elo,
        home_advantage=cfg.home_advantage,
    )
    return prob, VERSION_ELO


def _confidence(p_home: float, quality: str) -> str:
    if quality == "insufficient":
        return "low"
    dist = abs(p_home - 0.5)
    if dist > 0.15 and quality == "ok":
        return "high"
    if dist > 0.08:
        return "medium"
    return "low"


def _previous_prediction(game_id: int, db: Session) -> Prediction | None:
    """Último pronóstico registrado para este partido, cualquier versión de modelo."""
    return (
        db.query(Prediction)
        .filter_by(game_id=game_id)
        .order_by(Prediction.issued_at.desc())
        .first()
    )


def _save_prediction(
    db: Session,
    game_id: int,
    model_version: str,
    home_win_prob: float | None,
    draw_prob: float | None,
    away_win_prob: float | None,
    confidence: str | None,
    data_quality: str,
    features: GameFeatures,
    change_reason: str | None = None,
) -> Prediction:
    prev = _previous_prediction(game_id, db)

    pred = Prediction(
        game_id=game_id,
        model_version=model_version,
        home_win_prob=home_win_prob,
        draw_prob=draw_prob,
        away_win_prob=away_win_prob,
        confidence=confidence,
        data_quality=data_quality,
        features_snapshot={
            "home_elo": features.home_elo,
            "away_elo": features.away_elo,
            "elo_diff": features.elo_diff,
            "home_games_played": features.home_games_played,
            "away_games_played": features.away_games_played,
            "home_rest_days": features.home_rest_days,
            "away_rest_days": features.away_rest_days,
            "home_form": features.home_form,
            "away_form": features.away_form,
            "home_b2b": features.home_b2b,
            "away_b2b": features.away_b2b,
        },
        is_demo=settings.demo_mode,
        issued_at=datetime.now(timezone.utc),
        previous_prediction_id=prev.id if prev else None,
        change_reason=change_reason,
    )
    db.add(pred)
    return pred
