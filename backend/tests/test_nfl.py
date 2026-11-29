"""
Tests del conector NFL (ESPN) — modo demo.
"""

from __future__ import annotations

import pytest

from app.connectors.espn_nfl import ESPNNFLConnector, _parse_team, _parse_game


@pytest.fixture
def nfl_connector():
    return ESPNNFLConnector(is_demo=True)


# ─────────────────────────────────────────────────────────────────────────────
# get_teams
# ─────────────────────────────────────────────────────────────────────────────


def test_get_teams_returns_32(nfl_connector):
    teams = nfl_connector.get_teams()
    assert len(teams) == 32


def test_get_teams_fields(nfl_connector):
    teams = nfl_connector.get_teams()
    for t in teams:
        assert t.espn_id
        assert t.name
        assert t.abbreviation


def test_get_teams_chiefs(nfl_connector):
    teams = nfl_connector.get_teams()
    chiefs = next((t for t in teams if t.abbreviation == "KC"), None)
    assert chiefs is not None
    assert "Chiefs" in chiefs.name


def test_get_teams_eagles(nfl_connector):
    teams = nfl_connector.get_teams()
    eagles = next((t for t in teams if t.abbreviation == "PHI"), None)
    assert eagles is not None


# ─────────────────────────────────────────────────────────────────────────────
# get_games
# ─────────────────────────────────────────────────────────────────────────────


def test_get_games_returns_4(nfl_connector):
    games = nfl_connector.get_games(season=2026)
    assert len(games) == 4


def test_get_games_final_has_scores(nfl_connector):
    games = nfl_connector.get_games(season=2026)
    finals = [g for g in games if g.status == "final"]
    assert len(finals) == 2
    for g in finals:
        assert g.home_score is not None
        assert g.away_score is not None


def test_get_games_scheduled_no_scores(nfl_connector):
    games = nfl_connector.get_games(season=2026)
    scheduled = [g for g in games if g.status == "scheduled"]
    assert len(scheduled) == 2
    for g in scheduled:
        assert g.home_score is None
        assert g.away_score is None


def test_get_games_season(nfl_connector):
    games = nfl_connector.get_games(season=2026)
    for g in games:
        assert g.season == 2026


def test_get_games_week(nfl_connector):
    games = nfl_connector.get_games(season=2026)
    # First two games are week 1, last two are week 2
    week1 = [g for g in games if g.week == 1]
    week2 = [g for g in games if g.week == 2]
    assert len(week1) == 2
    assert len(week2) == 2


# ─────────────────────────────────────────────────────────────────────────────
# _parse_team / _parse_game (unit)
# ─────────────────────────────────────────────────────────────────────────────


def test_parse_team():
    raw = {"id": "12", "displayName": "Kansas City Chiefs", "abbreviation": "KC", "location": "Kansas City"}
    t = _parse_team(raw)
    assert t.espn_id == "12"
    assert t.abbreviation == "KC"
    assert "Chiefs" in t.name


def test_parse_game_final():
    raw = {
        "id": "401671801",
        "date": "2026-09-07T17:00:00Z",
        "season": {"year": 2026, "type": 2},
        "week": {"number": 1},
        "status": {"type": {"completed": True, "description": "Final"}},
        "competitions": [{
            "competitors": [
                {"homeAway": "home", "team": {"id": "12"}, "score": "27"},
                {"homeAway": "away", "team": {"id": "17"}, "score": "20"},
            ]
        }],
    }
    g = _parse_game(raw, season=2026)
    assert g.status == "final"
    assert g.home_score == 27
    assert g.away_score == 20
    assert g.home_team_espn_id == "12"
    assert g.week == 1
    assert not g.postseason


def test_parse_game_scheduled():
    raw = {
        "id": "401671901",
        "date": "2026-09-13T17:00:00Z",
        "season": {"year": 2026, "type": 2},
        "week": {"number": 2},
        "status": {"type": {"completed": False, "description": "Scheduled"}},
        "competitions": [{
            "competitors": [
                {"homeAway": "home", "team": {"id": "6"},  "score": "0"},
                {"homeAway": "away", "team": {"id": "21"}, "score": "0"},
            ]
        }],
    }
    g = _parse_game(raw, season=2026)
    assert g.status == "scheduled"
    assert g.home_score is None
    assert g.away_score is None
