"""
Conector para football-data.org API v4.

API oficial de football-data.org.
Free tier (Plan Free):
  - 10 req/min
  - Competiciones: PL, PD, BL1, SA, FL1, CL (top 5 ligas + Champions)
  - Requiere API key (registro gratuito en https://www.football-data.org)

Modo demo (DEMO_MODE=true):
  - Carga fixtures desde tests/fixtures/soccer_teams.json y soccer_schedule.json
  - No realiza ninguna llamada real
  - Los registros se marcan con is_demo=True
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

BASE_URL = "https://api.football-data.org/v4"
REQUEST_TIMEOUT = 15.0
MAX_RETRIES = 3
RETRY_DELAY = 3.0
PAGE_DELAY = 6.5    # 10 req/min free → 1 cada 6s


@dataclass
class FDTeam:
    fd_id: int
    name: str
    short_name: str
    tla: str           # 3-letter abbreviation
    area: str          # país / región
    competition: str   # código de competición (PL, PD, ...)


@dataclass
class FDGame:
    fd_id: int
    home_team_fd_id: int
    away_team_fd_id: int
    scheduled_at: datetime
    status: str          # "scheduled" | "in_progress" | "final"
    home_score: int | None
    away_score: int | None
    winner: str | None   # "HOME_TEAM" | "AWAY_TEAM" | "DRAW" | None
    season: int
    matchday: int | None
    competition: str


class FootballDataAPIConnector(BaseConnector):
    provider_name = "footballdataapi"

    def __init__(self, api_key: str = "", is_demo: bool = False):
        super().__init__(is_demo=is_demo)
        self._api_key = api_key
        self._headers = {"X-Auth-Token": api_key} if api_key else {}

    # ── Equipos ──────────────────────────────────────────────────────────────

    def get_teams(
        self,
        competition: str | None = None,
        season: int | None = None,
        db=None,
    ) -> list[FDTeam]:
        """Devuelve los equipos de una competición."""
        if self.is_demo:
            raw = self._load_fixture("soccer_teams.json")
            comp = competition or settings.soccer_competition
            if db:
                self._log_result(db, f"/competitions/{comp}/teams", "demo",
                                 records=len(raw["teams"]))
            return [_parse_team(t, comp) for t in raw["teams"]]

        comp = competition or settings.soccer_competition
        target = season or settings.soccer_current_season
        raw = self._get(f"/competitions/{comp}/teams", params={"season": target}, db=db)
        return [_parse_team(t, comp) for t in raw.get("teams", [])]

    # ── Partidos ─────────────────────────────────────────────────────────────

    def get_games(
        self,
        competition: str | None = None,
        season: int | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        db=None,
    ) -> list[FDGame]:
        """Devuelve partidos de una competición y temporada."""
        if self.is_demo:
            raw = self._load_fixture("soccer_schedule.json")
            comp = competition or settings.soccer_competition
            target = season or settings.soccer_current_season
            games = [_parse_game(m, target, comp) for m in raw.get("matches", [])]
            if db:
                self._log_result(db, f"/competitions/{comp}/matches", "demo",
                                 records=len(games))
            return games

        comp = competition or settings.soccer_competition
        target = season or settings.soccer_current_season
        params: dict[str, Any] = {"season": target}
        if date_from:
            params["dateFrom"] = date_from.isoformat()
        if date_to:
            params["dateTo"] = date_to.isoformat()

        raw = self._get(f"/competitions/{comp}/matches", params=params, db=db)
        return [_parse_game(m, target, comp) for m in raw.get("matches", [])]

    def get_today_games(self, db=None) -> list[FDGame]:
        today = date.today()
        return self.get_games(date_from=today, date_to=today, db=db)

    # ── HTTP helper ──────────────────────────────────────────────────────────

    def _get(self, endpoint: str, params: dict | None = None, db=None) -> dict:
        url = BASE_URL + endpoint
        t0 = time.monotonic()

        for attempt in range(1, MAX_RETRIES + 1):
            try:
                if attempt > 1:
                    time.sleep(PAGE_DELAY)

                resp = httpx.get(
                    url,
                    headers=self._headers,
                    params=params,
                    timeout=REQUEST_TIMEOUT,
                )
                elapsed = int((time.monotonic() - t0) * 1000)

                if resp.status_code == 429:
                    logger.warning("football-data.org rate limit en %s", endpoint)
                    if db:
                        self._log_result(db, endpoint, "rate_limited", elapsed_ms=elapsed)
                    time.sleep(RETRY_DELAY * attempt * 2)
                    continue

                resp.raise_for_status()
                data = resp.json()
                records = len(data.get("teams", data.get("matches", [])))
                if db:
                    self._log_result(
                        db, endpoint, "success", records=records, elapsed_ms=elapsed
                    )
                return data

            except httpx.HTTPStatusError as e:
                elapsed = int((time.monotonic() - t0) * 1000)
                logger.error("FD API HTTP error en %s: %s", endpoint, e)
                if db:
                    self._log_result(db, endpoint, "error", error=str(e), elapsed_ms=elapsed)
                if attempt == MAX_RETRIES:
                    raise
                time.sleep(RETRY_DELAY * attempt)

            except httpx.RequestError as e:
                elapsed = int((time.monotonic() - t0) * 1000)
                logger.error("FD API conexión fallida en %s: %s", endpoint, e)
                if db:
                    self._log_result(db, endpoint, "error", error=str(e), elapsed_ms=elapsed)
                if attempt == MAX_RETRIES:
                    raise
                time.sleep(RETRY_DELAY * attempt)

        return {}


# ─────────────────────────────────────────────────────────────────────────────
# Parsers
# ─────────────────────────────────────────────────────────────────────────────


def _parse_team(raw: dict, competition: str) -> FDTeam:
    area = raw.get("area", {}).get("name", "")
    return FDTeam(
        fd_id=raw["id"],
        name=raw.get("name", ""),
        short_name=raw.get("shortName", raw.get("name", "")),
        tla=raw.get("tla", ""),
        area=area,
        competition=competition,
    )


def _parse_game(raw: dict, season: int, competition: str) -> FDGame:
    raw_status = raw.get("status", "TIMED")
    if raw_status == "FINISHED":
        status = "final"
    elif raw_status in ("IN_PLAY", "PAUSED", "HALFTIME"):
        status = "in_progress"
    elif raw_status in ("CANCELLED", "POSTPONED", "SUSPENDED"):
        status = "cancelled"
    else:
        status = "scheduled"

    utc_date = raw.get("utcDate") or raw.get("kickoff") or ""
    try:
        scheduled_at = datetime.fromisoformat(utc_date.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        scheduled_at = datetime.now(timezone.utc)

    score = raw.get("score", {})
    full_time = score.get("fullTime", {})
    home_score = full_time.get("home")
    away_score = full_time.get("away")
    winner = score.get("winner")  # "HOME_TEAM" | "AWAY_TEAM" | "DRAW" | None

    return FDGame(
        fd_id=raw["id"],
        home_team_fd_id=raw.get("homeTeam", {}).get("id", 0),
        away_team_fd_id=raw.get("awayTeam", {}).get("id", 0),
        scheduled_at=scheduled_at,
        status=status,
        home_score=home_score,
        away_score=away_score,
        winner=winner,
        season=season,
        matchday=raw.get("matchday"),
        competition=competition,
    )
