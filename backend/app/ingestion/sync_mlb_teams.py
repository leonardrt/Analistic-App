"""
Sincroniza equipos MLB desde MLB Stats API → tabla teams.

Estrategia: upsert por mlb_id almacenado en external_ids.
- Si ya existe, actualiza nombre/liga/división.
- Si no existe, lo inserta con sport="mlb".
"""

from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from app.connectors.mlbstatsapi import MLBStatsAPIConnector, MLBTeam
from app.models.team import Team

logger = logging.getLogger(__name__)


def sync_mlb_teams(db: Session, connector: MLBStatsAPIConnector) -> int:
    """
    Sincroniza los 30 equipos MLB activos.
    Devuelve el número de equipos procesados.
    """
    all_teams = connector.get_teams(db=db)
    count = 0

    for mlb_team in all_teams:
        existing = _find_team(db, mlb_team.mlb_id)
        if existing:
            _update_team(existing, mlb_team)
            logger.debug("MLB team actualizado: %s", mlb_team.abbreviation)
        else:
            db.add(_create_team(mlb_team))
            logger.info("MLB team nuevo: %s", mlb_team.full_name)
        count += 1

    db.flush()
    logger.info("sync_mlb_teams: %d equipos procesados", count)
    return count


def _find_team(db: Session, mlb_id: int) -> Team | None:
    """Busca por external_ids->>'mlbstatsapi'."""
    # PostgreSQL JSONB path: cast a text y compara
    return (
        db.query(Team)
        .filter(Team.sport == "mlb")
        .filter(Team.external_ids[("mlbstatsapi",)].as_integer() == mlb_id)
        .first()
    )


def _create_team(t: MLBTeam) -> Team:
    return Team(
        name=t.name,
        full_name=t.full_name,
        abbreviation=t.abbreviation,
        city=t.location_name,
        conference=_league_to_conference(t.league),
        division=t.division,
        sport="mlb",
        external_ids={"mlbstatsapi": t.mlb_id},
    )


def _update_team(team: Team, t: MLBTeam) -> None:
    team.name = t.name
    team.full_name = t.full_name
    team.abbreviation = t.abbreviation
    team.city = t.location_name
    team.conference = _league_to_conference(t.league)
    team.division = t.division


def _league_to_conference(league: str) -> str:
    """Mapea 'American League' / 'National League' a 'AL' / 'NL'."""
    if "American" in league:
        return "AL"
    if "National" in league:
        return "NL"
    return league
