"""
Sincroniza partidos de soccer desde football-data.org → tabla games.
Actualiza ELOs usando parámetros Soccer (K=20/30, home_advantage=65).

Para partidos finalizados en Soccer se detecta el empate por:
  home_score == away_score (o por winner == "DRAW" en la API).
"""

from __future__ import annotations

import logging
from datetime import date

from sqlalchemy.orm import Session

from app.config import settings
from app.connectors.footballdataapi import FDGame, FootballDataAPIConnector
from app.engine import elo as elo_engine
from app.engine.sport_config import get_config as get_sport_config
from app.models.elo import TeamElo
from app.models.game import Game
from app.models.prediction import Prediction
from app.models.team import Team

logger = logging.getLogger(__name__)

SOCCER_CFG = get_sport_config("soccer")


def sync_soccer_games(
    db: Session,
    connector: FootballDataAPIConnector,
    competition: str | None = None,
    season: int | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> dict[str, int]:
    """
    Sincroniza partidos de soccer de una competición.
    Devuelve {inserted, updated, elo_updates}.
    """
    target_season = season or settings.soccer_current_season
    fd_games = connector.get_games(
        competition=competition,
        season=target_season,
        date_from=date_from,
        date_to=date_to,
        db=db,
    )

    stats = {"inserted": 0, "updated": 0, "elo_updates": 0}

    for fd_game in fd_games:
        if fd_game.status == "cancelled":
            continue

        home = _find_team(db, fd_game.home_team_fd_id)
        away = _find_team(db, fd_game.away_team_fd_id)

        if not home or not away:
            logger.warning(
                "Equipo soccer no encontrado para partido FD %d (home=%d, away=%d). "
                "Ejecuta sync_soccer_teams primero.",
                fd_game.fd_id,
                fd_game.home_team_fd_id,
                fd_game.away_team_fd_id,
            )
            continue

        existing = _find_game(db, fd_game.fd_id)

        if existing:
            prev_status = existing.status
            _update_game(existing, fd_game)

            if prev_status != "final" and fd_game.status == "final":
                _update_elo(db, existing, fd_game, stats)
                _update_brier(db, existing, fd_game)

            stats["updated"] += 1
        else:
            game = _create_game(fd_game, home.id, away.id, target_season)
            db.add(game)
            db.flush()

            if fd_game.status == "final":
                _update_elo(db, game, fd_game, stats)

            stats["inserted"] += 1

    db.flush()
    logger.info(
        "sync_soccer_games: inserted=%d updated=%d elo_updates=%d",
        stats["inserted"], stats["updated"], stats["elo_updates"],
    )
    return stats


# ─────────────────────────────────────────────────────────────────────────────
# ELO — soccer trata el empate como resultado neutral (0.5 a cada equipo)
# ─────────────────────────────────────────────────────────────────────────────


def _update_elo(
    db: Session, game: Game, fd_game: FDGame, stats: dict
) -> None:
    if game.home_score is None or game.away_score is None:
        return

    # Empate = home_won=False + ajuste simétrico se obtiene automáticamente
    # porque ELO trata el empate como resultado esperado en el centro
    home_won = game.home_score > game.away_score
    is_draw = game.home_score == game.away_score

    home_elo_rec = _get_or_create_elo(db, game.home_team_id, game.season)
    away_elo_rec = _get_or_create_elo(db, game.away_team_id, game.season)

    if is_draw:
        # En empate, si P(home) > 0.5 el local pierde ELO (y viceversa).
        # ELO estándar lo maneja con home_won=True aplicado con peso 0.5,
        # pero la función update() espera bool. Usamos el truco de llamar
        # con home_won=False y luego ajustar manualmente.
        new_home, new_away = elo_engine.update(
            home_elo_rec.elo,
            away_elo_rec.elo,
            home_won=False,   # provisional
            is_playoffs=game.season_type == "playoffs",
            home_advantage=SOCCER_CFG.home_advantage,
            k_regular=SOCCER_CFG.k_regular,
            k_playoffs=SOCCER_CFG.k_playoffs,
        )
        # Resultado del empate = media de ganar y perder para ambos
        new_home_draw = (home_elo_rec.elo + new_home) / 2
        new_away_draw = (away_elo_rec.elo + new_away) / 2

        # Corregir: re-calcular con home_won=True para simétrico correcto
        new_home_win, new_away_win = elo_engine.update(
            home_elo_rec.elo,
            away_elo_rec.elo,
            home_won=True,
            is_playoffs=game.season_type == "playoffs",
            home_advantage=SOCCER_CFG.home_advantage,
            k_regular=SOCCER_CFG.k_regular,
            k_playoffs=SOCCER_CFG.k_playoffs,
        )
        # Empate ELO = promedio entre "home ganó" y "home perdió"
        new_home = (new_home_win + new_home) / 2
        new_away = (new_away_win + new_away) / 2
    else:
        new_home, new_away = elo_engine.update(
            home_elo_rec.elo,
            away_elo_rec.elo,
            home_won=home_won,
            is_playoffs=game.season_type == "playoffs",
            home_advantage=SOCCER_CFG.home_advantage,
            k_regular=SOCCER_CFG.k_regular,
            k_playoffs=SOCCER_CFG.k_playoffs,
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


def _update_brier(db: Session, game: Game, fd_game: FDGame) -> None:
    from app.engine.predictor import update_brier, update_brier_soccer

    preds = (
        db.query(Prediction)
        .filter_by(game_id=game.id)
        .filter(Prediction.brier_score.is_(None))
        .all()
    )
    if not preds or game.home_score is None or game.away_score is None:
        return

    if game.home_score == game.away_score:
        outcome = "draw"
    elif game.home_score > game.away_score:
        outcome = "home"
    else:
        outcome = "away"

    for pred in preds:
        if pred.draw_prob is not None:
            update_brier_soccer(pred.id, outcome, db)
        else:
            update_brier(pred.id, outcome == "home", db)


# ─────────────────────────────────────────────────────────────────────────────
# Lookups y constructores
# ─────────────────────────────────────────────────────────────────────────────


def _find_team(db: Session, fd_id: int) -> Team | None:
    return (
        db.query(Team)
        .filter(Team.sport == "soccer")
        .filter(Team.external_ids[("footballdataapi",)].as_integer() == fd_id)
        .first()
    )


def _find_game(db: Session, fd_id: int) -> Game | None:
    return (
        db.query(Game)
        .filter(Game.external_source == "footballdataapi", Game.bdl_id == fd_id)
        .first()
    )


def _create_game(fd: FDGame, home_id: int, away_id: int, season: int) -> Game:
    return Game(
        bdl_id=fd.fd_id,
        external_source="footballdataapi",
        home_team_id=home_id,
        away_team_id=away_id,
        scheduled_at=fd.scheduled_at,
        status=fd.status,
        home_score=fd.home_score,
        away_score=fd.away_score,
        season=season,
        season_type="playoffs" if fd.matchday is None else "regular",
        sport="soccer",
    )


def _update_game(game: Game, fd: FDGame) -> None:
    game.status = fd.status
    game.home_score = fd.home_score
    game.away_score = fd.away_score
    game.scheduled_at = fd.scheduled_at
