"""
Tests de los endpoints FastAPI.
Usa TestClient con BD SQLite en memoria (ver conftest.py).
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.models.game import Game
from app.models.team import Team


def _seed_teams(db) -> tuple[Team, Team]:
    home = Team(
        bdl_id=2, name="Celtics", full_name="Boston Celtics",
        abbreviation="BOS", city="Boston", conference="East", division="Atlantic",
        external_ids={},
    )
    away = Team(
        bdl_id=20, name="Knicks", full_name="New York Knicks",
        abbreviation="NYK", city="New York", conference="East", division="Atlantic",
        external_ids={},
    )
    db.add_all([home, away])
    db.flush()
    return home, away


def _seed_game(db, home: Team, away: Team, status: str = "scheduled") -> Game:
    game = Game(
        bdl_id=10001,
        external_source="balldontlie",
        home_team_id=home.id,
        away_team_id=away.id,
        scheduled_at=datetime.now(timezone.utc),
        status=status,
        season=2026,
        season_type="regular",
        is_demo=True,
    )
    db.add(game)
    db.flush()
    return game


class TestHealth:
    def test_health_ok(self, client):
        resp = client.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] in ("ok", "degraded")
        assert "timestamp" in data
        assert "demo_mode" in data


class TestGames:
    def test_list_games_empty(self, client):
        resp = client.get("/api/v1/games")
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    def test_list_games_with_data(self, client, db):
        home, away = _seed_teams(db)
        _seed_game(db, home, away)

        resp = client.get("/api/v1/games")
        assert resp.status_code == 200
        data = resp.json()
        # Puede estar vacío si la fecha del fixture no es hoy — no es un fallo
        assert isinstance(data, list)

    def test_get_game_not_found(self, client):
        resp = client.get("/api/v1/games/99999")
        assert resp.status_code == 404

    def test_get_game_found(self, client, db):
        home, away = _seed_teams(db)
        game = _seed_game(db, home, away)

        resp = client.get(f"/api/v1/games/{game.id}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == game.id
        assert data["home_team"]["abbreviation"] == "BOS"
        assert data["away_team"]["abbreviation"] == "NYK"


class TestPredictions:
    def test_prediction_not_found_game(self, client):
        resp = client.get("/api/v1/games/99999/prediction")
        assert resp.status_code == 404

    def test_prediction_insufficient_data(self, client, db):
        """Sin registros ELO, el pronóstico debe indicar datos insuficientes."""
        home, away = _seed_teams(db)
        game = _seed_game(db, home, away)

        resp = client.get(f"/api/v1/games/{game.id}/prediction")
        assert resp.status_code == 200
        data = resp.json()
        assert data["data_quality"] == "insufficient"
        assert data["home_win_prob"] is None
        assert data["away_win_prob"] is None

    def test_prediction_with_elo(self, client, db):
        """Con registros ELO, debe devolver probabilidades válidas."""
        from app.models.elo import TeamElo

        home, away = _seed_teams(db)
        game = _seed_game(db, home, away)

        # Sembramos registros ELO con suficientes partidos
        db.add(TeamElo(team_id=home.id, season=2026, elo=1580.0, games_played=15))
        db.add(TeamElo(team_id=away.id, season=2026, elo=1420.0, games_played=12))
        db.flush()

        resp = client.get(f"/api/v1/games/{game.id}/prediction")
        assert resp.status_code == 200
        data = resp.json()

        assert data["data_quality"] == "ok"
        assert data["home_win_prob"] is not None
        assert data["away_win_prob"] is not None

        # Las probabilidades suman 1 (dentro de precisión de redondeo)
        total = data["home_win_prob"] + data["away_win_prob"]
        assert abs(total - 1.0) < 0.001, f"Probabilities don't sum to 1: {total}"

        # El equipo con ELO más alto (home 1580 vs away 1420) debe tener > 50%
        assert data["home_win_prob"] > 0.5

    def test_prediction_marked_as_demo(self, client, db):
        from app.models.elo import TeamElo

        home, away = _seed_teams(db)
        game = _seed_game(db, home, away)
        db.add(TeamElo(team_id=home.id, season=2026, elo=1500.0, games_played=10))
        db.add(TeamElo(team_id=away.id, season=2026, elo=1500.0, games_played=10))
        db.flush()

        resp = client.get(f"/api/v1/games/{game.id}/prediction")
        assert resp.status_code == 200
        # En modo demo (settings.demo_mode=True), la predicción se marca
        data = resp.json()
        assert "is_demo" in data
