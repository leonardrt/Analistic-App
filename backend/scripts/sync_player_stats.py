#!/usr/bin/env python
"""
sync_player_stats.py -- Sincroniza stats de carrera NBA desde nba_api.

Que hace:
  1. Lee todos los jugadores con nba_id NOT NULL desde la BD.
  2. Llama PlayerCareerStats por jugador (nba_api stats.nba.com).
  3. Filtra solo la temporada activa (ej. "2026-27").
  4. Upsert en player_season_stats (una fila por jugador × equipo × temporada).
  5. Verifica el cruce bdl↔nba comparando el equipo de nba_api contra
     PlayerTeamHistory; si coincide → Player.id_verified = True.
  6. Registra fallas en un log sin abortar el batch completo.

Restricciones tecnicas:
  - nba_api es un wrapper no oficial de stats.nba.com.
  - IPs de cloud (AWS, GCP, Azure) pueden ser bloqueadas.
  - Sin documentacion de rate limit; usamos 2s entre llamadas + retry con backoff.
  - Si falla en produccion: documentar el limite y NO expandir la integracion.
  - NO usar proxies, rotacion de IPs ni tecnicas de evasion.

Uso:
  cd backend
  python scripts/sync_player_stats.py [--season 2026] [--limit 50] [--dry-run]

  --season  Temporada a sincronizar (default: nba_current_season del .env).
  --limit   Max jugadores a procesar en esta corrida (0 = todos).
  --dry-run Solo imprime sin escribir en BD.
"""

from __future__ import annotations

import argparse
import io
import logging
import os
import sys
import time
from datetime import datetime, timezone

if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Cargar .env
_env_path = os.path.join(os.path.dirname(__file__), "..", ".env")
if os.path.exists(_env_path):
    with open(_env_path) as _f:
        for _line in _f:
            _line = _line.strip()
            if _line and not _line.startswith("#") and "=" in _line:
                _k, _, _v = _line.partition("=")
                os.environ.setdefault(_k.strip(), _v.strip())

logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(message)s")
log = logging.getLogger(__name__)

# Pausa entre jugadores (evitar bloqueo de stats.nba.com)
NBA_API_SLEEP   = 2.0
NBA_API_TIMEOUT = 30
MAX_RETRIES     = 3

# Algunas abreviaturas de nba_api difieren de las nuestras; mapa de normalizacion
NBA_API_ABBR_MAP = {
    "NOP": "NOP",   # New Orleans Pelicans (a veces "NOH" en datos viejos)
    "BKN": "BKN",   # Brooklyn Nets (a veces "NJN")
    "CHA": "CHA",   # Charlotte Hornets (a veces "CHH" o "CHO")
    "OKC": "OKC",   # Oklahoma City Thunder (a veces "SEA" en datos viejos)
}


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def season_id_string(season: int) -> str:
    """Convierte int (2026) al formato nba_api "2026-27"."""
    suffix = str(season + 1)[2:]
    return f"{season}-{suffix}"


def normalize_abbr(abbr: str) -> str:
    """Normaliza abreviatura de nba_api al formato de nuestra BD."""
    return NBA_API_ABBR_MAP.get(abbr, abbr)


def safe_float(val, gp: int) -> float | None:
    """Convierte total a promedio; None si no disponible."""
    try:
        total = float(val)
        return round(total / max(gp, 1), 2)
    except (TypeError, ValueError):
        return None


def safe_pct(val) -> float | None:
    try:
        return round(float(val), 4) if val is not None else None
    except (TypeError, ValueError):
        return None


def fetch_career_stats(nba_id: int) -> list[dict] | None:
    """
    Llama nba_api.PlayerCareerStats con retry y backoff exponencial.
    Retorna lista de filas de SeasonTotalsRegularSeason, o None si falla.
    """
    try:
        from nba_api.stats.endpoints import PlayerCareerStats
    except ImportError:
        log.error("nba_api no instalado. Instala con: pip install nba_api")
        sys.exit(1)

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            time.sleep(NBA_API_SLEEP)
            career = PlayerCareerStats(
                player_id=nba_id,
                timeout=NBA_API_TIMEOUT,
            )
            df = career.get_data_frames()[0]  # SeasonTotalsRegularSeason
            if df.empty:
                return []
            return df.to_dict("records")

        except Exception as exc:
            wait = 5 * (2 ** (attempt - 1))  # 5, 10, 20
            if attempt < MAX_RETRIES:
                log.warning(
                    "  [attempt %d/%d] nba_api error para nba_id=%d: %s. Reintentando en %ds...",
                    attempt, MAX_RETRIES, nba_id, type(exc).__name__, wait,
                )
                time.sleep(wait)
            else:
                log.warning(
                    "  [FALLO] nba_api nba_id=%d despues de %d intentos: %s",
                    nba_id, MAX_RETRIES, exc,
                )
                return None
    return None


def process_player(
    db,
    player,
    season: int,
    team_abbr_to_id: dict[str, int],
    dry_run: bool,
) -> dict:
    """
    Procesa un jugador: obtiene stats, hace upsert, verifica cruce.
    Retorna dict con resultado: 'ok' | 'skipped' | 'failed' | 'no_season'.
    """
    from app.models.player import Player
    from app.models.player_season_stats import PlayerSeasonStats
    from app.models.player_team_history import PlayerTeamHistory

    target_season_id = season_id_string(season)

    rows = fetch_career_stats(player.nba_id)
    if rows is None:
        return {"status": "failed", "nba_id": player.nba_id}

    # Filtrar solo la temporada activa (excluir filas "TOT" = multi-equipo total)
    season_rows = [
        r for r in rows
        if str(r.get("SEASON_ID", "")) == target_season_id
        and str(r.get("TEAM_ABBREVIATION", "")) != "TOT"
    ]

    if not season_rows:
        return {"status": "no_season", "player_id": player.id}

    if dry_run:
        for r in season_rows:
            log.info(
                "    [dry-run] %s %s | season=%s team=%s gp=%s pts=%s",
                player.first_name, player.last_name,
                r.get("SEASON_ID"), r.get("TEAM_ABBREVIATION"),
                r.get("GP"), r.get("PTS"),
            )
        return {"status": "ok_dry", "rows": len(season_rows)}

    now = datetime.now(timezone.utc)
    upserted = 0
    team_abbrs_matched: list[str] = []

    for r in season_rows:
        raw_abbr  = str(r.get("TEAM_ABBREVIATION", ""))
        abbr      = normalize_abbr(raw_abbr)
        team_id   = team_abbr_to_id.get(abbr)

        if not team_id:
            log.debug(
                "  Equipo '%s' no encontrado en BD para player %d", abbr, player.id
            )
            continue

        gp = int(r.get("GP", 0))

        existing = (
            db.query(PlayerSeasonStats)
            .filter_by(
                player_id   = player.id,
                team_id     = team_id,
                season      = season,
                season_type = "regular",
            )
            .first()
        )

        stats_data = dict(
            games_played  = gp,
            games_started = int(r.get("GS", 0)) if r.get("GS") is not None else None,
            min_per_game  = safe_float(r.get("MIN"), gp),
            pts_per_game  = safe_float(r.get("PTS"), gp),
            ast_per_game  = safe_float(r.get("AST"), gp),
            reb_per_game  = safe_float(r.get("REB"), gp),
            stl_per_game  = safe_float(r.get("STL"), gp),
            blk_per_game  = safe_float(r.get("BLK"), gp),
            tov_per_game  = safe_float(r.get("TOV"), gp),
            fg_pct        = safe_pct(r.get("FG_PCT")),
            fg3_pct       = safe_pct(r.get("FG3_PCT")),
            ft_pct        = safe_pct(r.get("FT_PCT")),
            source        = "nba_api",
            fetched_at    = now,
        )

        if existing:
            for k, v in stats_data.items():
                setattr(existing, k, v)
        else:
            db.add(PlayerSeasonStats(
                player_id   = player.id,
                team_id     = team_id,
                season      = season,
                season_type = "regular",
                **stats_data,
            ))

        upserted += 1
        team_abbrs_matched.append(abbr)

    # Actualizar nba_fetched_at en el modelo Player
    player.nba_fetched_at = now

    # Verificar cruce bdl↔nba:
    # Buscar el equipo BDL del jugador en la temporada activa
    bdl_history = (
        db.query(PlayerTeamHistory)
        .filter_by(player_id=player.id, season=season, season_type="regular")
        .first()
    )
    if bdl_history and not player.id_verified:
        # Obtener abreviatura del equipo en BDL history
        from app.models.team import Team as TeamModel
        bdl_team = db.get(TeamModel, bdl_history.team_id)
        if bdl_team and bdl_team.abbreviation in team_abbrs_matched:
            player.id_verified = True
            log.info(
                "  id_verified=True: %s %s (bdl=%d nba=%d equipo=%s)",
                player.first_name, player.last_name,
                player.bdl_id, player.nba_id, bdl_team.abbreviation,
            )

    db.flush()
    return {"status": "ok", "rows": upserted}


# ─────────────────────────────────────────────────────────────────────────────
# Main
# ─────────────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="Sync player stats from nba_api")
    parser.add_argument("--season", type=int, default=0,
                        help="Temporada a sincronizar (default: nba_current_season)")
    parser.add_argument("--limit", type=int, default=0,
                        help="Max jugadores a procesar (0 = todos)")
    parser.add_argument("--dry-run", action="store_true",
                        help="Solo imprime, no escribe en BD")
    args = parser.parse_args()

    from app.config import settings
    from app.database import db_session, SessionLocal
    from app.models.player import Player
    from app.models.team import Team

    season = args.season or settings.nba_current_season
    season_str = season_id_string(season)

    log.info("=" * 60)
    log.info("sync_player_stats.py -- temporada %s%s", season_str,
             " [DRY-RUN]" if args.dry_run else "")
    log.info("=" * 60)

    # 1. Cargar mapa abreviatura → team.id
    with db_session() as db:
        teams = db.query(Team).filter(Team.sport == "nba").all()
        team_abbr_to_id: dict[str, int] = {t.abbreviation: t.id for t in teams}
        log.info("[1] %d equipos NBA cargados.", len(team_abbr_to_id))

    # 2. Cargar jugadores con nba_id
    db = SessionLocal()
    try:
        query = db.query(Player).filter(
            Player.nba_id.isnot(None),
            Player.sport == "nba",
        ).order_by(Player.last_name)

        if args.limit:
            query = query.limit(args.limit)

        players = query.all()
        log.info("[2] %d jugadores con nba_id a procesar.", len(players))

        if not players:
            log.warning("  Sin jugadores con nba_id. Ejecuta sync_nba_rosters primero.")
            return

        # 3. Procesar cada jugador
        counts = {"ok": 0, "ok_dry": 0, "no_season": 0, "failed": 0, "skipped": 0}
        failures: list[int] = []

        for i, player in enumerate(players):
            log.info(
                "[%d/%d] %s %s (bdl=%d nba=%d)...",
                i + 1, len(players),
                player.first_name, player.last_name,
                player.bdl_id, player.nba_id,
            )

            result = process_player(
                db, player, season, team_abbr_to_id, args.dry_run
            )
            status = result["status"]
            counts[status] = counts.get(status, 0) + 1

            if status == "failed":
                failures.append(player.nba_id)
            elif status == "no_season":
                log.debug(
                    "  Sin stats para %s en %s", player.last_name, season_str
                )

            if not args.dry_run:
                db.commit()

    finally:
        db.close()

    # 4. Resumen
    log.info("=" * 60)
    log.info("RESUMEN temporada %s:", season_str)
    log.info("  Exitosos (stats guardados)  : %d", counts.get("ok", 0) + counts.get("ok_dry", 0))
    log.info("  Sin stats en temporada      : %d", counts.get("no_season", 0))
    log.info("  Fallidos (nba_api error)    : %d", counts.get("failed", 0))
    if failures:
        log.info("  nba_ids fallidos: %s", failures[:10])
        if len(failures) > 10:
            log.info("  ... y %d mas", len(failures) - 10)
    log.info("=" * 60)
    log.info("Siguiente: verificar id_verified en BD y revisar jugadores fallidos.")
    log.info("  python scripts/check_verification.py  (aun no creado)")


if __name__ == "__main__":
    main()
