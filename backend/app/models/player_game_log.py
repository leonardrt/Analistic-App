from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import (
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class PlayerGameLog(Base):
    """
    Estadísticas de un jugador por partido individual.

    Fuente: nba_api PlayerGameLog.
    game_id es NULLABLE — se cruza con games.id por fecha + abbr de matchup string,
    pero puede quedar NULL si el partido no existe en nuestra BD.

    matchup: string original de nba_api, ej. "MIA vs BOS" o "MIA @ BOS".
    home_team_abbr / away_team_abbr: inferido del matchup string
    ("vs" = local, "@" = visitante).
    """

    __tablename__ = "player_game_logs"
    __table_args__ = (
        UniqueConstraint(
            "player_id", "game_date", "matchup",
            name="uq_player_game_log",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    player_id: Mapped[int] = mapped_column(
        ForeignKey("players.id"), nullable=False
    )
    # FK nullable — puede no coincidir con un partido en nuestra BD
    game_id: Mapped[int | None] = mapped_column(
        ForeignKey("games.id"), nullable=True
    )

    game_date: Mapped[date] = mapped_column(Date, nullable=False)
    matchup: Mapped[str] = mapped_column(String(30), nullable=False)

    # Inferido del matchup string; no garantizado
    home_team_abbr: Mapped[str | None] = mapped_column(String(10))
    away_team_abbr: Mapped[str | None] = mapped_column(String(10))

    season: Mapped[int] = mapped_column(Integer, nullable=False)
    # "regular" | "playoffs"
    season_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default="regular"
    )

    # "W" o "L"; NULL si no disponible
    wl: Mapped[str | None] = mapped_column(String(1))

    min_played: Mapped[float | None] = mapped_column(Float)
    pts: Mapped[float | None] = mapped_column(Float)
    ast: Mapped[float | None] = mapped_column(Float)
    reb: Mapped[float | None] = mapped_column(Float)
    stl: Mapped[float | None] = mapped_column(Float)
    blk: Mapped[float | None] = mapped_column(Float)
    tov: Mapped[float | None] = mapped_column(Float)
    fg_pct: Mapped[float | None] = mapped_column(Float)
    fg3_pct: Mapped[float | None] = mapped_column(Float)
    plus_minus: Mapped[float | None] = mapped_column(Float)

    source: Mapped[str] = mapped_column(
        String(30), nullable=False, default="nba_api"
    )
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )

    # ── Relaciones ───────────────────────────────────────────────────────────
    player: Mapped["Player"] = relationship(  # noqa: F821
        "Player", back_populates="game_logs"
    )

    def __repr__(self) -> str:
        return (
            f"<PlayerGameLog player={self.player_id} "
            f"date={self.game_date} matchup='{self.matchup}'>"
        )
