"""
Tests de sync_odds — integración con BD SQLite en memoria.

Cubre:
  - sync_odds inserta cuotas correctamente.
  - Duplicados (mismo game/bookmaker/market/observed_at) son ignorados.
  - Partidos no encontrados en BD: se omiten sin error.
  - Estadísticas devueltas son correctas.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.connectors.theoddsapi import OddsAPIBookmaker, OddsAPIEvent, TheOddsAPIConnector
from app.ingestion.sync_odds import sync_odds
from app.models.game import Game
from app.models.odds import Odds
from app.models.team import Team


# ─────────────────────────────────────────────────────────────────────────────
# Helpers de setup
# ─────────────────────────────────────────────────────────────────────────────


def _make_team(db, bdl_id: int, full_name: str, name: str, abbreviation: str) -> Team:
    team = Team(
        bdl_id=bdl_id,
        name=name,
        full_name=full_name,
        abbreviation=abbreviation,
        city=full_name.rsplit(" ", 1)[0] if " " in full_name else full_name,
        conference="East",
        division="Atlantic",
    )
    db.add(team)
    db.flush()
    return team


def _make_game(
    db, home: Team, away: Team, scheduled_at: datetime, season: int = 2026
) -> Game:
    game = Game(
        home_team_id=home.id,
        away_team_id=away.id,
        scheduled_at=scheduled_at,
        status="scheduled",
        season=season,
    )
    db.add(game)
    db.flush()
    return game


def _make_event(
    home_team: str,
    away_team: str,
    commence_time: datetime,
    bookmakers: list[OddsAPIBookmaker] | None = None,
) -> OddsAPIEvent:
    if bookmakers is None:
        bookmakers = [
            OddsAPIBookmaker(
                key="draftkings",
                title="DraftKings",
                last_update=commence_time,
                home_odds=1.80,
                away_odds=2.00,
            )
        ]
    return OddsAPIEvent(
        event_id="test_event",
        home_team=home_team,
        away_team=away_team,
        commence_time=commence_time,
        bookmakers=bookmakers,
    )


class _MockConnector(TheOddsAPIConnector):
    """Conector con lista de eventos fija, sin fixture ni red."""

    def __init__(self, events: list[OddsAPIEvent]):
        super().__init__(is_demo=False)
        self._events = events

    def get_upcoming_odds(self, db=None) -> list[OddsAPIEvent]:
        return self._events


# ─────────────────────────────────────────────────────────────────────────────
# Tests
# ─────────────────────────────────────────────────────────────────────────────


def test_sync_inserts_odds(db):
    bos = _make_team(db, 2, "Boston Celtics", "Celtics", "BOS")
    nyk = _make_team(db, 20, "New York Knicks", "Knicks", "NYK")
    game_time = datetime(2026, 11, 9, 0, 0, 0, tzinfo=timezone.utc)
    game = _make_game(db, bos, nyk, game_time)

    event = _make_event("Boston Celtics", "New York Knicks", game_time)
    connector = _MockConnector([event])

    stats = sync_odds(db, connector)

    assert stats["events_fetched"] == 1
    assert stats["events_matched"] == 1
    assert stats["odds_inserted"] == 1
    assert stats["odds_skipped"] == 0

    odds = db.query(Odds).filter_by(game_id=game.id).all()
    assert len(odds) == 1
    assert odds[0].bookmaker == "DraftKings"
    assert odds[0].home_odds == 1.80
    assert odds[0].away_odds == 2.00
    assert odds[0].market == "h2h"
    assert odds[0].source == "the_odds_api"


def test_sync_skips_duplicates(db):
    bos = _make_team(db, 3, "Boston Celtics", "Celtics", "BOS")
    nyk = _make_team(db, 21, "New York Knicks", "Knicks", "NYK")
    game_time = datetime(2026, 11, 10, 0, 0, 0, tzinfo=timezone.utc)
    game = _make_game(db, bos, nyk, game_time)

    event = _make_event("Boston Celtics", "New York Knicks", game_time)
    connector = _MockConnector([event])

    stats1 = sync_odds(db, connector)
    db.flush()
    stats2 = sync_odds(db, connector)

    assert stats1["odds_inserted"] == 1
    assert stats2["odds_inserted"] == 0
    assert stats2["odds_skipped"] == 1

    odds = db.query(Odds).filter_by(game_id=game.id).all()
    assert len(odds) == 1


def test_sync_multiple_bookmakers(db):
    lal = _make_team(db, 14, "Los Angeles Lakers", "Lakers", "LAL")
    den = _make_team(db, 8, "Denver Nuggets", "Nuggets", "DEN")
    game_time = datetime(2026, 11, 9, 3, 30, 0, tzinfo=timezone.utc)
    game = _make_game(db, lal, den, game_time)

    bks = [
        OddsAPIBookmaker("draftkings", "DraftKings", game_time, 1.95, 1.90),
        OddsAPIBookmaker("fanduel", "FanDuel", game_time, 1.93, 1.92),
    ]
    event = _make_event("Los Angeles Lakers", "Denver Nuggets", game_time, bks)
    connector = _MockConnector([event])

    stats = sync_odds(db, connector)

    assert stats["odds_inserted"] == 2
    odds = db.query(Odds).filter_by(game_id=game.id).order_by(Odds.id).all()
    assert len(odds) == 2
    assert {o.bookmaker for o in odds} == {"DraftKings", "FanDuel"}


def test_sync_unmatched_event_skipped(db):
    """Evento sin partido en BD debe omitirse sin lanzar excepción."""
    game_time = datetime(2026, 11, 9, 0, 0, 0, tzinfo=timezone.utc)
    event = _make_event("Unknown Team A", "Unknown Team B", game_time)
    connector = _MockConnector([event])

    stats = sync_odds(db, connector)

    assert stats["events_fetched"] == 1
    assert stats["events_matched"] == 0
    assert stats["odds_inserted"] == 0

    odds = db.query(Odds).all()
    assert len(odds) == 0


def test_sync_demo_connector(db):
    """Modo demo: usa fixture real y no explota aunque no haya partidos en BD."""
    connector = TheOddsAPIConnector(is_demo=True)
    stats = sync_odds(db, connector)

    # No hay partidos en BD vacía → 0 coincidencias, sin excepción
    assert stats["events_fetched"] == 2
    assert stats["events_matched"] == 0
    assert stats["odds_inserted"] == 0


def test_sync_returns_zero_bookmaker_odds_skipped(db):
    """Bookmaker con home_odds=None y away_odds=None no se inserta."""
    bos = _make_team(db, 5, "Boston Celtics", "Celtics", "BOS")
    nyk = _make_team(db, 22, "New York Knicks", "Knicks", "NYK")
    game_time = datetime(2026, 11, 11, 0, 0, 0, tzinfo=timezone.utc)
    _make_game(db, bos, nyk, game_time)

    bks = [OddsAPIBookmaker("empty", "EmptySite", game_time, None, None)]
    event = _make_event("Boston Celtics", "New York Knicks", game_time, bks)
    connector = _MockConnector([event])

    stats = sync_odds(db, connector)

    assert stats["events_matched"] == 1
    assert stats["odds_inserted"] == 0
