from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Player(Base):
    """
    Identidad estable de un jugador NBA.

    bdl_id  — ID de BallDontLie (fuente primaria de identidad).
    nba_id  — ID de stats.nba.com; NULL hasta que el cruce sea verificado.
    id_verified — True solo si el cruce bdl_id↔nba_id fue confirmado manualmente
                  o por coincidencia exacta de nombre + equipo desde dos fuentes.

    Nunca cruzar por nombre solo — puede no ser único.
    """

    __tablename__ = "players"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    # ── Identidad cross-provider ──────────────────────────────────────────────
    bdl_id: Mapped[int] = mapped_column(Integer, unique=True, nullable=False)
    nba_id: Mapped[int | None] = mapped_column(Integer, unique=True, nullable=True)
    # True cuando el cruce bdl↔nba fue confirmado
    id_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # ── Datos de identidad ────────────────────────────────────────────────────
    first_name: Mapped[str] = mapped_column(String(100), nullable=False)
    last_name: Mapped[str] = mapped_column(String(100), nullable=False)
    position: Mapped[str | None] = mapped_column(String(10))
    jersey_number: Mapped[str | None] = mapped_column(String(5))

    # Medidas (BDL devuelve "6-9"; se convierte a pulgadas en ingesta)
    height_inches: Mapped[float | None] = mapped_column(Float)
    weight_pounds: Mapped[int | None] = mapped_column(Integer)

    country: Mapped[str | None] = mapped_column(String(100))
    college: Mapped[str | None] = mapped_column(String(150))

    # Draft (NULL si no draftado o no disponible)
    draft_year: Mapped[int | None] = mapped_column(Integer)
    draft_round: Mapped[int | None] = mapped_column(Integer)
    draft_pick: Mapped[int | None] = mapped_column(Integer)

    sport: Mapped[str] = mapped_column(String(20), nullable=False, default="nba")

    # ── Metadatos de ingesta ──────────────────────────────────────────────────
    bdl_fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )
    nba_fetched_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )

    # ── Relaciones ───────────────────────────────────────────────────────────
    team_histories: Mapped[list["PlayerTeamHistory"]] = relationship(  # noqa: F821
        "PlayerTeamHistory", back_populates="player", cascade="all, delete-orphan"
    )
    season_stats: Mapped[list["PlayerSeasonStats"]] = relationship(  # noqa: F821
        "PlayerSeasonStats", back_populates="player", cascade="all, delete-orphan"
    )
    game_logs: Mapped[list["PlayerGameLog"]] = relationship(  # noqa: F821
        "PlayerGameLog", back_populates="player", cascade="all, delete-orphan"
    )
    availability_records: Mapped[list["PlayerAvailability"]] = relationship(  # noqa: F821
        "PlayerAvailability", back_populates="player", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Player {self.first_name} {self.last_name} bdl={self.bdl_id}>"
