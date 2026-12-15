from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class PlayerSeasonStats(Base):
    """
    Estadísticas de un jugador por temporada (promedios por partido).

    Una fila por (player, team, season, season_type).
    Si el jugador jugó para 2 equipos en la misma temporada (traspaso),
    habrá 2 filas separadas — cada una refleja el rendimiento en ese equipo.

    Fuente: nba_api PlayerCareerStats (totales convertidos a promedios).
    Los stats NULL significan que el dato no estaba disponible en la fuente,
    no que sea cero.
    """

    __tablename__ = "player_season_stats"
    __table_args__ = (
        UniqueConstraint(
            "player_id", "team_id", "season", "season_type",
            name="uq_player_stats_season",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    player_id: Mapped[int] = mapped_column(
        ForeignKey("players.id"), nullable=False
    )
    team_id: Mapped[int] = mapped_column(
        ForeignKey("teams.id"), nullable=False
    )

    season: Mapped[int] = mapped_column(Integer, nullable=False)
    # "regular" | "playoffs"
    season_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default="regular"
    )

    games_played: Mapped[int | None] = mapped_column(Integer)
    games_started: Mapped[int | None] = mapped_column(Integer)

    min_per_game: Mapped[float | None] = mapped_column(Float)
    pts_per_game: Mapped[float | None] = mapped_column(Float)
    ast_per_game: Mapped[float | None] = mapped_column(Float)
    reb_per_game: Mapped[float | None] = mapped_column(Float)
    stl_per_game: Mapped[float | None] = mapped_column(Float)
    blk_per_game: Mapped[float | None] = mapped_column(Float)
    tov_per_game: Mapped[float | None] = mapped_column(Float)

    fg_pct: Mapped[float | None] = mapped_column(Float)
    fg3_pct: Mapped[float | None] = mapped_column(Float)
    ft_pct: Mapped[float | None] = mapped_column(Float)

    source: Mapped[str] = mapped_column(
        String(30), nullable=False, default="nba_api"
    )
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )

    # ── Relaciones ───────────────────────────────────────────────────────────
    player: Mapped["Player"] = relationship(  # noqa: F821
        "Player", back_populates="season_stats"
    )
    team: Mapped["Team"] = relationship(  # noqa: F821
        "Team", foreign_keys=[team_id]
    )

    def __repr__(self) -> str:
        return (
            f"<PlayerSeasonStats player={self.player_id} "
            f"season={self.season} pts={self.pts_per_game}>"
        )
