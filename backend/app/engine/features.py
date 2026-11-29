"""
Construcción de variables (features) para el motor de predicción.

Principio clave: solo se usan datos disponibles ANTES del partido.
Nada de estadísticas del partido en cuestión ni resultados futuros.

Fase 3 — variables añadidas:
  - home_form / away_form : W% últimos 10 partidos (None si < 5 disponibles)
  - home_b2b  / away_b2b  : True si jugó un partido ayer (back-to-back)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy.orm import Session

from app.models.game import Game
from app.models.elo import TeamElo

FORM_WINDOW = 10          # partidos para calcular la forma reciente
FORM_MIN_GAMES = 5        # mínimo para que el dato sea confiable
B2B_WINDOW_HOURS = 28     # horas hacia atrás para detectar back-to-back


@dataclass
class GameFeatures:
    """
    Snapshot de variables para un partido dado.
    Incluye información de calidad para evitar presentar conclusiones
    con datos insuficientes.
    """

    game_id: int

    home_elo: float
    away_elo: float

    # Días de descanso desde el último partido (None = primer partido)
    home_rest_days: Optional[int]
    away_rest_days: Optional[int]

    # Partidos jugados en la temporada (indicador de madurez del ELO)
    home_games_played: int
    away_games_played: int

    # Fase 3: forma reciente — W% últimos FORM_WINDOW partidos
    home_form: Optional[float] = None
    away_form: Optional[float] = None

    # Fase 3: back-to-back — jugó partido ayer
    home_b2b: bool = False
    away_b2b: bool = False

    # Fase 4: deporte ("nba" | "mlb") — afecta umbrales de calidad
    sport: str = "nba"

    # Fecha de actualización de los datos
    data_as_of: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def elo_diff(self) -> float:
        """home_elo - away_elo. Positivo favorece al local."""
        return self.home_elo - self.away_elo

    @property
    def data_quality(self) -> str:
        """
        ok          → ambos equipos con suficientes partidos (umbral por deporte)
        degraded    → alguno en zona intermedia
        insufficient → alguno con muy pocos partidos

        NBA: ok ≥ 10, degraded 5-9, insufficient < 5
        MLB: ok ≥ 50, degraded 20-49, insufficient < 20
        """
        from app.engine.sport_config import get_config
        cfg = get_config(self.sport)
        min_games = min(self.home_games_played, self.away_games_played)
        if min_games < cfg.min_games_degraded:
            return "insufficient"
        if min_games < cfg.min_games_ok:
            return "degraded"
        return "ok"

    def to_lr_vector(self) -> list[float]:
        """
        Vector de variables para Logistic Regression.
        Todos los valores son numéricos; None → imputación por defecto.

        Orden: [elo_diff, rest_diff, home_form, away_form, home_b2b, away_b2b]

        Imputaciones:
          rest_days None  → 3 días (descanso típico)
          form None       → 0.50 (W% promedio de liga)
        """
        rest_diff = (
            (self.home_rest_days if self.home_rest_days is not None else 3)
            - (self.away_rest_days if self.away_rest_days is not None else 3)
        )
        return [
            self.elo_diff,
            rest_diff,
            self.home_form if self.home_form is not None else 0.5,
            self.away_form if self.away_form is not None else 0.5,
            1.0 if self.home_b2b else 0.0,
            1.0 if self.away_b2b else 0.0,
        ]

    @property
    def confidence(self) -> str:
        raise NotImplementedError("Llama Predictor._confidence() con la probabilidad.")


def build_features(game_id: int, db: Session) -> GameFeatures:
    """
    Construye el snapshot de variables para un partido.
    Lanza ValueError si el partido no existe.
    """
    game: Game | None = db.get(Game, game_id)
    if game is None:
        raise ValueError(f"Partido {game_id} no encontrado")

    home_elo_rec = (
        db.query(TeamElo)
        .filter_by(team_id=game.home_team_id, season=game.season)
        .first()
    )
    away_elo_rec = (
        db.query(TeamElo)
        .filter_by(team_id=game.away_team_id, season=game.season)
        .first()
    )

    home_elo = home_elo_rec.elo if home_elo_rec else 1500.0
    away_elo = away_elo_rec.elo if away_elo_rec else 1500.0
    home_games = home_elo_rec.games_played if home_elo_rec else 0
    away_games = away_elo_rec.games_played if away_elo_rec else 0

    t = game.scheduled_at

    return GameFeatures(
        game_id=game_id,
        home_elo=home_elo,
        away_elo=away_elo,
        home_rest_days=_rest_days(game.home_team_id, t, db),
        away_rest_days=_rest_days(game.away_team_id, t, db),
        home_games_played=home_games,
        away_games_played=away_games,
        home_form=_recent_form(game.home_team_id, t, db),
        away_form=_recent_form(game.away_team_id, t, db),
        home_b2b=_is_back_to_back(game.home_team_id, t, db),
        away_b2b=_is_back_to_back(game.away_team_id, t, db),
        sport=getattr(game, "sport", "nba"),
    )


# ─────────────────────────────────────────────────────────────────────────────
# Helpers privados
# ─────────────────────────────────────────────────────────────────────────────


def _rest_days(team_id: int, before: datetime, db: Session) -> Optional[int]:
    """Días desde el último partido finalizado antes de `before`."""
    last = (
        db.query(Game)
        .filter(
            (Game.home_team_id == team_id) | (Game.away_team_id == team_id),
            Game.status == "final",
            Game.scheduled_at < before,
        )
        .order_by(Game.scheduled_at.desc())
        .first()
    )
    if last is None:
        return None
    delta = before - last.scheduled_at
    return max(0, delta.days)


def _recent_form(
    team_id: int, before: datetime, db: Session, n: int = FORM_WINDOW
) -> Optional[float]:
    """
    W% del equipo en los últimos `n` partidos finalizados antes de `before`.
    Devuelve None si hay menos de FORM_MIN_GAMES disponibles.
    """
    games = (
        db.query(Game)
        .filter(
            (Game.home_team_id == team_id) | (Game.away_team_id == team_id),
            Game.status == "final",
            Game.scheduled_at < before,
            Game.home_score.is_not(None),
            Game.away_score.is_not(None),
        )
        .order_by(Game.scheduled_at.desc())
        .limit(n)
        .all()
    )

    if len(games) < FORM_MIN_GAMES:
        return None

    wins = sum(
        1
        for g in games
        if (
            (g.home_team_id == team_id and g.home_score > g.away_score)
            or (g.away_team_id == team_id and g.away_score > g.home_score)
        )
    )
    return wins / len(games)


def _is_back_to_back(team_id: int, game_time: datetime, db: Session) -> bool:
    """
    True si el equipo jugó un partido en las últimas B2B_WINDOW_HOURS horas
    (excluyendo las 4h inmediatamente anteriores para evitar el partido en sí).
    """
    window_start = game_time - timedelta(hours=B2B_WINDOW_HOURS)
    window_end = game_time - timedelta(hours=4)

    count = (
        db.query(Game)
        .filter(
            (Game.home_team_id == team_id) | (Game.away_team_id == team_id),
            Game.status == "final",
            Game.scheduled_at >= window_start,
            Game.scheduled_at < window_end,
        )
        .count()
    )
    return count > 0
