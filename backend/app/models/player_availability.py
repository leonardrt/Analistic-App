from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class PlayerAvailability(Base):
    """
    Historial de disponibilidad de un jugador. Append-only.

    Reglas:
    - NUNCA se borra un registro. Si el sync falla → marcar is_stale=True
      en el registro más reciente del jugador.
    - Sin registros = sin reporte disponible. NO se asume "disponible".
    - injury_description es el texto exacto de la fuente, sin modificar.
    - status "unknown" indica que no hay reporte activo (default conservador).

    status válidos:
      "available"    — confirmado disponible
      "questionable" — probable pero con duda
      "doubtful"     — probable que no juegue
      "out"          — confirmado fuera del partido
      "unknown"      — sin reporte o fuente no disponible

    Fuentes actuales:
      "bdl_all_star"  — disponible en BallDontLie ALL-STAR tier ($9.99/mes)
      "manual"        — ingresado manualmente
    (ESPN descartada: ToS ambiguo, endpoint no estable)
    """

    __tablename__ = "player_availability"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    player_id: Mapped[int] = mapped_column(
        ForeignKey("players.id"), nullable=False
    )
    # FK nullable — disponibilidad puede reportarse sin saber el partido exacto
    game_id: Mapped[int | None] = mapped_column(
        ForeignKey("games.id"), nullable=True
    )

    # "available" | "questionable" | "doubtful" | "out" | "unknown"
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="unknown"
    )

    # Texto exacto de la fuente, sin modificar
    injury_description: Mapped[str | None] = mapped_column(Text)

    # Nombre de la fuente (ej. "bdl_all_star", "manual")
    source: Mapped[str] = mapped_column(String(100), nullable=False)

    # Fecha del reporte según la fuente (puede diferir de captured_at)
    report_date: Mapped[date | None] = mapped_column(Date)

    # Cuándo lo capturamos nosotros
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )

    # True si el sync falló después de este registro y los datos pueden estar desactualizados
    is_stale: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # ── Relaciones ───────────────────────────────────────────────────────────
    player: Mapped["Player"] = relationship(  # noqa: F821
        "Player", back_populates="availability_records"
    )

    def __repr__(self) -> str:
        return (
            f"<PlayerAvailability player={self.player_id} "
            f"status={self.status} source={self.source}>"
        )
