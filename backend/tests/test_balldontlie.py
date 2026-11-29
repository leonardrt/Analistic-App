"""
Tests del conector BallDontLie en modo demo (sin llamadas reales).
"""

import pytest

from app.connectors.balldontlie import BallDontLieConnector, BDLGame, BDLTeam


@pytest.fixture
def connector():
    return BallDontLieConnector(is_demo=True)


class TestGetTeams:
    def test_returns_list_of_bdl_teams(self, connector):
        teams = connector.get_teams()
        assert isinstance(teams, list)
        assert len(teams) > 0
        assert all(isinstance(t, BDLTeam) for t in teams)

    def test_all_thirty_teams(self, connector):
        teams = connector.get_teams()
        assert len(teams) == 30

    def test_team_has_required_fields(self, connector):
        team = connector.get_teams()[0]
        assert team.bdl_id > 0
        assert team.abbreviation
        assert team.full_name
        assert team.conference in ("East", "West")

    def test_boston_celtics_present(self, connector):
        teams = connector.get_teams()
        bos = next((t for t in teams if t.abbreviation == "BOS"), None)
        assert bos is not None
        assert bos.full_name == "Boston Celtics"
        assert bos.conference == "East"


class TestGetGames:
    def test_returns_list_of_bdl_games(self, connector):
        games = connector.get_games(season=2026)
        assert isinstance(games, list)
        assert len(games) > 0
        assert all(isinstance(g, BDLGame) for g in games)

    def test_game_has_required_fields(self, connector):
        game = connector.get_games(season=2026)[0]
        assert game.bdl_id > 0
        assert game.home_team_bdl_id > 0
        assert game.away_team_bdl_id > 0
        assert game.home_team_bdl_id != game.away_team_bdl_id
        assert game.scheduled_at is not None
        assert game.season == 2026

    def test_final_game_has_scores(self, connector):
        games = connector.get_games(season=2026)
        final = next((g for g in games if g.status == "final"), None)
        assert final is not None
        assert final.home_score is not None
        assert final.away_score is not None

    def test_scheduled_game_has_no_scores(self, connector):
        games = connector.get_games(season=2026)
        scheduled = next((g for g in games if g.status == "scheduled"), None)
        assert scheduled is not None
        assert scheduled.home_score is None or scheduled.home_score == 0

    def test_status_normalization(self, connector):
        """Verifica que "Final" se normaliza a "final"."""
        games = connector.get_games(season=2026)
        for g in games:
            assert g.status in ("scheduled", "in_progress", "final", "postponed")


class TestDemoMode:
    def test_demo_mode_enabled(self, connector):
        assert connector.is_demo is True

    def test_live_connector_is_not_demo(self):
        live = BallDontLieConnector(api_key="test_key", is_demo=False)
        assert live.is_demo is False
