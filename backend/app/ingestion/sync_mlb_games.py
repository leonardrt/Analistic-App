"""
Sincroniza partidos MLB desde MLB Stats API → tabla games.
Actualiza ELOs usando parámetros MLB (K=4/8, home_advantage=50).
"""

from __future__ import annotations

import logging
from datetime import date

from sqlalchemy.orm import Session

from app.config import settings
from app.connectors.mlbstatsapi import MLBGame, MLBStatsAPIConnector
from app.engine import elo as elo_engine
from app.engine.sport_config import get_config as get_sport_config
from app.models.elo import TeamElo
from app.models.game import Game
from app.models.prediction import Prediction
from app.models.team import Team

logger = logging.getLogger(__name__)

MLB_CFG = get_sport_config("mlb")


def sync_mlb_games(
    db: Session,
    connector: MLBStatsAPIConnector,
    season: int | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
) -> dict[str, int]:
    """
    Sincroniza partidos de una temporada MLB.
    Devuelve {inserted, updated, elo_updates}.
    """
    target_season = season or settings.mlb_current_season
    mlb_games = connector.get_games(
        season=target_season, start_date=start_date, end_date=end_date, db=db
    )

    stats = {"inserted": 0, "updated": 0, "elo_updates": 0}

    for mlb_game in mlb_games:
        home = _find_team(db, mlb_game.home_team_mlb_id)
        away = _find_team(db, mlb_game.away_team_mlb_id)

        if not home or not away:
            logger.warning(
                "Equipo MLB no encontrado para gamePk %d (home=%d, away=%d). "
                "Ejecuta sync_mlb_teams primero.",
                mlb_game.game_pk,
                mlb_game.home_team_mlb_id,
                mlb_game.away_team_mlb_id,
            )
            continue

        existing = _find_game(db, mlb_game.game_pk)

        if existing:
            prev_status = existing.status
            _update_game(existing, mlb_game)

            if prev_status != "final" and mlb_game.status == "final":
                _update_elo(db, existing, stats)
                _update_brier(db, existing)

            stats["updated"] += 1
        else:
            game = _create_game(mlb_game, home.id, away.id)
            db.add(game)
            db.flush()

            if mlb_game.status == "final":
                _update_elo(db, game, stats)

            stats["inserted"] += 1

    db.flush()
    logger.info(
        "sync_mlb_games: inserted=%d updated=%d elo_updates=%d",
        stats["inserted"], stats["updated"], stats["elo_updates"],
    )
    return stats


# ─────────────────────────────────────────────────────────────────────────────
# ELO
# ─────────────────────────────────────────────────────────────────────────────


def _update_elo(db: Session, game: Game, stats: dict) -> None:
    if game.home_score is None or game.away_score is None:
        logger.warning("Partido MLB %d marcado final pero sin scores", game.id)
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
        home_advantage=MLB_CFG.home_advantage,
        k_regular=MLB_CFG.k_regular,
        k_playoffs=MLB_CFG.k_playoffs,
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


# ─────────────────────────────────────────────────────────────────────────────
# Constructores y lookups
# ─────────────────────────────────────────────────────────────────────────────


def _find_team(db: Session, mlb_id: int) -> Team | None:
    return (
        db.query(Team)
        .filter(Team.sport == "mlb")
        .filter(Team.external_ids[("mlbstatsapi",)].as_integer() == mlb_id)
        .first()
    )


def _find_game(db: Session, game_pk: int) -> Game | None:
    """Busca partido MLB por external_source + bdl_id reused as pk."""
    return (
        db.query(Game)
        .filter(Game.external_source == "mlbstatsapi", Game.bdl_id == game_pk)
        .first()
    )


def _create_game(mlb: MLBGame, home_id: int, away_id: int) -> Game:
    return Game(
        bdl_id=mlb.game_pk,          # reutilizamos bdl_id como external PK genérico
        external_source="mlbstatsapi",
        home_team_id=home_id,
        away_team_id=away_id,
        scheduled_at=mlb.scheduled_at,
        status=mlb.status,
        home_score=mlb.home_score,
        away_score=mlb.away_score,
        season=mlb.season,
        season_type="playoffs" if mlb.postseason else "regular",
        sport="mlb",
    )


def _update_game(game: Game, mlb: MLBGame) -> None:
    game.status = mlb.status
    game.home_score = mlb.home_score
    game.away_score = mlb.away_score
    game.scheduled_at = mlb.scheduled_at
