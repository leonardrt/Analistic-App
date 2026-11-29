"""
Sincroniza equipos de soccer desde football-data.org → tabla teams.

Estrategia: upsert por fd_id almacenado en external_ids.
Un mismo equipo puede aparecer en varias competiciones pero se guarda
una sola vez (mismo club, misma liga). Se actualiza si ya existe.
"""

from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from app.connectors.footballdataapi import FootballDataAPIConnector, FDTeam
from app.models.team import Team

logger = logging.getLogger(__name__)


def sync_soccer_teams(
    db: Session,
    connector: FootballDataAPIConnector,
    competition: str | None = None,
) -> int:
    """
    Sincroniza equipos de una competición de soccer.
    Devuelve el número de equipos procesados.
    """
    teams = connector.get_teams(competition=competition, db=db)
    count = 0

    for fd_team in teams:
        existing = _find_team(db, fd_team.fd_id)
        if existing:
            _update_team(existing, fd_team)
            logger.debug("Soccer team actualizado: %s", fd_team.tla)
        else:
            db.add(_create_team(fd_team))
            logger.info("Soccer team nuevo: %s", fd_team.name)
        count += 1

    db.flush()
    logger.info("sync_soccer_teams: %d equipos procesados", count)
    return count


def _find_team(db: Session, fd_id: int) -> Team | None:
    return (
        db.query(Team)
        .filter(Team.sport == "soccer")
        .filter(Team.external_ids[("footballdataapi",)].as_integer() == fd_id)
        .first()
    )


def _create_team(t: FDTeam) -> Team:
    return Team(
        name=t.short_name,
        full_name=t.name,
        abbreviation=t.tla,
        city=t.area,
        conference=t.competition,   # usamos conference para guardar el código de liga
        division=None,
        sport="soccer",
        external_ids={"footballdataapi": t.fd_id},
    )


def _update_team(team: Team, t: FDTeam) -> None:
    team.name = t.short_name
    team.full_name = t.name
    team.abbreviation = t.tla
    team.city = t.area
    team.conference = t.competition
