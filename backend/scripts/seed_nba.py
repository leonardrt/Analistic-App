#!/usr/bin/env python
"""
seed_nba.py — Bootstrap completo de datos NBA desde BallDontLie.

Qué hace:
  1. Verifica conexión a la DB y crea las tablas si no existen.
  2. Sincroniza los 30 equipos.
  3. Descarga y procesa 4 temporadas históricas (2022-23 → 2025-26)
     en orden cronológico para construir ELOs precisos.
  4. Aplica regresión estacional entre temporadas.
  5. Sincroniza la temporada actual 2026-27.
  6. Muestra el ranking ELO final.

Uso:
  cd backend
  python scripts/seed_nba.py

Requisitos en .env:
  BALLDONTLIE_API_KEY=tu_clave
  DEMO_MODE=false
  DATABASE_URL=postgresql://analistic:analistic@localhost:5432/analistic_db
"""

from __future__ import annotations

import sys
import os
import io
import time
from datetime import datetime, timezone

# Forzar UTF-8 en Windows (cp1252 no soporta emojis ni algunos caracteres)
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# Agregar backend/ al path para importar app.*
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.config import settings
from app.database import Base, db_session, engine
from app.connectors.balldontlie import BallDontLieConnector
from app.ingestion.sync_teams import sync_teams
from app.ingestion.sync_games import sync_games
from app.ingestion.bootstrap import seed_historical_season, apply_season_reversion_all
from app.models.elo import TeamElo
from app.models.team import Team

# ─────────────────────────────────────────────────────────────────────────────
# Configuración del seed
# ─────────────────────────────────────────────────────────────────────────────

BOOTSTRAP_SEASONS = [2022, 2023, 2024, 2025]   # históricas
CURRENT_SEASON    = 2026                         # activa (2026-27)

# Pausa entre temporadas para respetar el rate limit del API (60 req/min)
INTER_SEASON_PAUSE = 2.0  # segundos


# ─────────────────────────────────────────────────────────────────────────────
# Helpers de UI
# ─────────────────────────────────────────────────────────────────────────────

def _hr(char: str = "-", width: int = 55) -> str:
    return char * width

def _ok(msg: str) -> None:
    print(f"  [OK] {msg}")

def _info(msg: str) -> None:
    print(f"  ... {msg}")

def _warn(msg: str) -> None:
    print(f"  [!] {msg}", file=sys.stderr)

def _section(title: str) -> None:
    print(f"\n{_hr()}")
    print(f"  {title}")
    print(_hr())


# ─────────────────────────────────────────────────────────────────────────────
# Validaciones previas
# ─────────────────────────────────────────────────────────────────────────────

def _validate_config() -> None:
    errors = []

    if not settings.balldontlie_api_key:
        errors.append(
            "BALLDONTLIE_API_KEY no está configurada.\n"
            "  Regístrate gratis en: https://www.balldontlie.io/#get-started\n"
            "  Luego agrega la clave al archivo .env"
        )

    if settings.demo_mode:
        errors.append(
            "DEMO_MODE=true — el seed necesita datos reales.\n"
            "  Cambia a DEMO_MODE=false en .env"
        )

    if errors:
        print("\n❌ Configuración incompleta:\n")
        for e in errors:
            print(f"  • {e}\n")
        sys.exit(1)


def _test_db_connection() -> None:
    """Verifica que la base de datos sea accesible."""
    try:
        from sqlalchemy import text
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception as exc:
        print(f"\n❌ No se pudo conectar a la base de datos:\n  {exc}")
        print(
            "\n  Verifica que PostgreSQL esté corriendo:\n"
            "  docker compose up -d db\n"
            "  Y que DATABASE_URL en .env sea correcta."
        )
        sys.exit(1)


def _test_api_key(connector: BallDontLieConnector) -> None:
    """Hace una llamada de prueba al API para validar la clave."""
    import httpx
    try:
        teams = connector.get_teams()
        if len(teams) != 30:
            _warn(f"El API devolvió {len(teams)} equipos (esperado 30). Continuando.")
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 401:
            print("\n❌ API key inválida o expirada (HTTP 401).")
            print("  Verifica BALLDONTLIE_API_KEY en .env")
            sys.exit(1)
        raise


# ─────────────────────────────────────────────────────────────────────────────
# Pasos del seed
# ─────────────────────────────────────────────────────────────────────────────

def step_init_db() -> None:
    _section("Inicializando base de datos")
    Base.metadata.create_all(bind=engine)
    _ok("Tablas verificadas/creadas")


def step_teams(connector: BallDontLieConnector) -> None:
    _section("Equipos NBA")
    with db_session() as db:
        count = sync_teams(db, connector)
    _ok(f"{count} equipos sincronizados")


def step_historical_seasons(connector: BallDontLieConnector) -> None:
    for i, season in enumerate(BOOTSTRAP_SEASONS):
        _section(f"Temporada {season}–{season + 1} (histórica {i + 1}/{len(BOOTSTRAP_SEASONS)})")

        # Descargar todos los partidos de la temporada usando consultas mensuales
        # (evita el cap de 300-500 registros del free tier en consultas de temporada completa)
        print(f"  Descargando partidos (mensual)...", end="", flush=True)
        all_games = connector.get_games_full_season(season=season)
        final_games = [g for g in all_games if g.status == "final"]
        scheduled   = [g for g in all_games if g.status != "final"]
        print(f" {len(all_games)} total")
        _info(f"{len(final_games)} finalizados | {len(scheduled)} no finalizados (ignorados)")

        if not final_games:
            _warn("Sin partidos finalizados para esta temporada. Saltando.")
            continue

        # Procesar en orden cronológico
        t0 = time.monotonic()
        with db_session() as db:
            stats = seed_historical_season(db, season, final_games)
        elapsed = time.monotonic() - t0

        _ok(
            f"{stats['inserted']} juegos insertados · "
            f"{stats['elo_updates']} ELO updates · "
            f"{elapsed:.1f}s"
        )
        if stats["skipped"]:
            _warn(f"{stats['skipped']} juegos saltados (equipos no en DB)")

        # Regresión estacional → siguiente temporada
        if i < len(BOOTSTRAP_SEASONS) - 1:
            next_season = BOOTSTRAP_SEASONS[i + 1]
            with db_session() as db:
                n = apply_season_reversion_all(db, season, next_season)
            _ok(f"Regresión estacional: {n} equipos → temporada {next_season}–{next_season + 1}")
            time.sleep(INTER_SEASON_PAUSE)

    # Regresión de 2025 → 2026 (actual)
    _section("Preparando temporada actual 2026–27")
    with db_session() as db:
        n = apply_season_reversion_all(db, 2025, CURRENT_SEASON)
    _ok(f"Regresión estacional: {n} equipos con ELO inicial para 2026–27")


def step_current_season(connector: BallDontLieConnector) -> None:
    _section(f"Temporada {CURRENT_SEASON}–{CURRENT_SEASON + 1} (actual)")
    with db_session() as db:
        stats = sync_games(db, connector, season=CURRENT_SEASON)
    _ok(
        f"{stats['inserted']} nuevos · "
        f"{stats['updated']} actualizados · "
        f"{stats['elo_updates']} ELO updates"
    )


def step_print_rankings() -> None:
    _section(f"Ranking ELO -- Temporada {CURRENT_SEASON}-{CURRENT_SEASON + 1}")

    # Convertir a tuplas dentro de la sesion para evitar DetachedInstanceError
    with db_session() as db:
        rows = (
            db.query(TeamElo, Team)
            .join(Team, Team.id == TeamElo.team_id)
            .filter(TeamElo.season == CURRENT_SEASON)
            .order_by(TeamElo.elo.desc())
            .all()
        )
        # Cargar todos los valores mientras la sesion esta abierta
        data = [
            (team.abbreviation, elo_rec.elo, elo_rec.games_played)
            for elo_rec, team in rows
        ]

    if not data:
        _warn("Sin registros ELO para la temporada actual.")
        return

    max_elo = data[0][1]
    min_elo = data[-1][1]
    spread  = max(max_elo - min_elo, 1)

    print(f"\n  {'#':>2}  {'ABB':<5} {'ELO':>7}  {'GP':>4}  Bar")
    print(f"  {'-'*48}")
    for rank, (abbr, elo, gp) in enumerate(data, 1):
        bar_len = int(30 * (elo - min_elo) / spread)
        bar     = "|" * bar_len
        marker  = " <- LEADER" if rank == 1 else ""
        print(f"  {rank:>2}. {abbr:<5} {elo:>7.1f}  {gp:>4}  {bar}{marker}")

    elos = [d[1] for d in data]
    mean = sum(elos) / len(elos)
    print(f"\n  Media: {mean:.1f} | Min: {min_elo:.1f} | Max: {max_elo:.1f}")


# ─────────────────────────────────────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────────────────────────────────────

def main() -> None:
    print(_hr("="))
    print("  Analistic-App -- Seed NBA")
    print(f"  {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}")
    print(_hr("="))

    _validate_config()

    connector = BallDontLieConnector(
        api_key=settings.balldontlie_api_key,
        is_demo=False,
    )

    # Test conexiones antes de empezar
    print("\nVerificando conexiones...")
    _test_db_connection()
    _ok("Base de datos accesible")
    _test_api_key(connector)
    _ok("API key válida")

    # Ejecutar pasos
    step_init_db()
    step_teams(connector)
    step_historical_seasons(connector)
    step_current_season(connector)
    step_print_rankings()

    print(f"\n{_hr('=')}")
    print("  SEED COMPLETADO")
    print(f"  Inicia el servidor con: uvicorn app.main:app --reload")
    print(_hr("="))


if __name__ == "__main__":
    main()
