"""
Conector para ESPN NFL API (no oficial).

Endpoint base: https://site.api.espn.com/apis/site/v2/sports/football/nfl

No requiere API key. No usar en producción comercial sin revisar los términos
de uso de ESPN. Ideal para proyectos personales / educativos.

Modo demo (DEMO_MODE=true):
  - Carga fixtures desde tests/fixtures/nfl_teams.json y nfl_schedule.json
  - No realiza ninguna llamada real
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

BASE_URL = "https://site.api.espn.com/apis/site/v2/sports/football/nfl"
REQUEST_TIMEOUT = 15.0
MAX_RETRIES = 3
RETRY_DELAY = 2.0


@dataclass
class ESPNTeam:
    espn_id: str
    name: str
    abbreviation: str
    location: str


@dataclass
class ESPNGame:
    espn_id: str
    home_team_espn_id: str
    away_team_espn_id: str
    scheduled_at: datetime
    status: str          # "scheduled" | "in_progress" | "final"
    home_score: int | None
    away_score: int | None
    season: int
    week: int | None
    postseason: bool


class ESPNNFLConnector(BaseConnector):
    provider_name = "espn_nfl"

    def __init__(self, is_demo: bool = False):
        super().__init__(is_demo=is_demo)

    # ── Equipos ──────────────────────────────────────────────────────────────

    def get_teams(self, db=None) -> list[ESPNTeam]:
        """Devuelve los 32 equipos NFL."""
        if self.is_demo:
            raw = self._load_fixture("nfl_teams.json")
            teams_raw = raw["sports"][0]["leagues"][0]["teams"]
            if db:
                self._log_result(db, "/teams", "demo", records=len(teams_raw))
            return [_parse_team(t["team"]) for t in teams_raw]

        raw = self._get("/teams", params={"limit": 100}, db=db)
        teams_raw = raw.get("sports", [{}])[0].get("leagues", [{}])[0].get("teams", [])
        return [_parse_team(t["team"]) for t in teams_raw]

    # ── Partidos ─────────────────────────────────────────────────────────────

    def get_games(
        self,
        season: int,
        week: int | None = None,
        season_type: int = 2,  # 1=pre, 2=regular, 3=playoffs
        db=None,
    ) -> list[ESPNGame]:
        """Devuelve partidos de una semana o temporada completa."""
        if self.is_demo:
            raw = self._load_fixture("nfl_schedule.json")
            if db:
                self._log_result(db, "/scoreboard", "demo", records=len(raw["events"]))
            return [_parse_game(e, season) for e in raw["events"]]

        params: dict[str, Any] = {"season": season, "seasontype": season_type}
        if week:
            params["week"] = week

        raw = self._get("/scoreboard", params=params, db=db)
        return [_parse_game(e, season) for e in raw.get("events", [])]

    def get_today_games(self, db=None) -> list[ESPNGame]:
        return self.get_games(season=settings.nfl_current_season, db=db)

    # ── HTTP helper ──────────────────────────────────────────────────────────

    def _get(self, endpoint: str, params: dict | None = None, db=None) -> dict:
        url = BASE_URL + endpoint
        t0 = time.monotonic()

        for attempt in range(1, MAX_RETRIES + 1):
            try:
                resp = httpx.get(url, params=params, timeout=REQUEST_TIMEOUT)
                elapsed = int((time.monotonic() - t0) * 1000)

                if resp.status_code == 429:
                    logger.warning("ESPN NFL rate limit en %s", endpoint)
                    time.sleep(RETRY_DELAY * attempt)
                    continue

                resp.raise_for_status()
                data = resp.json()
                if db:
                    self._log_result(db, endpoint, "success", elapsed_ms=elapsed)
                return data

            except httpx.HTTPStatusError as e:
                elapsed = int((time.monotonic() - t0) * 1000)
                logger.error("ESPN NFL HTTP error en %s: %s", endpoint, e)
                if db:
                    self._log_result(db, endpoint, "error", error=str(e), elapsed_ms=elapsed)
                if attempt == MAX_RETRIES:
                    raise
                time.sleep(RETRY_DELAY * attempt)

            except httpx.RequestError as e:
                elapsed = int((time.monotonic() - t0) * 1000)
                logger.error("ESPN NFL conexión fallida en %s: %s", endpoint, e)
                if db:
                    self._log_result(db, endpoint, "error", error=str(e), elapsed_ms=elapsed)
                if attempt == MAX_RETRIES:
                    raise
                time.sleep(RETRY_DELAY * attempt)

        return {}


# ─────────────────────────────────────────────────────────────────────────────
# Parsers
# ─────────────────────────────────────────────────────────────────────────────


def _parse_team(raw: dict) -> ESPNTeam:
    return ESPNTeam(
        espn_id=str(raw["id"]),
        name=raw.get("displayName", ""),
        abbreviation=raw.get("abbreviation", ""),
        location=raw.get("location", ""),
    )


def _parse_game(raw: dict, season: int) -> ESPNGame:
    status_obj = raw.get("status", {}).get("type", {})
    completed = status_obj.get("completed", False)
    desc = status_obj.get("description", "Scheduled").lower()

    if completed:
        status = "final"
    elif "in progress" in desc or "half" in desc:
        status = "in_progress"
    else:
        status = "scheduled"

    game_date = raw.get("date", "")
    try:
        scheduled_at = datetime.fromisoformat(game_date.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        scheduled_at = datetime.now(timezone.utc)

    week = raw.get("week", {}).get("number") if isinstance(raw.get("week"), dict) else None

    season_obj = raw.get("season", {})
    season_type = season_obj.get("type", 2)  # 2=regular, 3=playoffs
    postseason = season_type == 3

    # Competitors
    competition = raw.get("competitions", [{}])[0] if raw.get("competitions") else {}
    competitors = competition.get("competitors", [])

    home = next((c for c in competitors if c.get("homeAway") == "home"), {})
    away = next((c for c in competitors if c.get("homeAway") == "away"), {})

    def _score(c: dict) -> int | None:
        s = c.get("score")
        if s is None or s == "0" and status == "scheduled":
            return None if status == "scheduled" else (int(s) if s else None)
        try:
            return int(s)
        except (ValueError, TypeError):
            return None

    return ESPNGame(
        espn_id=str(raw.get("id", "")),
        home_team_espn_id=str(home.get("team", {}).get("id", "")),
        away_team_espn_id=str(away.get("team", {}).get("id", "")),
        scheduled_at=scheduled_at,
        status=status,
        home_score=_score(home) if status == "final" else None,
        away_score=_score(away) if status == "final" else None,
        season=season,
        week=week,
        postseason=postseason,
    )
