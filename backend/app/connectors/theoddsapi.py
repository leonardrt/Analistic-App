"""
Conector para The Odds API v4.

Documentación oficial: https://the-odds-api.com/liveapi/guides/v4/

Free tier:
  - 500 requests/mes
  - Requiere API key (registro gratuito)
  - Mercados disponibles: h2h, spreads, totals

Estrategia de uso (500 req/mes ≈ 16/día):
  - 1 llamada diaria a /odds para obtener cuotas de partidos de hoy
  - Solo durante la temporada activa NBA

Modo demo (DEMO_MODE=true):
  - Carga fixture desde tests/fixtures/theoddsapi_odds.json
  - No realiza ninguna llamada real
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone

import httpx

from app.connectors.base import BaseConnector

logger = logging.getLogger(__name__)

BASE_URL = "https://api.the-odds-api.com/v4"
REQUEST_TIMEOUT = 15.0
MAX_RETRIES = 3
RETRY_DELAY = 5.0


# ─────────────────────────────────────────────────────────────────────────────
# DTOs internos
# ─────────────────────────────────────────────────────────────────────────────


@dataclass
class OddsAPIBookmaker:
    key: str                    # "draftkings"
    title: str                  # "DraftKings"
    last_update: datetime
    home_odds: float | None     # Cuota decimal home (h2h)
    away_odds: float | None     # Cuota decimal away (h2h)


@dataclass
class OddsAPIEvent:
    event_id: str               # ID único del evento en TheOddsAPI
    home_team: str              # Nombre completo, ej. "Boston Celtics"
    away_team: str
    commence_time: datetime     # UTC
    bookmakers: list[OddsAPIBookmaker] = field(default_factory=list)


# ─────────────────────────────────────────────────────────────────────────────
# Conector
# ─────────────────────────────────────────────────────────────────────────────


class TheOddsAPIConnector(BaseConnector):
    provider_name = "the_odds_api"

    def __init__(self, api_key: str = "", is_demo: bool = False):
        super().__init__(is_demo=is_demo)
        self._api_key = api_key

    # ── Cuotas NBA de partidos próximos ──────────────────────────────────────

    def get_upcoming_odds(self, db=None) -> list[OddsAPIEvent]:
        """
        Devuelve cuotas h2h de los próximos partidos NBA.

        En modo demo carga el fixture 'theoddsapi_odds.json'.
        En modo real llama a /v4/sports/basketball_nba/odds con:
          - regions=us
          - markets=h2h
          - oddsFormat=decimal
          - dateFormat=iso
        """
        if self.is_demo:
            raw = self._load_fixture("theoddsapi_odds.json")
            if db:
                self._log_result(
                    db,
                    "/sports/basketball_nba/odds",
                    "demo",
                    records=len(raw),
                )
            return [_parse_event(e) for e in raw]

        params = {
            "apiKey": self._api_key,
            "regions": "us",
            "markets": "h2h",
            "oddsFormat": "decimal",
            "dateFormat": "iso",
        }
        raw = self._get("/sports/basketball_nba/odds", params=params, db=db)
        return [_parse_event(e) for e in raw]

    # ── HTTP helper ──────────────────────────────────────────────────────────

    def _get(self, endpoint: str, params: dict | None = None, db=None) -> list:
        url = BASE_URL + endpoint
        t0 = time.monotonic()

        for attempt in range(1, MAX_RETRIES + 1):
            try:
                resp = httpx.get(
                    url,
                    params=params,
                    timeout=REQUEST_TIMEOUT,
                )
                elapsed = int((time.monotonic() - t0) * 1000)

                if resp.status_code == 429:
                    logger.warning(
                        "TheOddsAPI rate limit en %s — esperando %ss",
                        endpoint,
                        RETRY_DELAY,
                    )
                    if db:
                        self._log_result(
                            db, endpoint, "rate_limited", elapsed_ms=elapsed
                        )
                    time.sleep(RETRY_DELAY * attempt)
                    continue

                resp.raise_for_status()
                data = resp.json()
                records = len(data) if isinstance(data, list) else 0

                # Cabeceras con créditos restantes del mes
                remaining = resp.headers.get("x-requests-remaining", "?")
                used = resp.headers.get("x-requests-used", "?")
                logger.info(
                    "TheOddsAPI: %d eventos | créditos usados=%s restantes=%s",
                    records,
                    used,
                    remaining,
                )

                if db:
                    self._log_result(
                        db,
                        endpoint,
                        "success",
                        records=records,
                        elapsed_ms=elapsed,
                    )
                return data

            except httpx.HTTPStatusError as e:
                elapsed = int((time.monotonic() - t0) * 1000)
                logger.error("TheOddsAPI HTTP error en %s: %s", endpoint, e)
                if db:
                    self._log_result(
                        db, endpoint, "error", error=str(e), elapsed_ms=elapsed
                    )
                if attempt == MAX_RETRIES:
                    raise
                time.sleep(RETRY_DELAY * attempt)

            except httpx.RequestError as e:
                elapsed = int((time.monotonic() - t0) * 1000)
                logger.error("TheOddsAPI conexión fallida en %s: %s", endpoint, e)
                if db:
                    self._log_result(
                        db, endpoint, "error", error=str(e), elapsed_ms=elapsed
                    )
                if attempt == MAX_RETRIES:
                    raise
                time.sleep(RETRY_DELAY * attempt)

        return []


# ─────────────────────────────────────────────────────────────────────────────
# Parsers
# ─────────────────────────────────────────────────────────────────────────────


def _parse_event(raw: dict) -> OddsAPIEvent:
    commence_time = _parse_dt(raw.get("commence_time", ""))
    bookmakers = [_parse_bookmaker(b, raw) for b in raw.get("bookmakers", [])]
    return OddsAPIEvent(
        event_id=raw.get("id", ""),
        home_team=raw.get("home_team", ""),
        away_team=raw.get("away_team", ""),
        commence_time=commence_time,
        bookmakers=[b for b in bookmakers if b is not None],
    )


def _parse_bookmaker(raw: dict, event: dict) -> OddsAPIBookmaker | None:
    """
    Extrae cuotas h2h para el bookmaker dado.
    Devuelve None si no hay mercado h2h disponible.
    """
    h2h_market = None
    for m in raw.get("markets", []):
        if m.get("key") == "h2h":
            h2h_market = m
            break

    if not h2h_market:
        return None

    home_name = event.get("home_team", "").lower().strip()
    away_name = event.get("away_team", "").lower().strip()

    home_odds: float | None = None
    away_odds: float | None = None

    for outcome in h2h_market.get("outcomes", []):
        name = outcome.get("name", "").lower().strip()
        price = outcome.get("price")
        if name == home_name:
            home_odds = float(price) if price is not None else None
        elif name == away_name:
            away_odds = float(price) if price is not None else None

    last_update = _parse_dt(raw.get("last_update", ""))

    return OddsAPIBookmaker(
        key=raw.get("key", ""),
        title=raw.get("title", raw.get("key", "")),
        last_update=last_update,
        home_odds=home_odds,
        away_odds=away_odds,
    )


def _parse_dt(raw: str) -> datetime:
    if not raw:
        return datetime.now(timezone.utc)
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return datetime.now(timezone.utc)
