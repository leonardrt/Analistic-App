"""
Esquemas de respuesta para pronósticos.

Principio: nunca mostrar probabilidades si data_quality == "insufficient".
El campo value_indicator es None cuando no hay cuotas disponibles.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, model_validator


class TeamBrief(BaseModel):
    id: int
    abbreviation: str
    full_name: str
    city: str
    model_config = {"from_attributes": True}


class GameBrief(BaseModel):
    id: int
    scheduled_at: datetime
    status: str
    home_score: int | None
    away_score: int | None
    home_team: TeamBrief
    away_team: TeamBrief
    sport: str
    season: int
    season_type: str
    model_config = {"from_attributes": True}


class RecentPredictionOut(BaseModel):
    id: int
    game_id: int
    model_version: str
    home_win_prob: float | None
    draw_prob: float | None = None
    away_win_prob: float | None
    confidence: str | None
    brier_score: float
    issued_at: datetime
    is_demo: bool
    game: GameBrief
    model_config = {"from_attributes": True}


class OddsSnapshot(BaseModel):
    bookmaker: str
    home_odds: float | None
    away_odds: float | None
    # Probabilidad implícita bruta: 1 / cuota
    home_implied_prob: float | None = None
    away_implied_prob: float | None = None
    observed_at: datetime

    @model_validator(mode="after")
    def compute_implied(self) -> "OddsSnapshot":
        if self.home_odds and self.home_odds > 0:
            self.home_implied_prob = round(1.0 / self.home_odds, 4)
        if self.away_odds and self.away_odds > 0:
            self.away_implied_prob = round(1.0 / self.away_odds, 4)
        return self


class ValueIndicator(BaseModel):
    """
    Comparación entre probabilidad estimada y cuota de mercado.
    Muestra SOLO si home_win_prob y cuotas están disponibles.
    Una diferencia positiva es una estimación sujeta a error,
    no una garantía de beneficio.
    """

    bookmaker: str
    home_ev: float | None   # prob_modelo × cuota_home - 1
    away_ev: float | None
    home_fair_odds: float | None  # 1 / prob_home
    away_fair_odds: float | None


class PredictionOut(BaseModel):
    id: int
    game_id: int
    model_version: str

    # Probabilidades (None si datos insuficientes)
    home_win_prob: float | None
    draw_prob: float | None = None   # Solo soccer; None para NBA/MLB/NFL
    away_win_prob: float | None

    # low | medium | high | None
    confidence: str | None

    # ok | degraded | insufficient
    data_quality: str

    # Mensaje legible del estado de los datos
    data_quality_label: str

    is_demo: bool
    issued_at: datetime

    # Variables clave usadas (subset del snapshot completo)
    key_factors: dict[str, Any] | None = None

    # Cuotas actuales (si disponibles)
    latest_odds: list[OddsSnapshot] = []

    # Indicador de valor (calculado solo si hay cuotas)
    value_indicators: list[ValueIndicator] = []

    # Brier score retrospectivo (solo cuando el partido terminó)
    brier_score: float | None

    model_config = {"from_attributes": True}


DATA_QUALITY_LABELS = {
    "ok": "Datos completos y actualizados",
    "degraded": "Datos limitados - estimacion menos precisa",
    "insufficient": "Datos insuficientes - no se emite conclusion",
}
