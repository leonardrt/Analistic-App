from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Game(Base):
    __tablename__ = "games"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    # ID del proveedor que originó este registro
    bdl_id: Mapped[int | None] = mapped_column(Integer, unique=True, nullable=True)
    external_source: Mapped[str | None] = mapped_column(String(50))  # "balldontlie"

    home_team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"), nullable=False)
    away_team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"), nullable=False)

    scheduled_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

    # Valores: scheduled | in_progress | final | postponed | cancelled
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="scheduled")

    home_score: Mapped[int | None] = mapped_column(Integer)
    away_score: Mapped[int | None] = mapped_column(Integer)

    season: Mapped[int] = mapped_column(Integer, nullable=False)
    # Valores: regular | playoffs | preseason
    season_type: Mapped[str] = mapped_column(String(20), default="regular")

    # Deporte: "nba" | "mlb"
    sport: Mapped[str] = mapped_column(String(20), nullable=False, default="nba")

    arena: Mapped[str | None] = mapped_column(String(150))

    # true cuando el registro viene de fixture (no de API real)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)

    # Respuesta original del proveedor (si la licencia lo permite)
    raw_response: Mapped[dict | None] = mapped_column(JSON)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )

    # Relaciones
    home_team: Mapped["Team"] = relationship(  # noqa: F821
        "Team", foreign_keys=[home_team_id], back_populates="home_games"
    )
    away_team: Mapped["Team"] = relationship(  # noqa: F821
        "Team", foreign_keys=[away_team_id], back_populates="away_games"
    )
    predictions: Mapped[list["Prediction"]] = relationship(  # noqa: F821
        "Prediction", back_populates="game", order_by="Prediction.issued_at"
    )
    odds_records: Mapped[list["Odds"]] = relationship(  # noqa: F821
        "Odds", back_populates="game"
    )

    def __repr__(self) -> str:
        return (
            f"<Game {self.id}: {self.home_team_id} vs {self.away_team_id} "
            f"@ {self.scheduled_at.date()}>"
        )
