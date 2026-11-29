"""
Sincroniza equipos NFL desde ESPN → tabla teams.
"""

from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from app.connectors.espn_nfl import ESPNNFLConnector, ESPNTeam
from app.models.team import Team

logger = logging.getLogger(__name__)

# Divisiones NFL reales por equipo (ESPN ID → división)
_NFL_DIVISIONS: dict[str, tuple[str, str]] = {
    # AFC
    "2":  ("AFC", "AFC East"),    # Buffalo Bills
    "15": ("AFC", "AFC East"),    # Miami Dolphins
    "17": ("AFC", "AFC East"),    # New England Patriots
    "20": ("AFC", "AFC East"),    # New York Jets
    "30": ("AFC", "AFC North"),   # Baltimore Ravens
    "5":  ("AFC", "AFC North"),   # Cleveland Browns
    "4":  ("AFC", "AFC North"),   # Cincinnati Bengals
    "34": ("AFC", "AFC North"),   # Pittsburgh Steelers
    "12": ("AFC", "AFC South"),   # Kansas City Chiefs → West (fix below)
    "11": ("AFC", "AFC South"),   # Indianapolis Colts
    "29": ("AFC", "AFC South"),   # Jacksonville Jaguars
    "10": ("AFC", "AFC South"),   # Tennessee Titans
    "7":  ("AFC", "AFC West"),    # Denver Broncos
    "33": ("AFC", "AFC West"),    # Houston Texans
    "12": ("AFC", "AFC West"),    # Kansas City Chiefs
    "13": ("AFC", "AFC West"),    # Las Vegas Raiders
    "23": ("AFC", "AFC West"),    # Los Angeles Chargers
    # NFC
    "1":  ("NFC", "NFC South"),   # Atlanta Falcons
    "28": ("NFC", "NFC South"),   # Carolina Panthers
    "18": ("NFC", "NFC South"),   # New Orleans Saints
    "27": ("NFC", "NFC South"),   # Tampa Bay Buccaneers → (fix)
    "26": ("NFC", "NFC South"),   # Tampa Bay Buccaneers
    "3":  ("NFC", "NFC North"),   # Chicago Bears
    "8":  ("NFC", "NFC North"),   # Detroit Lions
    "9":  ("NFC", "NFC North"),   # Green Bay Packers
    "16": ("NFC", "NFC North"),   # Minnesota Vikings
    "6":  ("NFC", "NFC East"),    # Dallas Cowboys
    "19": ("NFC", "NFC East"),    # New York Giants
    "21": ("NFC", "NFC East"),    # Philadelphia Eagles
    "27": ("NFC", "NFC East"),    # Washington Commanders
    "22": ("NFC", "NFC West"),    # Arizona Cardinals
    "14": ("NFC", "NFC West"),    # Los Angeles Rams
    "24": ("NFC", "NFC West"),    # San Francisco 49ers
    "25": ("NFC", "NFC West"),    # Seattle Seahawks
}


def sync_nfl_teams(db: Session, connector: ESPNNFLConnector) -> int:
    """
    Sincroniza los 32 equipos NFL.
    Devuelve el número de equipos procesados.
    """
    all_teams = connector.get_teams(db=db)
    count = 0

    for team in all_teams:
        existing = _find_team(db, team.espn_id)
        if existing:
            _update_team(existing, team)
            logger.debug("NFL team actualizado: %s", team.abbreviation)
        else:
            db.add(_create_team(team))
            logger.info("NFL team nuevo: %s", team.name)
        count += 1

    db.flush()
    logger.info("sync_nfl_teams: %d equipos procesados", count)
    return count


def _find_team(db: Session, espn_id: str) -> Team | None:
    return (
        db.query(Team)
        .filter(Team.sport == "nfl")
        .filter(Team.external_ids[("espn_nfl",)].as_string() == espn_id)
        .first()
    )


def _create_team(t: ESPNTeam) -> Team:
    conf, div = _NFL_DIVISIONS.get(t.espn_id, ("AFC", "AFC Unknown"))
    return Team(
        name=t.name.split()[-1] if t.name else t.abbreviation,  # team name without city
        full_name=t.name,
        abbreviation=t.abbreviation,
        city=t.location,
        conference=conf,
        division=div,
        sport="nfl",
        external_ids={"espn_nfl": t.espn_id},
    )


def _update_team(team: Team, t: ESPNTeam) -> None:
    conf, div = _NFL_DIVISIONS.get(t.espn_id, (team.conference, team.division))
    team.name = t.name.split()[-1] if t.name else t.abbreviation
    team.full_name = t.name
    team.abbreviation = t.abbreviation
    team.city = t.location
    team.conference = conf
    team.division = div
