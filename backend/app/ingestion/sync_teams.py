"""
Sincroniza equipos desde BallDontLie → tabla teams.

Estrategia: upsert por bdl_id.
- Si el equipo ya existe, actualiza nombre/conferencia/división.
- Si no existe, lo inserta.
- No elimina equipos existentes (safe para producción).
"""

from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from app.connectors.balldontlie import BallDontLieConnector, BDLTeam
from app.models.team import Team

logger = logging.getLogger(__name__)


def sync_teams(db: Session, connector: BallDontLieConnector) -> int:
    """
    Sincroniza los 30 equipos NBA activos.
    BallDontLie puede devolver equipos de G-League u otras ligas —
    se filtran manteniendo solo los de conferencia East o West.
    Devuelve el número de equipos procesados.
    """
    all_teams = connector.get_teams(db=db)
    # Solo equipos NBA activos (conferencia East o West, no G-League)
    teams = [t for t in all_teams if t.conference in ("East", "West")]
    count = 0

    for bdl_team in teams:
        existing = db.query(Team).filter_by(bdl_id=bdl_team.bdl_id).first()
        if existing:
            _update_team(existing, bdl_team)
            logger.debug("Team actualizado: %s", bdl_team.abbreviation)
        else:
            db.add(_create_team(bdl_team))
            logger.info("Team nuevo: %s", bdl_team.full_name)
        count += 1

    db.flush()
    logger.info("sync_teams: %d equipos procesados", count)
    return count


def _create_team(t: BDLTeam) -> Team:
    return Team(
        bdl_id=t.bdl_id,
        name=t.name,
        full_name=t.full_name,
        abbreviation=t.abbreviation,
        city=t.city,
        conference=t.conference,
        division=t.division,
        external_ids={"balldontlie": t.bdl_id},
    )


def _update_team(team: Team, t: BDLTeam) -> None:
    team.name = t.name
    team.full_name = t.full_name
    team.abbreviation = t.abbreviation
    team.city = t.city
    team.conference = t.conference
    team.division = t.division
