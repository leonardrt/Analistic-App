"""
Modelos para el sistema de alertas.

AlertPreference — preferencias del usuario para recibir notificaciones.
PendingAlert    — alertas generadas pendientes de entrega.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class AlertPreference(Base):
    """
    Preferencias de alerta de un usuario.

    Un usuario puede tener múltiples preferencias (p.ej. una para NBA alta
    confianza y otra para soccer con EV > 0.05).
    """

    __tablename__ = "alert_preferences"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)

    # Deporte al que aplica esta preferencia ("nba" | "mlb" | "soccer" | "nfl" | "all")
    sport: Mapped[str] = mapped_column(String(20), nullable=False, default="all")

    # Confianza mínima para disparar alerta ("low" | "medium" | "high")
    min_confidence: Mapped[str] = mapped_column(String(20), nullable=False, default="high")

    # EV mínimo (Expected Value vs bookmakers). None = no filtrar por EV
    min_ev: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Si la alerta está activa
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )

    # Relaciones
    pending_alerts: Mapped[list["PendingAlert"]] = relationship(
        "PendingAlert", back_populates="preference"
    )

    def __repr__(self) -> str:
        return (
            f"<AlertPreference user={self.user_id} sport={self.sport} "
            f"min_conf={self.min_confidence} active={self.active}>"
        )


class PendingAlert(Base):
    """
    Alerta generada esperando entrega.

    Se crea cuando una predicción cumple los criterios de una preferencia.
    sent_at=None significa pendiente de envío.
    """

    __tablename__ = "pending_alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    preference_id: Mapped[int] = mapped_column(
        ForeignKey("alert_preferences.id"), nullable=False
    )
    game_id: Mapped[int] = mapped_column(ForeignKey("games.id"), nullable=False)
    prediction_id: Mapped[int] = mapped_column(
        ForeignKey("predictions.id"), nullable=False
    )

    # Razón: "confidence_high" | "value_opportunity" | "confidence_and_value"
    alert_reason: Mapped[str] = mapped_column(String(50), nullable=False)

    # Resumen legible para mostrar en el frontend
    summary: Mapped[str | None] = mapped_column(Text)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )
    sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Relaciones
    preference: Mapped[AlertPreference] = relationship(
        "AlertPreference", back_populates="pending_alerts"
    )

    def __repr__(self) -> str:
        return (
            f"<PendingAlert game={self.game_id} reason={self.alert_reason} "
            f"sent={'yes' if self.sent_at else 'pending'}>"
        )
