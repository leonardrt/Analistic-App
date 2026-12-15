#!/usr/bin/env python
"""
sync_nba_rosters.py -- Sincroniza el roster NBA completo desde BallDontLie.

Que hace:
  1. Pagina /v1/players (per_page=100) hasta obtener todos los jugadores NBA.
  2. Upsert en tabla `players` usando bdl_id como clave.
  3. Busca nba_id via nba_api static data (sin llamadas de red) por coincidencia
     exacta de nombre. nba_id se guarda NULL si hay ambiguedad o no hay match.
  4. Crea/actualiza PlayerTeamHistory para la temporada activa.
  5. id_verified permanece False -- se confirma en sync_player_stats cuando
     se verifican los stats de carrera y coincide el equipo.

Uso:
  cd backend
  python scripts/sync_nba_rosters.py

Rate limit:
  BDL free tier: 5 req/min. El script respeta 13s entre requests.
  ~500 jugadores / 100 por pagina = 5-6 paginas = ~65-78 segundos para BDL.
  nba_api static data: sin red, instantaneo.

Requisitos en .env:
  BALLDONTLIE_API_KEY=tu_clave
  DATABASE_URL=postgresql://...
"""

from __future__ import annotations

import io
import logging
import os
import sys
import time
from datetime import datetime, timezone

# Forzar stdout UTF-8 en Windows
if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

# Agregar el directorio backend/ al path para que `app` sea importable
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import unicodedata

import httpx

# Cargar .env
_env_path = os.path.join(os.path.dirname(__file__), "..", ".env")
if os.path.exists(_env_path):
    with open(_env_path) as _f:
        for _line in _f:
            _line = _line.strip()
            if _line and not _line.startswith("#") and "=" in _line:
                _k, _, _v = _line.partition("=")
                os.environ.setdefault(_k.strip(), _v.strip())

BDL_API_KEY = os.environ.get("BALLDONTLIE_API_KEY", "")
BDL_BASE = "https://api.balldontlie.io/v1"
REQUEST_TIMEOUT = 25.0
PAGE_DELAY = 15.0   # 5 req/min = 12s minimo; usamos 15s para margen
RETRY_429_WAIT = 65.0  # espera tras 429 antes de reintentar

logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(message)s")
log = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# BDL helpers
# ─────────────────────────────────────────────────────────────────────────────

def bdl_get(path: str, params: dict | None = None) -> dict:
    if not BDL_API_KEY:
        log.error("BALLDONTLIE_API_KEY no configurada. Revisa tu .env")
        sys.exit(1)
    for attempt in range(1, 4):
        r = httpx.get(
            f"{BDL_BASE}{path}",
            params=params,
            headers={"Authorization": BDL_API_KEY},
            timeout=REQUEST_TIMEOUT,
        )
        if r.status_code == 429:
            if attempt < 3:
                log.warning("  429 recibido. Esperando %.0fs antes de reintentar (intento %d/3)...", RETRY_429_WAIT, attempt)
                time.sleep(RETRY_429_WAIT)
                continue
        r.raise_for_status()
        return r.json()
    r.raise_for_status()  # sube el 429 si agotamos reintentos
    return r.json()  # unreachable


def fetch_players_by_teams(team_bdl_ids: list[int]) -> list[dict]:
    """
    Estrategia eficiente: una peticion por equipo (30 equipos × 13s = ~7 min).
    Evita paginar los ~4500 jugadores historicos de BDL.
    BDL devuelve roster actual del equipo con per_page=100.
    """
    all_players: list[dict] = []
    seen_ids: set[int] = set()

    for i, team_id in enumerate(team_bdl_ids):
        if i > 0:
            log.info("  Esperando %.0fs (rate limit 5 req/min)...", PAGE_DELAY)
            time.sleep(PAGE_DELAY)

        log.info("  Equipo bdl_id=%d (%d/%d)...", team_id, i + 1, len(team_bdl_ids))
        data = bdl_get("/players", {"team_ids[]": team_id, "per_page": 100})
        batch = data.get("data", [])
        for p in batch:
            if p["id"] not in seen_ids:
                seen_ids.add(p["id"])
                all_players.append(p)

    log.info("  Total jugadores NBA (roster actual): %d", len(all_players))
    return all_players


def fetch_all_players() -> list[dict]:
    """
    Fallback: pagina /v1/players completo (incluye historicos, ~45 pags).
    Usar solo si fetch_players_by_teams falla.
    """
    all_players: list[dict] = []
    cursor: int | None = None
    page = 0

    while True:
        params: dict = {"per_page": 100}
        if cursor:
            params["cursor"] = cursor

        if page > 0:
            log.info("  Esperando %.0fs (rate limit 5 req/min)...", PAGE_DELAY)
            time.sleep(PAGE_DELAY)

        log.info("  Pagina %d (cursor=%s)...", page + 1, cursor)
        data = bdl_get("/players", params)
        batch = data.get("data", [])
        all_players.extend(batch)

        page += 1
        next_cursor = data.get("meta", {}).get("next_cursor")
        if not next_cursor:
            break
        cursor = next_cursor

    log.info("  Total jugadores en BDL (con historicos): %d", len(all_players))
    return all_players


# ─────────────────────────────────────────────────────────────────────────────
# nba_api static name index (sin red)
# ─────────────────────────────────────────────────────────────────────────────

def build_nba_name_index() -> dict[str, dict | None]:
    """
    Construye un indice {nombre_lower: player_dict | None}.
    None cuando hay ambiguedad (varios jugadores con el mismo nombre).
    Carga desde el JSON estatico local de nba_api (sin red).
    """
    try:
        from nba_api.stats.static import players as nba_players_static
    except ImportError:
        log.warning("nba_api no instalado; nba_id no sera cruzado.")
        return {}

    index: dict[str, dict | None] = {}
    for p in nba_players_static.get_players():
        key = normalize_name(p["full_name"])
        if key in index:
            index[key] = None   # ambiguo
        else:
            index[key] = p
    log.info("  nba_api static index: %d nombres cargados", len(index))
    return index


# ─────────────────────────────────────────────────────────────────────────────
# Parsers
# ─────────────────────────────────────────────────────────────────────────────

def parse_height_inches(h: str | None) -> float | None:
    """Convierte "6-9" (pies-pulgadas) a pulgadas totales (81.0)."""
    if not h:
        return None
    try:
        parts = h.split("-")
        if len(parts) == 2:
            return float(int(parts[0]) * 12 + int(parts[1]))
    except (ValueError, AttributeError):
        pass
    return None


def safe_int(val) -> int | None:
    """Convierte un valor a int; retorna None si es None, vacío o no numérico."""
    if val is None:
        return None
    try:
        s = str(val).strip()
        return int(s) if s else None
    except (ValueError, TypeError):
        return None


def normalize_name(name: str) -> str:
    """Elimina diacríticos y normaliza a minúsculas.
    Ej: 'Nikola Jokić' → 'nikola jokic'  |  'Luka Dončić' → 'luka doncic'
    """
    nfkd = unicodedata.normalize("NFD", name)
    return "".join(c for c in nfkd if unicodedata.category(c) != "Mn").lower()


# ─────────────────────────────────────────────────────────────────────────────
# DB upsert helpers
# ─────────────────────────────────────────────────────────────────────────────

def upsert_player(
    db,
    bdl: dict,
    nba_name_index: dict[str, dict | None],
    current_season: int,
    team_id_by_bdl: dict[int, int],
) -> tuple[object, bool]:
    """
    Inserta o actualiza un jugador.
    Devuelve (player_orm, is_new).
    """
    from app.models.player import Player

    bdl_id = bdl["id"]
    first  = bdl.get("first_name") or ""
    last   = bdl.get("last_name") or ""

    # Buscar nba_id por nombre normalizado (sin diacríticos, sin red)
    full_name_lower = normalize_name(f"{first} {last}".strip())
    candidate = nba_name_index.get(full_name_lower)
    nba_id    = candidate["id"] if candidate else None

    # Si el nba_id ya esta asignado a otro bdl_id, dejarlo en NULL para evitar conflicto
    if nba_id:
        taken = db.query(Player).filter(Player.nba_id == nba_id).first()
        if taken and taken.bdl_id != bdl_id:
            log.debug(
                "  nba_id=%d ya asignado a bdl_id=%d; nba_id=NULL para bdl_id=%d (%s %s)",
                nba_id, taken.bdl_id, bdl_id, first, last,
            )
            nba_id = None

    existing = db.query(Player).filter_by(bdl_id=bdl_id).first()
    now = datetime.now(timezone.utc)

    if existing:
        existing.first_name     = first
        existing.last_name      = last
        existing.position       = bdl.get("position") or None
        existing.jersey_number  = str(bdl.get("jersey_number")).split()[0][:5] if bdl.get("jersey_number") else None
        existing.height_inches  = parse_height_inches(bdl.get("height"))
        existing.weight_pounds  = safe_int(bdl.get("weight"))
        existing.country        = bdl.get("country") or None
        existing.college        = bdl.get("college") or None
        existing.draft_year     = safe_int(bdl.get("draft_year"))
        existing.draft_round    = safe_int(bdl.get("draft_round"))
        existing.draft_pick     = safe_int(bdl.get("draft_number"))
        existing.bdl_fetched_at = now
        # Solo actualizar nba_id si aun no esta verificado
        if not existing.id_verified and nba_id and not existing.nba_id:
            existing.nba_id = nba_id
        return existing, False
    else:
        player = Player(
            bdl_id         = bdl_id,
            nba_id         = nba_id,
            id_verified    = False,
            first_name     = first,
            last_name      = last,
            position       = bdl.get("position") or None,
            jersey_number  = str(bdl.get("jersey_number")).split()[0][:5] if bdl.get("jersey_number") else None,
            height_inches  = parse_height_inches(bdl.get("height")),
            weight_pounds  = safe_int(bdl.get("weight")),
            country        = bdl.get("country") or None,
            college        = bdl.get("college") or None,
            draft_year     = safe_int(bdl.get("draft_year")),
            draft_round    = safe_int(bdl.get("draft_round")),
            draft_pick     = safe_int(bdl.get("draft_number")),
            sport          = "nba",
            bdl_fetched_at = now,
        )
        db.add(player)
        return player, True


def upsert_team_history(
    db,
    player,
    team_id: int,
    current_season: int,
) -> None:
    """
    Crea o actualiza PlayerTeamHistory para el equipo actual del jugador.
    Si ya existe la fila (uq_player_team_season_type), no hace nada.
    """
    from app.models.player_team_history import PlayerTeamHistory

    existing = (
        db.query(PlayerTeamHistory)
        .filter_by(
            player_id   = player.id,
            team_id     = team_id,
            season      = current_season,
            season_type = "regular",
        )
        .first()
    )
    if existing:
        # Actualizar source si era manual y ahora tenemos dato BDL
        if existing.source != "bdl_roster":
            existing.source = "bdl_roster"
        return

    history = PlayerTeamHistory(
        player_id      = player.id,
        team_id        = team_id,
        season         = current_season,
        season_type    = "regular",
        is_primary_team= True,
        source         = "bdl_roster",
        source_detail  = f"bdl player.team.id={player.bdl_id}",
        confirmed      = False,
    )
    db.add(history)


# ─────────────────────────────────────────────────────────────────────────────
# Main
# ─────────────────────────────────────────────────────────────────────────────

def main() -> None:
    from app.config import settings
    from app.database import db_session
    from app.models.team import Team

    current_season = settings.nba_current_season
    log.info("=" * 60)
    log.info("sync_nba_rosters.py -- temporada %d", current_season)
    log.info("=" * 60)

    # 1. Construir indice nba_api (sin red)
    log.info("[1] Cargando nba_api static index...")
    nba_name_index = build_nba_name_index()

    # 2. Construir mapa bdl_team_id -> team.id (desde nuestra BD)
    log.info("[2] Leyendo equipos desde la BD...")
    with db_session() as db:
        teams_in_db = db.query(Team).filter(
            Team.sport == "nba",
            Team.bdl_id.isnot(None),
        ).all()
        team_id_by_bdl: dict[int, int] = {t.bdl_id: t.id for t in teams_in_db}
        log.info("  %d equipos NBA en BD.", len(team_id_by_bdl))

    if not team_id_by_bdl:
        log.error(
            "No hay equipos NBA en la BD. Ejecuta primero: python scripts/seed_nba.py"
        )
        sys.exit(1)

    # 3. Obtener jugadores por equipo (eficiente: 30 req vs ~45 pags historicas)
    log.info("[3] Obteniendo roster actual por equipo (30 equipos)...")
    team_bdl_ids = list(team_id_by_bdl.keys())
    try:
        raw_players = fetch_players_by_teams(team_bdl_ids)
    except httpx.HTTPStatusError as e:
        log.error("BDL HTTP %d: %s", e.response.status_code, e.response.text[:200])
        if e.response.status_code == 429:
            log.error("Rate limit. Espera 60s y reintenta.")
        sys.exit(1)

    # Filtrar solo jugadores de equipos NBA conocidos
    nba_players = [
        p for p in raw_players
        if p.get("team") and p["team"].get("id") in team_id_by_bdl
    ]
    log.info("  %d jugadores con equipo NBA conocido (de %d total).", len(nba_players), len(raw_players))

    if not nba_players:
        log.warning("Sin jugadores NBA. Verifica que los equipos esten en la BD.")
        sys.exit(0)

    # 4. Upsert en BD (commit por jugador para aislar errores de datos)
    log.info("[4] Sincronizando jugadores en BD (temporada %d)...", current_season)
    inserted = 0
    updated  = 0
    skipped  = 0
    errors   = 0
    with_nba_id = 0

    from app.database import SessionLocal
    db = SessionLocal()
    try:
        for bdl in nba_players:
            bdl_team_id = bdl.get("team", {}).get("id")
            team_id = team_id_by_bdl.get(bdl_team_id)

            if not team_id:
                skipped += 1
                continue

            try:
                player, is_new = upsert_player(
                    db, bdl, nba_name_index, current_season, team_id_by_bdl
                )
                db.flush()   # genera player.id si es nuevo
                upsert_team_history(db, player, team_id, current_season)
                db.commit()

                if player.nba_id:
                    with_nba_id += 1
                if is_new:
                    inserted += 1
                else:
                    updated += 1

            except Exception as exc:
                db.rollback()
                errors += 1
                log.warning(
                    "  [SKIP] bdl_id=%s (%s %s): %s",
                    bdl.get("id"), bdl.get("first_name", ""), bdl.get("last_name", ""),
                    exc,
                )
    finally:
        db.close()

    # 5. Resumen
    log.info("=" * 60)
    log.info("RESUMEN:")
    log.info("  Nuevos jugadores insertados : %d", inserted)
    log.info("  Jugadores actualizados      : %d", updated)
    log.info("  Omitidos (equipo no en BD)  : %d", skipped)
    log.info("  Errores de datos (saltados) : %d", errors)
    log.info("  Con nba_id cruzado          : %d / %d", with_nba_id, inserted + updated)
    log.info("  id_verified                 : 0 (se confirma en sync_player_stats)")
    log.info("=" * 60)
    log.info("Siguiente paso: sync_player_stats.py para stats de carrera y verificacion.")


if __name__ == "__main__":
    main()
