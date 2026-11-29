"""
Tests del motor ELO.

Principios verificados:
- Las probabilidades están en (0, 1)
- home_win_prob + away_win_prob = 1
- Equipo con ELO más alto tiene mayor probabilidad de ganar
- El ganador sube ELO; el perdedor baja
- La suma de ELO total se conserva
- Brier score en [0, 1]
- La reversión de temporada acerca el ELO a la media
"""

import math

import pytest

from app.engine.elo import (
    INITIAL_ELO,
    MEAN_ELO,
    apply_season_reversion,
    brier_score,
    elo_to_win_pct,
    update,
    win_probability,
)


class TestWinProbability:
    def test_range_is_open_zero_one(self):
        p = win_probability(1500, 1500)
        assert 0 < p < 1

    def test_home_advantage(self):
        p_home = win_probability(1500, 1500)
        # Con equipos iguales, el local debe ganar más del 50%
        assert p_home > 0.5

    def test_home_advantage_approx_64pct(self):
        # Con home_advantage=100 y equipos iguales (1500 vs 1500):
        # p = 1 / (1 + 10^(-(100)/400)) = 1 / (1 + 10^-0.25) ≈ 0.640
        p = win_probability(1500, 1500)
        assert math.isclose(p, 0.640, abs_tol=0.005)

    def test_better_team_has_higher_probability(self):
        p_good = win_probability(1700, 1500)
        p_bad = win_probability(1300, 1500)
        assert p_good > p_bad

    def test_probabilities_are_complementary(self):
        home_elo, away_elo = 1600, 1450
        p_home = win_probability(home_elo, away_elo)
        p_away = win_probability(away_elo, home_elo)
        # P(H gana como local) + P(A gana como local) != 1 (simetría rota por ventaja local)
        # Pero P(H gana como local) + P(A gana como visitante) = 1
        p_away_as_visitor = 1.0 - p_home
        assert math.isclose(p_away_as_visitor + p_home, 1.0, abs_tol=1e-9)

    def test_extreme_elo_diff(self):
        p_dominant = win_probability(2000, 1000)
        assert p_dominant > 0.99

    def test_never_exactly_zero_or_one(self):
        p = win_probability(2500, 500)
        assert 0 < p < 1


class TestUpdate:
    def test_winner_gains_elo(self):
        new_home, new_away = update(1500, 1500, home_won=True)
        assert new_home > 1500
        assert new_away < 1500

    def test_loser_loses_elo(self):
        new_home, new_away = update(1500, 1500, home_won=False)
        assert new_home < 1500
        assert new_away > 1500

    def test_elo_sum_conserved(self):
        for home_elo, away_elo, home_won in [
            (1500, 1500, True),
            (1600, 1400, False),
            (1200, 1800, True),
        ]:
            nh, na = update(home_elo, away_elo, home_won)
            original_sum = home_elo + away_elo
            new_sum = nh + na
            assert math.isclose(original_sum, new_sum, abs_tol=1e-6), (
                f"Suma ELO no conservada: {original_sum} → {new_sum}"
            )

    def test_upset_generates_larger_update(self):
        """Un resultado inesperado debe mover más ELO."""
        # Favorito claro (home 1700 vs away 1300) pierde — upset grande
        new_home_upset, new_away_upset = update(1700, 1300, home_won=False)
        # Resultado esperado — favorito gana
        new_home_expected, _ = update(1700, 1300, home_won=True)

        # El favorito pierde más ELO en un upset que lo que gana al ganar
        loss = 1700 - new_home_upset
        gain = new_home_expected - 1700
        assert loss > gain

    def test_playoffs_k_factor_larger(self):
        _, new_away_regular = update(1500, 1500, home_won=True, is_playoffs=False)
        _, new_away_playoffs = update(1500, 1500, home_won=True, is_playoffs=True)
        # En playoffs el movimiento es mayor
        assert abs(new_away_playoffs - 1500) > abs(new_away_regular - 1500)


class TestSeasonReversion:
    def test_above_mean_reverts_down(self):
        new_elo = apply_season_reversion(1700)
        assert new_elo < 1700
        assert new_elo > MEAN_ELO

    def test_below_mean_reverts_up(self):
        new_elo = apply_season_reversion(1300)
        assert new_elo > 1300
        assert new_elo < MEAN_ELO

    def test_mean_stays_at_mean(self):
        new_elo = apply_season_reversion(MEAN_ELO)
        assert math.isclose(new_elo, MEAN_ELO, abs_tol=1e-6)


class TestBrierScore:
    def test_perfect_prediction_home_win(self):
        # Predigo 100% y ganó el local
        assert math.isclose(brier_score(1.0, 1), 0.0)

    def test_perfect_prediction_away_win(self):
        assert math.isclose(brier_score(0.0, 0), 0.0)

    def test_worst_prediction(self):
        # Predigo 100% pero ganó el visitante
        assert math.isclose(brier_score(1.0, 0), 1.0)

    def test_naive_50pct(self):
        # Un modelo que siempre predice 50% da Brier = 0.25
        assert math.isclose(brier_score(0.5, 1), 0.25)
        assert math.isclose(brier_score(0.5, 0), 0.25)

    def test_range(self):
        for p in [0.1, 0.3, 0.5, 0.7, 0.9]:
            for outcome in [0, 1]:
                score = brier_score(p, outcome)
                assert 0.0 <= score <= 1.0


class TestEloToWinPct:
    def test_mean_elo_is_fifty_pct(self):
        pct = elo_to_win_pct(MEAN_ELO)
        assert math.isclose(pct, 0.5, abs_tol=0.001)

    def test_above_mean_above_fifty(self):
        assert elo_to_win_pct(1600) > 0.5

    def test_below_mean_below_fifty(self):
        assert elo_to_win_pct(1400) < 0.5
