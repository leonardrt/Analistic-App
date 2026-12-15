from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    DateTime,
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


class PlayerTeamHistory(Base):
    """
    Registra la pertenencia de un jugador a un equipo por temporada.

    Append-only: nunca se borra un registro histórico.
    Si un jugador fue traspasado en la misma temporada, tendrá 2 filas
    con is_primary_team=False en la fila del equipo de origen.

    source:
      "bdl_roster"      — datos de /v1/players de BallDontLie (equipo actual)
      "nba_api_career"  — inferido de PlayerCareerStats.TEAM_ABBREVIATION
      "manual"          — corrección manual verificada

    confirmed: True si el vínculo fue verificado por ≥2 fuentes o revisión manual.
    """

    __tablename__ = "player_team_history"
    __table_args__ = (
        UniqueConstraint(
            "player_id", "team_id", "season", "season_type",
            name="uq_player_team_season_type",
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

    # "regular" | "playoffs" | "two_way" | "g_league"
    season_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default="regular"
    )

    # False cuando el jugador fue traspasado y aparece para 2 equipos en la misma temporada
    is_primary_team: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    games_played: Mapped[int | None] = mapped_column(Integer)

    # "bdl_roster" | "nba_api_career" | "manual"
    source: Mapped[str] = mapped_column(String(30), nullable=False)

    # Detalle libre: ej. "nba_api TEAM_ID=1610612748 season=2026-27"
    source_detail: Mapped[str | None] = mapped_column(Text)

    # True si verificado manualmente o por 2 fuentes independientes
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    notes: Mapped[str | None] = mapped_column(Text)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now
    )

    # ── Relaciones ───────────────────────────────────────────────────────────
    player: Mapped["Player"] = relationship(  # noqa: F821
        "Player", back_populates="team_histories"
    )
    team: Mapped["Team"] = relationship(  # noqa: F821
        "Team", foreign_keys=[team_id]
    )

    def __repr__(self) -> str:
        return (
            f"<PlayerTeamHistory player={self.player_id} "
            f"team={self.team_id} season={self.season}>"
        )
