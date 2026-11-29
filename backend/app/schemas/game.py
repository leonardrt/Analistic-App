from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel

from app.schemas.team import TeamOut


class GameOut(BaseModel):
    id: int
    home_team: TeamOut
    away_team: TeamOut
    scheduled_at: datetime
    status: str
    home_score: int | None
    away_score: int | None
    season: int
    season_type: str
    sport: str
    is_demo: bool

    model_config = {"from_attributes": True}
