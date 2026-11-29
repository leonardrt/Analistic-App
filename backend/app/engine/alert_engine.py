"""
Motor de alertas — detecta predicciones que cumplen preferencias de usuario.

Lógica:
  1. Para cada predicción nueva, buscar AlertPreferences activas que apliquen
     al mismo deporte (o "all").
  2. Si la predicción cumple min_confidence y/o min_ev → crear PendingAlert.
  3. Nunca duplicar: si ya hay un PendingAlert para (preference_id, game_id)
     no-enviado, no crear otro.

Entrega de alertas (simplificada para Fase 5):
  - Se registra en PendingAlert con sent_at=None.
  - Un job diario puede consumir la cola (email, webhook, Telegram).
  - El frontend también puede mostrar alertas pendientes en /alertas.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.alert import AlertPreference, PendingAlert
from app.models.game import Game
from app.models.prediction import Prediction

logger = logging.getLogger(__name__)

CONFIDENCE_ORDER = {"low": 0, "medium": 1, "high": 2}


def check_and_queue_alerts(
    prediction: Prediction, db: Session
) -> int:
    """
    Evalúa todas las AlertPreferences activas contra la predicción dada.
    Crea PendingAlert para cada preferencia que se cumpla.
    Devuelve el número de alertas encoladas.
    """
    if prediction.home_win_prob is None or prediction.confidence is None:
        return 0

    game = db.get(Game, prediction.game_id)
    if game is None:
        return 0

    # Cargar preferencias activas que apliquen al deporte del partido
    prefs = (
        db.query(AlertPreference)
        .filter(
            AlertPreference.active.is_(True),
            AlertPreference.sport.in_([game.sport, "all"]),
        )
        .all()
    )

    queued = 0
    for pref in prefs:
        if _already_queued(pref.id, game.id, db):
            continue

        reason = _evaluate(prediction, pref)
        if reason is None:
            continue

        summary = _build_summary(game, prediction, reason)
        alert = PendingAlert(
            preference_id=pref.id,
            game_id=game.id,
            prediction_id=prediction.id,
            alert_reason=reason,
            summary=summary,
        )
        db.add(alert)
        queued += 1

    if queued:
        logger.info(
            "alert_engine: %d alertas encoladas para partido %d",
            queued, prediction.game_id
        )
    return queued


def get_pending_alerts(user_id: int, db: Session) -> list[PendingAlert]:
    """Devuelve todas las alertas (pendientes y enviadas) de un usuario."""
    return (
        db.query(PendingAlert)
        .join(AlertPreference, AlertPreference.id == PendingAlert.preference_id)
        .filter(AlertPreference.user_id == user_id)
        .order_by(PendingAlert.created_at.desc())
        .limit(50)
        .all()
    )


def mark_sent(alert_id: int, db: Session) -> None:
    """Marca una alerta como enviada."""
    alert = db.get(PendingAlert, alert_id)
    if alert and alert.sent_at is None:
        alert.sent_at = datetime.now(timezone.utc)


# ─────────────────────────────────────────────────────────────────────────────
# Helpers privados
# ─────────────────────────────────────────────────────────────────────────────


def _evaluate(pred: Prediction, pref: AlertPreference) -> str | None:
    """
    Devuelve la razón de la alerta si la predicción cumple la preferencia.
    Devuelve None si no aplica.
    """
    conf_ok = (
        pred.confidence is not None
        and CONFIDENCE_ORDER.get(pred.confidence, 0)
        >= CONFIDENCE_ORDER.get(pref.min_confidence, 2)
    )
    # EV check: si min_ev está configurado, verificar que haya algún EV positivo
    # (en Fase 5 no calculamos EV en tiempo real aquí, solo confianza)
    ev_ok = pref.min_ev is None   # skip EV check for now

    if conf_ok and ev_ok:
        return "confidence_high"
    return None


def _already_queued(preference_id: int, game_id: int, db: Session) -> bool:
    """Devuelve True si ya hay una alerta no-enviada para esta preferencia+partido."""
    return (
        db.query(PendingAlert)
        .filter_by(preference_id=preference_id, game_id=game_id)
        .filter(PendingAlert.sent_at.is_(None))
        .first()
    ) is not None


def _build_summary(game: Game, pred: Prediction, reason: str) -> str:
    home = game.home_team.full_name if game.home_team else f"Team {game.home_team_id}"
    away = game.away_team.full_name if game.away_team else f"Team {game.away_team_id}"
    prob = f"{pred.home_win_prob:.0%}" if pred.home_win_prob else "N/A"
    sport = game.sport.upper()
    return (
        f"[{sport}] {home} vs {away} — "
        f"P(local) {prob} — Confianza {pred.confidence} — {reason}"
    )
