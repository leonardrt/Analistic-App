"""
Endpoint de ranking ELO.

Devuelve los 30 equipos NBA ordenados por Elo descendente usando los
valores guardados en team_elo, que son los mismos que usa elo_v1 para
calcular win_probability en cada partido.

La ventaja de jugar en casa (+100 ELO pts) se aplica al comparar dos
equipos en un partido concreto, pero NO altera el Elo base del ranking:
  - PHI Elo base 1576.8  →  rank más bajo
  - BOS Elo base 1603.4  →  rank más alto
  Aunque PHI sea favorito (60 %) cuando recibe a BOS en casa.
"""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models.elo import TeamElo
from app.models.team import Team
from app.schemas.ranking import RankingEntry, RankingsOut

router = APIRouter(prefix="/api/v1", tags=["rankings"])

TEAM_COUNT = 30   # NBA y MLB tienen 30 equipos cada uno


@router.get("/rankings", response_model=RankingsOut)
def get_rankings(
    season: int | None = Query(
        None,
        description="Temporada (ej. 2026 = 2026-27). Sin valor usa la temporada actual.",
    ),
    sport: str = Query("nba", description="Deporte: nba | mlb"),
    db: Session = Depends(get_db),
):
    """
    Ranking ELO de los 30 equipos para la temporada y deporte indicados.

    Ordena por Elo descendente; los empates exactos se resuelven por
    full_name ascendente para mantener un orden consistente.
    Los equipos sin Elo aparecen al final marcados como «Pendiente».
    """
    target_season = season or (
        settings.nba_current_season if sport == "nba" else settings.mlb_current_season
    )

    # Conferencias válidas según deporte
    conferences = ["East", "West"] if sport == "nba" else ["AL", "NL"]

    # ── Equipos con Elo registrado ─────────────────────────────────
    elo_rows = (
        db.query(TeamElo, Team)
        .join(Team, Team.id == TeamElo.team_id)
        .filter(TeamElo.season == target_season, Team.sport == sport)
        .order_by(TeamElo.elo.desc(), Team.full_name.asc())
        .all()
    )

    # IDs de equipos que ya tienen Elo
    ranked_team_ids = {team.id for _, team in elo_rows}

    # ── Equipos sin Elo (aún no procesados) ───────────────────────
    pending_teams = (
        db.query(Team)
        .filter(
            Team.sport == sport,
            Team.conference.in_(conferences),
            Team.id.notin_(ranked_team_ids),
        )
        .order_by(Team.full_name.asc())
        .all()
    )

    # ── Construir entradas del ranking ─────────────────────────────
    entries: list[RankingEntry] = []

    rank = 1
    for elo_rec, team in elo_rows:
        entries.append(
            RankingEntry(
                rank=rank,
                team_id=team.id,
                abbreviation=team.abbreviation,
                full_name=team.full_name,
                city=team.city,
                conference=team.conference,
                division=team.division,
                elo=round(elo_rec.elo, 1),
                games_played=elo_rec.games_played,
                updated_at=elo_rec.updated_at,
            )
        )
        rank += 1

    for team in pending_teams:
        entries.append(
            RankingEntry(
                rank=None,
                team_id=team.id,
                abbreviation=team.abbreviation,
                full_name=team.full_name,
                city=team.city,
                conference=team.conference,
                division=team.division,
                elo=None,
                games_played=None,
                updated_at=None,
            )
        )

    teams_with_elo = len(elo_rows)

    return RankingsOut(
        season=target_season,
        total_teams=TEAM_COUNT,
        teams_with_elo=teams_with_elo,
        is_provisional=teams_with_elo < TEAM_COUNT,
        generated_at=datetime.now(timezone.utc),
        entries=entries,
    )
