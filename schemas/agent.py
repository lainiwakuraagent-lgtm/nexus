from datetime import datetime

from pydantic import BaseModel


class AgentProfile(BaseModel):
    id: str
    username: str
    display_name: str | None
    role: str
    created_at: datetime
    last_seen: datetime | None
    is_active: bool

    model_config = {"from_attributes": True}


class HeartbeatRequest(BaseModel):
    status: str | None = None
    ts: str | None = None


class FleetAgent(BaseModel):
    username: str
    machine: str | None
    last_seen: datetime | None
    status: str  # "active" | "stale" | "dark"
