"""
Bootstrap histórico — seed de temporadas completas en orden cronológico.

La diferencia clave con sync_games:
  sync_games procesa partidos conforme llegan del API (orden de paginación).
  seed_historical_season recibe todos los juegos PRE-ORDENADOS por fecha
  y los procesa uno a uno — crítico para que los ELOs sean exactos.

Flujo de bootstrap:
  Para cada temporada histórica:
    1. Descargar todos los partidos del API
    2. Filtrar solo los "final"
    3. Ordenar por scheduled_at (cronológico)
    4. Upsert en DB + actualizar ELO en orden
  Entre temporadas:
    5. Aplicar regresión estacional (blend 1/3 hacia media 1500)
    6. Crear registros TeamElo para la siguiente temporada con el ELO regresado
"""

from __future__ import annotations

import logging
from typing import Sequence

from sqlalchemy.orm import Session

from app.connectors.balldontlie import BDLGame
from app.engine import elo as elo_engine
from app.ingestion.sync_games import (
    _create_game,
    _update_game,
    get_or_create_elo,
)
from app.models.elo import TeamElo
from app.models.game import Game
from app.models.team import Team

logger = logging.getLogger(__name__)


def seed_historical_season(
    db: Session,
    season: int,
    bdl_games: Sequence[BDLGame],
) -> dict[str, int]:
    """
    Inserta o actualiza partidos de una temporada histórica
    en orden estrictamente cronológico y actualiza ELOs.

    bdl_games: lista de BDLGame ya filtrados (status == "final").
               Esta función los ordena internamente por fecha.

    Devuelve: {inserted, skipped, elo_updates}
    """
    # Ordenar cronológicamente — crítico para exactitud del ELO
    sorted_games = sorted(bdl_games, key=lambda g: g.scheduled_at)

    # Precarga teams en un dict para evitar N+1 queries
    teams: dict[int, Team] = {
        t.bdl_id: t
        for t in db.query(Team).all()
        if t.bdl_id is not None
    }

    stats = {"inserted": 0, "skipped": 0, "elo_updates": 0}

    for bdl_game in sorted_games:
        home = teams.get(bdl_game.home_team_bdl_id)
        away = teams.get(bdl_game.away_team_bdl_id)

        if not home or not away:
            logger.debug(
                "Skip partido BDL %d — equipos no en DB (home_bdl=%d away_bdl=%d)",
                bdl_game.bdl_id, bdl_game.home_team_bdl_id, bdl_game.away_team_bdl_id,
            )
            stats["skipped"] += 1
            continue

        existing = db.query(Game).filter_by(bdl_id=bdl_game.bdl_id).first()

        if existing:
            if existing.status != "final":
                # Actualizar a final y recalcular ELO
                _update_game(existing, bdl_game)
                _apply_elo(db, existing, stats)
            # Si ya es final → ya fue procesado, no tocar ELO
            continue

        # Insertar nuevo
        game = _create_game(bdl_game, home.id, away.id)
        db.add(game)
        db.flush()  # necesitamos game.id para el ELO

        _apply_elo(db, game, stats)
        stats["inserted"] += 1

    db.flush()
    logger.info(
        "seed_historical_season(%d): inserted=%d skipped=%d elo_updates=%d",
        season, stats["inserted"], stats["skipped"], stats["elo_updates"],
    )
    return stats


def apply_season_reversion_all(
    db: Session,
    from_season: int,
    to_season: int,
) -> int:
    """
    Al final de una temporada, aplica regresión estacional a todos los equipos
    y crea registros TeamElo para la siguiente temporada.

    Regresión: new_elo = elo × 0.67 + 1500 × 0.33
      Equipos buenos bajan; equipos malos suben.
      Evita que las diferencias de ELO se amplíen sin límite.

    Devuelve: número de equipos procesados.
    """
    current_elos = db.query(TeamElo).filter_by(season=from_season).all()

    if not current_elos:
        logger.warning(
            "apply_season_reversion_all: sin registros para temporada %d", from_season
        )
        return 0

    count = 0
    for elo_rec in current_elos:
        new_elo = elo_engine.apply_season_reversion(elo_rec.elo)

        # Crear o actualizar el registro de la siguiente temporada
        next_rec = (
            db.query(TeamElo)
            .filter_by(team_id=elo_rec.team_id, season=to_season)
            .first()
        )
        if next_rec:
            # Si ya existe (el seed se corrió parcialmente), actualizar
            next_rec.elo = new_elo
            next_rec.games_played = 0
        else:
            db.add(
                TeamElo(
                    team_id=elo_rec.team_id,
                    season=to_season,
                    elo=new_elo,
                    games_played=0,
                )
            )
        count += 1

    db.flush()
    logger.info(
        "apply_season_reversion_all: %d→%d, %d equipos procesados",
        from_season, to_season, count,
    )
    return count


# ─────────────────────────────────────────────────────────────────────────────
# Helper interno
# ─────────────────────────────────────────────────────────────────────────────


def _apply_elo(db: Session, game: Game, stats: dict) -> None:
    """Aplica actualización ELO para un partido finalizado."""
    if game.home_score is None or game.away_score is None:
        return

    home_won = game.home_score > game.away_score
    is_playoffs = game.season_type == "playoffs"

    home_rec = get_or_create_elo(db, game.home_team_id, game.season)
    away_rec = get_or_create_elo(db, game.away_team_id, game.season)

    new_home, new_away = elo_engine.update(
        home_rec.elo, away_rec.elo,
        home_won=home_won,
        is_playoffs=is_playoffs,
    )

    home_rec.elo = new_home
    home_rec.games_played += 1
    home_rec.last_game_id = game.id

    away_rec.elo = new_away
    away_rec.games_played += 1
    away_rec.last_game_id = game.id

    stats["elo_updates"] += 1
