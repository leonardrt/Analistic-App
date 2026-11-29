"""
Motor ELO para NBA.

Parámetros basados en el modelo de FiveThirtyEight (referencia pública):
  - K regular season : 20
  - K playoffs       : 40
  - Ventaja local    : +100 ELO puntos
  - Reversión media  : blend 1/3 hacia 1500 al inicio de cada temporada
  - ELO inicial      : 1500

Estas funciones son puras (sin efectos secundarios) para facilitar los tests.
"""

from __future__ import annotations

HOME_COURT_ADVANTAGE: float = 100.0
K_REGULAR: float = 20.0
K_PLAYOFFS: float = 40.0
MEAN_ELO: float = 1500.0
INITIAL_ELO: float = 1500.0
SEASON_REVERSION: float = 0.33   # fracción que se acerca a la media


# ─────────────────────────────────────────────────────────────────────────────
# Predicción
# ─────────────────────────────────────────────────────────────────────────────


def win_probability(
    home_elo: float,
    away_elo: float,
    home_advantage: float = HOME_COURT_ADVANTAGE,
) -> float:
    """
    Devuelve P(equipo local gana) según los ELOs actuales.
    La ventaja de local se suma al ELO efectivo del equipo de casa.

    Rango: (0, 1) — nunca exactamente 0 ni 1.

    Args:
        home_advantage: puntos ELO de ventaja local (NBA=100, MLB=50).
    """
    effective_home = home_elo + home_advantage
    return 1.0 / (1.0 + 10.0 ** ((away_elo - effective_home) / 400.0))


# ─────────────────────────────────────────────────────────────────────────────
# Actualización
# ─────────────────────────────────────────────────────────────────────────────


def update(
    home_elo: float,
    away_elo: float,
    home_won: bool,
    is_playoffs: bool = False,
    home_advantage: float = HOME_COURT_ADVANTAGE,
    k_regular: float = K_REGULAR,
    k_playoffs: float = K_PLAYOFFS,
) -> tuple[float, float]:
    """
    Calcula los nuevos ELOs tras un partido terminado.

    Devuelve: (new_home_elo, new_away_elo)

    Args:
        home_advantage: puntos ELO de ventaja local (NBA=100, MLB=50).
        k_regular: factor K temporada regular (NBA=20, MLB=4).
        k_playoffs: factor K playoffs (NBA=40, MLB=8).
    """
    p_home = win_probability(home_elo, away_elo, home_advantage=home_advantage)
    actual_home = 1.0 if home_won else 0.0
    k = k_playoffs if is_playoffs else k_regular

    new_home = home_elo + k * (actual_home - p_home)
    new_away = away_elo + k * ((1.0 - actual_home) - (1.0 - p_home))

    return new_home, new_away


# ─────────────────────────────────────────────────────────────────────────────
# Gestión de temporada
# ─────────────────────────────────────────────────────────────────────────────


def apply_season_reversion(elo: float) -> float:
    """
    Regresión al inicio de nueva temporada: blend (1 - r) × elo + r × media.
    Equipos buenos bajan un poco; equipos malos suben un poco.
    """
    return elo * (1.0 - SEASON_REVERSION) + MEAN_ELO * SEASON_REVERSION


# ─────────────────────────────────────────────────────────────────────────────
# Métricas de calidad
# ─────────────────────────────────────────────────────────────────────────────


def brier_score(predicted_prob: float, actual_outcome: int) -> float:
    """
    Brier score para un partido individual.
    actual_outcome: 1 = ganó el local, 0 = ganó el visitante.
    Rango: [0, 1]; más bajo es mejor.
    """
    return (predicted_prob - actual_outcome) ** 2


def elo_to_win_pct(elo: float, mean: float = MEAN_ELO) -> float:
    """
    Convierte un rating ELO a porcentaje de victorias esperado
    contra un equipo promedio (sin ventaja de local).
    Útil para mostrar en UI.
    """
    return 1.0 / (1.0 + 10.0 ** ((mean - elo) / 400.0))
