#!/usr/bin/env python
"""
resync_nba.py — Completa el histórico NBA y reconstruye ELO desde cero.

Fases:
  1. DATOS — Descarga juegos faltantes de cada temporada histórica usando
     consultas mensuales (supera el cap de 300-500 del free tier de BallDontLie).
     Upsert seguro: no duplica ni modifica partidos ya existentes.

  2. ELO — Borra todos los registros TeamElo y los reconstruye en orden
     cronológico a partir de los juegos finalizados en DB.
     - Primera temporada (2022): todos los equipos comienzan en ELO 1500.
     - Siguientes temporadas: ELO inicial = regresión del final de la anterior.
     - Preserva los 9 pronósticos (sus snapshots de ELO son inmutables).

  3. RESUMEN — Conteos antes/después y verificación de consistencia.

Idempotente: se puede correr N veces con el mismo resultado.

Uso:
  cd backend
  python scripts/resync_nba.py

Requisitos .env:
  BALLDONTLIE_API_KEY=...
  DEMO_MODE=false
  DATABASE_URL=postgresql://analistic:analistic@localhost:5432/analistic_db
"""

from __future__ import annotations

import sys
import os
import time
from datetime import datetime, timezone

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import settings
from app.database import db_session, engine
from app.connectors.balldontlie import BallDontLieConnector
from app.engine import elo as elo_engine
from app.ingestion.sync_games import sync_games, get_or_create_elo
from app.ingestion.bootstrap import seed_historical_season
from app.models.elo import TeamElo
from app.models.game import Game

HISTORICAL_SEASONS = [2022, 2023, 2024, 2025]
CURRENT_SEASON = 2026
INTER_SEASON_PAUSE = 1.5  # s entre temporadas al descargar


# ─────────────────────────────────────────────────────────────────────────────
# UI helpers
# ─────────────────────────────────────────────────────────────────────────────

def _hr(char: str = "-", n: int = 55) -> str:
    return char * n

def _section(title: str) -> None:
    print(f"\n{_hr('=')}")
    print(f"  {title}")
    print(_hr("="))

def _ok(msg: str)   -> None: print(f"  [OK] {msg}")
def _info(msg: str) -> None: print(f"  ...  {msg}")
def _warn(msg: str) -> None: print(f"  [!]  {msg}", file=sys.stderr)


# ─────────────────────────────────────────────────────────────────────────────
# Conteos de DB
# ─────────────────────────────────────────────────────────────────────────────

def _db_counts() -> dict:
    with engine.connect() as conn:
        total  = conn.execute(text("SELECT COUNT(*) FROM games WHERE sport='nba'")).fetchone()[0]
        final  = conn.execute(text("SELECT COUNT(*) FROM games WHERE sport='nba' AND status='final'")).fetchone()[0]
        elo    = conn.execute(text("SELECT COUNT(*) FROM team_elo")).fetchone()[0]
        preds  = conn.execute(text("SELECT COUNT(*) FROM predictions")).fetchone()[0]
        by_s   = conn.execute(text(
            "SELECT season, COUNT(*) as cnt, "
            "SUM(CASE WHEN status='final' THEN 1 ELSE 0 END) as final "
            "FROM games WHERE sport='nba' GROUP BY season ORDER BY season"
        )).fetchall()
    return {"total": total, "final": final, "elo": elo, "preds": preds, "by_season": by_s}


def _print_counts(label: str, counts: dict) -> None:
    print(f"\n  {label}")
    print(f"  {'Temporada':>10}  {'Total':>7}  {'Final':>7}")
    print(f"  {_hr(n=30)}")
    for row in counts["by_season"]:
        print(f"  {row.season:>10}  {row.cnt:>7}  {row.final:>7}")
    print(f"  {_hr(n=30)}")
    print(f"  {'TOTAL':>10}  {counts['total']:>7}  {counts['final']:>7}")
    print(f"  ELO registros: {counts['elo']} | Predicciones: {counts['preds']}")


# ─────────────────────────────────────────────────────────────────────────────
# Fase 1: Descarga de datos faltantes
# ─────────────────────────────────────────────────────────────────────────────

def phase1_download(connector: BallDontLieConnector) -> None:
    _section("FASE 1 — Descarga de juegos faltantes (consultas mensuales)")

    for i, season in enumerate(HISTORICAL_SEASONS):
        print(f"\n  Temporada {season}-{season+1}  ({i+1}/{len(HISTORICAL_SEASONS)})")

        _info("Descargando...")
        t0 = time.monotonic()
        all_games   = connector.get_games_full_season(season=season)
        final_games = [g for g in all_games if g.status == "final"]
        elapsed     = time.monotonic() - t0

        _ok(f"{len(all_games)} descargados | {len(final_games)} finales | {elapsed:.1f}s")

        if not final_games:
            _warn("Sin partidos finalizados. Saltando.")
            time.sleep(INTER_SEASON_PAUSE)
            continue

        t1 = time.monotonic()
        with db_session() as db:
            # seed_historical_season hace upsert seguro.
            # Para juegos ya-finales existentes NO toca ELO (evita doble conteo).
            # La fase 2 reconstruye ELO completo desde cero.
            stats = seed_historical_season(db, season, final_games)
        elapsed_seed = time.monotonic() - t1

        _ok(
            f"insertados={stats['inserted']}  skipped={stats['skipped']}  "
            f"(ELO se recalcula en Fase 2)  {elapsed_seed:.1f}s"
        )
        time.sleep(INTER_SEASON_PAUSE)

    # Temporada actual: sync normal (juegos programados + resultados recientes)
    _section(f"Temporada {CURRENT_SEASON}-{CURRENT_SEASON+1} (actual)")
    with db_session() as db:
        # Solo insertamos juegos faltantes; ELO se manejará en fase 2
        bdl_games = connector.get_games(season=CURRENT_SEASON)
        from app.models.team import Team
        inserted = 0
        for bdl_game in bdl_games:
            home = db.query(Team).filter_by(bdl_id=bdl_game.home_team_bdl_id).first()
            away = db.query(Team).filter_by(bdl_id=bdl_game.away_team_bdl_id).first()
            if not home or not away:
                continue
            existing = db.query(Game).filter_by(bdl_id=bdl_game.bdl_id).first()
            if existing:
                # Actualizar status/scores si cambio
                existing.status       = bdl_game.status
                existing.home_score   = bdl_game.home_score
                existing.away_score   = bdl_game.away_score
                existing.scheduled_at = bdl_game.scheduled_at
            else:
                from app.ingestion.sync_games import _create_game
                game = _create_game(bdl_game, home.id, away.id)
                db.add(game)
                inserted += 1
        db.flush()
    _ok(f"{inserted} nuevos juegos 2026 insertados")


# ─────────────────────────────────────────────────────────────────────────────
# Fase 2: Reconstrucción completa de ELO desde DB
# ─────────────────────────────────────────────────────────────────────────────

def phase2_rebuild_elo(all_seasons: list[int]) -> None:
    _section("FASE 2 — Reconstruccion de ELO desde DB (orden cronologico)")

    with db_session() as db:
        # Borrar todos los registros de ELO
        deleted = db.query(TeamElo).delete()
        db.flush()
        _ok(f"{deleted} registros TeamElo borrados")

        total_elo_updates = 0

        for i, season in enumerate(all_seasons):
            print(f"\n  Temporada {season}-{season+1}")

            # Si hay temporada anterior, crear ELOs iniciales por regresion
            if i > 0:
                prev = all_seasons[i - 1]
                prev_elos = db.query(TeamElo).filter_by(season=prev).all()
                count_init = 0
                for rec in prev_elos:
                    new_elo = elo_engine.apply_season_reversion(rec.elo)
                    db.add(TeamElo(
                        team_id=rec.team_id,
                        season=season,
                        elo=new_elo,
                        games_played=0,
                    ))
                    count_init += 1
                db.flush()
                _info(f"ELO inicial por regresion: {count_init} equipos desde temporada {prev}")

            # Procesar todos los juegos finales de la temporada en orden cronologico
            final_games = (
                db.query(Game)
                .filter(
                    Game.season == season,
                    Game.status == "final",
                    Game.sport == "nba",
                    Game.home_score.isnot(None),
                    Game.away_score.isnot(None),
                )
                .order_by(Game.scheduled_at)
                .all()
            )

            updates = 0
            for game in final_games:
                home_rec = get_or_create_elo(db, game.home_team_id, season)
                away_rec = get_or_create_elo(db, game.away_team_id, season)

                is_playoffs = game.season_type == "playoffs"
                home_won    = game.home_score > game.away_score

                new_h, new_a = elo_engine.update(
                    home_rec.elo, away_rec.elo,
                    home_won=home_won,
                    is_playoffs=is_playoffs,
                )
                home_rec.elo = new_h
                home_rec.games_played += 1
                home_rec.last_game_id = game.id

                away_rec.elo = new_a
                away_rec.games_played += 1
                away_rec.last_game_id = game.id

                updates += 1

            db.flush()
            total_elo_updates += updates
            _ok(f"{len(final_games)} juegos finales procesados | {updates} ELO updates")

        _ok(f"Total ELO updates: {total_elo_updates}")

    # Verificacion: media de ELO debe ser ~1500 en todas las temporadas
    _section("Verificacion de ELO")
    with engine.connect() as conn:
        rows = conn.execute(text(
            "SELECT season, COUNT(*) as teams, "
            "ROUND(AVG(elo)::numeric,1) as avg_elo, "
            "ROUND(MIN(elo)::numeric,1) as min_elo, "
            "ROUND(MAX(elo)::numeric,1) as max_elo, "
            "SUM(games_played) as gp "
            "FROM team_elo GROUP BY season ORDER BY season"
        )).fetchall()
        print(f"\n  {'Season':>8}  {'Teams':>6}  {'Avg':>8}  {'Min':>8}  {'Max':>8}  {'GP':>6}")
        print(f"  {_hr(n=50)}")
        for r in rows:
            ok_marker = "" if abs(r.avg_elo - 1500) < 1 else " <-- ADVERTENCIA"
            print(f"  {r.season:>8}  {r.teams:>6}  {r.avg_elo:>8}  {r.min_elo:>8}  {r.max_elo:>8}  {r.gp:>6}{ok_marker}")


# ─────────────────────────────────────────────────────────────────────────────
# Validacion de configuracion
# ─────────────────────────────────────────────────────────────────────────────

def _validate() -> None:
    if not settings.balldontlie_api_key:
        print("\nERROR: BALLDONTLIE_API_KEY no configurada en .env")
        sys.exit(1)
    if settings.demo_mode:
        print("\nERROR: DEMO_MODE=true — el resync necesita datos reales.")
        sys.exit(1)
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        # Verificar que migraciones esten aplicadas
        with engine.connect() as conn:
            ver = conn.execute(text("SELECT version_num FROM alembic_version")).fetchone()[0]
            if ver != "003":
                print(f"\nERROR: DB en migracion {ver}, se requiere 003.")
                print("  Ejecuta: alembic upgrade head")
                sys.exit(1)
    except Exception as e:
        print(f"\nERROR DB: {e}")
        sys.exit(1)


# ─────────────────────────────────────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────────────────────────────────────

def main() -> None:
    print(_hr("="))
    print("  Analistic-App -- Resync NBA + Reconstruccion ELO")
    print(f"  {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}")
    print(_hr("="))

    _validate()

    connector = BallDontLieConnector(
        api_key=settings.balldontlie_api_key,
        is_demo=False,
    )

    before = _db_counts()
    _print_counts("ESTADO ANTES:", before)

    # Fase 1: descargar datos faltantes
    phase1_download(connector)

    # Fase 2: reconstruir ELO desde cero con todos los juegos disponibles
    all_seasons = HISTORICAL_SEASONS + [CURRENT_SEASON]
    phase2_rebuild_elo(all_seasons)

    after = _db_counts()
    _print_counts("ESTADO DESPUES:", after)

    _section("RESUMEN")
    print(f"  Juegos totales:  {before['total']:>6}  ->  {after['total']:>6}  (+{after['total'] - before['total']})")
    print(f"  Juegos finales:  {before['final']:>6}  ->  {after['final']:>6}  (+{after['final'] - before['final']})")
    print(f"  ELO registros:   {before['elo']:>6}  ->  {after['elo']:>6}")
    print(f"  Predicciones:    {before['preds']:>6}  ->  {after['preds']:>6}  (preservadas)")

    # Verificar predicciones intactas
    with engine.connect() as conn:
        preds = conn.execute(text(
            "SELECT p.id, g.scheduled_at::date, p.home_win_prob, p.brier_score "
            "FROM predictions p JOIN games g ON g.id=p.game_id ORDER BY p.id"
        )).fetchall()
    print(f"\n  Predicciones preservadas ({len(preds)}):")
    for p in preds:
        brier = f"{p.brier_score:.4f}" if p.brier_score is not None else "None"
        print(f"    id={p.id}  game={p.scheduled_at}  p_home={p.home_win_prob:.4f}  brier={brier}")

    print(f"\n{_hr('=')}")
    print("  LISTO. Inicia el servidor con: uvicorn app.main:app --reload")
    print(_hr("="))


if __name__ == "__main__":
    main()
