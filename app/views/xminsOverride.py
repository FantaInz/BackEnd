from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


XMinsOverrideScope = Literal["next_gw", "all_gws"]


class XMinsOverrideUpsert(BaseModel):
    override_mins: float = Field(ge=0.0, le=90.0)
    scope: XMinsOverrideScope = "next_gw"
    note: str | None = None
    gameweek: int | None = Field(default=None, ge=1, le=38)


class XMinsOverrideRead(BaseModel):
    id: int
    player_id: int
    gameweek: int
    override_mins: float
    scope: XMinsOverrideScope
    note: str | None = None
    updated_at: datetime
    player_name: str | None = None
    team_id: int | None = None
    team_name: str | None = None
