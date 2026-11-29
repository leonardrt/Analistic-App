"""
Sincroniza partidos desde BallDontLie → tabla games.
Actualiza ELOs cuando un partido cambia a estado "final".
"""

from __future__ import annotations

import logging
from datetime import date

from sqlalchemy.orm import Session

from app.config import settings
from app.connectors.balldontlie import BallDontLieConnector, BDLGame
from app.engine import elo as elo_engine
from app.models.elo import TeamElo
from app.models.game import Game
from app.models.prediction import Prediction
from app.models.team import Team

logger = logging.getLogger(__name__)


def sync_games(
    db: Session,
    connector: BallDontLieConnector,
    season: int | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
) -> dict[str, int]:
    """
    Sincroniza partidos de una temporada.
    Devuelve {inserted, updated, elo_updates}.
    """
    target_season = season or settings.nba_current_season
    bdl_games = connector.get_games(
        season=target_season, start_date=start_date, end_date=end_date, db=db
    )

    stats = {"inserted": 0, "updated": 0, "elo_updates": 0}

    for bdl_game in bdl_games:
        home = db.query(Team).filter_by(bdl_id=bdl_game.home_team_bdl_id).first()
        away = db.query(Team).filter_by(bdl_id=bdl_game.away_team_bdl_id).first()

        if not home or not away:
            logger.warning(
                "Equipo no encontrado para partido BDL %d (home_bdl=%d, away_bdl=%d). "
                "Ejecuta sync_teams primero.",
                bdl_game.bdl_id,
                bdl_game.home_team_bdl_id,
                bdl_game.away_team_bdl_id,
            )
            continue

        existing = db.query(Game).filter_by(bdl_id=bdl_game.bdl_id).first()

        if existing:
            prev_status = existing.status
            _update_game(existing, bdl_game)

            if prev_status != "final" and bdl_game.status == "final":
                _update_elo(db, existing, stats)
                _update_brier(db, existing)

            stats["updated"] += 1
        else:
            game = _create_game(bdl_game, home.id, away.id)
            db.add(game)
            db.flush()  # necesitamos el ID para ELO

            if bdl_game.status == "final":
                _update_elo(db, game, stats)

            stats["inserted"] += 1

    db.flush()
    logger.info(
        "sync_games: inserted=%d updated=%d elo_updates=%d",
        stats["inserted"], stats["updated"], stats["elo_updates"],
    )
    return stats


# ─────────────────────────────────────────────────────────────────────────────
# ELO
# ─────────────────────────────────────────────────────────────────────────────


def _update_elo(db: Session, game: Game, stats: dict) -> None:
    """Actualiza los ELOs de ambos equipos tras un partido finalizado."""
    if game.home_score is None or game.away_score is None:
        logger.warning("Partido %d marcado final pero sin scores", game.id)
        return

    home_won = game.home_score > game.away_score
    is_playoffs = game.season_type == "playoffs"

    home_elo_rec = _get_or_create_elo(db, game.home_team_id, game.season)
    away_elo_rec = _get_or_create_elo(db, game.away_team_id, game.season)

    new_home, new_away = elo_engine.update(
        home_elo_rec.elo, away_elo_rec.elo, home_won=home_won, is_playoffs=is_playoffs
    )

    home_elo_rec.elo = new_home
    home_elo_rec.games_played += 1
    home_elo_rec.last_game_id = game.id

    away_elo_rec.elo = new_away
    away_elo_rec.games_played += 1
    away_elo_rec.last_game_id = game.id

    stats["elo_updates"] += 1
    logger.debug(
        "ELO actualizado partido %d: home %.1f→%.1f, away %.1f→%.1f",
        game.id,
        home_elo_rec.elo - (new_home - home_elo_rec.elo),   # valor previo aproximado
        new_home,
        away_elo_rec.elo - (new_away - away_elo_rec.elo),
        new_away,
    )


def get_or_create_elo(db: Session, team_id: int, season: int) -> TeamElo:
    """Público — usado también por bootstrap.py."""
    rec = db.query(TeamElo).filter_by(team_id=team_id, season=season).first()
    if rec:
        return rec
    rec = TeamElo(team_id=team_id, season=season, elo=elo_engine.INITIAL_ELO)
    db.add(rec)
    db.flush()
    return rec


# Alias privado para compatibilidad interna
_get_or_create_elo = get_or_create_elo


def _update_brier(db: Session, game: Game) -> None:
    """Calcula Brier score de predicciones pendientes para este partido."""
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
# Constructores
# ─────────────────────────────────────────────────────────────────────────────


def _create_game(bdl: BDLGame, home_id: int, away_id: int) -> Game:
    return Game(
        bdl_id=bdl.bdl_id,
        external_source="balldontlie",
        home_team_id=home_id,
        away_team_id=away_id,
        scheduled_at=bdl.scheduled_at,
        status=bdl.status,
        home_score=bdl.home_score,
        away_score=bdl.away_score,
        season=bdl.season,
        season_type="playoffs" if bdl.postseason else "regular",
    )


def _update_game(game: Game, bdl: BDLGame) -> None:
    game.status = bdl.status
    game.home_score = bdl.home_score
    game.away_score = bdl.away_score
    game.scheduled_at = bdl.scheduled_at
