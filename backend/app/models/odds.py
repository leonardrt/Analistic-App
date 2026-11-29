from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Odds(Base):
    """
    Cuotas decimales de una casa de apuestas para un partido.
    Se almacenan históricamente (cada snapshot es un registro nuevo).
    """

    __tablename__ = "odds"
    __table_args__ = (
        UniqueConstraint(
            "game_id", "bookmaker", "market", "observed_at", name="uq_odds_snapshot"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    game_id: Mapped[int] = mapped_column(ForeignKey("games.id"), nullable=False)

    bookmaker: Mapped[str] = mapped_column(String(100), nullable=False)
    # mercado: "h2h" (ganador del partido)
    market: Mapped[str] = mapped_column(String(50), default="h2h")

    # Cuotas decimales (ej. 1.85)
    home_odds: Mapped[float | None] = mapped_column(Float)
    away_odds: Mapped[float | None] = mapped_column(Float)
    draw_odds: Mapped[float | None] = mapped_column(Float)   # NULL para NBA

    # Cuándo se observaron estas cuotas
    observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

    # Proveedor que entregó el dato (ej. "the_odds_api")
    source: Mapped[str] = mapped_column(String(50), nullable=False)

    # Relaciones
    game: Mapped["Game"] = relationship("Game", back_populates="odds_records")  # noqa: F821

    def __repr__(self) -> str:
        return (
            f"<Odds game={self.game_id} {self.bookmaker} "
            f"home={self.home_odds} away={self.away_odds}>"
        )
