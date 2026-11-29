from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models.game import Game
from app.schemas.game import GameOut

router = APIRouter(prefix="/api/v1", tags=["games"])


@router.get("/games", response_model=list[GameOut])
def list_games(
    date_filter: date | None = Query(
        None,
        alias="date",
        description="Filtrar por fecha (YYYY-MM-DD). Sin valor devuelve partidos de hoy.",
    ),
    status: Literal["scheduled", "in_progress", "final", "all"] = Query(
        "all", description="Estado del partido"
    ),
    season: int | None = Query(None, description="Temporada (ej. 2026 = 2026-27)"),
    sport: Literal["nba", "mlb", "all"] = Query("nba", description="Deporte"),
    db: Session = Depends(get_db),
):
    """
    Lista partidos por deporte.
    Por defecto muestra los de hoy para NBA.
    """
    target_date = date_filter or date.today()

    q = (
        db.query(Game)
        .options(joinedload(Game.home_team), joinedload(Game.away_team))
        .filter(
            Game.scheduled_at >= datetime(
                target_date.year, target_date.month, target_date.day,
                tzinfo=timezone.utc
            ),
            Game.scheduled_at < datetime(
                target_date.year, target_date.month, target_date.day + 1,
                tzinfo=timezone.utc
            ),
        )
    )

    if status != "all":
        q = q.filter(Game.status == status)

    if season:
        q = q.filter(Game.season == season)

    if sport != "all":
        q = q.filter(Game.sport == sport)

    games = q.order_by(Game.scheduled_at).all()
    return games


@router.get("/games/{game_id}", response_model=GameOut)
def get_game(game_id: int, db: Session = Depends(get_db)):
    game = (
        db.query(Game)
        .options(joinedload(Game.home_team), joinedload(Game.away_team))
        .filter(Game.id == game_id)
        .first()
    )
    if not game:
        raise HTTPException(status_code=404, detail=f"Partido {game_id} no encontrado")
    return game
