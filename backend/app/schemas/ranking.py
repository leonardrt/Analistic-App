"""
Esquemas de respuesta para el ranking ELO.

El ranking usa el Elo guardado en team_elo (el mismo que usa elo_v1
para calcular win_probability). La ventaja de localía (+100 pts) se
aplica solo al comparar dos equipos en un partido concreto; aquí el
orden es siempre por Elo base, sin modificadores.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class RankingEntry(BaseModel):
    # None mientras el equipo no tenga Elo procesado aún
    rank: int | None
    team_id: int
    abbreviation: str
    full_name: str
    city: str
    conference: str | None
    division: str | None
    elo: float | None          # None → "Pendiente"
    games_played: int | None   # None → "Pendiente"
    updated_at: datetime | None

    model_config = {"from_attributes": True}


class RankingsOut(BaseModel):
    season: int
    total_teams: int           # equipos esperados (30 NBA)
    teams_with_elo: int        # equipos con Elo calculado
    is_provisional: bool       # True si teams_with_elo < total_teams
    generated_at: datetime
    entries: list[RankingEntry]
