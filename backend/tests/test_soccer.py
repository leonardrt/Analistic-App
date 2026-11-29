"""
Tests de soccer: conector, motor 3-way ELO, ingestion.
"""

from __future__ import annotations

import pytest

from app.connectors.footballdataapi import (
    FootballDataAPIConnector,
    _parse_team,
    _parse_game,
)
from app.engine import soccer_elo


# ─────────────────────────────────────────────────────────────────────────────
# Soccer ELO 3-way
# ─────────────────────────────────────────────────────────────────────────────


def test_three_way_sums_to_one():
    for p in [0.3, 0.4, 0.5, 0.6, 0.7, 0.8]:
        h, d, a = soccer_elo.three_way_probs(p)
        assert abs(h + d + a - 1.0) < 1e-6, f"p={p}: {h}+{d}+{a}={h+d+a}"


def test_three_way_equal_teams_max_draw():
    h, d, a = soccer_elo.three_way_probs(0.5)
    # Partidos iguales: draw must be highest
    assert d >= h, f"draw={d} should >= home={h}"
    assert d >= a, f"draw={d} should >= away={a}"


def test_three_way_dominant_home_low_draw():
    h, d, a = soccer_elo.three_way_probs(0.85)
    assert d < 0.10, f"draw={d} should be low when home dominant"
    assert h > a, f"home={h} should > away={a} when home dominant"


def test_three_way_all_probs_positive():
    for p in [0.1, 0.2, 0.5, 0.8, 0.9]:
        h, d, a = soccer_elo.three_way_probs(p)
        assert h > 0, f"p={p}: home prob should be > 0"
        assert d >= 0, f"p={p}: draw prob should be >= 0"
        assert a > 0, f"p={p}: away prob should be > 0"


def test_three_way_symmetry():
    """P(0.6) del home == P(0.4) del away."""
    h1, d1, a1 = soccer_elo.three_way_probs(0.6)
    h2, d2, a2 = soccer_elo.three_way_probs(0.4)
    assert abs(h1 - a2) < 1e-6
    assert abs(a1 - h2) < 1e-6
    assert abs(d1 - d2) < 1e-6


def test_brier_score_3way_perfect_home():
    score = soccer_elo.brier_score_3way(1.0, 0.0, 0.0, "home")
    assert score == 0.0


def test_brier_score_3way_worst_case():
    score = soccer_elo.brier_score_3way(0.0, 0.0, 0.0, "home")
    # (1²+0+0)/3 = 1/3
    assert abs(score - 1 / 3) < 1e-6


def test_brier_score_3way_draw():
    score = soccer_elo.brier_score_3way(0.0, 1.0, 0.0, "draw")
    assert score == 0.0


# ─────────────────────────────────────────────────────────────────────────────
# Football-data.org connector — demo mode
# ─────────────────────────────────────────────────────────────────────────────


@pytest.fixture
def soccer_connector():
    return FootballDataAPIConnector(is_demo=True)


def test_get_teams_demo_returns_20(soccer_connector):
    teams = soccer_connector.get_teams()
    assert len(teams) == 20


def test_get_teams_demo_fields(soccer_connector):
    teams = soccer_connector.get_teams()
    for t in teams:
        assert t.fd_id > 0
        assert t.name
        assert t.tla
        assert t.competition  # should be "PL" or similar


def test_get_teams_demo_arsenal(soccer_connector):
    teams = soccer_connector.get_teams()
    arsenal = next((t for t in teams if t.fd_id == 57), None)
    assert arsenal is not None
    assert "Arsenal" in arsenal.name
    assert arsenal.tla == "ARS"


def test_get_games_demo_returns_4(soccer_connector):
    games = soccer_connector.get_games(season=2026)
    assert len(games) == 4


def test_get_games_demo_finished(soccer_connector):
    games = soccer_connector.get_games(season=2026)
    finished = [g for g in games if g.status == "final"]
    assert len(finished) == 2
    for g in finished:
        assert g.home_score is not None
        assert g.away_score is not None


def test_get_games_demo_draw(soccer_connector):
    games = soccer_connector.get_games(season=2026)
    draw = next((g for g in games if g.winner == "DRAW"), None)
    assert draw is not None
    assert draw.home_score == draw.away_score


def test_get_games_demo_scheduled(soccer_connector):
    games = soccer_connector.get_games(season=2026)
    scheduled = [g for g in games if g.status == "scheduled"]
    assert len(scheduled) == 2


# ─────────────────────────────────────────────────────────────────────────────
# _parse_team / _parse_game (unit)
# ─────────────────────────────────────────────────────────────────────────────


def test_parse_team_full():
    raw = {
        "id": 65,
        "name": "Manchester City FC",
        "shortName": "Man City",
        "tla": "MCI",
        "area": {"name": "England"},
    }
    t = _parse_team(raw, "PL")
    assert t.fd_id == 65
    assert t.tla == "MCI"
    assert t.competition == "PL"
    assert t.area == "England"


def test_parse_game_draw():
    raw = {
        "id": 500001,
        "utcDate": "2026-09-14T14:00:00Z",
        "status": "FINISHED",
        "matchday": 5,
        "homeTeam": {"id": 65},
        "awayTeam": {"id": 64},
        "score": {"fullTime": {"home": 2, "away": 2}, "winner": "DRAW"},
    }
    g = _parse_game(raw, season=2026, competition="PL")
    assert g.status == "final"
    assert g.home_score == 2
    assert g.away_score == 2
    assert g.winner == "DRAW"


def test_parse_game_home_win():
    raw = {
        "id": 500002,
        "utcDate": "2026-09-14T16:30:00Z",
        "status": "FINISHED",
        "matchday": 5,
        "homeTeam": {"id": 57},
        "awayTeam": {"id": 73},
        "score": {"fullTime": {"home": 3, "away": 1}, "winner": "HOME_TEAM"},
    }
    g = _parse_game(raw, season=2026, competition="PL")
    assert g.status == "final"
    assert g.winner == "HOME_TEAM"


def test_parse_game_scheduled():
    raw = {
        "id": 500003,
        "utcDate": "2026-09-21T14:00:00Z",
        "status": "TIMED",
        "matchday": 6,
        "homeTeam": {"id": 64},
        "awayTeam": {"id": 57},
        "score": {"fullTime": {"home": None, "away": None}, "winner": None},
    }
    g = _parse_game(raw, season=2026, competition="PL")
    assert g.status == "scheduled"
    assert g.home_score is None
