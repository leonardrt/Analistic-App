from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.database import get_db
from app.models.player import Player
from app.models.player_team_history import PlayerTeamHistory
from app.models.player_season_stats import PlayerSeasonStats
from app.models.player_availability import PlayerAvailability
from app.models.team import Team
from app.schemas.player import (
    PlayerListItem,
    PlayerDetail,
    GameRosterOut,
)

router = APIRouter(prefix="/api/v1", tags=["players"])


@router.get("/players", response_model=list[PlayerListItem])
def list_players(
    team_id: int | None = Query(None, description="Filtrar por team.id interno"),
    bdl_team_id: int | None = Query(None, description="Filtrar por bdl team id"),
    season: int | None = Query(None, description="Temporada (ej. 2026). Default: sin filtro"),
    name: str | None = Query(None, description="Búsqueda por nombre (parcial, insensible a mayúsculas)"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    """
    Lista jugadores con filtros opcionales.
    - `team_id` + `season`: roster de un equipo en esa temporada (via PlayerTeamHistory).
    - `name`: búsqueda full-text simple.
    """
    query = db.query(Player).filter(Player.sport == "nba")

    if name:
        term = f"%{name.lower()}%"
        query = query.filter(
            (Player.first_name.ilike(term)) | (Player.last_name.ilike(term))
        )

    # Filtrar por equipo via PlayerTeamHistory
    resolved_team_id = team_id
    if bdl_team_id and not resolved_team_id:
        t = db.query(Team).filter_by(bdl_id=bdl_team_id, sport="nba").first()
        if t:
            resolved_team_id = t.id

    if resolved_team_id:
        s = season
        if s:
            query = query.join(
                PlayerTeamHistory,
                (PlayerTeamHistory.player_id == Player.id)
                & (PlayerTeamHistory.team_id == resolved_team_id)
                & (PlayerTeamHistory.season == s)
                & (PlayerTeamHistory.season_type == "regular"),
            )
        else:
            query = query.join(
                PlayerTeamHistory,
                (PlayerTeamHistory.player_id == Player.id)
                & (PlayerTeamHistory.team_id == resolved_team_id),
            ).distinct()

    players = (
        query
        .options(
            joinedload(Player.team_histories).joinedload(PlayerTeamHistory.team),
            joinedload(Player.season_stats),
        )
        .order_by(Player.last_name, Player.first_name)
        .offset(offset)
        .limit(limit)
        .all()
    )

    # Cuando no se pasa season, mostrar stats de la temporada activa
    effective_season = season or settings.nba_current_season

    # Attach latest availability for each player
    result = []
    for p in players:
        latest_avail = (
            db.query(PlayerAvailability)
            .filter_by(player_id=p.id, is_stale=False)
            .order_by(PlayerAvailability.captured_at.desc())
            .first()
        )
        result.append(PlayerListItem.from_orm_with_avail(p, latest_avail, effective_season))
    return result


@router.get("/players/{player_id}", response_model=PlayerDetail)
def get_player(
    player_id: int,
    db: Session = Depends(get_db),
):
    """
    Perfil completo de un jugador: datos básicos + stats por temporada
    + historial de equipos + disponibilidad actual.
    """
    player = (
        db.query(Player)
        .options(
            joinedload(Player.season_stats).joinedload(PlayerSeasonStats.team),
            joinedload(Player.team_histories).joinedload(PlayerTeamHistory.team),
        )
        .filter_by(id=player_id)
        .first()
    )
    if not player:
        raise HTTPException(status_code=404, detail="Jugador no encontrado")

    latest_avail = (
        db.query(PlayerAvailability)
        .filter_by(player_id=player_id, is_stale=False)
        .order_by(PlayerAvailability.captured_at.desc())
        .first()
    )

    return PlayerDetail.from_orm_full(player, latest_avail)


@router.get("/games/{game_id}/players", response_model=GameRosterOut)
def get_game_players(
    game_id: int,
    season: int | None = Query(None, description="Temporada. Default: inferida del partido"),
    db: Session = Depends(get_db),
):
    """
    Ambos rosters con disponibilidad para un partido dado.
    """
    from app.models.game import Game

    game = (
        db.query(Game)
        .options(joinedload(Game.home_team), joinedload(Game.away_team))
        .filter_by(id=game_id)
        .first()
    )
    if not game:
        raise HTTPException(status_code=404, detail="Partido no encontrado")

    s = season or game.season

    def _roster(team_id: int) -> list:
        # Outerjoin PlayerSeasonStats para filtrar jugadores activos.
        # BDL devuelve ~100 jugadores históricos por equipo; aquí retenemos
        # solo los que tienen stats reales en la temporada (nba_api) O están
        # id_verified (nba_api confirmó su asignación de equipo).
        players = (
            db.query(Player)
            .join(
                PlayerTeamHistory,
                (PlayerTeamHistory.player_id == Player.id)
                & (PlayerTeamHistory.team_id == team_id)
                & (PlayerTeamHistory.season == s)
                & (PlayerTeamHistory.season_type == "regular"),
            )
            .outerjoin(
                PlayerSeasonStats,
                (PlayerSeasonStats.player_id == Player.id)
                & (PlayerSeasonStats.season == s)
                & (PlayerSeasonStats.season_type == "regular"),
            )
            .filter(
                (Player.id_verified == True) | (PlayerSeasonStats.id.isnot(None))
            )
            .options(joinedload(Player.season_stats))
            .order_by(Player.last_name)
            .all()
        )
        result = []
        for p in players:
            avail = (
                db.query(PlayerAvailability)
                .filter_by(player_id=p.id, is_stale=False)
                .order_by(PlayerAvailability.captured_at.desc())
                .first()
            )
            result.append(PlayerListItem.from_orm_with_avail(p, avail, s))
        return result

    home_roster = _roster(game.home_team_id)
    away_roster = _roster(game.away_team_id)

    return GameRosterOut(
        game_id=game_id,
        home_team_abbr=game.home_team.abbreviation,
        away_team_abbr=game.away_team.abbreviation,
        season=s,
        coverage_note="Disponibilidad no disponible sin fuente confirmada.",
        home_roster=home_roster,
        away_roster=away_roster,
    )
