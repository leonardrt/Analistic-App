from __future__ import annotations

from pydantic import BaseModel


class TeamOut(BaseModel):
    id: int
    name: str
    full_name: str
    abbreviation: str
    city: str
    conference: str | None
    division: str | None

    model_config = {"from_attributes": True}
