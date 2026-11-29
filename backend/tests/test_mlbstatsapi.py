"""
Tests del conector MLB Stats API — modo demo.
"""

from __future__ import annotations

import pytest

from app.connectors.mlbstatsapi import MLBStatsAPIConnector, _parse_team, _parse_game


# ─────────────────────────────────────────────────────────────────────────────
# Fixtures
# ─────────────────────────────────────────────────────────────────────────────


@pytest.fixture
def connector():
    return MLBStatsAPIConnector(is_demo=True)


# ─────────────────────────────────────────────────────────────────────────────
# get_teams — demo mode
# ─────────────────────────────────────────────────────────────────────────────


def test_get_teams_demo_returns_30(connector):
    teams = connector.get_teams()
    assert len(teams) == 30


def test_get_teams_demo_fields(connector):
    teams = connector.get_teams()
    for t in teams:
        assert t.mlb_id > 0
        assert t.name
        assert t.full_name
        assert t.abbreviation
        assert t.league in ("American League", "National League")


def test_get_teams_demo_yankees(connector):
    teams = connector.get_teams()
    nyyid = {t.mlb_id: t for t in teams}
    assert 147 in nyyid
    nyy = nyyid[147]
    assert nyy.abbreviation == "NYY"
    assert nyy.league == "American League"
    assert "East" in nyy.division


def test_get_teams_demo_dodgers(connector):
    teams = connector.get_teams()
    lad = next((t for t in teams if t.mlb_id == 119), None)
    assert lad is not None
    assert lad.abbreviation == "LAD"
    assert lad.league == "National League"
    assert "West" in lad.division


# ─────────────────────────────────────────────────────────────────────────────
# get_games — demo mode
# ─────────────────────────────────────────────────────────────────────────────


def test_get_games_demo_returns_games(connector):
    games = connector.get_games(season=2026)
    assert len(games) == 4


def test_get_games_demo_final_has_scores(connector):
    games = connector.get_games(season=2026)
    finals = [g for g in games if g.status == "final"]
    assert len(finals) == 2
    for g in finals:
        assert g.home_score is not None
        assert g.away_score is not None


def test_get_games_demo_scheduled_has_no_scores(connector):
    games = connector.get_games(season=2026)
    scheduled = [g for g in games if g.status == "scheduled"]
    assert len(scheduled) == 2
    for g in scheduled:
        assert g.home_score is None or g.home_score == 0 or g.home_score is None


def test_get_games_demo_team_ids(connector):
    games = connector.get_games(season=2026)
    game = games[0]  # NYY @ BOS
    assert game.away_team_mlb_id == 147  # NYY
    assert game.home_team_mlb_id == 111  # BOS
    assert game.season == 2026


# ─────────────────────────────────────────────────────────────────────────────
# _parse_team (unit)
# ─────────────────────────────────────────────────────────────────────────────


def test_parse_team_full():
    raw = {
        "id": 110,
        "name": "Orioles",
        "teamName": "Orioles",
        "abbreviation": "BAL",
        "locationName": "Baltimore",
        "league": {"name": "American League"},
        "division": {"name": "AL East"},
    }
    t = _parse_team(raw)
    assert t.mlb_id == 110
    assert t.abbreviation == "BAL"
    assert t.league == "American League"
    assert t.division == "AL East"


# ─────────────────────────────────────────────────────────────────────────────
# _parse_game (unit)
# ─────────────────────────────────────────────────────────────────────────────


def test_parse_game_final():
    raw = {
        "gamePk": 999,
        "gameDate": "2026-07-15T23:10:00Z",
        "gameType": "R",
        "status": {"abstractGameState": "Final"},
        "teams": {
            "home": {"team": {"id": 111}, "score": 7},
            "away": {"team": {"id": 147}, "score": 5},
        },
    }
    g = _parse_game(raw, season=2026)
    assert g.status == "final"
    assert g.home_score == 7
    assert g.away_score == 5
    assert not g.postseason


def test_parse_game_scheduled():
    raw = {
        "gamePk": 998,
        "gameDate": "2026-07-16T22:10:00Z",
        "gameType": "R",
        "status": {"abstractGameState": "Preview"},
        "teams": {
            "home": {"team": {"id": 137}, "score": None},
            "away": {"team": {"id": 119}, "score": None},
        },
    }
    g = _parse_game(raw, season=2026)
    assert g.status == "scheduled"


def test_parse_game_playoffs():
    raw = {
        "gamePk": 997,
        "gameDate": "2026-10-05T22:00:00Z",
        "gameType": "D",
        "status": {"abstractGameState": "Final"},
        "teams": {
            "home": {"team": {"id": 119}, "score": 4},
            "away": {"team": {"id": 147}, "score": 2},
        },
    }
    g = _parse_game(raw, season=2026)
    assert g.postseason is True
