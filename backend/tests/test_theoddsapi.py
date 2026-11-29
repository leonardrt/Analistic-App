"""
Tests del conector TheOddsAPIConnector.

Cubre:
  - Modo demo: carga fixture y parsea correctamente.
  - Parseo de cuotas h2h por bookmaker.
  - Manejo de bookmaker sin mercado h2h (devuelve None → se filtra).
  - _parse_dt: fechas válidas e inválidas.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.connectors.theoddsapi import (
    OddsAPIBookmaker,
    OddsAPIEvent,
    TheOddsAPIConnector,
    _parse_dt,
    _parse_event,
)


# ─────────────────────────────────────────────────────────────────────────────
# Modo demo
# ─────────────────────────────────────────────────────────────────────────────


def test_demo_returns_events():
    connector = TheOddsAPIConnector(is_demo=True)
    events = connector.get_upcoming_odds()
    assert len(events) == 2


def test_demo_first_event_teams():
    connector = TheOddsAPIConnector(is_demo=True)
    events = connector.get_upcoming_odds()
    first = events[0]
    assert first.home_team == "Boston Celtics"
    assert first.away_team == "New York Knicks"


def test_demo_first_event_bookmakers():
    connector = TheOddsAPIConnector(is_demo=True)
    events = connector.get_upcoming_odds()
    first = events[0]
    assert len(first.bookmakers) == 2
    bk_titles = {b.title for b in first.bookmakers}
    assert "DraftKings" in bk_titles
    assert "FanDuel" in bk_titles


def test_demo_home_odds_parsed():
    connector = TheOddsAPIConnector(is_demo=True)
    events = connector.get_upcoming_odds()
    first = events[0]
    dk = next(b for b in first.bookmakers if b.title == "DraftKings")
    assert dk.home_odds == 1.72
    assert dk.away_odds == 2.15


def test_demo_second_event_teams():
    connector = TheOddsAPIConnector(is_demo=True)
    events = connector.get_upcoming_odds()
    second = events[1]
    assert second.home_team == "Los Angeles Lakers"
    assert second.away_team == "Denver Nuggets"


def test_demo_second_event_bookmakers():
    connector = TheOddsAPIConnector(is_demo=True)
    events = connector.get_upcoming_odds()
    second = events[1]
    assert len(second.bookmakers) == 2
    bk_keys = {b.key for b in second.bookmakers}
    assert "draftkings" in bk_keys
    assert "betmgm" in bk_keys


def test_demo_logs_to_db(db):
    connector = TheOddsAPIConnector(is_demo=True)
    connector.get_upcoming_odds(db=db)
    db.flush()

    from app.models.log import DataSourceLog
    log = db.query(DataSourceLog).filter_by(provider="the_odds_api", status="demo").first()
    assert log is not None
    assert log.records_fetched == 2


# ─────────────────────────────────────────────────────────────────────────────
# _parse_event
# ─────────────────────────────────────────────────────────────────────────────


def test_parse_event_structure():
    raw = {
        "id": "test_id",
        "sport_key": "basketball_nba",
        "commence_time": "2026-11-09T00:00:00Z",
        "home_team": "Boston Celtics",
        "away_team": "New York Knicks",
        "bookmakers": [
            {
                "key": "draftkings",
                "title": "DraftKings",
                "last_update": "2026-11-09T18:00:00Z",
                "markets": [
                    {
                        "key": "h2h",
                        "last_update": "2026-11-09T18:00:00Z",
                        "outcomes": [
                            {"name": "Boston Celtics", "price": 1.72},
                            {"name": "New York Knicks", "price": 2.15},
                        ],
                    }
                ],
            }
        ],
    }
    event = _parse_event(raw)
    assert isinstance(event, OddsAPIEvent)
    assert event.event_id == "test_id"
    assert len(event.bookmakers) == 1
    assert isinstance(event.bookmakers[0], OddsAPIBookmaker)


def test_parse_event_no_h2h_market_filtered():
    """Un bookmaker sin mercado h2h debe ser omitido."""
    raw = {
        "id": "x",
        "commence_time": "2026-11-09T00:00:00Z",
        "home_team": "Boston Celtics",
        "away_team": "New York Knicks",
        "bookmakers": [
            {
                "key": "somesite",
                "title": "SomeSite",
                "last_update": "2026-11-09T18:00:00Z",
                "markets": [
                    {"key": "spreads", "last_update": "...", "outcomes": []}
                ],
            }
        ],
    }
    event = _parse_event(raw)
    assert event.bookmakers == []


def test_parse_event_empty_bookmakers():
    raw = {
        "id": "y",
        "commence_time": "2026-11-09T00:00:00Z",
        "home_team": "Team A",
        "away_team": "Team B",
        "bookmakers": [],
    }
    event = _parse_event(raw)
    assert event.bookmakers == []


# ─────────────────────────────────────────────────────────────────────────────
# _parse_dt
# ─────────────────────────────────────────────────────────────────────────────


def test_parse_dt_iso_z():
    dt = _parse_dt("2026-11-09T00:00:00Z")
    assert dt.year == 2026
    assert dt.month == 11
    assert dt.day == 9
    assert dt.tzinfo is not None


def test_parse_dt_iso_offset():
    dt = _parse_dt("2026-11-09T18:00:00+00:00")
    assert dt.hour == 18


def test_parse_dt_empty_returns_now():
    before = datetime.now(timezone.utc)
    dt = _parse_dt("")
    after = datetime.now(timezone.utc)
    assert before <= dt <= after


def test_parse_dt_invalid_returns_now():
    before = datetime.now(timezone.utc)
    dt = _parse_dt("not-a-date")
    after = datetime.now(timezone.utc)
    assert before <= dt <= after
