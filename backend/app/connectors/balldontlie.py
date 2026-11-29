"""
Conector para BallDontLie API v1.

Documentación oficial: https://www.balldontlie.io/api-docs/

Free tier:
  - 60 req/min
  - Requiere API key (registro gratuito)
  - Autorizado para uso comercial (verificar términos vigentes)

Modo demo (DEMO_MODE=true):
  - Carga fixtures desde tests/fixtures/bdl_teams.json y bdl_games.json
  - No realiza ninguna llamada real
  - Los registros se marcan con is_demo=True

NOTA: Revisa los términos de uso actuales en https://www.balldontlie.io/#terms
antes de publicar en producción.
"""

from __future__ import annotations

import calendar
import logging
import time
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any

import httpx

from app.config import settings
from app.connectors.base import BaseConnector

logger = logging.getLogger(__name__)

BASE_URL = "https://api.balldontlie.io/v1"
REQUEST_TIMEOUT = 15.0   # segundos
MAX_RETRIES = 5
RETRY_DELAY = 3.0        # segundos entre reintentos en rate limit
PAGE_DELAY  = 0.6        # segundos entre páginas (respeta 60 req/min)


# ─────────────────────────────────────────────────────────────────────────────
# DTOs internos (desacoplados del ORM)
# ─────────────────────────────────────────────────────────────────────────────


@dataclass
class BDLTeam:
    bdl_id: int
    name: str
    full_name: str
    abbreviation: str
    city: str
    conference: str
    division: str


@dataclass
class BDLGame:
    bdl_id: int
    home_team_bdl_id: int
    away_team_bdl_id: int
    scheduled_at: datetime
    status: str          # "Final" | "scheduled" | número de período
    home_score: int | None
    away_score: int | None
    season: int
    postseason: bool


# ─────────────────────────────────────────────────────────────────────────────
# Conector
# ─────────────────────────────────────────────────────────────────────────────


class BallDontLieConnector(BaseConnector):
    provider_name = "balldontlie"

    def __init__(self, api_key: str = "", is_demo: bool = False):
        super().__init__(is_demo=is_demo)
        self._api_key = api_key
        self._headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}

    # ── Equipos ──────────────────────────────────────────────────────────────

    def get_teams(self, db=None) -> list[BDLTeam]:
        """Devuelve los 30 equipos de la NBA."""
        if self.is_demo:
            raw = self._load_fixture("bdl_teams.json")
            if db:
                self._log_result(db, "/teams", "demo", records=len(raw["data"]))
            return [_parse_team(t) for t in raw["data"]]

        raw = self._get("/teams", params={"per_page": 100}, db=db)
        return [_parse_team(t) for t in raw.get("data", [])]

    # ── Partidos ─────────────────────────────────────────────────────────────

    def get_games(
        self,
        season: int,
        start_date: date | None = None,
        end_date: date | None = None,
        db=None,
    ) -> list[BDLGame]:
        """
        Devuelve partidos de una temporada, con paginación automática.
        BallDontLie usa cursor-based pagination en v1.
        """
        if self.is_demo:
            raw = self._load_fixture("bdl_games.json")
            if db:
                self._log_result(db, "/games", "demo", records=len(raw["data"]))
            return [_parse_game(g) for g in raw["data"]]

        params: dict[str, Any] = {
            "seasons[]": season,
            "per_page": 100,
        }
        if start_date:
            params["start_date"] = start_date.isoformat()
        if end_date:
            params["end_date"] = end_date.isoformat()

        all_games: list[BDLGame] = []
        cursor: int | None = None
        page = 0

        while True:
            if cursor:
                params["cursor"] = cursor

            # Delay entre páginas para respetar 60 req/min del free tier
            if page > 0:
                time.sleep(PAGE_DELAY)

            raw = self._get("/games", params=params, db=db)
            batch = raw.get("data", [])
            all_games.extend([_parse_game(g) for g in batch])
            page += 1

            next_cursor = raw.get("meta", {}).get("next_cursor")
            if not next_cursor:
                break
            cursor = next_cursor

        return all_games

    def get_games_full_season(self, season: int, db=None) -> list[BDLGame]:
        """
        Descarga una temporada completa fragmentando por mes.

        El free tier de BallDontLie detiene el cursor después de 300–500 registros
        en una consulta de temporada completa. Fragmentar por mes resuelve el límite:
        cada mes NBA tiene ~90–160 partidos (1-2 páginas), bien dentro del cap.

        Temporada NBA: octubre del año `season` → junio del año `season + 1`.
        """
        if self.is_demo:
            return self.get_games(season=season, db=db)

        all_games: list[BDLGame] = []

        # Octubre–Diciembre del año `season`
        for month in range(10, 13):
            last_day = calendar.monthrange(season, month)[1]
            batch = self.get_games(
                season=season,
                start_date=date(season, month, 1),
                end_date=date(season, month, last_day),
                db=db,
            )
            all_games.extend(batch)
            time.sleep(PAGE_DELAY)

        # Enero–Junio del año `season + 1` (playoffs terminan en junio)
        for month in range(1, 7):
            last_day = calendar.monthrange(season + 1, month)[1]
            batch = self.get_games(
                season=season,
                start_date=date(season + 1, month, 1),
                end_date=date(season + 1, month, last_day),
                db=db,
            )
            all_games.extend(batch)
            time.sleep(PAGE_DELAY)

        # Eliminar duplicados por bdl_id (un partido puede aparecer en dos rangos
        # si scheduled_at está exactamente en el límite de mes)
        seen: set[int] = set()
        unique: list[BDLGame] = []
        for g in all_games:
            if g.bdl_id not in seen:
                seen.add(g.bdl_id)
                unique.append(g)

        logger.info(
            "get_games_full_season(%d): %d juegos únicos (antes dedup: %d)",
            season, len(unique), len(all_games),
        )
        return unique

    def get_today_games(self, db=None) -> list[BDLGame]:
        today = date.today()
        return self.get_games(
            season=settings.nba_current_season,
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
                resp = httpx.get(
                    url,
                    headers=self._headers,
                    params=params,
                    timeout=REQUEST_TIMEOUT,
                )
                elapsed = int((time.monotonic() - t0) * 1000)

                if resp.status_code == 429:
                    logger.warning("BDL rate limit en %s — esperando %ss", endpoint, RETRY_DELAY)
                    if db:
                        self._log_result(db, endpoint, "rate_limited", elapsed_ms=elapsed)
                    time.sleep(RETRY_DELAY * attempt)
                    continue

                resp.raise_for_status()
                data = resp.json()
                records = len(data.get("data", []))

                if db:
                    self._log_result(
                        db, endpoint, "success", records=records, elapsed_ms=elapsed
                    )
                return data

            except httpx.HTTPStatusError as e:
                elapsed = int((time.monotonic() - t0) * 1000)
                logger.error("BDL HTTP error en %s: %s", endpoint, e)
                if db:
                    self._log_result(db, endpoint, "error", error=str(e), elapsed_ms=elapsed)
                if attempt == MAX_RETRIES:
                    raise
                time.sleep(RETRY_DELAY * attempt)

            except httpx.RequestError as e:
                elapsed = int((time.monotonic() - t0) * 1000)
                logger.error("BDL conexión fallida en %s: %s", endpoint, e)
                if db:
                    self._log_result(db, endpoint, "error", error=str(e), elapsed_ms=elapsed)
                if attempt == MAX_RETRIES:
                    raise
                time.sleep(RETRY_DELAY * attempt)

        return {}


# ─────────────────────────────────────────────────────────────────────────────
# Parsers — transforman respuesta del proveedor al formato interno
# ─────────────────────────────────────────────────────────────────────────────


def _parse_team(raw: dict) -> BDLTeam:
    return BDLTeam(
        bdl_id=raw["id"],
        name=raw.get("name", ""),
        full_name=raw.get("full_name", ""),
        abbreviation=raw.get("abbreviation", ""),
        city=raw.get("city", ""),
        conference=raw.get("conference", ""),
        division=raw.get("division", ""),
    )


def _parse_game(raw: dict) -> BDLGame:
    # BDL devuelve status = "Final" cuando terminó; número de período si está en curso
    raw_status = str(raw.get("status", "scheduled")).strip()
    if raw_status.lower() == "final":
        status = "final"
    elif raw_status.isdigit() or "ht" in raw_status.lower():
        status = "in_progress"
    else:
        status = "scheduled"

    # Fecha: BDL devuelve "2026-11-07T00:00:00.000Z"
    raw_date = raw.get("date") or raw.get("scheduled_at") or ""
    try:
        scheduled_at = datetime.fromisoformat(raw_date.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        scheduled_at = datetime.now(timezone.utc)

    return BDLGame(
        bdl_id=raw["id"],
        home_team_bdl_id=raw["home_team"]["id"],
        away_team_bdl_id=raw["visitor_team"]["id"],
        scheduled_at=scheduled_at,
        status=status,
        home_score=raw.get("home_team_score") or None,
        away_score=raw.get("visitor_team_score") or None,
        season=raw.get("season", settings.nba_current_season),
        postseason=raw.get("postseason", False),
    )
