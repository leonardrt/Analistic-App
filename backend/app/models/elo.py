from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, ForeignKey, Integer, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class TeamElo(Base):
    """
    Rating ELO de cada equipo por temporada.
    Se actualiza tras cada partido finalizado.
    """

    __tablename__ = "team_elo"
    __table_args__ = (
        UniqueConstraint("team_id", "season", name="uq_team_elo_season"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"), nullable=False)
    season: Mapped[int] = mapped_column(Integer, nullable=False)

    elo: Mapped[float] = mapped_column(Float, default=1500.0, nullable=False)
    games_played: Mapped[int] = mapped_column(Integer, default=0)

    # FK al último partido que modificó este rating
    last_game_id: Mapped[int | None] = mapped_column(
        ForeignKey("games.id"), nullable=True
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )

    # Relaciones
    team: Mapped["Team"] = relationship("Team", back_populates="elo_records")  # noqa: F821

    def __repr__(self) -> str:
        return f"<TeamElo team={self.team_id} season={self.season} elo={self.elo:.1f}>"
