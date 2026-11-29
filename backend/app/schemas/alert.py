from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class AlertPreferenceCreate(BaseModel):
    sport: str = "all"
    min_confidence: str = "high"
    min_ev: float | None = None

    model_config = {"from_attributes": True}


class AlertPreferenceOut(BaseModel):
    id: int
    user_id: int
    sport: str
    min_confidence: str
    min_ev: float | None
    active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class PendingAlertOut(BaseModel):
    id: int
    preference_id: int
    game_id: int
    prediction_id: int
    alert_reason: str
    summary: str | None
    created_at: datetime
    sent_at: datetime | None

    model_config = {"from_attributes": True}
