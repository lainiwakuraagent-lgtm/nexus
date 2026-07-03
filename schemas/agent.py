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
