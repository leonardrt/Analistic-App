"""
Conector para MLB Stats API (statsapi.mlb.com).

API oficial de MLB — sin autenticación requerida, sin costo.
Documentación: https://statsapi.mlb.com

Modo demo (DEMO_MODE=true):
  - Carga fixtures desde tests/fixtures/mlb_teams.json y mlb_schedule.json
  - No realiza ninguna llamada real
  - Los registros se marcan con is_demo=True

Endpoints usados:
  - GET /api/v1/teams?sportId=1&season=YYYY   → 30 equipos MLB
  - GET /api/v1/schedule?sportId=1&season=YYYY&startDate=...&endDate=...
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any

import httpx

from app.config import settings
from app.connectors.base import BaseConnector

logger = logging.getLogger(__name__)

BASE_URL = "https://statsapi.mlb.com"
REQUEST_TIMEOUT = 15.0
MAX_RETRIES = 3
RETRY_DELAY = 2.0


# ─────────────────────────────────────────────────────────────────────────────
# DTOs
# ─────────────────────────────────────────────────────────────────────────────


@dataclass
class MLBTeam:
    mlb_id: int
    name: str
    full_name: str
    abbreviation: str
    location_name: str
    league: str    # "American League" | "National League"
    division: str  # "AL East" | "NL West" etc.


@dataclass
class MLBGame:
    game_pk: int
    home_team_mlb_id: int
    away_team_mlb_id: int
    scheduled_at: datetime
    status: str          # "scheduled" | "in_progress" | "final"
    home_score: int | None
    away_score: int | None
    season: int
    postseason: bool = False


# ─────────────────────────────────────────────────────────────────────────────
# Conector
# ─────────────────────────────────────────────────────────────────────────────


class MLBStatsAPIConnector(BaseConnector):
    provider_name = "mlbstatsapi"

    def __init__(self, is_demo: bool = False):
        super().__init__(is_demo=is_demo)

    # ── Equipos ──────────────────────────────────────────────────────────────

    def get_teams(self, season: int | None = None, db=None) -> list[MLBTeam]:
        """Devuelve los 30 equipos MLB activos."""
        if self.is_demo:
            raw = self._load_fixture("mlb_teams.json")
            if db:
                self._log_result(db, "/teams", "demo", records=len(raw["teams"]))
            return [_parse_team(t) for t in raw["teams"]]

        target = season or settings.mlb_current_season
        raw = self._get(
            "/api/v1/teams",
            params={"sportId": 1, "season": target},
            db=db,
        )
        return [_parse_team(t) for t in raw.get("teams", [])]

    # ── Partidos ─────────────────────────────────────────────────────────────

    def get_games(
        self,
        season: int,
        start_date: date | None = None,
        end_date: date | None = None,
        db=None,
    ) -> list[MLBGame]:
        """Devuelve partidos de una temporada MLB."""
        if self.is_demo:
            raw = self._load_fixture("mlb_schedule.json")
            games: list[MLBGame] = []
            for day in raw.get("dates", []):
                for g in day.get("games", []):
                    games.append(_parse_game(g, season))
            if db:
                self._log_result(db, "/schedule", "demo", records=len(games))
            return games

        params: dict[str, Any] = {
            "sportId": 1,
            "season": season,
            "gameType": "R,F,D,L,W",   # Regular + Playoffs
        }
        if start_date:
            params["startDate"] = start_date.strftime("%m/%d/%Y")
        if end_date:
            params["endDate"] = end_date.strftime("%m/%d/%Y")

        raw = self._get("/api/v1/schedule", params=params, db=db)
        games = []
        for day in raw.get("dates", []):
            for g in day.get("games", []):
                games.append(_parse_game(g, season))
        return games

    def get_today_games(self, db=None) -> list[MLBGame]:
        today = date.today()
        return self.get_games(
            season=settings.mlb_current_season,
            start_date=today,
            end_date=today,
            db=db,
        )

    # ── HTTP helper ──────────────────────────────────────────────────────────

    def _get(self, endpoint: str, params: dict | None = None, db=None) -> dict:
        url = BASE_URL + endpoint
        t0 = time.monotonic()

        for attempt in range(1, MAX_RETRIES + 1):
            try:
                resp = httpx.get(url, params=params, timeout=REQUEST_TIMEOUT)
                elapsed = int((time.monotonic() - t0) * 1000)

                if resp.status_code == 429:
                    logger.warning("MLB Stats API rate limit en %s", endpoint)
                    if db:
                        self._log_result(db, endpoint, "rate_limited", elapsed_ms=elapsed)
                    time.sleep(RETRY_DELAY * attempt)
                    continue

                resp.raise_for_status()
                data = resp.json()
                records = len(data.get("teams", data.get("dates", [])))

                if db:
                    self._log_result(
                        db, endpoint, "success", records=records, elapsed_ms=elapsed
                    )
                return data

            except httpx.HTTPStatusError as e:
                elapsed = int((time.monotonic() - t0) * 1000)
                logger.error("MLB Stats API HTTP error en %s: %s", endpoint, e)
                if db:
                    self._log_result(db, endpoint, "error", error=str(e), elapsed_ms=elapsed)
                if attempt == MAX_RETRIES:
                    raise
                time.sleep(RETRY_DELAY * attempt)

            except httpx.RequestError as e:
                elapsed = int((time.monotonic() - t0) * 1000)
                logger.error("MLB Stats API conexión fallida en %s: %s", endpoint, e)
                if db:
                    self._log_result(db, endpoint, "error", error=str(e), elapsed_ms=elapsed)
                if attempt == MAX_RETRIES:
                    raise
                time.sleep(RETRY_DELAY * attempt)

        return {}


# ─────────────────────────────────────────────────────────────────────────────
# Parsers
# ─────────────────────────────────────────────────────────────────────────────


def _parse_team(raw: dict) -> MLBTeam:
    league = raw.get("league", {}).get("name", "")
    division = raw.get("division", {}).get("name", "")
    location = raw.get("locationName", raw.get("city", ""))
    return MLBTeam(
        mlb_id=raw["id"],
        name=raw.get("teamName", raw.get("name", "")),
        full_name=raw.get("name", ""),
        abbreviation=raw.get("abbreviation", ""),
        location_name=location,
        league=league,
        division=division,
    )


def _parse_game(raw: dict, season: int) -> MLBGame:
    state = raw.get("status", {}).get("abstractGameState", "Preview")
    if state == "Final":
        status = "final"
    elif state == "Live":
        status = "in_progress"
    else:
        status = "scheduled"

    game_date = raw.get("gameDate") or raw.get("officialDate") or ""
    try:
        scheduled_at = datetime.fromisoformat(game_date.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        scheduled_at = datetime.now(timezone.utc)

    home = raw.get("teams", {}).get("home", {})
    away = raw.get("teams", {}).get("away", {})

    home_score = home.get("score")
    away_score = away.get("score")

    # MLB Stats API devuelve null para partidos no jugados
    if home_score == 0 and status == "scheduled":
        home_score = None
    if away_score == 0 and status == "scheduled":
        away_score = None

    game_type = raw.get("gameType", "R")
    postseason = game_type in ("F", "D", "L", "W")

    return MLBGame(
        game_pk=raw["gamePk"],
        home_team_mlb_id=home.get("team", {}).get("id", 0),
        away_team_mlb_id=away.get("team", {}).get("id", 0),
        scheduled_at=scheduled_at,
        status=status,
        home_score=home_score,
        away_score=away_score,
        season=season,
        postseason=postseason,
    )
