"""
Modelo de probabilidades 3-way para soccer (fútbol).

Extiende el modelo ELO binario (home/away) a un modelo trinomial
(home_win / draw / away_win), ya que el empate es un resultado válido.

Modelo:
  El ELO estándar calcula P tal que:
      P = P(home_win) + 0.5 × P(draw)   [el empate vale ½ a cada equipo]

  Dado un draw_rate D que depende de lo igualado que sea el partido:
      P(draw)      = D
      P(home_win)  = P - D/2
      P(away_win)  = (1-P) - D/2

  D disminuye cuando uno de los equipos es claramente superior:
      D = D_max × max(0, 1 - 3|P - 0.5|)

  Con D_max = 0.34, el promedio ponderado de draw_rate sobre distribuciones
  reales de partidos de las ligas top resulta en ≈ 0.26, alineado con datos
  históricos (Premier League, La Liga, Bundesliga, Serie A, Ligue 1).

Referencia:
  Dixon & Coles (1997), Hvattum & Arntzen (2010)
"""

from __future__ import annotations

D_MAX = 0.34       # draw rate máximo (partidos perfectamente igualados)
MIN_PROB = 0.01    # piso para evitar probabilidades ≤ 0


def three_way_probs(p_elo: float) -> tuple[float, float, float]:
    """
    Convierte la probabilidad ELO binaria en probabilidades (home/draw/away).

    Parámetros
    ----------
    p_elo : float
        Probabilidad ELO de victoria local (0 < p_elo < 1).
        Incluye efecto de home_advantage.

    Devuelve
    --------
    (p_home_win, p_draw, p_away_win) — suman 1.0.
    """
    # Cuánto de igualado es el partido (máximo en 0.5, cero en extremos)
    closeness = max(0.0, 1.0 - 3.0 * abs(p_elo - 0.5))
    draw_rate = D_MAX * closeness

    p_home = p_elo - draw_rate / 2
    p_away = (1.0 - p_elo) - draw_rate / 2

    # Aplicar piso mínimo y renormalizar
    p_home = max(MIN_PROB, p_home)
    p_away = max(MIN_PROB, p_away)
    p_draw = max(0.0, 1.0 - p_home - p_away)

    # Renormalizar para garantizar suma == 1.0
    total = p_home + p_draw + p_away
    return (
        round(p_home / total, 6),
        round(p_draw / total, 6),
        round(p_away / total, 6),
    )


def brier_score_3way(
    p_home: float, p_draw: float, p_away: float, outcome: str
) -> float:
    """
    Brier score para predicción 3-way.

    outcome: "home" | "draw" | "away"

    Fórmula: mean squared error sobre el vector de probabilidades.
    Referencia: Brier (1950), extendido a multinomial.
    """
    actual = {
        "home": (1.0, 0.0, 0.0),
        "draw": (0.0, 1.0, 0.0),
        "away": (0.0, 0.0, 1.0),
    }.get(outcome, (0.0, 0.0, 0.0))

    return round(
        ((p_home - actual[0]) ** 2 + (p_draw - actual[1]) ** 2 + (p_away - actual[2]) ** 2)
        / 3.0,
        6,
    )
