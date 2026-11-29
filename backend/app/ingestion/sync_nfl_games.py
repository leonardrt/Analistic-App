"""
Sincroniza partidos NFL desde ESPN → tabla games.
Actualiza ELOs usando parámetros NFL (K=20/40, home_advantage=48).
"""

from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from app.config import settings
from app.connectors.espn_nfl import ESPNGame, ESPNNFLConnector
from app.engine import elo as elo_engine
from app.engine.sport_config import get_config as get_sport_config
from app.models.elo import TeamElo
from app.models.game import Game
from app.models.prediction import Prediction
from app.models.team import Team

logger = logging.getLogger(__name__)

NFL_CFG = get_sport_config("nfl")


def sync_nfl_games(
    db: Session,
    connector: ESPNNFLConnector,
    season: int | None = None,
    week: int | None = None,
) -> dict[str, int]:
    """
    Sincroniza partidos de una semana o temporada NFL.
    Devuelve {inserted, updated, elo_updates}.
    """
    target_season = season or settings.nfl_current_season
    espn_games = connector.get_games(season=target_season, week=week, db=db)

    stats = {"inserted": 0, "updated": 0, "elo_updates": 0}

    for eg in espn_games:
        home = _find_team(db, eg.home_team_espn_id)
        away = _find_team(db, eg.away_team_espn_id)

        if not home or not away:
            logger.warning(
                "Equipo NFL no encontrado para evento ESPN %s (home=%s, away=%s). "
                "Ejecuta sync_nfl_teams primero.",
                eg.espn_id, eg.home_team_espn_id, eg.away_team_espn_id,
            )
            continue

        existing = _find_game(db, eg.espn_id)

        if existing:
            prev_status = existing.status
            _update_game(existing, eg)

            if prev_status != "final" and eg.status == "final":
                _update_elo(db, existing, stats)
                _update_brier(db, existing)

            stats["updated"] += 1
        else:
            game = _create_game(eg, home.id, away.id)
            db.add(game)
            db.flush()

            if eg.status == "final":
                _update_elo(db, game, stats)

            stats["inserted"] += 1

    db.flush()
    logger.info(
        "sync_nfl_games: inserted=%d updated=%d elo_updates=%d",
        stats["inserted"], stats["updated"], stats["elo_updates"],
    )
    return stats


def _update_elo(db: Session, game: Game, stats: dict) -> None:
    if game.home_score is None or game.away_score is None:
        return

    home_won = game.home_score > game.away_score
    is_playoffs = game.season_type == "playoffs"

    home_elo_rec = _get_or_create_elo(db, game.home_team_id, game.season)
    away_elo_rec = _get_or_create_elo(db, game.away_team_id, game.season)

    new_home, new_away = elo_engine.update(
        home_elo_rec.elo,
        away_elo_rec.elo,
        home_won=home_won,
        is_playoffs=is_playoffs,
        home_advantage=NFL_CFG.home_advantage,
        k_regular=NFL_CFG.k_regular,
        k_playoffs=NFL_CFG.k_playoffs,
    )

    home_elo_rec.elo = new_home
    home_elo_rec.games_played += 1
    home_elo_rec.last_game_id = game.id

    away_elo_rec.elo = new_away
    away_elo_rec.games_played += 1
    away_elo_rec.last_game_id = game.id

    stats["elo_updates"] += 1


def _get_or_create_elo(db: Session, team_id: int, season: int) -> TeamElo:
    rec = db.query(TeamElo).filter_by(team_id=team_id, season=season).first()
    if rec:
        return rec
    rec = TeamElo(team_id=team_id, season=season, elo=elo_engine.INITIAL_ELO)
    db.add(rec)
    db.flush()
    return rec


def _update_brier(db: Session, game: Game) -> None:
    from app.engine.predictor import update_brier

    preds = (
        db.query(Prediction)
        .filter_by(game_id=game.id)
        .filter(Prediction.brier_score.is_(None))
        .all()
    )
    if not preds or game.home_score is None or game.away_score is None:
        return

    home_won = game.home_score > game.away_score
    for pred in preds:
        update_brier(pred.id, home_won, db)


def _find_team(db: Session, espn_id: str) -> Team | None:
    return (
        db.query(Team)
        .filter(Team.sport == "nfl")
        .filter(Team.external_ids[("espn_nfl",)].as_string() == espn_id)
        .first()
    )


def _find_game(db: Session, espn_id: str) -> Game | None:
    return (
        db.query(Game)
        .filter(Game.external_source == "espn_nfl")
        .filter(Game.arena == espn_id)   # reuse arena field for ESPN ID string
        .first()
    )


def _create_game(eg: ESPNGame, home_id: int, away_id: int) -> Game:
    return Game(
        bdl_id=None,
        external_source="espn_nfl",
        arena=eg.espn_id,            # store ESPN ID in arena field
        home_team_id=home_id,
        away_team_id=away_id,
        scheduled_at=eg.scheduled_at,
        status=eg.status,
        home_score=eg.home_score,
        away_score=eg.away_score,
        season=eg.season,
        season_type="playoffs" if eg.postseason else "regular",
        sport="nfl",
    )


def _update_game(game: Game, eg: ESPNGame) -> None:
    game.status = eg.status
    game.home_score = eg.home_score
    game.away_score = eg.away_score
    game.scheduled_at = eg.scheduled_at
