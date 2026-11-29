from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, Integer, JSON, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Team(Base):
    __tablename__ = "teams"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    # IDs externos (distintos proveedores usan distintos IDs)
    bdl_id: Mapped[int | None] = mapped_column(Integer, unique=True, nullable=True)
    nba_id: Mapped[int | None] = mapped_column(Integer, unique=True, nullable=True)

    name: Mapped[str] = mapped_column(String(100), nullable=False)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    abbreviation: Mapped[str] = mapped_column(String(10), nullable=False)
    city: Mapped[str] = mapped_column(String(100), nullable=False)
    conference: Mapped[str | None] = mapped_column(String(20))   # East / West
    division: Mapped[str | None] = mapped_column(String(50))

    # Deporte: "nba" | "mlb"
    sport: Mapped[str] = mapped_column(String(20), nullable=False, default="nba")

    # IDs adicionales de otros proveedores en formato libre
    # JSON genérico: JSONB en PostgreSQL (producción), TEXT en SQLite (tests)
    external_ids: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )

    # Relaciones
    home_games: Mapped[list["Game"]] = relationship(  # noqa: F821
        "Game", foreign_keys="Game.home_team_id", back_populates="home_team"
    )
    away_games: Mapped[list["Game"]] = relationship(  # noqa: F821
        "Game", foreign_keys="Game.away_team_id", back_populates="away_team"
    )
    elo_records: Mapped[list["TeamElo"]] = relationship(  # noqa: F821
        "TeamElo", back_populates="team"
    )

    def __repr__(self) -> str:
        return f"<Team {self.abbreviation} — {self.full_name}>"
