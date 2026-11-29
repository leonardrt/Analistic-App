"""
Sincronización de cuotas de The Odds API → tabla odds.

Flujo:
  1. Obtener eventos próximos de TheOddsAPIConnector.
  2. Para cada evento, buscar el partido correspondiente en la BD
     por fecha + nombre completo de equipos (case-insensitive).
  3. Para cada bookmaker del evento, insertar un registro Odds
     si aún no existe (misma combinación game_id/bookmaker/market/observed_at).
  4. Devolver estadísticas de la operación.

Notas:
  - No modifica partidos existentes ni ratings ELO.
  - Los registros Odds son inmutables (histórico de snapshots).
  - Si un partido no se encuentra en BD, se registra una advertencia y se omite.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.connectors.theoddsapi import OddsAPIEvent, TheOddsAPIConnector
from app.models.game import Game
from app.models.odds import Odds
from app.models.team import Team

logger = logging.getLogger(__name__)

SOURCE = "the_odds_api"


def sync_odds(
    db: Session,
    connector: TheOddsAPIConnector,
) -> dict[str, int]:
    """
    Sincroniza cuotas desde TheOddsAPI hacia la tabla odds.

    Returns:
        {
            "events_fetched": int,
            "events_matched": int,
            "odds_inserted": int,
            "odds_skipped": int,   # duplicados ignorados
        }
    """
    stats = {
        "events_fetched": 0,
        "events_matched": 0,
        "odds_inserted": 0,
        "odds_skipped": 0,
    }

    events = connector.get_upcoming_odds(db=db)
    stats["events_fetched"] = len(events)

    for event in events:
        game = _find_game(db, event)
        if game is None:
            logger.warning(
                "Partido no encontrado para evento: %s vs %s @ %s",
                event.home_team,
                event.away_team,
                event.commence_time.date(),
            )
            continue

        stats["events_matched"] += 1

        for bk in event.bookmakers:
            if bk.home_odds is None and bk.away_odds is None:
                continue

            inserted = _upsert_odds(db, game.id, bk.title, bk.last_update, bk.home_odds, bk.away_odds)
            if inserted:
                stats["odds_inserted"] += 1
            else:
                stats["odds_skipped"] += 1

    return stats


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────


def _find_game(db: Session, event: OddsAPIEvent) -> Game | None:
    """
    Busca un partido en BD por fecha y nombres de equipo (case-insensitive).
    Ventana de búsqueda: ±1 día alrededor de commence_time (cubre desfases de zona horaria).
    """
    target_date = event.commence_time.date()
    window_start = datetime(
        target_date.year, target_date.month, target_date.day,
        0, 0, 0, tzinfo=timezone.utc
    )
    window_end = window_start + timedelta(days=1)

    home_norm = event.home_team.lower().strip()
    away_norm = event.away_team.lower().strip()

    games = (
        db.query(Game)
        .join(Team, Game.home_team_id == Team.id)
        .filter(
            Game.scheduled_at >= window_start,
            Game.scheduled_at < window_end,
        )
        .all()
    )

    for game in games:
        ht = game.home_team.full_name.lower().strip() if game.home_team else ""
        at = game.away_team.full_name.lower().strip() if game.away_team else ""

        if ht == home_norm and at == away_norm:
            return game

        # Fallback: comparar solo el nombre corto por si difieren
        ht_short = game.home_team.name.lower().strip() if game.home_team else ""
        at_short = game.away_team.name.lower().strip() if game.away_team else ""
        home_last = home_norm.split()[-1] if home_norm else ""
        away_last = away_norm.split()[-1] if away_norm else ""

        if (
            (ht_short and ht_short == home_last)
            and (at_short and at_short == away_last)
        ):
            logger.debug(
                "Partido %d encontrado por nombre corto: %s vs %s",
                game.id,
                ht_short,
                at_short,
            )
            return game

    return None


def _upsert_odds(
    db: Session,
    game_id: int,
    bookmaker: str,
    observed_at: datetime,
    home_odds: float | None,
    away_odds: float | None,
) -> bool:
    """
    Inserta un registro Odds si no existe ya ese snapshot exacto.
    Devuelve True si se insertó, False si era duplicado.
    """
    existing = (
        db.query(Odds)
        .filter_by(
            game_id=game_id,
            bookmaker=bookmaker,
            market="h2h",
            observed_at=observed_at,
        )
        .first()
    )

    if existing:
        return False

    record = Odds(
        game_id=game_id,
        bookmaker=bookmaker,
        market="h2h",
        home_odds=home_odds,
        away_odds=away_odds,
        draw_odds=None,
        observed_at=observed_at,
        source=SOURCE,
    )
    db.add(record)
    return True
