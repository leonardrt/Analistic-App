#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
probe_players.py -- Verificacion manual del sistema de jugadores NBA.

Fase A: scope reducido.
  1. Busca el roster de Cleveland Cavaliers (CLE) en BallDontLie.
  2. Para los 2 primeros jugadores del roster intenta obtener stats de nba_api.
  3. Imprime una tabla con: bdl_id | nba_id candidato | nombre | stats | equipo coincide.
  4. NO escribe nada en la base de datos.

Uso:
  cd backend
  python scripts/probe_players.py

Verificacion manual sugerida:
  Contrastar los stats con https://www.basketball-reference.com/players/
  Si los datos coinciden -> continuar a Fase 2b (migration 004).
"""

from __future__ import annotations

import io
import os
import sys
import time

# Forzar stdout UTF-8 en Windows (evita UnicodeEncodeError con caracteres especiales)
if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

import httpx

# ─────────────────────────────────────────────────────────────────────────────
# Configuración
# ─────────────────────────────────────────────────────────────────────────────

# Cargar .env manualmente (sin importar el módulo de app)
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
REQUEST_TIMEOUT = 20.0
NBA_API_SLEEP = 2.0        # segundos entre llamadas a nba_api (evitar bloqueo)
NBA_API_TIMEOUT = 30       # timeout para nba_api (bloqueos frecuentes en cloud)


# ─────────────────────────────────────────────────────────────────────────────
# BallDontLie helpers
# ─────────────────────────────────────────────────────────────────────────────

def bdl_get(path: str, params: dict | None = None) -> dict:
    """GET a BallDontLie endpoint. Raises on HTTP error."""
    if not BDL_API_KEY:
        print("[ERROR] BALLDONTLIE_API_KEY no configurada. Revisa tu .env")
        sys.exit(1)
    headers = {"Authorization": BDL_API_KEY}
    url = f"{BDL_BASE}{path}"
    r = httpx.get(url, params=params, headers=headers, timeout=REQUEST_TIMEOUT)
    r.raise_for_status()
    return r.json()


def find_team_bdl_id(city: str = "Cleveland", name: str = "Cavaliers") -> tuple[int, str] | tuple[None, None]:
    """
    Busca un equipo en BDL filtrando por ciudad o nombre en la lista completa.
    BDL /teams devuelve todos los equipos; el parametro 'search' no es fiable
    para filtrar por ciudad -- hay que iterar la respuesta.
    Retorna (bdl_id, abbreviation) o (None, None) si no se encuentra.
    """
    # BDL devuelve todos los equipos en una sola pagina (30 equipos)
    data = bdl_get("/teams", {"per_page": 100})
    teams = data.get("data", [])

    city_lower = city.lower()
    name_lower = name.lower()

    for t in teams:
        if city_lower in t.get("city", "").lower() or name_lower in t.get("name", "").lower():
            return int(t["id"]), t["abbreviation"]

    # Fallback: mostrar todos para diagnóstico
    print(f"  [WARN] No se encontro equipo con ciudad='{city}' o nombre='{name}'.")
    print("  Equipos disponibles en BDL:")
    for t in teams[:10]:
        print(f"    id={t['id']} | {t.get('full_name','?')} | abbr={t.get('abbreviation','?')}")
    return None, None


def get_roster_bdl(team_bdl_id: int, per_page: int = 10) -> list[dict]:
    """
    Obtiene jugadores de un equipo desde BallDontLie.
    Nota: /v1/players no tiene filtro de temporada activa; devuelve jugadores
    asociados al equipo en la base de datos de BDL.
    """
    data = bdl_get("/players", {
        "team_ids[]": team_bdl_id,
        "per_page": per_page,
    })
    return data.get("data", [])


# ─────────────────────────────────────────────────────────────────────────────
# nba_api helpers
# ─────────────────────────────────────────────────────────────────────────────

def find_nba_player_candidate(first_name: str, last_name: str) -> dict | None:
    """
    Busca jugador en nba_api static data (sin llamada de red).
    Retorna None si no hay exactamente una coincidencia o si hay ambiguedad.
    """
    try:
        from nba_api.stats.static import players as nba_players_static
    except ImportError:
        print("[WARN] nba_api no instalado. Instala con: pip install nba_api")
        return None

    full_name = f"{first_name} {last_name}".strip().lower()
    matches = [
        p for p in nba_players_static.get_players()
        if p["full_name"].lower() == full_name
    ]
    if len(matches) == 1:
        return matches[0]  # {"id": ..., "full_name": ..., "is_active": ...}
    if len(matches) > 1:
        print(f"  [AMBIGUO] Multiples resultados para '{full_name}' -- nba_id=NULL")
        return None
    return None


def get_career_stats_nba(nba_id: int) -> dict | None:
    """
    Obtiene la ultima temporada de stats de carrera desde nba_api.
    Retorna None si falla (timeout, bloqueo, etc.).
    """
    try:
        from nba_api.stats.endpoints import PlayerCareerStats
    except ImportError:
        return None

    try:
        time.sleep(NBA_API_SLEEP)
        career = PlayerCareerStats(
            player_id=nba_id,
            timeout=NBA_API_TIMEOUT,
        )
        df = career.get_data_frames()[0]  # RegularSeasonTotals
        if df.empty:
            return None
        # Ultima fila = temporada mas reciente
        last = df.iloc[-1]
        gp = int(last.get("GP", 0))
        return {
            "season_id":  str(last.get("SEASON_ID", "?")),
            "team_abbr":  str(last.get("TEAM_ABBREVIATION", "?")),
            "gp":         gp,
            "pts":        round(float(last.get("PTS", 0)) / max(gp, 1), 1),
            "ast":        round(float(last.get("AST", 0)) / max(gp, 1), 1),
            "reb":        round(float(last.get("REB", 0)) / max(gp, 1), 1),
        }
    except Exception as exc:
        print(f"  [nba_api ERROR] {type(exc).__name__}: {exc}")
        return None


# ─────────────────────────────────────────────────────────────────────────────
# Main
# ─────────────────────────────────────────────────────────────────────────────

def main() -> None:
    print("=" * 70)
    print("probe_players.py -- Verificacion manual roster CLE (READ-ONLY)")
    print("=" * 70)

    # 1. Encontrar CLE en BDL
    print("\n[1] Buscando Cleveland Cavaliers en BallDontLie...")
    try:
        team_id, team_abbr = find_team_bdl_id("Cleveland", "Cavaliers")
    except httpx.HTTPStatusError as e:
        print(f"[ERROR] BallDontLie HTTP {e.response.status_code}: {e.response.text}")
        sys.exit(1)
    except Exception as e:
        print(f"[ERROR] {e}")
        sys.exit(1)

    if team_id is None:
        print("[ERROR] No se encontro el equipo. Verifica tu API key.")
        sys.exit(1)

    print(f"  Equipo encontrado: Cleveland Cavaliers (bdl_id={team_id}, abbr={team_abbr})")

    # 2. Obtener roster
    print(f"\n[2] Obteniendo roster (bdl_team_id={team_id})...")
    try:
        time.sleep(13)   # 5 req/min free tier = min 12s entre requests
        players = get_roster_bdl(team_id, per_page=10)
    except httpx.HTTPStatusError as e:
        print(f"[ERROR] BallDontLie HTTP {e.response.status_code}")
        if e.response.status_code == 429:
            print("  Rate limit alcanzado. Espera 60 segundos y reintenta.")
        sys.exit(1)
    except Exception as e:
        print(f"[ERROR] {e}")
        sys.exit(1)

    if not players:
        print("[WARN] BallDontLie no devolvio jugadores para este equipo.")
        print("  Posibles causas: fuera de temporada, endpoint vacio, API key sin acceso.")
        sys.exit(0)

    print(f"  {len(players)} jugadores encontrados en BDL para CLE.")

    # 3. Intentar cruce nba_api para los 2 primeros jugadores
    print("\n[3] Cruzando con nba_api (solo 2 jugadores, lectura pura)...")
    print("  NOTA: nba_api puede tardar o fallar en conexiones cloud/VPN.\n")

    probe_subset = players[:2]
    results = []

    for p in probe_subset:
        bdl_id   = p["id"]
        first    = p.get("first_name", "")
        last     = p.get("last_name", "")
        position = p.get("position", "?")
        bdl_abbr = p.get("team", {}).get("abbreviation", "?")

        print(f"  Procesando: {first} {last} (bdl_id={bdl_id}, pos={position})")

        # Buscar en nba_api static data (sin red)
        candidate = find_nba_player_candidate(first, last)
        nba_id    = candidate["id"] if candidate else None
        nba_name  = candidate["full_name"] if candidate else "?"
        is_active = candidate["is_active"] if candidate else None

        # Obtener stats si encontramos nba_id
        stats      = None
        team_match = "?"
        if nba_id:
            print(f"    -> nba_id candidato: {nba_id} ({nba_name}, activo={is_active})")
            stats = get_career_stats_nba(nba_id)
            if stats:
                nba_team   = stats["team_abbr"]
                team_match = (
                    "OK COINCIDE" if nba_team == bdl_abbr
                    else f"DIFIERE (nba_api={nba_team}, bdl={bdl_abbr})"
                )
            else:
                team_match = "stats no disponibles"
        else:
            print(f"    -> Sin candidato unico en nba_api")

        results.append({
            "bdl_id":     bdl_id,
            "nombre":     f"{first} {last}",
            "pos":        position,
            "nba_id":     nba_id or "NULL",
            "stats":      stats,
            "team_match": team_match,
        })

    # 4. Imprimir tabla resumen
    print("\n" + "=" * 70)
    print("RESUMEN -- verificar manualmente en basketball-reference.com")
    print("=" * 70)

    header = (
        f"{'bdl_id':>8} | {'Nombre':<22} | {'P':>2} | {'nba_id':>8} | "
        f"{'Tmp':<8} | {'GP':>4} | {'PTS':>5} | {'AST':>5} | {'REB':>5} | Equipo"
    )
    print(header)
    print("-" * len(header))

    for r in results:
        s   = r["stats"]
        tmp = s["season_id"] if s else "?"
        gp  = str(s["gp"])   if s else "?"
        pts = str(s["pts"])  if s else "?"
        ast = str(s["ast"])  if s else "?"
        reb = str(s["reb"])  if s else "?"
        print(
            f"{str(r['bdl_id']):>8} | {r['nombre']:<22} | {r['pos']:>2} | "
            f"{str(r['nba_id']):>8} | {tmp:<8} | {gp:>4} | {pts:>5} | {ast:>5} | {reb:>5} | {r['team_match']}"
        )

    print("\n" + "=" * 70)
    print("PROXIMOS PASOS:")
    print("  1. Verifica cada jugador en https://www.basketball-reference.com")
    print("  2. Confirma que bdl_id y nba_id corresponden a la misma persona")
    print("  3. Confirma que los stats coinciden con la temporada mas reciente")
    print("  4. Si todo OK -> continuar a Fase 2b (migration 004)")
    print("  5. Si hay discrepancias -> revisar logica de cruce antes de expandir")
    print("=" * 70)

    # 5. Resto del roster (solo nombres, sin verificar)
    if len(players) > 2:
        print(f"\nOtros {len(players) - 2} jugadores en el roster BDL (no verificados aun):")
        for p in players[2:]:
            print(
                f"  bdl_id={p['id']} | "
                f"{p.get('first_name','')} {p.get('last_name','')} | "
                f"pos={p.get('position','?')} | "
                f"team={p.get('team', {}).get('abbreviation', '?')}"
            )


if __name__ == "__main__":
    main()
