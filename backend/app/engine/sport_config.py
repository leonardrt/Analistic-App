"""
Configuración ELO por deporte.

Cada deporte tiene parámetros distintos porque el volumen de partidos,
la aleatoriedad del juego y la ventaja de local son diferentes.

Referencias:
  NBA: FiveThirtyEight (K=20 regular, K=40 playoffs, home=100)
  MLB: FiveThirtyEight (K≈4 regular, home≈50 — más aleatorio, 162 juegos)
  Soccer: home_adv≈65 — Europa top, K=20 regular, K=30 copa/CL
  NFL: FiveThirtyEight (K=20 regular, K=40 playoffs, home=48)
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class SportConfig:
    sport: str              # "nba" | "mlb" | "soccer" | "nfl"
    home_advantage: float   # ELO puntos ventaja local
    k_regular: float        # Factor K temporada regular
    k_playoffs: float       # Factor K playoffs/copa
    team_count: int         # Equipos en la liga (referencia)
    min_games_ok: int       # Mínimo de partidos para calidad "ok"
    min_games_degraded: int # Mínimo para calidad "degraded" (< = insufficient)
    has_draw: bool = False  # True si el deporte admite empate (soccer)


NBA = SportConfig(
    sport="nba",
    home_advantage=100.0,
    k_regular=20.0,
    k_playoffs=40.0,
    team_count=30,
    min_games_ok=10,
    min_games_degraded=5,
)

MLB = SportConfig(
    sport="mlb",
    home_advantage=50.0,    # Baseball: menor ventaja local que basketball
    k_regular=4.0,          # 162 juegos/temporada → ajuste más lento
    k_playoffs=8.0,
    team_count=30,
    min_games_ok=50,        # Muchos juegos necesarios para ELO estable
    min_games_degraded=20,
)

SOCCER = SportConfig(
    sport="soccer",
    home_advantage=65.0,    # Ligas europeas top: ~65 pts ventaja local
    k_regular=20.0,
    k_playoffs=30.0,        # Copa / Champions League
    team_count=20,          # Ligas típicas de 20 equipos
    min_games_ok=8,         # ~¼ temporada (38 juegos)
    min_games_degraded=3,
    has_draw=True,          # Soccer admite empate
)

NFL = SportConfig(
    sport="nfl",
    home_advantage=48.0,    # FiveThirtyEight NFL model
    k_regular=20.0,
    k_playoffs=40.0,
    team_count=32,
    min_games_ok=8,         # ~½ temporada (18 juegos)
    min_games_degraded=3,
)

_CONFIGS = {"nba": NBA, "mlb": MLB, "soccer": SOCCER, "nfl": NFL}


def get_config(sport: str) -> SportConfig:
    """Devuelve la configuración ELO para el deporte dado. Default: NBA."""
    return _CONFIGS.get(sport.lower(), NBA)


SPORTS_WITH_DRAW = {s for s, c in _CONFIGS.items() if c.has_draw}

