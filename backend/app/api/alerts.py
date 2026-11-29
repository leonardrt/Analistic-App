"""
Endpoints del sistema de alertas.

Todos requieren autenticación.
Los value_indicators solo aplican para usuarios premium,
pero el sistema de alertas de confianza es gratuito.

GET  /api/v1/alerts/preferences        → listar preferencias del usuario
POST /api/v1/alerts/preferences        → crear preferencia
DELETE /api/v1/alerts/preferences/{id} → desactivar preferencia
GET  /api/v1/alerts/pending            → listar alertas generadas
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database import get_db
from app.engine.alert_engine import get_pending_alerts, mark_sent
from app.models.alert import AlertPreference, PendingAlert
from app.models.user import User
from app.schemas.alert import AlertPreferenceCreate, AlertPreferenceOut, PendingAlertOut

router = APIRouter(prefix="/api/v1/alerts", tags=["alerts"])
logger = logging.getLogger(__name__)

VALID_SPORTS = {"nba", "mlb", "soccer", "nfl", "all"}
VALID_CONFIDENCE = {"low", "medium", "high"}


# ── Preferencias ──────────────────────────────────────────────────────────────


@router.get("/preferences", response_model=list[AlertPreferenceOut])
def list_preferences(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Lista las preferencias de alerta activas del usuario."""
    return (
        db.query(AlertPreference)
        .filter_by(user_id=user.id, active=True)
        .order_by(AlertPreference.created_at.desc())
        .all()
    )


@router.post(
    "/preferences",
    response_model=AlertPreferenceOut,
    status_code=status.HTTP_201_CREATED,
)
def create_preference(
    body: AlertPreferenceCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Crea una nueva preferencia de alerta."""
    if body.sport not in VALID_SPORTS:
        raise HTTPException(
            status_code=422,
            detail=f"sport inválido. Opciones: {sorted(VALID_SPORTS)}",
        )
    if body.min_confidence not in VALID_CONFIDENCE:
        raise HTTPException(
            status_code=422,
            detail=f"min_confidence inválido. Opciones: {sorted(VALID_CONFIDENCE)}",
        )

    pref = AlertPreference(
        user_id=user.id,
        sport=body.sport,
        min_confidence=body.min_confidence,
        min_ev=body.min_ev,
    )
    db.add(pref)
    db.commit()
    db.refresh(pref)
    return pref


@router.delete("/preferences/{pref_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_preference(
    pref_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Desactiva una preferencia de alerta (no elimina el historial)."""
    pref = db.get(AlertPreference, pref_id)
    if not pref or pref.user_id != user.id:
        raise HTTPException(status_code=404, detail="Preferencia no encontrada")
    pref.active = False
    db.commit()


# ── Alertas generadas ─────────────────────────────────────────────────────────


@router.get("/pending", response_model=list[PendingAlertOut])
def list_pending(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Lista las últimas 50 alertas generadas para el usuario."""
    return get_pending_alerts(user.id, db)


@router.post("/pending/{alert_id}/mark-sent", status_code=status.HTTP_204_NO_CONTENT)
def mark_alert_sent(
    alert_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Marca una alerta como leída/enviada."""
    alert = db.get(PendingAlert, alert_id)
    if not alert:
        raise HTTPException(status_code=404, detail="Alerta no encontrada")

    # Verificar que pertenece al usuario
    pref = db.get(AlertPreference, alert.preference_id)
    if not pref or pref.user_id != user.id:
        raise HTTPException(status_code=403, detail="No autorizado")

    mark_sent(alert_id, db)
    db.commit()
